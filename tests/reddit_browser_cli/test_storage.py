from __future__ import annotations

import json

from reddit_browser_cli.models import ChatMessage, RoomHistory, RoomSummary
from reddit_browser_cli.storage import (
    load_room_history_snapshot,
    load_rooms_snapshot,
    save_room_history_snapshot,
    save_rooms_snapshot,
)


def test_save_and_load_rooms_snapshot(tmp_path) -> None:
    rooms = [
        RoomSummary(
            index=1,
            room_id="!a:reddit.com",
            display_name="Room A",
            timeline_event_count=3,
            latest_sender="@u",
            latest_ts=123,
            latest_message="hello",
            chat_type="direct",
            participants=("@u", "@v"),
            member_display_names={"@u": "alice", "@v": "bob"},
        )
    ]
    save_rooms_snapshot(repo_root=tmp_path, rooms=rooms)
    loaded = load_rooms_snapshot(repo_root=tmp_path)
    assert loaded is not None
    assert len(loaded) == 1
    assert loaded[0].room_id == "!a:reddit.com"
    assert loaded[0].latest_message == "hello"
    assert loaded[0].chat_type == "direct"
    assert loaded[0].participants == ("@u", "@v")
    assert loaded[0].member_display_names == {"@u": "alice", "@v": "bob"}

    raw = json.loads((tmp_path / "data/system/chat/rooms/latest.json").read_text(encoding="utf-8"))
    assert raw["user_map"] == {"@u": "alice", "@v": "bob"}


def test_save_and_load_room_history_snapshot(tmp_path) -> None:
    history = RoomHistory(
        room_id="!a:reddit.com",
        selected_by_index=1,
        pages_fetched=2,
        seed_timeline_events=10,
        message_count=1,
        hit_cap=False,
        messages=[
            ChatMessage(event_id="$1", sender="@u", ts=123, body="body"),
        ],
    )
    save_room_history_snapshot(repo_root=tmp_path, history=history)
    loaded = load_room_history_snapshot(repo_root=tmp_path, room_id="!a:reddit.com")
    assert loaded is not None
    assert loaded.room_id == history.room_id
    assert loaded.messages[0].body == "body"


def test_save_rooms_snapshot_merges_existing_user_map(tmp_path) -> None:
    rooms_dir = tmp_path / "data/system/chat/rooms"
    rooms_dir.mkdir(parents=True, exist_ok=True)
    (rooms_dir / "latest.json").write_text(
        """{
  "schema_version": 1,
  "fetched_at_utc": "2026-02-28T00:00:00+00:00",
  "rooms": [],
  "user_map": {"@t2_old:reddit.com": "legacy_user"}
}
""",
        encoding="utf-8",
    )

    rooms = [
        RoomSummary(
            index=1,
            room_id="!a:reddit.com",
            display_name=None,
            timeline_event_count=1,
            latest_sender="@t2_new:reddit.com",
            latest_ts=1,
            latest_message="hello",
            member_display_names={"@t2_new:reddit.com": "new_user"},
        )
    ]
    save_rooms_snapshot(repo_root=tmp_path, rooms=rooms)
    raw = json.loads((rooms_dir / "latest.json").read_text(encoding="utf-8"))
    assert raw["user_map"] == {
        "@t2_new:reddit.com": "new_user",
        "@t2_old:reddit.com": "legacy_user",
    }
