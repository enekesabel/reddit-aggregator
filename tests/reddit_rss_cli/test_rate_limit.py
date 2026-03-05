from __future__ import annotations

from datetime import datetime, timedelta, timezone

from reddit_rss_cli.models import RateInfo
from reddit_rss_cli.rate_limit import (
    apply_pre_request_gate,
    extract_rate_info,
    format_rate_line,
    load_state,
    update_state_after_response,
)


def test_extract_rate_info_utilization() -> None:
    headers = {
        "x-ratelimit-used": "10",
        "x-ratelimit-remaining": "90",
        "x-ratelimit-reset": "60",
    }
    rate = extract_rate_info(headers, status=200)
    assert rate.status == "200"
    assert rate.utilization_pct == "10.0"
    assert rate.headers_present is True


def test_format_rate_line_shape() -> None:
    rate = RateInfo(status="200", used="1", remaining="2", reset="3", retry_after="", utilization_pct="33.3")
    line = format_rate_line(rate, "https://example.com")
    assert line.startswith("RATE_LIMIT ")
    assert "status=200" in line
    assert "utilization_pct=33.3" in line


def test_pre_gate_fail_mode(tmp_path) -> None:
    state_path = tmp_path / "state.json"
    now = datetime(2026, 1, 1, tzinfo=timezone.utc)
    rate = RateInfo(status="200", remaining="0", reset="30", headers_present=True)
    update_state_after_response(state_path, "https://reddit.com", rate, min_remaining=5.0, now_fn=lambda: now)

    pauses, slept, events, err = apply_pre_request_gate(
        state_path,
        mode="fail",
        max_sleep_sec=20.0,
        now_fn=lambda: now,
    )
    assert pauses == 0
    assert slept == 0.0
    assert events == []
    assert err is not None


def test_pre_gate_wait_mode_sleeps_in_chunks(tmp_path) -> None:
    state_path = tmp_path / "state.json"
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    current = {"value": start}

    def now_fn() -> datetime:
        return current["value"]

    def sleep_fn(seconds: float) -> None:
        current["value"] = current["value"] + timedelta(seconds=seconds)

    rate = RateInfo(status="200", retry_after="25", headers_present=True)
    update_state_after_response(state_path, "https://reddit.com", rate, min_remaining=5.0, now_fn=now_fn)

    pauses, slept, events, err = apply_pre_request_gate(
        state_path,
        mode="wait",
        max_sleep_sec=10.0,
        now_fn=now_fn,
        sleep_fn=sleep_fn,
    )
    assert err is None
    assert pauses == 3
    assert slept == 25.0
    assert len(events) == 3


def test_update_state_persists_next_allowed(tmp_path) -> None:
    state_path = tmp_path / "state.json"
    now = datetime(2026, 1, 1, tzinfo=timezone.utc)
    rate = RateInfo(status="200", remaining="1", reset="10", headers_present=True)

    update_state_after_response(state_path, "https://reddit.com", rate, min_remaining=5.0, now_fn=lambda: now)
    state = load_state(state_path)
    assert state.next_allowed_at_utc != ""
    assert state.last_request["url"] == "https://reddit.com"
