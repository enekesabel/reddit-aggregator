from __future__ import annotations

import json
import subprocess
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from .parse import extract_result_json


CHAT_URL = "https://chat.reddit.com/"


class MatrixBackend(Protocol):
    def sync(self, *, timeline_limit: int) -> dict[str, Any]:
        ...

    def messages(self, *, room_id: str, from_token: str, limit: int) -> dict[str, Any]:
        ...


@dataclass
class PlaywrightMatrixBackend:
    profile_dir: Path
    session: str
    browser_channel: str = "chrome"
    headed: bool = False
    keep_session: bool = False
    pw_mcp_package: str = "@playwright/mcp@0.0.60"

    _config_path: Path | None = None

    def __enter__(self) -> "PlaywrightMatrixBackend":
        self._start_session()
        return self

    def __exit__(self, _exc_type, _exc, _tb) -> None:
        self._cleanup()

    def sync(self, *, timeline_limit: int) -> dict[str, Any]:
        js = f"""
async (page) => {{
  const timelineLimit = {timeline_limit};
  const raw = await page.evaluate(() => ({{
    matrixAccess: localStorage.getItem('chat:matrix-access-token'),
    chatAccess: localStorage.getItem('chat:access-token'),
  }}));

  let token = '';
  try {{ token = raw.matrixAccess ? JSON.parse(raw.matrixAccess) : ''; }} catch {{}}
  if (!token) {{
    try {{
      const parsed = raw.chatAccess ? JSON.parse(raw.chatAccess) : null;
      token = parsed && parsed.token ? parsed.token : '';
    }} catch {{}}
  }}
  if (!token) {{
    return {{ error: 'missing_chat_token' }};
  }}

  const filter = encodeURIComponent(JSON.stringify({{ room: {{ timeline: {{ limit: timelineLimit }} }} }}));
  const url = 'https://matrix.redditspace.com/_matrix/client/v3/sync?timeout=0&filter=' + filter;
  const response = await page.request.get(url, {{
    headers: {{ Authorization: 'Bearer ' + token, Accept: 'application/json' }},
  }});

  const text = await response.text();
  let data = null;
  try {{ data = JSON.parse(text); }} catch {{}}
  if (!data) {{
    return {{
      error: 'sync_parse_error',
      status: response.status(),
      preview: text.slice(0, 280),
    }};
  }}
  return {{ status: response.status(), data }};
}}
""".strip()
        payload = self._run_code_json(js)
        return self._require_payload_data(payload=payload, action="sync")

    def messages(self, *, room_id: str, from_token: str, limit: int) -> dict[str, Any]:
        room_literal = json.dumps(room_id)
        from_literal = json.dumps(from_token)
        js = f"""
async (page) => {{
  const roomId = {room_literal};
  const fromToken = {from_literal};
  const pageLimit = {limit};

  const raw = await page.evaluate(() => ({{
    matrixAccess: localStorage.getItem('chat:matrix-access-token'),
    chatAccess: localStorage.getItem('chat:access-token'),
  }}));

  let token = '';
  try {{ token = raw.matrixAccess ? JSON.parse(raw.matrixAccess) : ''; }} catch {{}}
  if (!token) {{
    try {{
      const parsed = raw.chatAccess ? JSON.parse(raw.chatAccess) : null;
      token = parsed && parsed.token ? parsed.token : '';
    }} catch {{}}
  }}
  if (!token) {{
    return {{ error: 'missing_chat_token' }};
  }}

  const url = 'https://matrix.redditspace.com/_matrix/client/v3/rooms/' +
    encodeURIComponent(roomId) +
    '/messages?dir=b&from=' + encodeURIComponent(fromToken) +
    '&limit=' + encodeURIComponent(String(pageLimit));
  const response = await page.request.get(url, {{
    headers: {{ Authorization: 'Bearer ' + token, Accept: 'application/json' }},
  }});

  const text = await response.text();
  let data = null;
  try {{ data = JSON.parse(text); }} catch {{}}
  if (!data) {{
    return {{
      error: 'messages_parse_error',
      status: response.status(),
      preview: text.slice(0, 280),
    }};
  }}
  return {{ status: response.status(), data }};
}}
""".strip()
        payload = self._run_code_json(js)
        return self._require_payload_data(payload=payload, action="messages")

    def _require_payload_data(self, *, payload: dict[str, Any], action: str) -> dict[str, Any]:
        if payload.get("error"):
            raise RuntimeError(f"{action} failed: {payload.get('error')} ({payload.get('preview', '')})")
        if payload.get("status") != 200:
            raise RuntimeError(f"{action} failed with status={payload.get('status')}")
        data = payload.get("data")
        if not isinstance(data, dict):
            raise RuntimeError(f"{action} returned unexpected payload shape.")
        return data

    def _start_session(self) -> None:
        if not self.profile_dir.exists():
            raise RuntimeError(
                f"Profile dir does not exist: {self.profile_dir}. "
                "Run chat auth bootstrap first."
            )

        self._config_path = self._write_temp_config()
        self._stop_session(ignore_errors=True)

        open_cmd = self._session_cmd(["--config", str(self._config_path), "open", CHAT_URL])
        if self.headed:
            open_cmd = self._session_cmd(["--config", str(self._config_path), "--headed", "open", CHAT_URL])

        try:
            self._run_cmd(open_cmd)
        except RuntimeError as exc:
            # Transient stale daemon socket issue; retry once with a fresh session name.
            if "ECONNREFUSED" in str(exc) and ".sock" in str(exc):
                self.session = f"{self.session}-recovery-{int(time.time())}"
                retry_cmd = self._session_cmd(["--config", str(self._config_path), "open", CHAT_URL])
                if self.headed:
                    retry_cmd = self._session_cmd(["--config", str(self._config_path), "--headed", "open", CHAT_URL])
                self._run_cmd(retry_cmd)
            else:
                raise

    def _cleanup(self) -> None:
        if not self.keep_session:
            self._stop_session(ignore_errors=True)
        if self._config_path is not None:
            self._config_path.unlink(missing_ok=True)

    def _run_code_json(self, js_function: str) -> dict[str, Any]:
        output = self._run_cmd(self._session_cmd(["run-code", js_function]))
        result_json = extract_result_json(output)
        if result_json is None:
            raise RuntimeError(f"Could not parse playwright result output.\n{output}")
        # playwright-cli occasionally emits control characters in large result payloads.
        sanitized = "".join(ch for ch in result_json if ch >= " ")
        try:
            payload = json.loads(sanitized)
        except json.JSONDecodeError:
            # Fallback: decode first JSON object prefix and ignore trailing noise.
            decoder = json.JSONDecoder()
            start = sanitized.find("{")
            if start < 0:
                raise RuntimeError(f"Invalid JSON payload from playwright output.\n{output}")
            try:
                payload, _ = decoder.raw_decode(sanitized[start:])
            except json.JSONDecodeError as exc:
                raise RuntimeError(f"Invalid JSON payload from playwright output: {exc}") from exc
        if not isinstance(payload, dict):
            raise RuntimeError("Playwright result payload must be a JSON object.")
        return payload

    def _stop_session(self, *, ignore_errors: bool) -> None:
        for command in ("session-stop", "session-delete"):
            cmd = self._base_cmd() + [command, self.session]
            if ignore_errors:
                self._run_cmd(cmd, check=False)
            else:
                self._run_cmd(cmd)

    def _write_temp_config(self) -> Path:
        cfg = {
            "browser": {
                "userDataDir": str(self.profile_dir),
                "launchOptions": {
                    "headless": not self.headed,
                    "channel": self.browser_channel,
                },
            }
        }
        with tempfile.NamedTemporaryFile("w", delete=False, suffix=".json", prefix="reddit-chat-config.") as f:
            json.dump(cfg, f)
            f.flush()
            return Path(f.name)

    def _base_cmd(self) -> list[str]:
        return ["npx", "--yes", "--package", self.pw_mcp_package, "playwright-cli"]

    def _session_cmd(self, extra_args: list[str]) -> list[str]:
        return self._base_cmd() + ["--session", self.session] + extra_args

    def _run_cmd(self, cmd: list[str], *, check: bool = True) -> str:
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
        output_parts = [part.strip() for part in (proc.stdout, proc.stderr) if part and part.strip()]
        output = "\n".join(output_parts)
        if check and proc.returncode != 0:
            raise RuntimeError(output or f"Command failed: {' '.join(cmd)}")
        return output
