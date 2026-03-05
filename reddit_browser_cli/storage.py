from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from urllib.parse import quote

from .models import ChatMessage, RoomHistory, RoomSummary


def chat_root(repo_root: Path) -> Path:
    return repo_root / "data/system/chat"


def _utc_now_iso() -> str:
    return dt.datetime.now(dt.UTC).isoformat(timespec="seconds")


def _utc_compact_timestamp() -> str:
    return dt.datetime.now(dt.UTC).strftime("%Y%m%dT%H%M%SZ")


def _write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _read_json(path: Path) -> dict | None:
    if not path.exists():
        return None
    text = path.read_text(encoding="utf-8")
    data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError(f"Expected JSON object at {path}")
    return data


def _room_key(room_id: str) -> str:
    return quote(room_id, safe="")


def _rooms_latest_path(repo_root: Path) -> Path:
    return chat_root(repo_root) / "rooms/latest.json"


def _rooms_history_path(repo_root: Path, stamp: str) -> Path:
    return chat_root(repo_root) / f"rooms/history/rooms__{stamp}.json"


def _room_latest_path(repo_root: Path, room_id: str) -> Path:
    return chat_root(repo_root) / f"threads/{_room_key(room_id)}/latest.json"


def _room_history_path(repo_root: Path, room_id: str, stamp: str) -> Path:
    return chat_root(repo_root) / f"threads/{_room_key(room_id)}/history/messages__{stamp}.json"


def _room_to_dict(room: RoomSummary) -> dict:
    return {
        "index": room.index,
        "room_id": room.room_id,
        "display_name": room.display_name,
        "timeline_event_count": room.timeline_event_count,
        "latest_sender": room.latest_sender,
        "latest_ts": room.latest_ts,
        "latest_message": room.latest_message,
        "chat_type": room.chat_type,
        "participants": list(room.participants),
        "member_display_names": dict(sorted(room.member_display_names.items())),
    }


def _room_from_dict(raw: dict) -> RoomSummary:
    participants_raw = raw.get("participants")
    participants: tuple[str, ...] = ()
    if isinstance(participants_raw, list):
        participants = tuple(str(item) for item in participants_raw if item is not None)

    member_names_raw = raw.get("member_display_names")
    member_display_names: dict[str, str] = {}
    if isinstance(member_names_raw, dict):
        member_display_names = {
            str(key): str(value)
            for key, value in member_names_raw.items()
            if key is not None and value is not None
        }

    return RoomSummary(
        index=int(raw.get("index") or 0),
        room_id=str(raw.get("room_id") or ""),
        display_name=raw.get("display_name"),
        timeline_event_count=int(raw.get("timeline_event_count") or 0),
        latest_sender=raw.get("latest_sender"),
        latest_ts=raw.get("latest_ts"),
        latest_message=raw.get("latest_message"),
        chat_type=raw.get("chat_type"),
        participants=participants,
        member_display_names=member_display_names,
    )


def _message_to_dict(message: ChatMessage) -> dict:
    return {
        "event_id": message.event_id,
        "sender": message.sender,
        "ts": message.ts,
        "body": message.body,
    }


def _message_from_dict(raw: dict) -> ChatMessage:
    return ChatMessage(
        event_id=raw.get("event_id"),
        sender=raw.get("sender"),
        ts=raw.get("ts"),
        body=str(raw.get("body") or ""),
    )


def save_rooms_snapshot(*, repo_root: Path, rooms: list[RoomSummary]) -> None:
    user_map: dict[str, str] = {}
    for room in rooms:
        user_map.update(room.member_display_names)

    existing_payload = _read_json(_rooms_latest_path(repo_root))
    if isinstance(existing_payload, dict):
        existing_user_map = existing_payload.get("user_map")
        if isinstance(existing_user_map, dict):
            user_map = {
                **{
                    str(key): str(value)
                    for key, value in existing_user_map.items()
                    if key is not None and value is not None
                },
                **user_map,
            }

    payload = {
        "schema_version": 1,
        "fetched_at_utc": _utc_now_iso(),
        "rooms": [_room_to_dict(room) for room in rooms],
        "user_map": dict(sorted(user_map.items())),
    }
    stamp = _utc_compact_timestamp()
    _write_json(_rooms_latest_path(repo_root), payload)
    _write_json(_rooms_history_path(repo_root, stamp), payload)


def load_rooms_snapshot(*, repo_root: Path) -> list[RoomSummary] | None:
    payload = _read_json(_rooms_latest_path(repo_root))
    if payload is None:
        return None
    rooms_raw = payload.get("rooms")
    if not isinstance(rooms_raw, list):
        raise ValueError("Invalid rooms cache payload: 'rooms' must be a list.")
    rooms = [_room_from_dict(item) for item in rooms_raw if isinstance(item, dict)]
    rooms.sort(key=lambda room: room.index)
    return rooms


def save_room_history_snapshot(*, repo_root: Path, history: RoomHistory) -> None:
    payload = {
        "schema_version": 1,
        "fetched_at_utc": _utc_now_iso(),
        "room_id": history.room_id,
        "selected_by_index": history.selected_by_index,
        "pages_fetched": history.pages_fetched,
        "seed_timeline_events": history.seed_timeline_events,
        "message_count": history.message_count,
        "hit_cap": history.hit_cap,
        "messages": [_message_to_dict(msg) for msg in history.messages],
    }
    stamp = _utc_compact_timestamp()
    _write_json(_room_latest_path(repo_root, history.room_id), payload)
    _write_json(_room_history_path(repo_root, history.room_id, stamp), payload)


def load_room_history_snapshot(*, repo_root: Path, room_id: str) -> RoomHistory | None:
    payload = _read_json(_room_latest_path(repo_root, room_id))
    if payload is None:
        return None
    messages_raw = payload.get("messages")
    if not isinstance(messages_raw, list):
        raise ValueError("Invalid room history cache payload: 'messages' must be a list.")
    messages = [_message_from_dict(item) for item in messages_raw if isinstance(item, dict)]
    return RoomHistory(
        room_id=str(payload.get("room_id") or room_id),
        selected_by_index=payload.get("selected_by_index"),
        pages_fetched=int(payload.get("pages_fetched") or 0),
        seed_timeline_events=int(payload.get("seed_timeline_events") or 0),
        message_count=int(payload.get("message_count") or len(messages)),
        hit_cap=bool(payload.get("hit_cap")),
        messages=messages,
    )
