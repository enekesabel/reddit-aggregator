from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .operations import (
    extract_urls_from_digest,
    fetch_subreddit,
    fetch_threads,
    fetch_user_comments,
    fetch_user_overview,
    fetch_user_submitted,
    parse_indices,
)
from .rate_limit import format_rate_line, resolve_rate_state_path


DEFAULT_USER_AGENT = "reddit-rss-cli/0.1"


def resolve_repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


def add_shared_rate_flags(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--rate-mode", choices=["wait", "fail", "off"], default="wait")
    parser.add_argument("--rate-min-remaining", type=float, default=5.0)
    parser.add_argument("--rate-max-sleep-sec", type=float, default=20.0)
    parser.add_argument("--rate-state-path", type=Path, default=None)


def print_rate_events(result) -> None:
    for event in result.rate_events:
        print(format_rate_line(event.info, event.url))
    for pause in result.pause_events:
        print(pause)


def cmd_fetch_subreddit(args: argparse.Namespace) -> int:
    repo_root = args.repo_root.resolve()
    state_path = resolve_rate_state_path(repo_root, args.rate_state_path)
    result, adjusted_limit = fetch_subreddit(
        repo_root=repo_root,
        subreddit=args.subreddit,
        sort=args.sort,
        limit=args.limit,
        query=args.query,
        time_filter=args.time,
        after=args.after,
        user_agent=args.user_agent,
        rate_mode=args.rate_mode,
        rate_min_remaining=args.rate_min_remaining,
        rate_max_sleep_sec=args.rate_max_sleep_sec,
        rate_state_path=state_path,
    )
    if adjusted_limit is not None:
        print(f"Adjusted --limit from {args.limit} to {adjusted_limit} (allowed range: 1..100)")
    print_rate_events(result)
    print(f"Wrote {result.entries_written} entries to {result.output_path}")
    print(f"Source: {result.source_url}")
    return 0


def cmd_fetch_user_overview(args: argparse.Namespace) -> int:
    repo_root = args.repo_root.resolve()
    state_path = resolve_rate_state_path(repo_root, args.rate_state_path)
    result, adjusted_limit = fetch_user_overview(
        repo_root=repo_root,
        username=args.username,
        limit=args.limit,
        user_agent=args.user_agent,
        rate_mode=args.rate_mode,
        rate_min_remaining=args.rate_min_remaining,
        rate_max_sleep_sec=args.rate_max_sleep_sec,
        rate_state_path=state_path,
    )
    if adjusted_limit is not None:
        print(f"Adjusted --limit from {args.limit} to {adjusted_limit} (allowed range: 1..100)")
    print_rate_events(result)
    print(f"Wrote {result.entries_written} entries to {result.output_path}")
    print(f"Source: {result.source_url}")
    return 0


def cmd_fetch_user_submitted(args: argparse.Namespace) -> int:
    repo_root = args.repo_root.resolve()
    state_path = resolve_rate_state_path(repo_root, args.rate_state_path)
    result, adjusted_limit = fetch_user_submitted(
        repo_root=repo_root,
        username=args.username,
        limit=args.limit,
        user_agent=args.user_agent,
        rate_mode=args.rate_mode,
        rate_min_remaining=args.rate_min_remaining,
        rate_max_sleep_sec=args.rate_max_sleep_sec,
        rate_state_path=state_path,
    )
    if adjusted_limit is not None:
        print(f"Adjusted --limit from {args.limit} to {adjusted_limit} (allowed range: 1..100)")
    print_rate_events(result)
    print(f"Wrote {result.entries_written} entries to {result.output_path}")
    print(f"Source: {result.source_url}")
    return 0


def cmd_fetch_user_comments(args: argparse.Namespace) -> int:
    repo_root = args.repo_root.resolve()
    state_path = resolve_rate_state_path(repo_root, args.rate_state_path)
    result, adjusted = fetch_user_comments(
        repo_root=repo_root,
        username=args.username,
        source=args.source,
        limit=args.limit,
        max_total=args.max_total,
        user_agent=args.user_agent,
        rate_mode=args.rate_mode,
        rate_min_remaining=args.rate_min_remaining,
        rate_max_sleep_sec=args.rate_max_sleep_sec,
        rate_state_path=state_path,
    )
    if adjusted["limit"] is not None:
        print(f"Adjusted --limit from {args.limit} to {adjusted['limit']} (allowed range: 1..100)")
    if adjusted["max_total"] is not None:
        print(f"Adjusted --max-total from {args.max_total} to {adjusted['max_total']} (allowed range: 1..1000)")

    print_rate_events(result)
    for line in result.page_events:
        print(line)

    print(f"Wrote {result.entries_written} entries to {result.output_path}")
    print(f"Source: {result.source_url}")
    return 0


def cmd_fetch_thread(args: argparse.Namespace) -> int:
    repo_root = args.repo_root.resolve()
    state_path = resolve_rate_state_path(repo_root, args.rate_state_path)

    urls = list(args.url)
    if args.from_digest:
        if not args.indices:
            raise SystemExit("--indices is required when using --from-digest")
        indices = parse_indices(args.indices)
        urls.extend(extract_urls_from_digest(Path(args.from_digest), indices))

    if not urls:
        raise SystemExit("Provide at least one --url or use --from-digest with --indices")

    result = fetch_threads(
        repo_root=repo_root,
        urls=urls,
        overwrite=args.overwrite,
        comment_sort=args.comment_sort,
        user_agent=args.user_agent,
        rate_mode=args.rate_mode,
        rate_min_remaining=args.rate_min_remaining,
        rate_max_sleep_sec=args.rate_max_sleep_sec,
        rate_state_path=state_path,
    )

    print_rate_events(result)
    for item in result.thread_results:
        if item.skipped:
            print(f"Skipped existing: {item.output_path}")
        else:
            print(f"Wrote: {item.output_path}")
    print(f"Done. Written={result.written}, Skipped={result.skipped}, Requested={len(urls)}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Reddit RSS/JSON atomic fetch CLI")
    parser.add_argument("--repo-root", type=Path, default=resolve_repo_root(), help="Repository root")
    sub = parser.add_subparsers(dest="command", required=True)

    p_sub = sub.add_parser("fetch-subreddit")
    p_sub.add_argument("--subreddit", default="technology")
    p_sub.add_argument("--sort", default="new", choices=["new", "hot", "top", "rising"])
    p_sub.add_argument("--limit", type=int, default=10)
    p_sub.add_argument("--query", default=None)
    p_sub.add_argument("--time", default="week", choices=["hour", "day", "week", "month", "year", "all"])
    p_sub.add_argument("--after", default=None)
    p_sub.add_argument("--user-agent", default=DEFAULT_USER_AGENT)
    add_shared_rate_flags(p_sub)
    p_sub.set_defaults(func=cmd_fetch_subreddit)

    p_overview = sub.add_parser("fetch-user-overview")
    p_overview.add_argument("--username", required=True)
    p_overview.add_argument("--limit", type=int, default=25)
    p_overview.add_argument("--user-agent", default=DEFAULT_USER_AGENT)
    add_shared_rate_flags(p_overview)
    p_overview.set_defaults(func=cmd_fetch_user_overview)

    p_submitted = sub.add_parser("fetch-user-submitted")
    p_submitted.add_argument("--username", required=True)
    p_submitted.add_argument("--limit", type=int, default=100)
    p_submitted.add_argument("--user-agent", default=DEFAULT_USER_AGENT)
    add_shared_rate_flags(p_submitted)
    p_submitted.set_defaults(func=cmd_fetch_user_submitted)

    p_comments = sub.add_parser("fetch-user-comments")
    p_comments.add_argument("--username", required=True)
    p_comments.add_argument("--source", choices=["json", "rss"], default="json")
    p_comments.add_argument("--limit", type=int, default=100)
    p_comments.add_argument("--max-total", type=int, default=1000)
    p_comments.add_argument("--user-agent", default=DEFAULT_USER_AGENT)
    add_shared_rate_flags(p_comments)
    p_comments.set_defaults(func=cmd_fetch_user_comments)

    p_thread = sub.add_parser("fetch-thread")
    p_thread.add_argument("--url", action="append", default=[])
    p_thread.add_argument("--from-digest", default=None)
    p_thread.add_argument("--indices", default=None)
    p_thread.add_argument("--overwrite", action="store_true")
    p_thread.add_argument("--comment-sort", default="best", choices=["best", "new", "top", "controversial", "old", "qa"])
    p_thread.add_argument("--user-agent", default=DEFAULT_USER_AGENT)
    add_shared_rate_flags(p_thread)
    p_thread.set_defaults(func=cmd_fetch_thread)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except Exception as exc:  # noqa: BLE001
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
