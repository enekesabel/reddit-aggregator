from __future__ import annotations

from typing import Any

from .backend import MatrixBackend
from .models import RoomHistory, RoomSummary
from .parse import extract_message_events, resolve_room_id, summarize_rooms_from_sync


def list_rooms(*, backend: MatrixBackend, timeline_limit: int = 20) -> list[RoomSummary]:
    sync_payload = backend.sync(timeline_limit=timeline_limit)
    return summarize_rooms_from_sync(sync_payload)


def room_history(
    *,
    backend: MatrixBackend,
    room_id: str | None,
    room_index: int | None,
    page_size: int,
    max_pages: int,
    max_events: int,
    timeline_limit: int | None = None,
) -> RoomHistory:
    sync_limit = timeline_limit if timeline_limit is not None else page_size
    sync_payload = backend.sync(timeline_limit=sync_limit)
    room_summaries = summarize_rooms_from_sync(sync_payload)

    selected_room_id, selected_by_index = resolve_room_id(
        room_id=room_id,
        room_index=room_index,
        rooms=room_summaries,
    )

    joined = (((sync_payload.get("rooms") or {}).get("join")) or {})
    selected_room = joined.get(selected_room_id)
    if not isinstance(selected_room, dict):
        raise ValueError(f"Selected room not found in sync payload: {selected_room_id}")

    timeline = (((selected_room.get("timeline") or {}).get("events")) or [])
    if not isinstance(timeline, list):
        timeline = []

    messages = extract_message_events(timeline)
    prev_batch = (selected_room.get("timeline") or {}).get("prev_batch")
    from_token = str(prev_batch) if prev_batch else ""
    pages_fetched = 1
    hit_cap = len(messages) >= max_events

    while pages_fetched < max_pages and from_token and not hit_cap:
        page_payload = backend.messages(
            room_id=selected_room_id,
            from_token=from_token,
            limit=page_size,
        )
        chunk = page_payload.get("chunk")
        if not isinstance(chunk, list):
            raise RuntimeError("Messages API response missing 'chunk' list.")

        messages.extend(extract_message_events(chunk))
        if len(messages) >= max_events:
            hit_cap = True
            break

        end_token = page_payload.get("end")
        pages_fetched += 1
        if not end_token or len(chunk) == 0:
            break
        from_token = str(end_token)

    if len(messages) > max_events:
        messages = messages[:max_events]

    return RoomHistory(
        room_id=selected_room_id,
        selected_by_index=selected_by_index,
        pages_fetched=pages_fetched,
        seed_timeline_events=len(timeline),
        message_count=len(messages),
        hit_cap=hit_cap,
        messages=messages,
    )
