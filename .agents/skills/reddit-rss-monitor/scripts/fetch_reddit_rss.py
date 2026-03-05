#!/usr/bin/env python3
"""Fetch Reddit subreddit RSS and write a markdown digest."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[4]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from reddit_rss_cli.operations import fetch_subreddit
from reddit_rss_cli.rate_limit import format_rate_line, resolve_rate_state_path


DEFAULT_USER_AGENT = "reddit-rss-monitor/0.1"


def main() -> int:
    parser = argparse.ArgumentParser(description="Fetch Reddit RSS feed and write a markdown digest.")
    parser.add_argument("--subreddit", default="technology", help="Subreddit name without r/ prefix")
    parser.add_argument("--sort", default="new", choices=["new", "hot", "top", "rising"], help="Feed sort")
    parser.add_argument("--limit", type=int, default=10, help="Maximum entries requested")
    parser.add_argument("--query", default=None, help="Optional subreddit search query")
    parser.add_argument("--time", default="week", choices=["hour", "day", "week", "month", "year", "all"], help="Time filter used only with --query")
    parser.add_argument("--after", default=None, help="Pagination marker for listing feeds (e.g. t3_<id>)")
    parser.add_argument("--user-agent", default=DEFAULT_USER_AGENT, help="HTTP User-Agent")
    args = parser.parse_args()

    rate_state_path = resolve_rate_state_path(REPO_ROOT, None)
    result, adjusted = fetch_subreddit(
        repo_root=REPO_ROOT,
        subreddit=args.subreddit,
        sort=args.sort,
        limit=args.limit,
        query=args.query,
        time_filter=args.time,
        after=args.after,
        user_agent=args.user_agent,
        rate_mode="wait",
        rate_min_remaining=5.0,
        rate_max_sleep_sec=20.0,
        rate_state_path=rate_state_path,
    )

    if adjusted is not None:
        print(f"Adjusted --limit from {args.limit} to {adjusted} (allowed range: 1..100)")

    for event in result.rate_events:
        print(format_rate_line(event.info, event.url))
    for line in result.pause_events:
        print(line)

    print(f"Wrote {result.entries_written} entries to {result.output_path.relative_to(REPO_ROOT)}")
    print(f"Source: {result.source_url}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
