name: inbox
description: Access authenticated Reddit Chat inbox threads using the local reddit_browser_cli. Use when the user asks to list their chat rooms, open/select a room, or retrieve conversation history from Reddit Chat DMs/threads. Do not use for legacy Reddit private-messages endpoints.
---

# Inbox

Use this skill to inspect Reddit Chat inbox threads via the repo-local Python CLI (`reddit_browser_cli`).

## Preconditions

1. Run commands from repository root.
2. Ensure authenticated runtime profile exists at `./.runtime/reddit-auth/chrome-profile`.
3. If authentication is missing or expired, bootstrap with:

```bash
scripts/experiments/reddit_auth_probe.sh --browser-channel chrome --keep-session
```

## Core Commands

Fetch and persist a fresh rooms snapshot:

```bash
PYTHONPATH=. python3 -m reddit_browser_cli list-rooms --refresh
```

List rooms from local cache only:

```bash
PYTHONPATH=. python3 -m reddit_browser_cli list-rooms
```

Fetch and persist room history by index:

```bash
PYTHONPATH=. python3 -m reddit_browser_cli room-history --room-index 1 --refresh
```

Read cached room history by explicit room id:

```bash
PYTHONPATH=. python3 -m reddit_browser_cli room-history --room-id '!ROOM_ID:reddit.com'
```

Adjust pagination/caps for deeper history:

```bash
PYTHONPATH=. python3 -m reddit_browser_cli room-history --room-index 1 --refresh --page-size 100 --max-pages 50 --max-events 5000
```

## Cache Behavior

- `list-rooms` and `room-history` read from `data/system/chat` by default.
- Use `--refresh` to fetch live data and update cache snapshots.
- If cache is missing and `--refresh` is not provided, commands fail fast.

## Match Chat Users To Saved Users

Refresh rooms with a small timeline window to maximize member-state coverage:

```bash
PYTHONPATH=. python3 -m reddit_browser_cli list-rooms --refresh --timeline-limit 1
```

Match cached chat user map to local saved users (`data/users/<username>`):

```bash
python3 - <<'PY'
import json
from pathlib import Path

rooms_cache = Path("data/system/chat/rooms/latest.json")
if not rooms_cache.exists():
    raise SystemExit("Missing rooms cache. Run list-rooms --refresh first.")

payload = json.loads(rooms_cache.read_text(encoding="utf-8"))
user_map = payload.get("user_map") or {}
if not isinstance(user_map, dict):
    raise SystemExit("Invalid rooms cache: user_map missing or not an object.")

saved_users_root = Path("data/users")
saved_users = {p.name.lower() for p in saved_users_root.iterdir() if p.is_dir()} if saved_users_root.exists() else set()

matched = []
unmatched = []
for matrix_user, username in sorted(user_map.items()):
    if not username:
        unmatched.append((matrix_user, username))
        continue
    if str(username).lower() in saved_users:
        matched.append((matrix_user, username))
    else:
        unmatched.append((matrix_user, username))

print(f"user_map_count={len(user_map)}")
print(f"matched={len(matched)} unmatched={len(unmatched)}")
for matrix_user, username in matched:
    print(f"MATCH {matrix_user} -> {username}")
for matrix_user, username in unmatched:
    print(f"UNMATCHED {matrix_user} -> {username}")
PY
```

Notes:
- `user_map` is sourced from Matrix room state (`m.room.member` display names).
- Matching is username-based unless your saved-user artifacts also include `t2` IDs.

## Local Test Workflow

Run local unit tests only:

```bash
PYTHONPATH=. python3 -m pytest -q tests/reddit_browser_cli
```

If `pytest` is unavailable in system Python, create a temporary virtualenv and run:

```bash
python3 -m venv /tmp/reddit-agg-venv
/tmp/reddit-agg-venv/bin/python -m pip install pytest
PYTHONPATH=. /tmp/reddit-agg-venv/bin/python -m pytest -q tests/reddit_browser_cli
```

Opt into live integration test locally:

```bash
REDDIT_CHAT_LIVE_TEST=1 REDDIT_AUTH_PROFILE_DIR="$PWD/.runtime/reddit-auth/chrome-profile" PYTHONPATH=. /tmp/reddit-agg-venv/bin/python -m pytest -q tests/reddit_browser_cli/test_live_integration.py
```

## Troubleshooting

If profile lock/stale socket errors occur:

```bash
npx --yes --package @playwright/mcp@0.0.60 playwright-cli session-stop-all
```

Then rerun the command.
