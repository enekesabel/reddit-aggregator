from __future__ import annotations

from reddit_browser_cli.parse import (
    extract_message_events,
    extract_result_json,
    resolve_room_id,
    summarize_rooms_from_sync,
)


def test_extract_result_json_reads_result_block() -> None:
    output = "\n".join(
        [
            "### Result",
            '{"ok": true}',
            "### Events",
            "- [INFO] x",
        ]
    )
    extracted = extract_result_json(output)
    assert extracted is not None
    assert extracted.startswith('{"ok": true}')


def test_extract_result_json_returns_none_without_marker() -> None:
    assert extract_result_json("hello") is None


def test_extract_message_events_filters_non_message_events() -> None:
    events = [
        {"type": "m.room.topic", "content": {"topic": "t"}},
        {"type": "m.room.message", "content": {"body": "hello"}, "sender": "@a", "origin_server_ts": 1},
        {"type": "m.room.message", "content": {}, "sender": "@b"},
    ]
    messages = extract_message_events(events)
    assert len(messages) == 1
    assert messages[0].body == "hello"
    assert messages[0].sender == "@a"


def test_summarize_rooms_sorts_by_latest_timestamp_desc() -> None:
    sync_payload = {
        "rooms": {
            "join": {
                "!old:reddit.com": {
                    "timeline": {
                        "events": [
                            {"type": "m.room.message", "content": {"body": "older"}, "sender": "@u1", "origin_server_ts": 100},
                            {"type": "m.room.name", "content": {"name": "Old Room"}},
                        ]
                    }
                },
                "!new:reddit.com": {
                    "timeline": {
                        "events": [
                            {"type": "m.room.message", "content": {"body": "newer"}, "sender": "@u2", "origin_server_ts": 200},
                            {"type": "m.room.name", "content": {"name": "New Room"}},
                        ]
                    }
                },
            }
        }
    }

    rooms = summarize_rooms_from_sync(sync_payload)
    assert [room.room_id for room in rooms] == ["!new:reddit.com", "!old:reddit.com"]
    assert [room.index for room in rooms] == [1, 2]
    assert rooms[0].display_name == "New Room"
    assert rooms[1].latest_message == "older"


def test_resolve_room_id_by_index() -> None:
    rooms = summarize_rooms_from_sync(
        {
            "rooms": {
                "join": {
                    "!a:reddit.com": {"timeline": {"events": []}},
                    "!b:reddit.com": {"timeline": {"events": [{"type": "m.room.message", "content": {"body": "x"}, "origin_server_ts": 1}]}},
                }
            }
        }
    )
    room_id, selected = resolve_room_id(room_id=None, room_index=1, rooms=rooms)
    assert room_id == rooms[0].room_id
    assert selected == 1


def test_summarize_rooms_extracts_participants_and_member_names() -> None:
    sync_payload = {
        "rooms": {
            "join": {
                "!direct:reddit.com": {
                    "timeline": {
                        "events": [
                            {
                                "type": "m.room.message",
                                "content": {"body": "hi"},
                                "sender": "@t2_a:reddit.com",
                                "origin_server_ts": 123,
                            }
                        ]
                    },
                    "state": {
                        "events": [
                            {
                                "type": "com.reddit.chat.type",
                                "content": {
                                    "type": "direct",
                                    "participants": ["@t2_a:reddit.com", "@t2_b:reddit.com"],
                                },
                            },
                            {
                                "type": "m.room.member",
                                "state_key": "@t2_a:reddit.com",
                                "content": {"displayname": "alice"},
                            },
                            {
                                "type": "m.room.member",
                                "state_key": "@t2_b:reddit.com",
                                "content": {"displayname": "bob"},
                            },
                        ]
                    },
                }
            }
        }
    }
    rooms = summarize_rooms_from_sync(sync_payload)
    assert len(rooms) == 1
    assert rooms[0].chat_type == "direct"
    assert rooms[0].participants == ("@t2_a:reddit.com", "@t2_b:reddit.com")
    assert rooms[0].member_display_names == {
        "@t2_a:reddit.com": "alice",
        "@t2_b:reddit.com": "bob",
    }
