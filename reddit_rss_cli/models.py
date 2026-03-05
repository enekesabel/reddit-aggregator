from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class RateInfo:
    status: str = ""
    used: str = ""
    remaining: str = ""
    reset: str = ""
    retry_after: str = ""
    utilization_pct: str = ""
    headers_present: bool = False


@dataclass
class RateEvent:
    url: str
    info: RateInfo


@dataclass
class ThreadWriteResult:
    url: str
    output_path: Path
    skipped: bool
    post_id: str
    subreddit: str
    title: str
    comments: int


@dataclass
class OperationResult:
    output_path: Path | None = None
    source_url: str = ""
    entries_written: int | None = None
    written: int = 0
    skipped: int = 0
    rate_events: list[RateEvent] = field(default_factory=list)
    pauses_applied: int = 0
    sleep_seconds: float = 0.0
    pause_events: list[str] = field(default_factory=list)
    page_events: list[str] = field(default_factory=list)
    thread_results: list[ThreadWriteResult] = field(default_factory=list)


@dataclass
class RateLimitState:
    updated_at_utc: str = ""
    last_request: dict[str, str] = field(default_factory=dict)
    next_allowed_at_utc: str = ""
    last_pause_reason: str = ""
