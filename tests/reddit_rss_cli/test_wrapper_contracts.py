from __future__ import annotations

import importlib.util
import sys
import uuid
from pathlib import Path

from reddit_rss_cli.models import OperationResult, RateEvent, RateInfo, ThreadWriteResult


REPO_ROOT = Path(__file__).resolve().parents[2]


def _load_script(path: Path):
    name = f"testmod_{path.stem}_{uuid.uuid4().hex}"
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _resolve_skill_script(skill_name: str, script_name: str) -> Path:
    candidates = [
        REPO_ROOT / ".agents/skills" / skill_name / "scripts" / script_name,
        REPO_ROOT / ".codex/skills" / skill_name / "scripts" / script_name,
    ]
    for candidate in candidates:
        if candidate.exists():
            return candidate
    raise AssertionError(
        f"Missing wrapper script {skill_name}/{script_name}. "
        f"Checked: {', '.join(str(p) for p in candidates)}"
    )


def test_fetch_reddit_rss_wrapper_markers(monkeypatch, capsys, tmp_path) -> None:
    script = _resolve_skill_script("reddit-rss-monitor", "fetch_reddit_rss.py")
    mod = _load_script(script)

    fake = OperationResult(
        output_path=REPO_ROOT / "data/subreddits/test/history/new__20260101T000000Z.md",
        source_url="https://www.reddit.com/r/test/new/.rss?limit=10",
        entries_written=3,
        rate_events=[RateEvent(url="https://u", info=RateInfo(status="200"))],
    )

    monkeypatch.setattr(mod, "fetch_subreddit", lambda **_: (fake, None))
    monkeypatch.setattr(sys, "argv", [str(script), "--subreddit", "test"])

    rc = mod.main()
    out = capsys.readouterr().out

    assert rc == 0
    assert "RATE_LIMIT" in out
    assert "Wrote 3 entries to" in out
    assert "Source:" in out


def test_fetch_user_comments_wrapper_markers(monkeypatch, capsys) -> None:
    script = _resolve_skill_script("reddit-rss-monitor", "fetch_reddit_user_comments.py")
    mod = _load_script(script)

    fake = OperationResult(
        output_path=REPO_ROOT / "data/users/foo/comments/history/json__20260101T000000Z.md",
        source_url="https://www.reddit.com/user/foo/comments.json?raw_json=1&limit=100",
        entries_written=2,
        rate_events=[RateEvent(url="https://u", info=RateInfo(status="200"))],
        page_events=["PAGE 1 fetched=2 total=2 after="],
    )

    monkeypatch.setattr(mod, "fetch_user_comments", lambda **_: (fake, {"limit": None, "max_total": None}))
    monkeypatch.setattr(sys, "argv", [str(script), "--username", "foo"])

    rc = mod.main()
    out = capsys.readouterr().out

    assert rc == 0
    assert "PAGE 1 fetched=2 total=2" in out
    assert "Wrote 2 entries to" in out


def test_store_threads_wrapper_wrote_and_done(monkeypatch, capsys) -> None:
    script = _resolve_skill_script("reddit-rss-monitor", "store_reddit_threads.py")
    mod = _load_script(script)

    fake = OperationResult(
        written=1,
        skipped=0,
        thread_results=[
            ThreadWriteResult(
                url="https://www.reddit.com/r/test/comments/abc/thread/",
                output_path=REPO_ROOT / "data/threads/test/thread__abc.md",
                skipped=False,
                post_id="abc",
                subreddit="test",
                title="thread",
                comments=1,
            )
        ],
        rate_events=[RateEvent(url="https://u", info=RateInfo(status="200"))],
    )

    monkeypatch.setattr(mod, "fetch_threads", lambda **_: fake)
    monkeypatch.setattr(sys, "argv", [str(script), "--url", "https://www.reddit.com/r/test/comments/abc/thread/"])

    rc = mod.main()
    out = capsys.readouterr().out

    assert rc == 0
    assert "Wrote:" in out
    assert "Done. Written=1, Skipped=0, Requested=1" in out
