#!/usr/bin/env python3
"""Fetch a Reddit user's comments feed and store raw history snapshot."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[4]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from reddit_rss_cli.operations import fetch_user_comments
from reddit_rss_cli.rate_limit import format_rate_line, resolve_rate_state_path


DEFAULT_USER_AGENT = "reddit-rss-monitor/0.1"
MAX_TOTAL_COMMENTS = 1000


def main() -> int:
    parser = argparse.ArgumentParser(description="Fetch user comments and store raw history snapshot.")
    parser.add_argument("--username", required=True, help="Reddit username without u/ prefix")
    parser.add_argument("--source", choices=["json", "rss"], default="json", help="Feed source")
    parser.add_argument("--limit", type=int, default=100, help="Per-request/page size (1..100)")
    parser.add_argument("--max-total", type=int, default=MAX_TOTAL_COMMENTS, help="Maximum comments to fetch")
    parser.add_argument(
        "--rate-pause",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Auto-pause when rate headers indicate low remaining budget",
    )
    parser.add_argument("--rate-min-remaining", type=float, default=5.0, help="Pause threshold for remaining")
    parser.add_argument("--rate-max-sleep-sec", type=float, default=20.0, help="Max pause duration")
    parser.add_argument("--user-agent", default=DEFAULT_USER_AGENT, help="HTTP User-Agent")
    args = parser.parse_args()

    rate_state_path = resolve_rate_state_path(REPO_ROOT, None)
    rate_mode = "wait" if args.rate_pause else "off"

    result, adjusted = fetch_user_comments(
        repo_root=REPO_ROOT,
        username=args.username,
        source=args.source,
        limit=args.limit,
        max_total=args.max_total,
        user_agent=args.user_agent,
        rate_mode=rate_mode,
        rate_min_remaining=args.rate_min_remaining,
        rate_max_sleep_sec=args.rate_max_sleep_sec,
        rate_state_path=rate_state_path,
    )

    if adjusted["limit"] is not None:
        print(f"Adjusted --limit from {args.limit} to {adjusted['limit']} (allowed range: 1..100)")
    if adjusted["max_total"] is not None:
        print(
            f"Adjusted --max-total from {args.max_total} to {adjusted['max_total']} "
            f"(allowed range: 1..{MAX_TOTAL_COMMENTS})"
        )

    for event in result.rate_events:
        print(format_rate_line(event.info, event.url))
    for line in result.pause_events:
        print(line)
    for line in result.page_events:
        print(line)

    print(f"Wrote {result.entries_written} entries to {result.output_path.relative_to(REPO_ROOT)}")
    print(f"Source: {result.source_url}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
