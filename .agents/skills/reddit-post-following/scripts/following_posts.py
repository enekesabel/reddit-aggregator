#!/usr/bin/env python3
"""Manage and sync followed Reddit posts for the local system config."""

from __future__ import annotations

import argparse
import os
import re
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

SCRIPT_PATH = Path(__file__).resolve()
FALLBACK_REPO_ROOT = SCRIPT_PATH.parents[4]
if str(FALLBACK_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(FALLBACK_REPO_ROOT))

from reddit_rss_cli.operations import fetch_threads
from reddit_rss_cli.rate_limit import format_rate_line, resolve_rate_state_path


COLUMNS = [
    "id",
    "url",
    "subreddit",
    "title",
    "status",
    "check_mode",
    "added_at_utc",
    "last_checked_at_utc",
    "last_seen_comments",
    "thread_file",
    "reason",
]
ALLOWED_STATUS = {"active", "paused", "done"}
DEFAULT_CHECK_MODE = "full_tree"
SKILL_ROOT = Path(__file__).resolve().parents[1]
TEMPLATE_DIR = SKILL_ROOT / "assets" / "templates"


@dataclass
class ThreadSnapshot:
    thread_file: str
    title: str
    subreddit: str
    comments: str


def now_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sanitize_cell(value: str) -> str:
    return value.replace("|", "/").replace("\n", " ").strip()


def parse_reddit_id(url: str) -> str:
    match = re.search(r"/comments/([a-z0-9]+)/", url, flags=re.IGNORECASE)
    if not match:
        raise ValueError(f"Could not parse post id from URL: {url}")
    return f"t3_{match.group(1).lower()}"


def parse_subreddit(url: str) -> str:
    match = re.search(r"/r/([^/]+)/", url, flags=re.IGNORECASE)
    return (match.group(1).lower() if match else "").strip()


def load_template(filename: str) -> str:
    template_path = TEMPLATE_DIR / filename
    if not template_path.exists() or not template_path.is_file():
        raise RuntimeError(f"Missing template file: {template_path}")
    return template_path.read_text(encoding="utf-8")


def ensure_table(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        return
    path.write_text(load_template("following_posts.md"), encoding="utf-8")


def load_rows(path: Path) -> list[dict[str, str]]:
    ensure_table(path)
    rows: list[dict[str, str]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped.startswith("|"):
            continue
        if "---" in stripped:
            continue
        cells = [c.strip() for c in stripped.strip("|").split("|")]
        if len(cells) != len(COLUMNS):
            continue
        if cells == COLUMNS:
            continue
        row = {col: cells[idx] for idx, col in enumerate(COLUMNS)}
        rows.append(row)
    return rows


def write_rows(path: Path, rows: list[dict[str, str]]) -> None:
    ensure_table(path)
    header = "| " + " | ".join(COLUMNS) + " |"
    divider = "|" + "|".join("---" for _ in COLUMNS) + "|"
    lines = ["# Following Posts", "", header, divider]
    for row in rows:
        values = [sanitize_cell(row.get(col, "")) for col in COLUMNS]
        lines.append("| " + " | ".join(values) + " |")
    lines.append("")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def find_row(rows: list[dict[str, str]], post_id: str) -> dict[str, str] | None:
    for row in rows:
        if row.get("id", "").strip().lower() == post_id.lower():
            return row
    return None


def resolve_repo_root() -> Path:
    return FALLBACK_REPO_ROOT


def parse_thread_markdown(path: Path) -> ThreadSnapshot:
    text = path.read_text(encoding="utf-8")
    title_match = re.search(r"^#\s+(.+)$", text, flags=re.MULTILINE)
    sub_match = re.search(r"^- Subreddit:\s+r/([^\s]+)\s*$", text, flags=re.MULTILINE)
    comments_match = re.search(r"^- Comments:\s+(\d+)\s*$", text, flags=re.MULTILINE)
    title = title_match.group(1).strip() if title_match else ""
    subreddit = sub_match.group(1).strip().lower() if sub_match else ""
    comments = comments_match.group(1).strip() if comments_match else ""
    return ThreadSnapshot(
        thread_file=str(path),
        title=title,
        subreddit=subreddit,
        comments=comments,
    )


def run_store_script(repo_root: Path, url: str, user_agent: str, overwrite: bool) -> ThreadSnapshot:
    state_path = resolve_rate_state_path(repo_root, None)
    result = fetch_threads(
        repo_root=repo_root,
        urls=[url],
        overwrite=overwrite,
        comment_sort="best",
        user_agent=user_agent,
        rate_mode="wait",
        rate_min_remaining=5.0,
        rate_max_sleep_sec=20.0,
        rate_state_path=state_path,
    )
    for line in result.pause_events:
        print(line)
    for event in result.rate_events:
        print(format_rate_line(event.info, event.url))

    if not result.thread_results:
        raise RuntimeError(f"Thread fetch did not return any results for {url}")

    item = result.thread_results[0]
    return ThreadSnapshot(
        thread_file=str(item.output_path),
        title=item.title,
        subreddit=item.subreddit,
        comments=str(item.comments),
    )


def cmd_init(args: argparse.Namespace) -> int:
    ensure_table(args.file)
    print(f"Initialized: {args.file}")
    return 0


def cmd_list(args: argparse.Namespace) -> int:
    rows = load_rows(args.file)
    if args.status:
        rows = [r for r in rows if r.get("status") == args.status]
    print(f"Rows: {len(rows)}")
    for row in rows:
        print(f"{row['id']} | {row['status']} | r/{row['subreddit']} | {row['title']}")
    return 0


def cmd_set_status(args: argparse.Namespace) -> int:
    rows = load_rows(args.file)
    row = find_row(rows, args.id)
    if row is None:
        raise SystemExit(f"Post id not found: {args.id}")
    row["status"] = args.status
    write_rows(args.file, rows)
    print(f"Updated status: {args.id} -> {args.status}")
    return 0


def cmd_add(args: argparse.Namespace) -> int:
    rows = load_rows(args.file)
    post_id = args.id or parse_reddit_id(args.url)
    subreddit = args.subreddit or parse_subreddit(args.url)
    title = args.title or ""
    thread_file = args.thread_file or ""
    comments = ""
    checked_at = ""

    if not args.skip_fetch:
        snapshot = run_store_script(args.repo_root, args.url, args.user_agent, overwrite=True)
        thread_file = snapshot.thread_file
        comments = snapshot.comments
        checked_at = now_utc()
        if not title:
            title = snapshot.title
        if not subreddit:
            subreddit = snapshot.subreddit

    if not title:
        raise SystemExit("Title is required when using --skip-fetch.")
    if not subreddit:
        raise SystemExit("Subreddit is required (pass --subreddit if URL is non-standard).")

    existing = find_row(rows, post_id)
    if existing is None:
        row = {col: "" for col in COLUMNS}
        row["id"] = post_id
        row["added_at_utc"] = now_utc()
        rows.append(row)
        existing = row

    existing["url"] = args.url
    existing["subreddit"] = subreddit
    existing["title"] = title
    existing["status"] = args.status
    existing["check_mode"] = DEFAULT_CHECK_MODE
    existing["thread_file"] = thread_file
    existing["reason"] = args.reason or existing.get("reason", "")
    if checked_at:
        existing["last_checked_at_utc"] = checked_at
    if comments:
        existing["last_seen_comments"] = comments

    write_rows(args.file, rows)
    print(f"Saved followed post: {post_id}")
    return 0


def cmd_sync(args: argparse.Namespace) -> int:
    rows = load_rows(args.file)
    target_ids = {x.lower() for x in args.id} if args.id else None
    selected = []
    for row in rows:
        if row.get("status") != "active":
            continue
        if target_ids and row.get("id", "").lower() not in target_ids:
            continue
        selected.append(row)

    if not selected:
        print("No active followed posts to sync.")
        return 0

    failures = 0
    for row in selected:
        post_id = row.get("id", "")
        url = row.get("url", "")
        if not url:
            failures += 1
            print(f"ERROR missing URL for {post_id}", file=sys.stderr)
            continue
        print(f"Syncing {post_id} ...")
        if args.dry_run:
            continue
        try:
            snapshot = run_store_script(args.repo_root, url, args.user_agent, overwrite=True)
            row["thread_file"] = snapshot.thread_file
            row["last_checked_at_utc"] = now_utc()
            row["last_seen_comments"] = snapshot.comments
            if snapshot.title:
                row["title"] = snapshot.title
            if snapshot.subreddit:
                row["subreddit"] = snapshot.subreddit
        except Exception as exc:  # noqa: BLE001
            failures += 1
            print(f"ERROR sync failed for {post_id}: {exc}", file=sys.stderr)

    if not args.dry_run:
        write_rows(args.file, rows)
    print(f"Sync done. Total={len(selected)} Failures={failures}")
    return 1 if failures else 0


def build_parser(default_file: Path, repo_root: Path) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Manage and sync followed Reddit posts.")
    parser.add_argument("--file", type=Path, default=default_file, help="Following-posts markdown path")
    parser.add_argument("--repo-root", type=Path, default=repo_root, help="Repository root path")
    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init", help="Create following_posts.md if missing")
    p_init.set_defaults(func=cmd_init)

    p_list = sub.add_parser("list", help="List followed posts")
    p_list.add_argument("--status", choices=sorted(ALLOWED_STATUS), help="Filter by status")
    p_list.set_defaults(func=cmd_list)

    p_add = sub.add_parser("add", help="Add/update a followed post")
    p_add.add_argument("--url", required=True, help="Reddit thread URL")
    p_add.add_argument("--id", default=None, help="Override post id (default derives from URL)")
    p_add.add_argument("--title", default=None, help="Title override (required if --skip-fetch)")
    p_add.add_argument("--subreddit", default=None, help="Subreddit override")
    p_add.add_argument("--reason", default="", help="Why this post is followed")
    p_add.add_argument("--status", default="active", choices=sorted(ALLOWED_STATUS), help="Follow status")
    p_add.add_argument("--thread-file", default=None, help="Thread markdown path override")
    p_add.add_argument("--skip-fetch", action="store_true", help="Do not refresh thread content while adding")
    p_add.add_argument("--user-agent", default=os.environ.get("REDDIT_USER_AGENT", "reddit-post-following/0.1"))
    p_add.set_defaults(func=cmd_add)

    p_status = sub.add_parser("set-status", help="Set follow status for an existing id")
    p_status.add_argument("--id", required=True, help="Post id (e.g. t3_1r9ubwa)")
    p_status.add_argument("--status", required=True, choices=sorted(ALLOWED_STATUS))
    p_status.set_defaults(func=cmd_set_status)

    p_sync = sub.add_parser("sync", help="Refresh all active followed posts")
    p_sync.add_argument("--id", action="append", default=[], help="Optional specific post id to sync (repeatable)")
    p_sync.add_argument("--dry-run", action="store_true", help="Show what would sync without fetching")
    p_sync.add_argument("--user-agent", default=os.environ.get("REDDIT_USER_AGENT", "reddit-post-following/0.1"))
    p_sync.set_defaults(func=cmd_sync)

    return parser


def main() -> int:
    repo_root = resolve_repo_root()
    default_file = repo_root / "data/system/following_posts.md"
    parser = build_parser(default_file=default_file, repo_root=repo_root)
    args = parser.parse_args()
    args.file = args.file.resolve()
    args.repo_root = args.repo_root.resolve()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
