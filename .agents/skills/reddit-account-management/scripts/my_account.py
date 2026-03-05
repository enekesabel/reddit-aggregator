#!/usr/bin/env python3
"""Manage account metadata and snapshot-driven my-post/my-comment workflows."""

from __future__ import annotations

import argparse
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

SCRIPT_PATH = Path(__file__).resolve()
FALLBACK_REPO_ROOT = SCRIPT_PATH.parents[4]
if str(FALLBACK_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(FALLBACK_REPO_ROOT))

from reddit_rss_cli.models import OperationResult
from reddit_rss_cli.operations import fetch_threads, fetch_user_comments, fetch_user_submitted
from reddit_rss_cli.rate_limit import format_rate_line, resolve_rate_state_path

DEFAULT_USER_AGENT = "reddit-account-management/0.2"
MAX_LIMIT = 100
MAX_TOTAL_COMMENTS = 1000
SKILL_ROOT = Path(__file__).resolve().parents[1]
TEMPLATE_DIR = SKILL_ROOT / "assets" / "templates"

SUBMITTED_COLUMNS = [
    "id",
    "url",
    "subreddit",
    "title",
    "post_created_at_utc",
    "author",
]

COMMENTS_COLUMNS = [
    "id",
    "url",
    "subreddit",
    "post_id",
    "post_title",
    "comment_created_at_utc",
]


def now_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def resolve_repo_root() -> Path:
    current = SCRIPT_PATH
    for parent in [current, *current.parents]:
        if (parent / "AGENTS.md").exists() and (parent / ".git").exists():
            return parent
    return FALLBACK_REPO_ROOT


def my_user_path(repo_root: Path) -> Path:
    return repo_root / "data/system/my_user.md"


def load_template(filename: str) -> str:
    template_path = TEMPLATE_DIR / filename
    if not template_path.exists() or not template_path.is_file():
        raise RuntimeError(f"Missing template file: {template_path}")
    return template_path.read_text(encoding="utf-8")


def split_frontmatter(text: str) -> tuple[dict[str, str], str]:
    if not text.startswith("---\n"):
        return {}, text

    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}, text

    end_idx = None
    for idx in range(1, len(lines)):
        if lines[idx].strip() == "---":
            end_idx = idx
            break

    if end_idx is None:
        return {}, text

    meta: dict[str, str] = {}
    for line in lines[1:end_idx]:
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        meta[key.strip()] = value.strip()

    remainder = "\n".join(lines[end_idx + 1 :])
    if text.endswith("\n"):
        remainder += "\n"
    return meta, remainder


def render_frontmatter(meta: dict[str, str]) -> str:
    lines = ["---"]
    for key, value in meta.items():
        lines.append(f"{key}: {value}")
    lines.append("---")
    lines.append("")
    return "\n".join(lines)


def read_my_user(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    text = path.read_text(encoding="utf-8")
    meta, _ = split_frontmatter(text)
    return meta


def write_my_user(path: Path, meta: dict[str, str]) -> None:
    ordered = {
        "username": meta.get("username", ""),
        "user_url": meta.get("user_url", ""),
        "profile_feed_url": meta.get("profile_feed_url", ""),
        "submitted_feed_url": meta.get("submitted_feed_url", ""),
        "comments_feed_url": meta.get("comments_feed_url", ""),
        "saved_page_url": meta.get("saved_page_url", ""),
        "created_at_utc": meta.get("created_at_utc", now_utc()),
        "last_verified_at_utc": meta.get("last_verified_at_utc", now_utc()),
    }

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_frontmatter(ordered) + load_template("my_user_body.md"), encoding="utf-8")


def parse_markdown_table(body_text: str, columns: list[str]) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for line in body_text.splitlines():
        stripped = line.strip()
        if not stripped.startswith("|"):
            continue
        if "---" in stripped:
            continue

        cells = [cell.strip() for cell in stripped.strip("|").split("|")]
        if cells == columns:
            continue
        if len(cells) != len(columns):
            continue

        rows.append({columns[idx]: cells[idx] for idx in range(len(columns))})
    return rows


def find_latest_snapshot(directory: Path, pattern: str) -> Path | None:
    if not directory.exists():
        return None
    files = sorted(directory.glob(pattern), key=lambda p: p.stat().st_mtime)
    if not files:
        return None
    return files[-1]


def resolve_snapshot_path(repo_root: Path, kind: str, username: str, snapshot: str, source: str = "any") -> Path:
    if snapshot != "latest":
        path = Path(snapshot)
        resolved = path if path.is_absolute() else (repo_root / path)
        if not resolved.exists():
            raise SystemExit(f"Snapshot not found: {resolved}")
        return resolved

    base = repo_root / "data/users" / username.lower()
    if kind == "submitted":
        latest = find_latest_snapshot(base / "submitted" / "history", "submitted__*.md")
        if latest is None:
            raise SystemExit(
                "No submitted snapshot found. Run: my_account.py fetch-my-submitted"
            )
        return latest

    if kind == "comments":
        history = base / "comments" / "history"
        candidates: list[Path] = []
        if source in {"any", "json"}:
            candidates.extend(history.glob("json__*.md"))
        if source in {"any", "rss"}:
            candidates.extend(history.glob("rss__*.md"))
        candidates = sorted(candidates, key=lambda p: p.stat().st_mtime)
        if not candidates:
            raise SystemExit(
                "No comments snapshot found. Run: my_account.py fetch-my-comments"
            )
        return candidates[-1]

    raise SystemExit(f"Unsupported snapshot kind: {kind}")


def read_snapshot_rows(path: Path, columns: list[str]) -> list[dict[str, str]]:
    text = path.read_text(encoding="utf-8")
    return parse_markdown_table(text, columns)


def canonical_post_id(value: str) -> str:
    v = (value or "").strip().lower()
    if not v:
        return ""
    return v if v.startswith("t3_") else f"t3_{v}"


def plain_post_id(value: str) -> str:
    v = canonical_post_id(value)
    if v.startswith("t3_"):
        return v[3:]
    return v


def canonical_comment_id(value: str) -> str:
    v = (value or "").strip().lower()
    if not v:
        return ""
    return v if v.startswith("t1_") else f"t1_{v}"


def parse_subreddit_from_url(url: str) -> str:
    match = re.search(r"/r/([^/]+)/", url or "", flags=re.IGNORECASE)
    return match.group(1).lower() if match else ""


def parse_post_id_from_url(url: str) -> str:
    match = re.search(r"/comments/([a-z0-9]+)/", url or "", flags=re.IGNORECASE)
    return match.group(1).lower() if match else ""


def build_thread_url(subreddit: str, post_id: str, fallback_url: str) -> str:
    post_plain = plain_post_id(post_id)
    if subreddit and post_plain:
        return f"https://www.reddit.com/r/{subreddit}/comments/{post_plain}/"

    parsed_sub = parse_subreddit_from_url(fallback_url)
    parsed_post_id = parse_post_id_from_url(fallback_url)
    if parsed_sub and parsed_post_id:
        return f"https://www.reddit.com/r/{parsed_sub}/comments/{parsed_post_id}/"

    return ""


def relative_to_repo(path: Path, repo_root: Path) -> str:
    try:
        return str(path.resolve().relative_to(repo_root))
    except ValueError:
        return str(path.resolve())


def resolve_username(args_username: str | None, user_meta: dict[str, str]) -> str:
    username = (args_username or user_meta.get("username", "")).strip()
    if not username:
        raise SystemExit("Username is required. Run init-user or pass --username.")
    return username


def print_rate_events(result: OperationResult) -> None:
    for event in result.rate_events:
        print(format_rate_line(event.info, event.url))
    for line in result.pause_events:
        print(line)


def print_thread_result(result: OperationResult, repo_root: Path, requested: int) -> None:
    print_rate_events(result)
    for item in result.thread_results:
        path_str = relative_to_repo(item.output_path, repo_root)
        if item.skipped:
            print(f"Skipped existing: {path_str}")
        else:
            print(f"Wrote: {path_str}")
    print(f"Done. Written={result.written}, Skipped={result.skipped}, Requested={requested}")


def cmd_init_user(args: argparse.Namespace) -> int:
    username = args.username.strip()
    if not username:
        raise SystemExit("--username cannot be empty")

    path = my_user_path(args.repo_root)
    existing = read_my_user(path)
    created_at = existing.get("created_at_utc") or now_utc()

    meta = {
        "username": username,
        "user_url": f"https://www.reddit.com/user/{username}/",
        "profile_feed_url": f"https://www.reddit.com/user/{username}/.rss?limit=100",
        "submitted_feed_url": f"https://www.reddit.com/user/{username}/submitted/.rss?limit=100",
        "comments_feed_url": f"https://www.reddit.com/user/{username}/comments/.rss?limit=100",
        "saved_page_url": f"https://www.reddit.com/user/{username}/saved/",
        "created_at_utc": created_at,
        "last_verified_at_utc": now_utc(),
    }

    write_my_user(path, meta)
    print(f"Wrote: {relative_to_repo(path, args.repo_root)}")
    return 0


def cmd_show_user(args: argparse.Namespace) -> int:
    path = my_user_path(args.repo_root)
    if not path.exists():
        print(f"Missing: {relative_to_repo(path, args.repo_root)}")
        return 1
    print(path.read_text(encoding="utf-8"))
    return 0


def cmd_fetch_my_submitted(args: argparse.Namespace) -> int:
    meta = read_my_user(my_user_path(args.repo_root))
    username = resolve_username(args.username, meta)
    rate_state_path = resolve_rate_state_path(args.repo_root, args.rate_state_path)

    result, adjusted = fetch_user_submitted(
        repo_root=args.repo_root,
        username=username,
        limit=args.limit,
        user_agent=args.user_agent,
        rate_mode=args.rate_mode,
        rate_min_remaining=args.rate_min_remaining,
        rate_max_sleep_sec=args.rate_max_sleep_sec,
        rate_state_path=rate_state_path,
    )

    if adjusted is not None:
        print(f"Adjusted --limit from {args.limit} to {adjusted} (allowed range: 1..{MAX_LIMIT})")

    print_rate_events(result)
    print(f"Wrote {result.entries_written} entries to {relative_to_repo(result.output_path, args.repo_root)}")
    print(f"Source: {result.source_url}")
    return 0


def cmd_fetch_my_comments(args: argparse.Namespace) -> int:
    meta = read_my_user(my_user_path(args.repo_root))
    username = resolve_username(args.username, meta)
    rate_state_path = resolve_rate_state_path(args.repo_root, args.rate_state_path)

    result, adjusted = fetch_user_comments(
        repo_root=args.repo_root,
        username=username,
        source=args.source,
        limit=args.limit,
        max_total=args.max_total,
        user_agent=args.user_agent,
        rate_mode=args.rate_mode,
        rate_min_remaining=args.rate_min_remaining,
        rate_max_sleep_sec=args.rate_max_sleep_sec,
        rate_state_path=rate_state_path,
    )

    if adjusted["limit"] is not None:
        print(f"Adjusted --limit from {args.limit} to {adjusted['limit']} (allowed range: 1..{MAX_LIMIT})")
    if adjusted["max_total"] is not None:
        print(
            f"Adjusted --max-total from {args.max_total} to {adjusted['max_total']} "
            f"(allowed range: 1..{MAX_TOTAL_COMMENTS})"
        )

    print_rate_events(result)
    for line in result.page_events:
        print(line)
    print(f"Wrote {result.entries_written} entries to {relative_to_repo(result.output_path, args.repo_root)}")
    print(f"Source: {result.source_url}")
    return 0


def cmd_list_my_submitted(args: argparse.Namespace) -> int:
    meta = read_my_user(my_user_path(args.repo_root))
    username = resolve_username(args.username, meta)
    snapshot_path = resolve_snapshot_path(args.repo_root, "submitted", username, args.snapshot)
    rows = read_snapshot_rows(snapshot_path, SUBMITTED_COLUMNS)

    print(f"Snapshot: {relative_to_repo(snapshot_path, args.repo_root)}")
    print(f"Rows: {len(rows)}")

    limit = args.limit if args.limit > 0 else len(rows)
    for row in rows[:limit]:
        print(
            f"{row.get('id', '')} | r/{row.get('subreddit', '')} | "
            f"{row.get('post_created_at_utc', '')} | {row.get('title', '')}"
        )
    return 0


def cmd_list_my_comments(args: argparse.Namespace) -> int:
    meta = read_my_user(my_user_path(args.repo_root))
    username = resolve_username(args.username, meta)
    snapshot_path = resolve_snapshot_path(args.repo_root, "comments", username, args.snapshot, source=args.source)
    rows = read_snapshot_rows(snapshot_path, COMMENTS_COLUMNS)

    print(f"Snapshot: {relative_to_repo(snapshot_path, args.repo_root)}")
    print(f"Rows: {len(rows)}")

    limit = args.limit if args.limit > 0 else len(rows)
    for row in rows[:limit]:
        print(
            f"{row.get('id', '')} | r/{row.get('subreddit', '')} | "
            f"t3_{plain_post_id(row.get('post_id', ''))} | {row.get('comment_created_at_utc', '')} | "
            f"{row.get('post_title', '')}"
        )
    return 0


def cmd_hydrate_my_posts(args: argparse.Namespace) -> int:
    meta = read_my_user(my_user_path(args.repo_root))
    username = resolve_username(args.username, meta)
    snapshot_path = resolve_snapshot_path(args.repo_root, "submitted", username, args.snapshot)
    rows = read_snapshot_rows(snapshot_path, SUBMITTED_COLUMNS)

    target_ids = {canonical_post_id(v) for v in args.post_id}
    selected_urls: list[str] = []
    seen_ids: set[str] = set()

    for row in rows:
        post_id = canonical_post_id(row.get("id", ""))
        url = row.get("url", "").strip()
        if not post_id or not url:
            continue
        if target_ids and post_id not in target_ids:
            continue
        if post_id in seen_ids:
            continue
        seen_ids.add(post_id)
        selected_urls.append(url)

    if args.max_posts > 0:
        selected_urls = selected_urls[: args.max_posts]

    if not selected_urls:
        print("No posts selected for hydration.")
        return 0

    if args.dry_run:
        print(f"Selected posts: {len(selected_urls)}")
        for url in selected_urls:
            print(url)
        return 0

    rate_state_path = resolve_rate_state_path(args.repo_root, args.rate_state_path)
    result = fetch_threads(
        repo_root=args.repo_root,
        urls=selected_urls,
        overwrite=not args.no_overwrite,
        comment_sort=args.comment_sort,
        user_agent=args.user_agent,
        rate_mode=args.rate_mode,
        rate_min_remaining=args.rate_min_remaining,
        rate_max_sleep_sec=args.rate_max_sleep_sec,
        rate_state_path=rate_state_path,
    )
    print_thread_result(result, args.repo_root, requested=len(selected_urls))
    return 0


def cmd_hydrate_comment_posts(args: argparse.Namespace) -> int:
    meta = read_my_user(my_user_path(args.repo_root))
    username = resolve_username(args.username, meta)
    snapshot_path = resolve_snapshot_path(args.repo_root, "comments", username, args.snapshot, source=args.source)
    rows = read_snapshot_rows(snapshot_path, COMMENTS_COLUMNS)

    target_comment_ids = {canonical_comment_id(v) for v in args.comment_id}
    target_post_ids = {canonical_post_id(v) for v in args.post_id}

    selected: list[dict[str, str]] = []
    for row in rows:
        comment_id = canonical_comment_id(row.get("id", ""))
        post_id = canonical_post_id(row.get("post_id", ""))

        if target_comment_ids and comment_id not in target_comment_ids:
            continue
        if target_post_ids and post_id not in target_post_ids:
            continue
        selected.append(row)

    if not target_comment_ids and not target_post_ids:
        selected = rows

    urls: list[str] = []
    seen_posts: set[str] = set()

    for row in selected:
        post_id = canonical_post_id(row.get("post_id", ""))
        subreddit = (row.get("subreddit", "") or "").strip().lower()
        fallback_url = row.get("url", "")

        thread_url = build_thread_url(subreddit, post_id, fallback_url)
        if not thread_url:
            continue

        post_key = canonical_post_id(post_id) or canonical_post_id(parse_post_id_from_url(thread_url))
        if post_key and post_key in seen_posts:
            continue
        if post_key:
            seen_posts.add(post_key)
        urls.append(thread_url)

    if args.max_posts > 0:
        urls = urls[: args.max_posts]

    if not urls:
        print("No comment-linked posts selected for hydration.")
        return 0

    if args.dry_run:
        print(f"Selected posts: {len(urls)}")
        for url in urls:
            print(url)
        return 0

    rate_state_path = resolve_rate_state_path(args.repo_root, args.rate_state_path)
    result = fetch_threads(
        repo_root=args.repo_root,
        urls=urls,
        overwrite=not args.no_overwrite,
        comment_sort=args.comment_sort,
        user_agent=args.user_agent,
        rate_mode=args.rate_mode,
        rate_min_remaining=args.rate_min_remaining,
        rate_max_sleep_sec=args.rate_max_sleep_sec,
        rate_state_path=rate_state_path,
    )
    print_thread_result(result, args.repo_root, requested=len(urls))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Manage account metadata and snapshot-based account workflows.")
    parser.add_argument("--repo-root", type=Path, default=resolve_repo_root(), help="Repository root")
    parser.add_argument("--rate-mode", choices=["wait", "fail", "off"], default="wait")
    parser.add_argument("--rate-min-remaining", type=float, default=5.0)
    parser.add_argument("--rate-max-sleep-sec", type=float, default=20.0)
    parser.add_argument("--rate-state-path", type=Path, default=None)

    sub = parser.add_subparsers(dest="command", required=True)

    p_init_user = sub.add_parser("init-user", help="Initialize/update data/system/my_user.md")
    p_init_user.add_argument("--username", required=True, help="Reddit username without u/ prefix")
    p_init_user.set_defaults(func=cmd_init_user)

    p_show_user = sub.add_parser("show-user", help="Print data/system/my_user.md")
    p_show_user.set_defaults(func=cmd_show_user)

    p_fetch_submitted = sub.add_parser("fetch-my-submitted", help="Fetch submitted snapshot for current user")
    p_fetch_submitted.add_argument("--username", default=None, help="Username override")
    p_fetch_submitted.add_argument("--limit", type=int, default=100, help="Submitted feed limit (1..100)")
    p_fetch_submitted.add_argument(
        "--user-agent",
        default=os.environ.get("REDDIT_USER_AGENT", DEFAULT_USER_AGENT),
        help="HTTP User-Agent",
    )
    p_fetch_submitted.set_defaults(func=cmd_fetch_my_submitted)

    p_fetch_comments = sub.add_parser("fetch-my-comments", help="Fetch comments snapshot for current user")
    p_fetch_comments.add_argument("--username", default=None, help="Username override")
    p_fetch_comments.add_argument("--source", choices=["json", "rss"], default="json", help="Feed source")
    p_fetch_comments.add_argument("--limit", type=int, default=100, help="Per-request/page size (1..100)")
    p_fetch_comments.add_argument("--max-total", type=int, default=1000, help="Maximum comments to fetch (1..1000)")
    p_fetch_comments.add_argument(
        "--user-agent",
        default=os.environ.get("REDDIT_USER_AGENT", DEFAULT_USER_AGENT),
        help="HTTP User-Agent",
    )
    p_fetch_comments.set_defaults(func=cmd_fetch_my_comments)

    p_list_submitted = sub.add_parser("list-my-submitted", help="List rows from submitted snapshot")
    p_list_submitted.add_argument("--username", default=None, help="Username override")
    p_list_submitted.add_argument("--snapshot", default="latest", help="Snapshot path or 'latest'")
    p_list_submitted.add_argument("--limit", type=int, default=20, help="Rows to print (0 = all)")
    p_list_submitted.set_defaults(func=cmd_list_my_submitted)

    p_list_comments = sub.add_parser("list-my-comments", help="List rows from comments snapshot")
    p_list_comments.add_argument("--username", default=None, help="Username override")
    p_list_comments.add_argument("--snapshot", default="latest", help="Snapshot path or 'latest'")
    p_list_comments.add_argument("--source", choices=["any", "json", "rss"], default="any", help="Latest snapshot source selector")
    p_list_comments.add_argument("--limit", type=int, default=20, help="Rows to print (0 = all)")
    p_list_comments.set_defaults(func=cmd_list_my_comments)

    p_hydrate_posts = sub.add_parser("hydrate-my-posts", help="Hydrate thread files from submitted snapshot")
    p_hydrate_posts.add_argument("--username", default=None, help="Username override")
    p_hydrate_posts.add_argument("--snapshot", default="latest", help="Snapshot path or 'latest'")
    p_hydrate_posts.add_argument("--post-id", action="append", default=[], help="Post id filter (repeatable)")
    p_hydrate_posts.add_argument("--max-posts", type=int, default=0, help="Max posts to hydrate (0 = all selected)")
    p_hydrate_posts.add_argument("--dry-run", action="store_true", help="Show selection only")
    p_hydrate_posts.add_argument("--no-overwrite", action="store_true", help="Do not overwrite existing thread files")
    p_hydrate_posts.add_argument("--comment-sort", choices=["best", "new", "top", "controversial", "old", "qa"], default="best")
    p_hydrate_posts.add_argument(
        "--user-agent",
        default=os.environ.get("REDDIT_USER_AGENT", DEFAULT_USER_AGENT),
        help="HTTP User-Agent",
    )
    p_hydrate_posts.set_defaults(func=cmd_hydrate_my_posts)

    p_hydrate_comment_posts = sub.add_parser(
        "hydrate-comment-posts",
        help="Hydrate parent thread files from comments snapshot",
    )
    p_hydrate_comment_posts.add_argument("--username", default=None, help="Username override")
    p_hydrate_comment_posts.add_argument("--snapshot", default="latest", help="Snapshot path or 'latest'")
    p_hydrate_comment_posts.add_argument("--source", choices=["any", "json", "rss"], default="any", help="Latest snapshot source selector")
    p_hydrate_comment_posts.add_argument("--comment-id", action="append", default=[], help="Comment id filter (repeatable)")
    p_hydrate_comment_posts.add_argument("--post-id", action="append", default=[], help="Post id filter (repeatable)")
    p_hydrate_comment_posts.add_argument("--max-posts", type=int, default=0, help="Max posts to hydrate (0 = all selected)")
    p_hydrate_comment_posts.add_argument("--dry-run", action="store_true", help="Show selection only")
    p_hydrate_comment_posts.add_argument("--no-overwrite", action="store_true", help="Do not overwrite existing thread files")
    p_hydrate_comment_posts.add_argument("--comment-sort", choices=["best", "new", "top", "controversial", "old", "qa"], default="best")
    p_hydrate_comment_posts.add_argument(
        "--user-agent",
        default=os.environ.get("REDDIT_USER_AGENT", DEFAULT_USER_AGENT),
        help="HTTP User-Agent",
    )
    p_hydrate_comment_posts.set_defaults(func=cmd_hydrate_comment_posts)

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    args.repo_root = args.repo_root.resolve()
    if not args.repo_root.exists():
        raise SystemExit(f"Repo root does not exist: {args.repo_root}")
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
