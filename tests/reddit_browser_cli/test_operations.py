from __future__ import annotations

from typing import Any

import pytest

from reddit_browser_cli.operations import list_rooms, room_history


class FakeBackend:
    def __init__(
        self,
        *,
        sync_payload: dict[str, Any],
        message_pages: dict[tuple[str, str], dict[str, Any]] | None = None,
    ) -> None:
        self.sync_payload = sync_payload
        self.message_pages = message_pages or {}
        self.sync_calls = 0
        self.message_calls: list[tuple[str, str, int]] = []

    def sync(self, *, timeline_limit: int) -> dict[str, Any]:
        self.sync_calls += 1
        return self.sync_payload

    def messages(self, *, room_id: str, from_token: str, limit: int) -> dict[str, Any]:
        self.message_calls.append((room_id, from_token, limit))
        return self.message_pages[(room_id, from_token)]


def test_list_rooms_returns_sorted_summaries() -> None:
    backend = FakeBackend(
        sync_payload={
            "rooms": {
                "join": {
                    "!r1:reddit.com": {
                        "timeline": {
                            "events": [
                                {"type": "m.room.message", "content": {"body": "1"}, "origin_server_ts": 1}
                            ]
                        }
                    },
                    "!r2:reddit.com": {
                        "timeline": {
                            "events": [
                                {"type": "m.room.message", "content": {"body": "2"}, "origin_server_ts": 2}
                            ]
                        }
                    },
                }
            }
        }
    )
    rooms = list_rooms(backend=backend, timeline_limit=20)
    assert [room.room_id for room in rooms] == ["!r2:reddit.com", "!r1:reddit.com"]


def test_room_history_by_index_paginates_from_prev_batch() -> None:
    room_id = "!r1:reddit.com"
    backend = FakeBackend(
        sync_payload={
            "rooms": {
                "join": {
                    room_id: {
                        "timeline": {
                            "prev_batch": "tok1",
                            "events": [
                                {
                                    "type": "m.room.message",
                                    "event_id": "$seed",
                                    "sender": "@a",
                                    "origin_server_ts": 10,
                                    "content": {"body": "seed"},
                                }
                            ],
                        }
                    }
                }
            }
        },
        message_pages={
            (room_id, "tok1"): {
                "chunk": [
                    {
                        "type": "m.room.message",
                        "event_id": "$p1",
                        "sender": "@b",
                        "origin_server_ts": 9,
                        "content": {"body": "page1"},
                    }
                ],
                "end": "tok2",
            },
            (room_id, "tok2"): {
                "chunk": [
                    {
                        "type": "m.room.message",
                        "event_id": "$p2",
                        "sender": "@c",
                        "origin_server_ts": 8,
                        "content": {"body": "page2"},
                    }
                ],
                "end": "",
            },
        },
    )

    result = room_history(
        backend=backend,
        room_id=None,
        room_index=1,
        page_size=100,
        max_pages=5,
        max_events=1000,
    )

    assert result.room_id == room_id
    assert result.message_count == 3
    assert [msg.body for msg in result.messages] == ["seed", "page1", "page2"]
    assert backend.message_calls == [(room_id, "tok1", 100), (room_id, "tok2", 100)]


def test_room_history_caps_results() -> None:
    room_id = "!r1:reddit.com"
    backend = FakeBackend(
        sync_payload={
            "rooms": {
                "join": {
                    room_id: {
                        "timeline": {
                            "prev_batch": "tok1",
                            "events": [
                                {
                                    "type": "m.room.message",
                                    "event_id": "$seed",
                                    "sender": "@a",
                                    "origin_server_ts": 10,
                                    "content": {"body": "seed"},
                                }
                            ],
                        }
                    }
                }
            }
        },
        message_pages={
            (room_id, "tok1"): {
                "chunk": [
                    {
                        "type": "m.room.message",
                        "event_id": "$p1",
                        "sender": "@b",
                        "origin_server_ts": 9,
                        "content": {"body": "page1"},
                    },
                    {
                        "type": "m.room.message",
                        "event_id": "$p2",
                        "sender": "@c",
                        "origin_server_ts": 8,
                        "content": {"body": "page2"},
                    },
                ],
                "end": "tok2",
            }
        },
    )
    result = room_history(
        backend=backend,
        room_id=room_id,
        room_index=None,
        page_size=100,
        max_pages=5,
        max_events=2,
    )
    assert result.hit_cap is True
    assert result.message_count == 2


def test_room_history_requires_room_selector() -> None:
    backend = FakeBackend(sync_payload={"rooms": {"join": {}}})
    with pytest.raises(ValueError):
        room_history(
            backend=backend,
            room_id=None,
            room_index=None,
            page_size=100,
            max_pages=5,
            max_events=100,
        )
