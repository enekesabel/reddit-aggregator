#!/usr/bin/env bash
set -euo pipefail

PW_MCP_PKG="${PW_MCP_PKG:-@playwright/mcp@0.0.60}"
CHAT_URL="https://chat.reddit.com/"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"

SESSION="${REDDIT_CHAT_SESSION:-reddit-chat-probe-$(date +%s)}"
PROFILE_DIR="${REDDIT_AUTH_PROFILE_DIR:-$REPO_ROOT/.runtime/reddit-auth/chrome-profile}"
BROWSER_CHANNEL="${REDDIT_BROWSER_CHANNEL:-chrome}"

PAGE_SIZE=100
MAX_PAGES=50
MAX_EVENTS=5000
HEADLESS="true"
KEEP_SESSION="false"

COMMAND=""
ROOM_ID=""
ROOM_INDEX=""

usage() {
  cat <<'EOF'
Reddit chat probe (authenticated Matrix-backed chat access).

Usage:
  scripts/experiments/reddit_chat_probe.sh <command> [options]

Commands:
  list-rooms                List your joined chat rooms with latest message snippets.
  room-history              Retrieve message history for a specific room.

Common options:
  --session <name>          Playwright session name (default: reddit-chat-probe)
  --profile-dir <path>      Browser profile dir (default: ./.runtime/reddit-auth/chrome-profile)
  --browser-channel <name>  Browser channel (default: chrome)
  --headed                  Launch headed browser instead of headless
  --keep-session            Keep Playwright session daemon running after command

room-history options:
  --room-id <id>            Matrix room id, e.g. !abc:reddit.com
  --room-index <n>          1-based room index as shown by list-rooms
  --page-size <n>           API page size per request (default: 100, max practical ~100)
  --max-pages <n>           Max pagination pages (default: 50)
  --max-events <n>          Hard cap on returned message events (default: 5000)

Environment overrides:
  PW_MCP_PKG
  REDDIT_CHAT_SESSION
  REDDIT_AUTH_PROFILE_DIR
  REDDIT_BROWSER_CHANNEL
EOF
}

if [[ $# -lt 1 ]]; then
  usage
  exit 2
fi

if [[ "$1" == "-h" || "$1" == "--help" ]]; then
  usage
  exit 0
fi

COMMAND="$1"
shift

while [[ $# -gt 0 ]]; do
  case "$1" in
    --session)
      SESSION="${2:?missing value for --session}"
      shift 2
      ;;
    --profile-dir)
      PROFILE_DIR="${2:?missing value for --profile-dir}"
      shift 2
      ;;
    --browser-channel)
      BROWSER_CHANNEL="${2:?missing value for --browser-channel}"
      shift 2
      ;;
    --room-id)
      ROOM_ID="${2:?missing value for --room-id}"
      shift 2
      ;;
    --room-index)
      ROOM_INDEX="${2:?missing value for --room-index}"
      shift 2
      ;;
    --page-size)
      PAGE_SIZE="${2:?missing value for --page-size}"
      shift 2
      ;;
    --max-pages)
      MAX_PAGES="${2:?missing value for --max-pages}"
      shift 2
      ;;
    --max-events)
      MAX_EVENTS="${2:?missing value for --max-events}"
      shift 2
      ;;
    --headed)
      HEADLESS="false"
      shift
      ;;
    --keep-session)
      KEEP_SESSION="true"
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Unknown argument: $1" >&2
      usage >&2
      exit 2
      ;;
  esac
done

if ! command -v npx >/dev/null 2>&1; then
  echo "npx is required but not found on PATH." >&2
  exit 1
fi

if ! command -v python3 >/dev/null 2>&1; then
  echo "python3 is required but not found on PATH." >&2
  exit 1
fi

if [[ ! -d "$PROFILE_DIR" ]]; then
  echo "Profile dir does not exist: $PROFILE_DIR" >&2
  echo "Run auth probe first to create and authenticate this profile." >&2
  exit 1
fi

for v in PAGE_SIZE MAX_PAGES MAX_EVENTS; do
  val="${!v}"
  if ! [[ "$val" =~ ^[0-9]+$ ]] || [[ "$val" -le 0 ]]; then
    echo "--${v,,} must be a positive integer." >&2
    exit 2
  fi
done

if [[ -n "$ROOM_INDEX" ]] && { ! [[ "$ROOM_INDEX" =~ ^[0-9]+$ ]] || [[ "$ROOM_INDEX" -le 0 ]]; }; then
  echo "--room-index must be a positive integer." >&2
  exit 2
fi

if [[ "$COMMAND" == "room-history" && -z "$ROOM_ID" && -z "$ROOM_INDEX" ]]; then
  echo "room-history requires --room-id or --room-index." >&2
  exit 2
fi

PW_CMD=(npx --yes --package "$PW_MCP_PKG" playwright-cli)

run_pw_raw() {
  "${PW_CMD[@]}" "$@"
}

run_pw() {
  run_pw_raw --session "$SESSION" "$@"
}

TMP_CONFIG="$(mktemp -t reddit-chat-config.XXXXXX.json)"

cleanup() {
  if [[ "$KEEP_SESSION" != "true" ]]; then
    run_pw_raw session-stop "$SESSION" >/dev/null 2>&1 || true
    run_pw_raw session-delete "$SESSION" >/dev/null 2>&1 || true
  fi
  rm -f "$TMP_CONFIG" >/dev/null 2>&1 || true
}
trap cleanup EXIT

cat >"$TMP_CONFIG" <<JSON
{
  "browser": {
    "userDataDir": "${PROFILE_DIR//\"/\\\"}",
    "launchOptions": {
      "headless": ${HEADLESS},
      "channel": "${BROWSER_CHANNEL//\"/\\\"}"
    }
  }
}
JSON

run_pw_raw session-stop "$SESSION" >/dev/null 2>&1 || true
run_pw_raw session-delete "$SESSION" >/dev/null 2>&1 || true

set +e
if [[ "$HEADLESS" == "true" ]]; then
  OPEN_OUTPUT="$(run_pw_raw --session "$SESSION" --config "$TMP_CONFIG" open "$CHAT_URL" 2>&1)"
  OPEN_EXIT=$?
else
  OPEN_OUTPUT="$(run_pw_raw --session "$SESSION" --config "$TMP_CONFIG" --headed open "$CHAT_URL" 2>&1)"
  OPEN_EXIT=$?
fi
set -e

if (( OPEN_EXIT != 0 )); then
  if printf '%s\n' "$OPEN_OUTPUT" | rg -q "ECONNREFUSED .*\\.sock"; then
    SESSION="${SESSION}-recovery-$(date +%s)"
    if [[ "$HEADLESS" == "true" ]]; then
      run_pw_raw --session "$SESSION" --config "$TMP_CONFIG" open "$CHAT_URL" >/dev/null
    else
      run_pw_raw --session "$SESSION" --config "$TMP_CONFIG" --headed open "$CHAT_URL" >/dev/null
    fi
  else
    printf '%s\n' "$OPEN_OUTPUT" >&2
    exit "$OPEN_EXIT"
  fi
fi

json_escape() {
  python3 -c 'import json,sys; print(json.dumps(sys.argv[1]))' "$1"
}

extract_result_json() {
  awk '
    BEGIN { in_result = 0 }
    /^### Result$/ { in_result = 1; next }
    /^### [A-Za-z]/ {
      if (in_result) exit
    }
    in_result { print }
  '
}

LIST_JS="$(cat <<'JS'
async (page) => {
  const raw = await page.evaluate(() => ({
    matrixAccess: localStorage.getItem('chat:matrix-access-token'),
    chatAccess: localStorage.getItem('chat:access-token'),
  }));

  let token = '';
  try { token = raw.matrixAccess ? JSON.parse(raw.matrixAccess) : ''; } catch {}
  if (!token) {
    try {
      const parsed = raw.chatAccess ? JSON.parse(raw.chatAccess) : null;
      token = parsed && parsed.token ? parsed.token : '';
    } catch {}
  }
  if (!token)
    return { error: 'missing_chat_token' };

  const filter = encodeURIComponent(JSON.stringify({ room: { timeline: { limit: 20 } } }));
  const url = 'https://matrix.redditspace.com/_matrix/client/v3/sync?timeout=0&filter=' + filter;
  const res = await page.request.get(url, {
    headers: { Authorization: 'Bearer ' + token, Accept: 'application/json' },
  });

  const text = await res.text();
  let data = null;
  try { data = JSON.parse(text); } catch {}
  if (!data)
    return { status: res.status(), parseError: true, preview: text.slice(0, 260) };

  const joined = (data.rooms && data.rooms.join) ? data.rooms.join : {};
  const rooms = Object.keys(joined).map((roomId) => {
    const timeline = (((joined[roomId] || {}).timeline || {}).events) || [];
    const latestMessage = [...timeline].reverse().find(
      (ev) => ev && ev.type === 'm.room.message' && ev.content && ev.content.body
    );
    const displayNameEvent = [...timeline].reverse().find(
      (ev) => ev && ev.type === 'm.room.name' && ev.content && ev.content.name
    );
    return {
      roomId,
      displayName: displayNameEvent ? displayNameEvent.content.name : null,
      timelineEventCount: timeline.length,
      latestSender: latestMessage ? latestMessage.sender : null,
      latestTs: latestMessage ? latestMessage.origin_server_ts : null,
      latestMessage: latestMessage ? String(latestMessage.content.body).slice(0, 280) : null,
    };
  });

  rooms.sort((a, b) => (b.latestTs || 0) - (a.latestTs || 0));

  return {
    status: res.status(),
    roomCount: rooms.length,
    rooms: rooms.map((room, idx) => ({ index: idx + 1, ...room })),
  };
}
JS
)"

HISTORY_JS_TEMPLATE="$(cat <<'JS'
async (page) => {
  const roomIdArg = __ROOM_ID_JSON__;
  const roomIndexArg = __ROOM_INDEX_JSON__;
  const pageSize = __PAGE_SIZE__;
  const maxPages = __MAX_PAGES__;
  const maxEvents = __MAX_EVENTS__;

  const raw = await page.evaluate(() => ({
    matrixAccess: localStorage.getItem('chat:matrix-access-token'),
    chatAccess: localStorage.getItem('chat:access-token'),
  }));

  let token = '';
  try { token = raw.matrixAccess ? JSON.parse(raw.matrixAccess) : ''; } catch {}
  if (!token) {
    try {
      const parsed = raw.chatAccess ? JSON.parse(raw.chatAccess) : null;
      token = parsed && parsed.token ? parsed.token : '';
    } catch {}
  }
  if (!token)
    return { error: 'missing_chat_token' };

  let roomId = roomIdArg;
  let indexedFromList = null;
  const syncFilterObj = { room: { timeline: { limit: pageSize } } };
  const syncUrl = 'https://matrix.redditspace.com/_matrix/client/v3/sync?timeout=0&filter=' +
    encodeURIComponent(JSON.stringify(syncFilterObj));
  const syncRes = await page.request.get(syncUrl, {
    headers: { Authorization: 'Bearer ' + token, Accept: 'application/json' },
  });
  const syncData = await syncRes.json().catch(() => null);
  if (!syncData)
    return { error: 'sync_failed', status: syncRes.status() };

  const joined = (syncData.rooms && syncData.rooms.join) ? syncData.rooms.join : {};
  const rooms = Object.keys(joined).map((rid) => {
    const timeline = (((joined[rid] || {}).timeline || {}).events) || [];
    const latestMessage = [...timeline].reverse().find(
      (ev) => ev && ev.type === 'm.room.message' && ev.content && ev.content.body
    );
    return { roomId: rid, latestTs: latestMessage ? latestMessage.origin_server_ts : 0 };
  });
  rooms.sort((a, b) => (b.latestTs || 0) - (a.latestTs || 0));

  if (!roomId && roomIndexArg) {
    const idx = Number(roomIndexArg) - 1;
    if (idx < 0 || idx >= rooms.length)
      return { error: 'room_index_out_of_range', roomIndexArg, availableRooms: rooms.length };
    roomId = rooms[idx].roomId;
    indexedFromList = roomIndexArg;
  }
  if (!roomId)
    return { error: 'missing_room_id' };

  const roomSeed = joined[roomId] || {};
  const seedTimeline = ((roomSeed.timeline || {}).events) || [];
  let from = (roomSeed.timeline || {}).prev_batch || null;
  let pages = 1;
  let hitCap = false;
  const collected = seedTimeline
    .filter((ev) => ev && ev.type === 'm.room.message' && ev.content && ev.content.body)
    .map((ev) => ({
      eventId: ev.event_id || null,
      sender: ev.sender || null,
      ts: ev.origin_server_ts || null,
      body: String(ev.content.body),
    }));

  while (pages < maxPages && from) {
    const url = 'https://matrix.redditspace.com/_matrix/client/v3/rooms/' +
      encodeURIComponent(roomId) +
      '/messages?dir=b&from=' + encodeURIComponent(from) +
      '&limit=' + encodeURIComponent(String(pageSize));

    const res = await page.request.get(url, {
      headers: { Authorization: 'Bearer ' + token, Accept: 'application/json' },
    });
    const status = res.status();
    const text = await res.text();
    let payload = null;
    try { payload = JSON.parse(text); } catch {}
    if (status !== 200 || !payload) {
      return {
        error: 'messages_fetch_failed',
        status,
        page: pages + 1,
        roomId,
        preview: text.slice(0, 260),
      };
    }

    const chunk = Array.isArray(payload.chunk) ? payload.chunk : [];
    const mapped = chunk
      .filter((ev) => ev && ev.type === 'm.room.message' && ev.content && ev.content.body)
      .map((ev) => ({
        eventId: ev.event_id || null,
        sender: ev.sender || null,
        ts: ev.origin_server_ts || null,
        body: String(ev.content.body),
      }));

    collected.push(...mapped);
    pages += 1;

    if (collected.length >= maxEvents) {
      hitCap = true;
      break;
    }

    if (!payload.end || chunk.length === 0)
      break;
    from = payload.end;
  }

  if (collected.length > maxEvents)
    collected.length = maxEvents;

  return {
    roomId,
    selectedByIndex: indexedFromList,
    pagesFetched: pages,
    seedTimelineEvents: seedTimeline.length,
    messageCount: collected.length,
    hitCap,
    messages: collected,
  };
}
JS
)"

case "$COMMAND" in
  list-rooms)
    LIST_OUTPUT="$(run_pw run-code "$LIST_JS")"
    RESULT_JSON="$(printf '%s\n' "$LIST_OUTPUT" | extract_result_json)"
    if [[ -z "$RESULT_JSON" ]]; then
      echo "Failed to parse list-rooms result from playwright-cli output." >&2
      printf '%s\n' "$LIST_OUTPUT" >&2
      exit 1
    fi
    python3 - <<'PY' "$RESULT_JSON"
import datetime
import json
import sys

payload = json.loads(sys.argv[1])
if payload.get("error"):
    print(json.dumps(payload, indent=2))
    raise SystemExit(1)

print(f"status={payload.get('status')} room_count={payload.get('roomCount')}")
for room in payload.get("rooms", []):
    ts = room.get("latestTs")
    when = "-"
    if ts:
        when = datetime.datetime.fromtimestamp(ts / 1000, datetime.UTC).isoformat(timespec="seconds")
    rid = room.get("roomId", "")
    sender = room.get("latestSender") or "-"
    snippet = (room.get("latestMessage") or "").replace("\n", " ")
    if len(snippet) > 120:
        snippet = snippet[:117] + "..."
    print(f"[{room.get('index')}] {rid}")
    print(f"  latest_at={when} sender={sender}")
    if snippet:
        print(f"  latest_message={snippet}")
PY
    ;;
  room-history)
    ROOM_ID_JSON="null"
    if [[ -n "$ROOM_ID" ]]; then
      ROOM_ID_JSON="$(json_escape "$ROOM_ID")"
    fi
    ROOM_INDEX_JSON="null"
    if [[ -n "$ROOM_INDEX" ]]; then
      ROOM_INDEX_JSON="$ROOM_INDEX"
    fi

    HISTORY_JS="${HISTORY_JS_TEMPLATE//__ROOM_ID_JSON__/$ROOM_ID_JSON}"
    HISTORY_JS="${HISTORY_JS//__ROOM_INDEX_JSON__/$ROOM_INDEX_JSON}"
    HISTORY_JS="${HISTORY_JS//__PAGE_SIZE__/$PAGE_SIZE}"
    HISTORY_JS="${HISTORY_JS//__MAX_PAGES__/$MAX_PAGES}"
    HISTORY_JS="${HISTORY_JS//__MAX_EVENTS__/$MAX_EVENTS}"

    HISTORY_OUTPUT="$(run_pw run-code "$HISTORY_JS")"
    RESULT_JSON="$(printf '%s\n' "$HISTORY_OUTPUT" | extract_result_json)"
    if [[ -z "$RESULT_JSON" ]]; then
      echo "Failed to parse room-history result from playwright-cli output." >&2
      printf '%s\n' "$HISTORY_OUTPUT" >&2
      exit 1
    fi
    python3 - <<'PY' "$RESULT_JSON"
import datetime
import json
import sys

payload = json.loads(sys.argv[1])
if payload.get("error"):
    print(json.dumps(payload, indent=2))
    raise SystemExit(1)

print(
    f"room_id={payload.get('roomId')} messages={payload.get('messageCount')} "
    f"pages={payload.get('pagesFetched')} hit_cap={payload.get('hitCap')}"
)
for msg in payload.get("messages", []):
    ts = msg.get("ts")
    when = "-"
    if ts:
        when = datetime.datetime.fromtimestamp(ts / 1000, datetime.UTC).isoformat(timespec="seconds")
    sender = msg.get("sender") or "-"
    body = (msg.get("body") or "").replace("\n", " ")
    print(f"{when} {sender}: {body}")
PY
    ;;
  *)
    echo "Unknown command: $COMMAND" >&2
    usage >&2
    exit 2
    ;;
esac
