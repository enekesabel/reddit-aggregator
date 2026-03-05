from __future__ import annotations

import re
from pathlib import Path

from .atom_parse import (
    parse_comments_listing_json,
    parse_subreddit_feed,
    parse_user_comments_rss,
    parse_user_overview_feed,
    parse_user_submitted_feed,
)
from .http_client import request_json, request_text
from .models import OperationResult, RateEvent, ThreadWriteResult
from .pathing import (
    sitewide_search_history_path,
    subreddit_history_path,
    thread_path,
    user_comments_history_path,
    user_overview_path,
    user_submitted_history_path,
)
from .reddit_urls import (
    build_sitewide_search_url,
    build_subreddit_feed_url,
    build_user_comments_json_url,
    build_user_comments_rss_url,
    build_user_overview_url,
    build_user_submitted_url,
    normalize_thread_url,
    thread_json_url,
)
from .render_markdown import (
    subreddit_digest_markdown,
    thread_markdown,
    user_comments_markdown,
    user_overview_markdown,
    user_submitted_markdown,
)
from .thread_parse import parse_thread_payload


MAX_LIMIT = 100
MAX_TOTAL_COMMENTS = 1000
MAX_COMMENT_LIMIT = 500


def _clamp_limit(limit: int, max_limit: int = MAX_LIMIT) -> int:
    return max(1, min(limit, max_limit))


def _ensure_parent(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)


def fetch_subreddit(
    *,
    repo_root: Path,
    subreddit: str,
    sort: str,
    limit: int,
    query: str | None,
    time_filter: str,
    after: str | None,
    user_agent: str,
    rate_mode: str,
    rate_min_remaining: float,
    rate_max_sleep_sec: float,
    rate_state_path: Path,
) -> tuple[OperationResult, int | None]:
    limit_clamped = _clamp_limit(limit)
    url = build_subreddit_feed_url(subreddit, sort, limit_clamped, query, time_filter, after)
    response = request_text(
        url=url,
        user_agent=user_agent,
        rate_mode=rate_mode,
        rate_min_remaining=rate_min_remaining,
        rate_max_sleep_sec=rate_max_sleep_sec,
        rate_state_path=rate_state_path,
    )
    meta, entries = parse_subreddit_feed(str(response.payload))
    markdown = subreddit_digest_markdown(meta, entries, url)

    out_path = subreddit_history_path(
        repo_root=repo_root,
        subreddit=subreddit,
        sort=sort,
        query=query,
        time_filter=time_filter,
        after=after,
    )
    _ensure_parent(out_path)
    out_path.write_text(markdown, encoding="utf-8")

    result = OperationResult(
        output_path=out_path,
        source_url=url,
        entries_written=len(entries),
        rate_events=[RateEvent(url=url, info=response.rate)],
        pauses_applied=response.pauses_applied,
        sleep_seconds=response.sleep_seconds,
        pause_events=list(response.pause_events),
    )
    adjusted = limit_clamped if limit_clamped != limit else None
    return result, adjusted


def fetch_sitewide_search(
    *,
    repo_root: Path,
    query: str,
    sort: str,
    time_filter: str,
    limit: int,
    user_agent: str,
    rate_mode: str,
    rate_min_remaining: float,
    rate_max_sleep_sec: float,
    rate_state_path: Path,
) -> tuple[OperationResult, int | None]:
    limit_clamped = _clamp_limit(limit)
    url = build_sitewide_search_url(query, sort, time_filter, limit_clamped)
    response = request_text(
        url=url,
        user_agent=user_agent,
        rate_mode=rate_mode,
        rate_min_remaining=rate_min_remaining,
        rate_max_sleep_sec=rate_max_sleep_sec,
        rate_state_path=rate_state_path,
    )
    meta, entries = parse_subreddit_feed(str(response.payload))
    markdown = subreddit_digest_markdown(meta, entries, url)

    out_path = sitewide_search_history_path(
        repo_root=repo_root,
        query=query,
        sort=sort,
        time_filter=time_filter,
    )
    _ensure_parent(out_path)
    out_path.write_text(markdown, encoding="utf-8")

    result = OperationResult(
        output_path=out_path,
        source_url=url,
        entries_written=len(entries),
        rate_events=[RateEvent(url=url, info=response.rate)],
        pauses_applied=response.pauses_applied,
        sleep_seconds=response.sleep_seconds,
        pause_events=list(response.pause_events),
    )
    adjusted = limit_clamped if limit_clamped != limit else None
    return result, adjusted


def fetch_user_overview(
    *,
    repo_root: Path,
    username: str,
    limit: int,
    user_agent: str,
    rate_mode: str,
    rate_min_remaining: float,
    rate_max_sleep_sec: float,
    rate_state_path: Path,
) -> tuple[OperationResult, int | None]:
    limit_clamped = _clamp_limit(limit)
    url = build_user_overview_url(username, limit_clamped)
    response = request_text(
        url=url,
        user_agent=user_agent,
        rate_mode=rate_mode,
        rate_min_remaining=rate_min_remaining,
        rate_max_sleep_sec=rate_max_sleep_sec,
        rate_state_path=rate_state_path,
    )
    meta, entries = parse_user_overview_feed(str(response.payload))
    markdown = user_overview_markdown(username, meta, entries, url)

    out_path = user_overview_path(repo_root, username)
    _ensure_parent(out_path)
    out_path.write_text(markdown, encoding="utf-8")

    result = OperationResult(
        output_path=out_path,
        source_url=url,
        entries_written=len(entries),
        rate_events=[RateEvent(url=url, info=response.rate)],
        pauses_applied=response.pauses_applied,
        sleep_seconds=response.sleep_seconds,
        pause_events=list(response.pause_events),
    )
    adjusted = limit_clamped if limit_clamped != limit else None
    return result, adjusted


def fetch_user_submitted(
    *,
    repo_root: Path,
    username: str,
    limit: int,
    user_agent: str,
    rate_mode: str,
    rate_min_remaining: float,
    rate_max_sleep_sec: float,
    rate_state_path: Path,
) -> tuple[OperationResult, int | None]:
    limit_clamped = _clamp_limit(limit)
    url = build_user_submitted_url(username, limit_clamped)
    response = request_text(
        url=url,
        user_agent=user_agent,
        rate_mode=rate_mode,
        rate_min_remaining=rate_min_remaining,
        rate_max_sleep_sec=rate_max_sleep_sec,
        rate_state_path=rate_state_path,
    )

    meta, posts = parse_user_submitted_feed(str(response.payload))
    markdown = user_submitted_markdown(username, url, meta, posts)

    out_path = user_submitted_history_path(repo_root, username)
    _ensure_parent(out_path)
    out_path.write_text(markdown, encoding="utf-8")

    result = OperationResult(
        output_path=out_path,
        source_url=url,
        entries_written=len(posts),
        rate_events=[RateEvent(url=url, info=response.rate)],
        pauses_applied=response.pauses_applied,
        sleep_seconds=response.sleep_seconds,
        pause_events=list(response.pause_events),
    )
    adjusted = limit_clamped if limit_clamped != limit else None
    return result, adjusted


def fetch_user_comments(
    *,
    repo_root: Path,
    username: str,
    source: str,
    limit: int,
    max_total: int,
    user_agent: str,
    rate_mode: str,
    rate_min_remaining: float,
    rate_max_sleep_sec: float,
    rate_state_path: Path,
) -> tuple[OperationResult, dict[str, int | None]]:
    limit_clamped = _clamp_limit(limit)
    max_total_clamped = max(1, min(max_total, MAX_TOTAL_COMMENTS))

    comments: list[dict[str, str]] = []
    source_url = ""
    rate_events: list[RateEvent] = []
    pause_events: list[str] = []
    total_pauses = 0
    total_sleep = 0.0
    page_events: list[str] = []

    if source == "rss":
        source_url = build_user_comments_rss_url(username, limit_clamped)
        response = request_text(
            url=source_url,
            user_agent=user_agent,
            rate_mode=rate_mode,
            rate_min_remaining=rate_min_remaining,
            rate_max_sleep_sec=rate_max_sleep_sec,
            rate_state_path=rate_state_path,
        )
        comments = parse_user_comments_rss(str(response.payload), username)
        if len(comments) > max_total_clamped:
            comments = comments[:max_total_clamped]

        rate_events.append(RateEvent(url=source_url, info=response.rate))
        pause_events.extend(response.pause_events)
        total_pauses += response.pauses_applied
        total_sleep += response.sleep_seconds
    else:
        after: str | None = None
        page = 0
        while len(comments) < max_total_clamped:
            page += 1
            request_limit = min(limit_clamped, max_total_clamped - len(comments))
            source_url = build_user_comments_json_url(username, request_limit, after)
            response = request_json(
                url=source_url,
                user_agent=user_agent,
                rate_mode=rate_mode,
                rate_min_remaining=rate_min_remaining,
                rate_max_sleep_sec=rate_max_sleep_sec,
                rate_state_path=rate_state_path,
            )
            page_items, after = parse_comments_listing_json(response.payload)
            if not page_items:
                break
            comments.extend(page_items)
            page_events.append(f"PAGE {page} fetched={len(page_items)} total={len(comments)} after={after or ''}")

            rate_events.append(RateEvent(url=source_url, info=response.rate))
            pause_events.extend(response.pause_events)
            total_pauses += response.pauses_applied
            total_sleep += response.sleep_seconds

            if not after:
                break

    markdown = user_comments_markdown(username, source, source_url, comments)
    out_path = user_comments_history_path(repo_root, username, source)
    _ensure_parent(out_path)
    out_path.write_text(markdown, encoding="utf-8")

    result = OperationResult(
        output_path=out_path,
        source_url=source_url,
        entries_written=len(comments),
        rate_events=rate_events,
        pauses_applied=total_pauses,
        sleep_seconds=total_sleep,
        pause_events=pause_events,
        page_events=page_events,
    )

    adjusted = {
        "limit": limit_clamped if limit_clamped != limit else None,
        "max_total": max_total_clamped if max_total_clamped != max_total else None,
    }
    return result, adjusted


def parse_indices(raw: str) -> list[int]:
    indices: list[int] = []
    for part in raw.split(","):
        part = part.strip()
        if not part:
            continue
        indices.append(int(part))
    return indices


def extract_urls_from_digest(path: Path, indices: list[int]) -> list[str]:
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()
    selected: dict[int, str] = {}
    current_index: int | None = None

    for line in lines:
        heading = re.match(r"^###\s+(\d+)\.\s+", line)
        if heading:
            current_index = int(heading.group(1))
            continue

        if current_index is None:
            continue

        link_match = re.match(r"^- Link:\s+(https://www\.reddit\.com/\S+)", line.strip())
        if link_match and current_index in indices:
            selected[current_index] = link_match.group(1)

    missing = [idx for idx in indices if idx not in selected]
    if missing:
        raise ValueError(f"Could not find links for indices: {missing}")

    return [selected[idx] for idx in indices]


def fetch_threads(
    *,
    repo_root: Path,
    urls: list[str],
    overwrite: bool,
    comment_sort: str,
    user_agent: str,
    rate_mode: str,
    rate_min_remaining: float,
    rate_max_sleep_sec: float,
    rate_state_path: Path,
) -> OperationResult:
    result = OperationResult()
    result.written = 0
    result.skipped = 0

    for raw_url in urls:
        thread_url = normalize_thread_url(raw_url)
        json_url = thread_json_url(thread_url, MAX_COMMENT_LIMIT, comment_sort)
        response = request_json(
            url=json_url,
            user_agent=user_agent,
            rate_mode=rate_mode,
            rate_min_remaining=rate_min_remaining,
            rate_max_sleep_sec=rate_max_sleep_sec,
            rate_state_path=rate_state_path,
        )
        result.rate_events.append(RateEvent(url=json_url, info=response.rate))
        result.pause_events.extend(response.pause_events)
        result.pauses_applied += response.pauses_applied
        result.sleep_seconds += response.sleep_seconds

        thread = parse_thread_payload(thread_url, response.payload, comment_sort)
        out_path = thread_path(
            repo_root=repo_root,
            subreddit=str(thread["subreddit"]),
            title=str(thread["title"]),
            post_id=str(thread["post_id"]),
        )
        _ensure_parent(out_path)

        if out_path.exists() and not overwrite:
            result.skipped += 1
            result.thread_results.append(
                ThreadWriteResult(
                    url=thread_url,
                    output_path=out_path,
                    skipped=True,
                    post_id=str(thread["post_id"]),
                    subreddit=str(thread["subreddit"]),
                    title=str(thread["title"]),
                    comments=int(thread["num_comments"]),
                )
            )
            continue

        markdown = thread_markdown(thread)
        out_path.write_text(markdown, encoding="utf-8")
        result.written += 1
        result.thread_results.append(
            ThreadWriteResult(
                url=thread_url,
                output_path=out_path,
                skipped=False,
                post_id=str(thread["post_id"]),
                subreddit=str(thread["subreddit"]),
                title=str(thread["title"]),
                comments=int(thread["num_comments"]),
            )
        )

    result.entries_written = len(urls)
    if result.thread_results:
        # Keep legacy-style single output reference for callers that fetch one URL.
        result.output_path = result.thread_results[-1].output_path
        result.source_url = result.thread_results[-1].url

    return result
