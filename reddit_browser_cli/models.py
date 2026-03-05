from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class ChatMessage:
    event_id: str | None
    sender: str | None
    ts: int | None
    body: str


@dataclass(frozen=True)
class RoomSummary:
    index: int
    room_id: str
    display_name: str | None
    timeline_event_count: int
    latest_sender: str | None
    latest_ts: int | None
    latest_message: str | None
    chat_type: str | None = None
    participants: tuple[str, ...] = ()
    member_display_names: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class RoomHistory:
    room_id: str
    selected_by_index: int | None
    pages_fetched: int
    seed_timeline_events: int
    message_count: int
    hit_cap: bool
    messages: list[ChatMessage]
