from __future__ import annotations

import argparse
import datetime as dt
import sys
import time
from pathlib import Path

from .backend import PlaywrightMatrixBackend
from .models import ChatMessage, RoomSummary
from .operations import list_rooms, room_history
from .parse import resolve_room_id
from .storage import (
    load_room_history_snapshot,
    load_rooms_snapshot,
    save_room_history_snapshot,
    save_rooms_snapshot,
)


def resolve_repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


def default_profile_dir(repo_root: Path) -> Path:
    return repo_root / ".runtime/reddit-auth/chrome-profile"


def _validate_positive_int(label: str, value: int) -> None:
    if value <= 0:
        raise ValueError(f"{label} must be a positive integer.")


def _to_iso_utc(ts_millis: int | None) -> str:
    if ts_millis is None:
        return "-"
    return dt.datetime.fromtimestamp(ts_millis / 1000, dt.UTC).isoformat(timespec="seconds")


def _truncate_single_line(text: str | None, max_len: int = 120) -> str:
    if not text:
        return ""
    normalized = text.replace("\n", " ").strip()
    if len(normalized) <= max_len:
        return normalized
    return f"{normalized[: max_len - 3]}..."


def add_shared_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--repo-root", type=Path, default=resolve_repo_root())
    parser.add_argument("--profile-dir", type=Path, default=None)
    parser.add_argument("--session", default=f"reddit-chat-cli-{int(time.time())}")
    parser.add_argument("--browser-channel", default="chrome")
    parser.add_argument("--pw-mcp-package", default="@playwright/mcp@0.0.60")
    parser.add_argument("--headed", action="store_true")
    parser.add_argument("--keep-session", action="store_true")
    parser.add_argument(
        "--refresh",
        action="store_true",
        help="Fetch live data from Reddit Chat and overwrite cache snapshots.",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Reddit Chat browser CLI (authenticated profile + Playwright)")
    sub = parser.add_subparsers(dest="command", required=True)

    p_list = sub.add_parser("list-rooms")
    add_shared_options(p_list)
    p_list.add_argument("--timeline-limit", type=int, default=20)
    p_list.set_defaults(func=cmd_list_rooms)

    p_history = sub.add_parser("room-history")
    add_shared_options(p_history)
    p_history.add_argument("--room-id", default=None)
    p_history.add_argument("--room-index", type=int, default=None)
    p_history.add_argument("--timeline-limit", type=int, default=None)
    p_history.add_argument("--page-size", type=int, default=100)
    p_history.add_argument("--max-pages", type=int, default=50)
    p_history.add_argument("--max-events", type=int, default=5000)
    p_history.set_defaults(func=cmd_room_history)

    return parser


def _build_backend(args: argparse.Namespace) -> PlaywrightMatrixBackend:
    repo_root = args.repo_root.resolve()
    profile_dir = args.profile_dir.resolve() if args.profile_dir else default_profile_dir(repo_root)
    return PlaywrightMatrixBackend(
        profile_dir=profile_dir,
        session=args.session,
        browser_channel=args.browser_channel,
        headed=args.headed,
        keep_session=args.keep_session,
        pw_mcp_package=args.pw_mcp_package,
    )


def _print_rooms(rooms: list[RoomSummary]) -> None:
    print(f"room_count={len(rooms)}")
    for room in rooms:
        print(f"[{room.index}] {room.room_id}")
        print(f"  latest_at={_to_iso_utc(room.latest_ts)} sender={room.latest_sender or '-'}")
        snippet = _truncate_single_line(room.latest_message)
        if snippet:
            print(f"  latest_message={snippet}")


def _print_messages(messages: list[ChatMessage]) -> None:
    for msg in messages:
        print(f"{_to_iso_utc(msg.ts)} {msg.sender or '-'}: {msg.body.replace(chr(10), ' ')}")


def cmd_list_rooms(args: argparse.Namespace) -> int:
    _validate_positive_int("--timeline-limit", args.timeline_limit)
    repo_root = args.repo_root.resolve()

    if args.refresh:
        with _build_backend(args) as backend:
            rooms = list_rooms(
                backend=backend,
                timeline_limit=args.timeline_limit,
            )
        save_rooms_snapshot(repo_root=repo_root, rooms=rooms)
    else:
        rooms = load_rooms_snapshot(repo_root=repo_root)
        if rooms is None:
            raise ValueError(
                "No cached rooms snapshot found at data/system/chat/rooms/latest.json. "
                "Run list-rooms with --refresh."
            )

    _print_rooms(rooms)
    return 0


def cmd_room_history(args: argparse.Namespace) -> int:
    if args.room_id is None and args.room_index is None:
        raise ValueError("room-history requires --room-id or --room-index.")
    _validate_positive_int("--page-size", args.page_size)
    _validate_positive_int("--max-pages", args.max_pages)
    _validate_positive_int("--max-events", args.max_events)
    if args.timeline_limit is not None:
        _validate_positive_int("--timeline-limit", args.timeline_limit)
    repo_root = args.repo_root.resolve()

    if args.refresh:
        with _build_backend(args) as backend:
            rooms = list_rooms(
                backend=backend,
                timeline_limit=args.timeline_limit or args.page_size,
            )
            history = room_history(
                backend=backend,
                room_id=args.room_id,
                room_index=args.room_index,
                page_size=args.page_size,
                max_pages=args.max_pages,
                max_events=args.max_events,
                timeline_limit=args.timeline_limit,
            )
        save_rooms_snapshot(repo_root=repo_root, rooms=rooms)
        save_room_history_snapshot(repo_root=repo_root, history=history)
    else:
        resolved_room_id = args.room_id
        if resolved_room_id is None:
            rooms = load_rooms_snapshot(repo_root=repo_root)
            if rooms is None:
                raise ValueError(
                    "No cached rooms snapshot found at data/system/chat/rooms/latest.json. "
                    "Run room-history or list-rooms with --refresh."
                )
            resolved_room_id, _ = resolve_room_id(
                room_id=None,
                room_index=args.room_index,
                rooms=rooms,
            )
        history = load_room_history_snapshot(repo_root=repo_root, room_id=resolved_room_id)
        if history is None:
            raise ValueError(
                f"No cached room history for {resolved_room_id}. "
                "Run room-history with --refresh."
            )

    print(
        f"room_id={history.room_id} messages={history.message_count} "
        f"pages={history.pages_fetched} hit_cap={history.hit_cap}"
    )
    _print_messages(history.messages)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except Exception as exc:  # noqa: BLE001
        print(str(exc), file=sys.stderr)
        return 1
