#!/usr/bin/env python3
"""Store selected Reddit threads as per-thread markdown files."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[4]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from reddit_rss_cli.operations import extract_urls_from_digest, fetch_threads, parse_indices
from reddit_rss_cli.rate_limit import format_rate_line, resolve_rate_state_path


DEFAULT_USER_AGENT = "reddit-rss-monitor/0.1"
COMMENT_SORT_OPTIONS = ["best", "new", "top", "controversial", "old", "qa"]


def main() -> int:
    parser = argparse.ArgumentParser(description="Store selected Reddit threads to markdown files.")
    parser.add_argument("--url", action="append", default=[], help="Thread URL to store (repeatable)")
    parser.add_argument("--from-digest", default=None, help="Existing markdown digest to select links from")
    parser.add_argument("--indices", default=None, help="Comma-separated thread numbers from digest (e.g. 1,4,8)")
    parser.add_argument("--overwrite", action="store_true", help="Overwrite existing thread files")
    parser.add_argument(
        "--comment-sort",
        default="best",
        choices=COMMENT_SORT_OPTIONS,
        help="Comment ordering used for thread JSON fetch",
    )
    parser.add_argument("--user-agent", default=DEFAULT_USER_AGENT, help="HTTP User-Agent")
    args = parser.parse_args()

    urls = list(args.url)
    if args.from_digest:
        if not args.indices:
            raise SystemExit("--indices is required when using --from-digest")
        indices = parse_indices(args.indices)
        urls.extend(extract_urls_from_digest(Path(args.from_digest), indices))

    if not urls:
        raise SystemExit("Provide at least one --url or use --from-digest with --indices")

    rate_state_path = resolve_rate_state_path(REPO_ROOT, None)
    result = fetch_threads(
        repo_root=REPO_ROOT,
        urls=urls,
        overwrite=args.overwrite,
        comment_sort=args.comment_sort,
        user_agent=args.user_agent,
        rate_mode="wait",
        rate_min_remaining=5.0,
        rate_max_sleep_sec=20.0,
        rate_state_path=rate_state_path,
    )

    for line in result.pause_events:
        print(line)

    for idx, item in enumerate(result.thread_results):
        if idx < len(result.rate_events):
            event = result.rate_events[idx]
            print(format_rate_line(event.info, event.url))
        rel = item.output_path.relative_to(REPO_ROOT)
        if item.skipped:
            print(f"Skipped existing: {rel}")
        else:
            print(f"Wrote: {rel}")

    print(f"Done. Written={result.written}, Skipped={result.skipped}, Requested={len(urls)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
