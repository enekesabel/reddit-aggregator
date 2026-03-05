from __future__ import annotations

from typing import Any

from reddit_browser_cli import cli


class StubBackend:
    sync_payload: dict[str, Any] = {}
    message_pages: dict[tuple[str, str], dict[str, Any]] = {}

    def __init__(self, **_kwargs) -> None:
        pass

    def __enter__(self) -> "StubBackend":
        return self

    def __exit__(self, _exc_type, _exc, _tb) -> None:
        return None

    def sync(self, *, timeline_limit: int) -> dict[str, Any]:
        return self.sync_payload

    def messages(self, *, room_id: str, from_token: str, limit: int) -> dict[str, Any]:
        return self.message_pages[(room_id, from_token)]


def test_cli_list_rooms(monkeypatch, capsys, tmp_path) -> None:
    StubBackend.sync_payload = {
        "rooms": {
            "join": {
                "!r1:reddit.com": {
                    "timeline": {
                        "events": [
                            {
                                "type": "m.room.message",
                                "sender": "@u",
                                "origin_server_ts": 1000,
                                "content": {"body": "hello"},
                            }
                        ]
                    }
                }
            }
        }
    }
    monkeypatch.setattr(cli, "PlaywrightMatrixBackend", StubBackend)

    rc = cli.main(
        [
            "list-rooms",
            "--repo-root",
            str(tmp_path),
            "--profile-dir",
            str(tmp_path),
            "--refresh",
        ]
    )
    out = capsys.readouterr().out

    assert rc == 0
    assert "room_count=1" in out
    assert "[1] !r1:reddit.com" in out


def test_cli_room_history(monkeypatch, capsys, tmp_path) -> None:
    room_id = "!r1:reddit.com"
    StubBackend.sync_payload = {
        "rooms": {
            "join": {
                room_id: {
                    "timeline": {
                        "prev_batch": "tok1",
                        "events": [
                            {
                                "type": "m.room.message",
                                "sender": "@u1",
                                "origin_server_ts": 1000,
                                "event_id": "$1",
                                "content": {"body": "seed"},
                            }
                        ],
                    }
                }
            }
        }
    }
    StubBackend.message_pages = {
        (room_id, "tok1"): {
            "chunk": [
                {
                    "type": "m.room.message",
                    "sender": "@u2",
                    "origin_server_ts": 900,
                    "event_id": "$2",
                    "content": {"body": "older"},
                }
            ],
            "end": "",
        }
    }
    monkeypatch.setattr(cli, "PlaywrightMatrixBackend", StubBackend)

    rc = cli.main(
        [
            "room-history",
            "--repo-root",
            str(tmp_path),
            "--profile-dir",
            str(tmp_path),
            "--room-id",
            room_id,
            "--max-pages",
            "3",
            "--refresh",
        ]
    )
    out = capsys.readouterr().out
    assert rc == 0
    assert f"room_id={room_id}" in out
    assert "@u1: seed" in out
    assert "@u2: older" in out


def test_cli_list_rooms_reads_from_cache_without_refresh(monkeypatch, capsys, tmp_path) -> None:
    monkeypatch.setattr(cli, "PlaywrightMatrixBackend", StubBackend)
    cache_root = tmp_path / "data/system/chat/rooms"
    cache_root.mkdir(parents=True, exist_ok=True)
    (cache_root / "latest.json").write_text(
        """{
  "schema_version": 1,
  "fetched_at_utc": "2026-02-28T00:00:00+00:00",
  "rooms": [
    {
      "index": 1,
      "room_id": "!cached:reddit.com",
      "display_name": null,
      "timeline_event_count": 0,
      "latest_sender": "@u",
      "latest_ts": 1000,
      "latest_message": "cached message"
    }
  ]
}
""",
        encoding="utf-8",
    )

    rc = cli.main(["list-rooms", "--repo-root", str(tmp_path)])
    out = capsys.readouterr().out
    assert rc == 0
    assert "!cached:reddit.com" in out


def test_cli_room_history_reads_from_cache_without_refresh(capsys, tmp_path) -> None:
    rooms_dir = tmp_path / "data/system/chat/rooms"
    rooms_dir.mkdir(parents=True, exist_ok=True)
    (rooms_dir / "latest.json").write_text(
        """{
  "schema_version": 1,
  "fetched_at_utc": "2026-02-28T00:00:00+00:00",
  "rooms": [
    {
      "index": 1,
      "room_id": "!cached:reddit.com",
      "display_name": null,
      "timeline_event_count": 0,
      "latest_sender": "@u",
      "latest_ts": 1000,
      "latest_message": "cached room"
    }
  ]
}
""",
        encoding="utf-8",
    )
    history_dir = tmp_path / "data/system/chat/threads/%21cached%3Areddit.com"
    history_dir.mkdir(parents=True, exist_ok=True)
    (history_dir / "latest.json").write_text(
        """{
  "schema_version": 1,
  "fetched_at_utc": "2026-02-28T00:00:00+00:00",
  "room_id": "!cached:reddit.com",
  "selected_by_index": 1,
  "pages_fetched": 1,
  "seed_timeline_events": 1,
  "message_count": 1,
  "hit_cap": false,
  "messages": [
    {
      "event_id": "$1",
      "sender": "@u",
      "ts": 1000,
      "body": "cached body"
    }
  ]
}
""",
        encoding="utf-8",
    )

    rc = cli.main(["room-history", "--repo-root", str(tmp_path), "--room-index", "1"])
    out = capsys.readouterr().out
    assert rc == 0
    assert "room_id=!cached:reddit.com" in out
    assert "@u: cached body" in out
