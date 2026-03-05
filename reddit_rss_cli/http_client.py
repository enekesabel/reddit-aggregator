from __future__ import annotations

import json
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Callable
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from .models import RateInfo
from .rate_limit import (
    apply_pre_request_gate,
    extract_rate_info,
    update_state_after_response,
    wait_or_fail_after_response,
)


@dataclass
class HttpResult:
    payload: object
    rate: RateInfo
    pauses_applied: int
    sleep_seconds: float
    pause_events: list[str]


class RateGateError(RuntimeError):
    pass


def request_text(
    *,
    url: str,
    user_agent: str,
    rate_mode: str,
    rate_min_remaining: float,
    rate_max_sleep_sec: float,
    rate_state_path: Path,
    now_fn: Callable[[], datetime] | None = None,
    sleep_fn: Callable[[float], None] = time.sleep,
    urlopen_fn=urlopen,
) -> HttpResult:
    pre_pauses, pre_sleep, pre_events, pre_err = apply_pre_request_gate(
        path=rate_state_path,
        mode=rate_mode,
        max_sleep_sec=rate_max_sleep_sec,
        now_fn=now_fn,
        sleep_fn=sleep_fn,
    )
    if pre_err:
        raise RateGateError(pre_err)

    req = Request(url, headers={"User-Agent": user_agent})
    try:
        with urlopen_fn(req, timeout=30) as resp:
            rate = extract_rate_info(resp.headers, getattr(resp, "status", None))
            text = resp.read().decode("utf-8", errors="replace")
    except HTTPError as err:
        rate = extract_rate_info(err.headers, err.code)
        state = update_state_after_response(
            path=rate_state_path,
            url=url,
            rate=rate,
            min_remaining=rate_min_remaining,
            now_fn=now_fn,
        )
        _p2, _s2, _e2, post_err = wait_or_fail_after_response(
            state,
            mode=rate_mode,
            max_sleep_sec=rate_max_sleep_sec,
            now_fn=now_fn,
            sleep_fn=sleep_fn,
        )
        if post_err:
            raise RateGateError(post_err) from err
        raise

    state = update_state_after_response(
        path=rate_state_path,
        url=url,
        rate=rate,
        min_remaining=rate_min_remaining,
        now_fn=now_fn,
    )
    _p2, _s2, _e2, post_err = wait_or_fail_after_response(
        state,
        mode=rate_mode,
        max_sleep_sec=rate_max_sleep_sec,
        now_fn=now_fn,
        sleep_fn=sleep_fn,
    )
    if post_err:
        raise RateGateError(post_err)

    return HttpResult(
        payload=text,
        rate=rate,
        pauses_applied=pre_pauses,
        sleep_seconds=pre_sleep,
        pause_events=pre_events,
    )


def request_json(**kwargs) -> HttpResult:
    result = request_text(**kwargs)
    payload = json.loads(str(result.payload))
    return HttpResult(
        payload=payload,
        rate=result.rate,
        pauses_applied=result.pauses_applied,
        sleep_seconds=result.sleep_seconds,
        pause_events=result.pause_events,
    )
