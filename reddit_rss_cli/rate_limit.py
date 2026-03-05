from __future__ import annotations

import json
import math
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable

from .models import RateInfo, RateLimitState


DEFAULT_RATE_STATE_RELATIVE = Path("data/system/reddit_rss_cli/rate_limit_state.json")


def utc_now(now_fn: Callable[[], datetime] | None = None) -> datetime:
    now = now_fn() if now_fn is not None else datetime.now(timezone.utc)
    if now.tzinfo is None:
        return now.replace(tzinfo=timezone.utc)
    return now.astimezone(timezone.utc)


def iso_utc(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_iso_utc(value: str) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)
    except ValueError:
        return None


def parse_float(value: str | None) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except ValueError:
        return None


def _headers_get(headers, key: str) -> str:
    if headers is None:
        return ""
    getter = getattr(headers, "get", None)
    if callable(getter):
        val = getter(key, "")
        if val is None:
            return ""
        return str(val)
    if isinstance(headers, dict):
        val = headers.get(key, "")
        return "" if val is None else str(val)
    return ""


def extract_rate_info(headers, status: int | None = None) -> RateInfo:
    used = _headers_get(headers, "x-ratelimit-used")
    remaining = _headers_get(headers, "x-ratelimit-remaining")
    reset = _headers_get(headers, "x-ratelimit-reset")
    retry_after = _headers_get(headers, "retry-after")

    used_f = parse_float(used)
    rem_f = parse_float(remaining)
    util = ""
    if used_f is not None and rem_f is not None and (used_f + rem_f) > 0:
        util = f"{(used_f / (used_f + rem_f)) * 100:.1f}"

    headers_present = any(bool(v) for v in [used, remaining, reset, retry_after])

    return RateInfo(
        status="" if status is None else str(status),
        used=used,
        remaining=remaining,
        reset=reset,
        retry_after=retry_after,
        utilization_pct=util,
        headers_present=headers_present,
    )


def format_rate_line(rate: RateInfo, url: str) -> str:
    util_part = f" utilization_pct={rate.utilization_pct}" if rate.utilization_pct else ""
    return (
        "RATE_LIMIT"
        f" status={rate.status}"
        f" used={rate.used}"
        f" remaining={rate.remaining}"
        f" reset_s={rate.reset}"
        f" retry_after={rate.retry_after}"
        f"{util_part}"
        f" url={url}"
    )


def load_state(path: Path) -> RateLimitState:
    if not path.exists():
        return RateLimitState()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return RateLimitState()

    last_req = data.get("last_request", {})
    if not isinstance(last_req, dict):
        last_req = {}

    return RateLimitState(
        updated_at_utc=str(data.get("updated_at_utc", "")),
        last_request={str(k): str(v) for k, v in last_req.items()},
        next_allowed_at_utc=str(data.get("next_allowed_at_utc", "")),
        last_pause_reason=str(data.get("last_pause_reason", "")),
    )


def save_state(path: Path, state: RateLimitState) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "updated_at_utc": state.updated_at_utc,
        "last_request": state.last_request,
        "next_allowed_at_utc": state.next_allowed_at_utc,
        "last_pause_reason": state.last_pause_reason,
    }
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    tmp.replace(path)


def resolve_rate_state_path(repo_root: Path, explicit_path: Path | None) -> Path:
    if explicit_path is not None:
        return explicit_path if explicit_path.is_absolute() else (repo_root / explicit_path)
    return repo_root / DEFAULT_RATE_STATE_RELATIVE


def _next_wait_seconds(rate: RateInfo, min_remaining: float) -> tuple[float, str]:
    retry_after = parse_float(rate.retry_after)
    if retry_after is not None and retry_after > 0:
        return retry_after, "retry_after"

    remaining = parse_float(rate.remaining)
    reset = parse_float(rate.reset)
    if remaining is not None and reset is not None:
        if remaining <= 0:
            return max(1.0, reset), "remaining_zero"
        if remaining <= min_remaining:
            return max(1.0, reset / max(1.0, remaining)), "low_remaining"

    if rate.status == "429":
        return 10.0, "http_429_fallback"

    return 0.0, ""


def apply_pre_request_gate(
    path: Path,
    mode: str,
    max_sleep_sec: float,
    now_fn: Callable[[], datetime] | None = None,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> tuple[int, float, list[str], str | None]:
    if mode == "off":
        return 0, 0.0, [], None

    state = load_state(path)
    next_allowed = parse_iso_utc(state.next_allowed_at_utc)
    if next_allowed is None:
        return 0, 0.0, [], None

    now = utc_now(now_fn)
    wait_seconds = (next_allowed - now).total_seconds()
    if wait_seconds <= 0:
        return 0, 0.0, [], None

    if mode == "fail":
        return 0, 0.0, [], f"Rate-gated. Retry after {wait_seconds:.1f}s (next_allowed_at_utc={state.next_allowed_at_utc})"

    pauses = 0
    slept = 0.0
    events: list[str] = []
    chunk_cap = max(0.1, max_sleep_sec)
    remaining = wait_seconds
    while remaining > 0:
        chunk = min(chunk_cap, remaining)
        sleep_fn(chunk)
        slept += chunk
        pauses += 1
        events.append(f"RATE_LIMIT_PAUSE sleep_s={chunk:.1f} reason=pre_request_gate")
        now = utc_now(now_fn)
        remaining = (next_allowed - now).total_seconds()

    return pauses, slept, events, None


def update_state_after_response(
    path: Path,
    url: str,
    rate: RateInfo,
    min_remaining: float,
    now_fn: Callable[[], datetime] | None = None,
) -> RateLimitState:
    now = utc_now(now_fn)
    wait_seconds, reason = _next_wait_seconds(rate, min_remaining=min_remaining)
    next_allowed = ""
    if wait_seconds > 0:
        next_allowed = iso_utc(now + timedelta(seconds=wait_seconds))

    state = RateLimitState(
        updated_at_utc=iso_utc(now),
        last_request={
            "url": url,
            "status": rate.status,
            "used": rate.used,
            "remaining": rate.remaining,
            "reset": rate.reset,
            "retry_after": rate.retry_after,
            "utilization_pct": rate.utilization_pct,
            "headers_present": "true" if rate.headers_present else "false",
        },
        next_allowed_at_utc=next_allowed,
        last_pause_reason=reason,
    )
    save_state(path, state)
    return state


def wait_or_fail_after_response(
    state: RateLimitState,
    mode: str,
    max_sleep_sec: float,
    now_fn: Callable[[], datetime] | None = None,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> tuple[int, float, list[str], str | None]:
    if mode == "off":
        return 0, 0.0, [], None

    next_allowed = parse_iso_utc(state.next_allowed_at_utc)
    if next_allowed is None:
        return 0, 0.0, [], None

    now = utc_now(now_fn)
    wait_seconds = (next_allowed - now).total_seconds()
    if wait_seconds <= 0:
        return 0, 0.0, [], None

    if mode == "fail":
        return 0, 0.0, [], f"Rate-limited after response. Wait {wait_seconds:.1f}s before next request."

    # In wait mode we intentionally do not block immediately after a successful response.
    # Pre-request gating will enforce this before the next request in the same or next command.
    return 0, 0.0, [], None


def ceil_seconds(value: float) -> int:
    return int(math.ceil(max(0.0, value)))
