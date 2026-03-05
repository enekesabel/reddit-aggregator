from __future__ import annotations

from typing import Any

from .models import ChatMessage, RoomSummary


def extract_result_json(playwright_output: str) -> str | None:
    lines = playwright_output.splitlines()
    in_result = False
    captured: list[str] = []

    for line in lines:
        if line.strip() == "### Result":
            in_result = True
            continue
        if in_result:
            captured.append(line)

    text = "\n".join(captured).strip()
    return text or None


def extract_message_events(events: list[dict[str, Any]]) -> list[ChatMessage]:
    messages: list[ChatMessage] = []
    for event in events:
        content = event.get("content")
        if event.get("type") != "m.room.message" or not isinstance(content, dict):
            continue
        body = content.get("body")
        if body is None:
            continue
        messages.append(
            ChatMessage(
                event_id=event.get("event_id"),
                sender=event.get("sender"),
                ts=event.get("origin_server_ts"),
                body=str(body),
            )
        )
    return messages


def summarize_rooms_from_sync(sync_payload: dict[str, Any]) -> list[RoomSummary]:
    joined = (((sync_payload.get("rooms") or {}).get("join")) or {})
    summaries: list[RoomSummary] = []

    for room_id, room_data in joined.items():
        timeline = (((room_data or {}).get("timeline") or {}).get("events")) or []
        if not isinstance(timeline, list):
            timeline = []

        latest_message_event: dict[str, Any] | None = None
        display_name: str | None = None

        for event in reversed(timeline):
            if display_name is None and event.get("type") == "m.room.name":
                content = event.get("content") or {}
                if isinstance(content, dict):
                    name_val = content.get("name")
                    display_name = str(name_val) if name_val is not None else None

            if latest_message_event is None:
                content = event.get("content") or {}
                if (
                    event.get("type") == "m.room.message"
                    and isinstance(content, dict)
                    and content.get("body") is not None
                ):
                    latest_message_event = event

            if latest_message_event is not None and display_name is not None:
                break

        latest_sender = None
        latest_ts = None
        latest_message = None
        if latest_message_event is not None:
            latest_sender = latest_message_event.get("sender")
            latest_ts = latest_message_event.get("origin_server_ts")
            body = (latest_message_event.get("content") or {}).get("body")
            latest_message = str(body) if body is not None else None

        state_events = (((room_data or {}).get("state") or {}).get("events")) or []
        if not isinstance(state_events, list):
            state_events = []

        chat_type: str | None = None
        participants: tuple[str, ...] = ()
        member_display_names: dict[str, str] = {}

        for event in state_events:
            event_type = event.get("type")
            content = event.get("content") or {}
            if not isinstance(content, dict):
                continue

            if event_type == "com.reddit.chat.type":
                raw_type = content.get("type")
                if raw_type is not None:
                    chat_type = str(raw_type)
                raw_participants = content.get("participants")
                if isinstance(raw_participants, list):
                    participants = tuple(str(item) for item in raw_participants if item is not None)
                continue

            if event_type == "m.room.member":
                member_id = event.get("state_key") or event.get("sender")
                member_name = content.get("displayname")
                if member_id and member_name:
                    member_display_names[str(member_id)] = str(member_name)

        summaries.append(
            RoomSummary(
                index=0,
                room_id=room_id,
                display_name=display_name,
                timeline_event_count=len(timeline),
                latest_sender=latest_sender,
                latest_ts=latest_ts,
                latest_message=latest_message,
                chat_type=chat_type,
                participants=participants,
                member_display_names=member_display_names,
            )
        )

    summaries.sort(key=lambda room: room.latest_ts or 0, reverse=True)
    return [
        RoomSummary(
            index=idx + 1,
            room_id=room.room_id,
            display_name=room.display_name,
            timeline_event_count=room.timeline_event_count,
            latest_sender=room.latest_sender,
            latest_ts=room.latest_ts,
            latest_message=room.latest_message,
            chat_type=room.chat_type,
            participants=room.participants,
            member_display_names=room.member_display_names,
        )
        for idx, room in enumerate(summaries)
    ]


def resolve_room_id(
    *,
    room_id: str | None,
    room_index: int | None,
    rooms: list[RoomSummary],
) -> tuple[str, int | None]:
    if room_id:
        return room_id, None
    if room_index is None:
        raise ValueError("Provide --room-id or --room-index.")
    if room_index < 1 or room_index > len(rooms):
        raise ValueError(f"--room-index out of range: {room_index} (available: 1..{len(rooms)})")
    return rooms[room_index - 1].room_id, room_index
