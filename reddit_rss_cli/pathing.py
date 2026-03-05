from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from .reddit_urls import slugify


def utc_timestamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def subreddit_history_path(repo_root: Path, subreddit: str, sort: str, query: str | None, time_filter: str, after: str | None, timestamp: str | None = None) -> Path:
    ts = timestamp or utc_timestamp()
    default_name = sort
    if query:
        default_name = f"search__{slugify(query)}__{sort}__{time_filter}"
    elif after:
        default_name = f"{sort}__after__{slugify(after, max_len=32)}"

    return repo_root / "data/subreddits" / subreddit.lower() / "history" / f"{default_name}__{ts}.md"


def sitewide_search_history_path(
    repo_root: Path, query: str, sort: str, time_filter: str, timestamp: str | None = None,
) -> Path:
    ts = timestamp or utc_timestamp()
    name = f"search__{slugify(query)}__{sort}__{time_filter}__{ts}.md"
    return repo_root / "data" / "search" / "history" / name


def user_overview_path(repo_root: Path, username: str) -> Path:
    return repo_root / "data/users" / username.lower() / "overview.md"


def user_submitted_history_path(repo_root: Path, username: str, timestamp: str | None = None) -> Path:
    ts = timestamp or utc_timestamp()
    return repo_root / "data/users" / username.lower() / "submitted" / "history" / f"submitted__{ts}.md"


def user_comments_history_path(repo_root: Path, username: str, source: str, timestamp: str | None = None) -> Path:
    ts = timestamp or utc_timestamp()
    return repo_root / "data/users" / username.lower() / "comments" / "history" / f"{source}__{ts}.md"


def thread_path(repo_root: Path, subreddit: str, title: str, post_id: str) -> Path:
    return repo_root / "data/threads" / subreddit.lower() / f"{slugify(title, fallback='thread')}__{post_id}.md"
