#!/usr/bin/env bash
set -euo pipefail

PW_MCP_PKG="${PW_MCP_PKG:-@playwright/mcp@0.0.60}"
LOGIN_URL="https://www.reddit.com/login/?dest=https%3A%2F%2Fwww.reddit.com%2F"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
DEFAULT_REPO_PROFILE_DIR="$REPO_ROOT/.runtime/reddit-auth/chrome-profile"

SESSION="${REDDIT_AUTH_SESSION:-reddit-auth}"
TIMEOUT_SEC="${REDDIT_AUTH_TIMEOUT_SEC:-420}"
ENDPOINT="${REDDIT_AUTH_ENDPOINT:-/message/inbox.json?limit=1&raw_json=1}"
PROFILE_DIR="${REDDIT_AUTH_PROFILE_DIR:-$DEFAULT_REPO_PROFILE_DIR}"
BROWSER_CHANNEL="${REDDIT_BROWSER_CHANNEL:-}"

HEADLESS="false"
KEEP_PROFILE="false"
KEEP_SESSION="false"

usage() {
  cat <<'EOF'
Interactive Reddit auth probe using Playwright CLI.

Usage:
  scripts/experiments/reddit_auth_probe.sh [options]

Options:
  --session <name>          Playwright session name (default: reddit-auth)
  --timeout-sec <seconds>   Max wait for auth success (default: 420)
  --endpoint <path>         Auth probe endpoint (default: /message/inbox.json?limit=1&raw_json=1)
  --profile-dir <path>      Browser profile directory (default: ./.runtime/reddit-auth/chrome-profile)
  --browser-channel <name>  Optional browser channel (for example: chrome)
  --headless                Run without UI (not recommended for interactive auth)
  --keep-profile            Keep temporary profile directory after script exits
  --keep-session            Keep Playwright session daemon running after script exits
  -h, --help                Show this help

Environment overrides:
  PW_MCP_PKG                Default: @playwright/mcp@0.0.60
  REDDIT_AUTH_SESSION
  REDDIT_AUTH_TIMEOUT_SEC
  REDDIT_AUTH_ENDPOINT
  REDDIT_AUTH_PROFILE_DIR
  REDDIT_BROWSER_CHANNEL
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --session)
      SESSION="${2:?missing value for --session}"
      shift 2
      ;;
    --timeout-sec)
      TIMEOUT_SEC="${2:?missing value for --timeout-sec}"
      shift 2
      ;;
    --endpoint)
      ENDPOINT="${2:?missing value for --endpoint}"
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
    --headless)
      HEADLESS="true"
      shift
      ;;
    --keep-profile)
      KEEP_PROFILE="true"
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

if ! [[ "$TIMEOUT_SEC" =~ ^[0-9]+$ ]] || [[ "$TIMEOUT_SEC" -le 0 ]]; then
  echo "--timeout-sec must be a positive integer." >&2
  exit 2
fi

if [[ "${ENDPOINT:0:1}" != "/" ]]; then
  echo "--endpoint must start with '/'." >&2
  exit 2
fi

PW_CMD=(npx --yes --package "$PW_MCP_PKG" playwright-cli)

run_pw_raw() {
  "${PW_CMD[@]}" "$@"
}

TMP_PROFILE_DIR=""
if [[ -z "$PROFILE_DIR" ]]; then
  TMP_PROFILE_DIR="$(mktemp -d -t reddit-auth-profile.XXXXXX)"
  PROFILE_DIR="$TMP_PROFILE_DIR"
else
  mkdir -p "$PROFILE_DIR"
fi

TMP_CONFIG="$(mktemp -t reddit-auth-config.XXXXXX.json)"

cleanup() {
  if [[ "$KEEP_SESSION" != "true" ]]; then
    run_pw_raw session-stop "$SESSION" >/dev/null 2>&1 || true
    run_pw_raw session-delete "$SESSION" >/dev/null 2>&1 || true
  fi
  rm -f "$TMP_CONFIG" >/dev/null 2>&1 || true
  if [[ -n "$TMP_PROFILE_DIR" && "$KEEP_PROFILE" != "true" ]]; then
    rm -rf "$TMP_PROFILE_DIR" >/dev/null 2>&1 || true
  fi
}
trap cleanup EXIT

CHANNEL_JSON=""
if [[ -n "$BROWSER_CHANNEL" ]]; then
  CHANNEL_JSON=", \"channel\": \"${BROWSER_CHANNEL//\"/\\\"}\""
fi

cat >"$TMP_CONFIG" <<JSON
{
  "browser": {
    "userDataDir": "${PROFILE_DIR//\"/\\\"}",
    "launchOptions": {
      "headless": ${HEADLESS}${CHANNEL_JSON}
    }
  }
}
JSON

run_pw() {
  run_pw_raw --session "$SESSION" "$@"
}

run_pw_open() {
  if [[ "$HEADLESS" == "true" ]]; then
    run_pw_raw --session "$SESSION" --config "$TMP_CONFIG" open "$LOGIN_URL"
  else
    run_pw_raw --session "$SESSION" --config "$TMP_CONFIG" --headed open "$LOGIN_URL"
  fi
}

# Reset any existing session with the same name to ensure deterministic behavior.
run_pw_raw session-stop "$SESSION" >/dev/null 2>&1 || true
run_pw_raw session-delete "$SESSION" >/dev/null 2>&1 || true

echo "Opening Reddit login flow..."
echo "Session: $SESSION"
echo "Profile dir: $PROFILE_DIR"
echo "Probe endpoint: $ENDPOINT"
DEFAULT_CHROME_PROFILE="$HOME/Library/Application Support/Google/Chrome"
if [[ "$PROFILE_DIR" == "$DEFAULT_CHROME_PROFILE" ]] && pgrep -x "Google Chrome" >/dev/null 2>&1; then
  echo "Refusing to use the live default Chrome profile while Chrome is already running." >&2
  echo "Close Chrome completely first, then rerun this script." >&2
  exit 2
fi

run_pw_open >/dev/null

echo "Complete login in the opened browser (password/2FA/CAPTCHA if needed)."
echo "Polling auth status for up to ${TIMEOUT_SEC}s..."

PROBE_JS="$(cat <<'JS'
async () => {
  try {
    const res = await fetch('__ENDPOINT__', {
      method: 'GET',
      credentials: 'include',
      headers: { 'accept': 'application/json,text/plain,*/*' }
    });
    const body = await res.text();
    const preview = body.replace(/\s+/g, ' ').slice(0, 220);
    const listing = /"kind"\s*:\s*"Listing"/.test(body);
    const needsLogin = /USER_REQUIRED|Please log in|login/i.test(body);
    if (res.status === 200 && listing && !needsLogin)
      return `AUTH_OK status=${res.status}`;
    return `AUTH_PENDING status=${res.status} preview=${preview}`;
  } catch (error) {
    return `AUTH_ERR ${String(error)}`;
  }
}
JS
)"
PROBE_JS="${PROBE_JS//__ENDPOINT__/$ENDPOINT}"

START_TS="$(date +%s)"
LAST_LOG_TS=0
SUCCESS="false"

while true; do
  NOW_TS="$(date +%s)"
  ELAPSED="$((NOW_TS - START_TS))"
  if (( ELAPSED > TIMEOUT_SEC )); then
    break
  fi

  set +e
  OUTPUT="$(run_pw eval "$PROBE_JS" 2>&1)"
  EVAL_EXIT=$?
  set -e

  if (( EVAL_EXIT != 0 )); then
    echo "Auth probe command failed while polling (exit=${EVAL_EXIT})." >&2
    echo "$OUTPUT" >&2
    echo "If you are using the real Chrome profile, close all Chrome windows and retry." >&2
    exit 1
  fi
  if printf '%s\n' "$OUTPUT" | rg -q 'AUTH_OK'; then
    SUCCESS="true"
    echo "Authentication probe succeeded."
    printf '%s\n' "$OUTPUT" | rg 'AUTH_(OK|PENDING|ERR).*' || true
    break
  fi

  if (( NOW_TS - LAST_LOG_TS >= 15 )); then
    LAST_LOG_TS="$NOW_TS"
    STATUS_LINE="$(printf '%s\n' "$OUTPUT" | rg 'AUTH_(OK|PENDING|ERR).*' | head -n 1 || true)"
    if [[ -n "$STATUS_LINE" ]]; then
      echo "Waiting... ${STATUS_LINE}"
    else
      echo "Waiting... elapsed=${ELAPSED}s"
    fi
  fi

  sleep 2
done

if [[ "$SUCCESS" != "true" ]]; then
  echo "Timed out after ${TIMEOUT_SEC}s without authenticated probe success." >&2
  echo "Try again with --browser-channel chrome and solve any Reddit challenge in the browser window." >&2
  exit 1
fi

echo "Done. You have an authenticated browser session."
if [[ "$KEEP_SESSION" == "true" ]]; then
  echo "Session daemon kept alive: $SESSION"
fi
if [[ -n "$TMP_PROFILE_DIR" && "$KEEP_PROFILE" == "true" ]]; then
  echo "Temporary profile kept at: $TMP_PROFILE_DIR"
fi
