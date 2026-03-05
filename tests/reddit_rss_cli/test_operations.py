from __future__ import annotations

from pathlib import Path

from reddit_rss_cli import operations
from reddit_rss_cli.http_client import HttpResult
from reddit_rss_cli.models import RateInfo


def _http_text(payload: str) -> HttpResult:
    return HttpResult(payload=payload, rate=RateInfo(status="200"), pauses_applied=0, sleep_seconds=0.0, pause_events=[])


def _http_json(payload: object) -> HttpResult:
    return HttpResult(payload=payload, rate=RateInfo(status="200"), pauses_applied=0, sleep_seconds=0.0, pause_events=[])


def test_fetch_subreddit_writes_markdown(tmp_path, monkeypatch) -> None:
    xml = """<?xml version='1.0' encoding='UTF-8'?>
<feed xmlns='http://www.w3.org/2005/Atom'>
  <title>r/test</title>
  <updated>2026-01-01T00:00:00+00:00</updated>
  <entry>
    <id>t3_abc</id>
    <title>Hello</title>
    <published>2026-01-01T00:00:00+00:00</published>
    <updated>2026-01-01T00:00:00+00:00</updated>
    <author><name>/u/tester</name></author>
    <link href='https://www.reddit.com/r/test/comments/abc/hello/' />
    <content type='html'>&lt;p&gt;Body&lt;/p&gt;</content>
  </entry>
</feed>"""

    monkeypatch.setattr(operations, "request_text", lambda **_: _http_text(xml))

    result, adjusted = operations.fetch_subreddit(
        repo_root=tmp_path,
        subreddit="test",
        sort="new",
        limit=10,
        query=None,
        time_filter="week",
        after=None,
        user_agent="ua",
        rate_mode="wait",
        rate_min_remaining=5.0,
        rate_max_sleep_sec=20.0,
        rate_state_path=tmp_path / "state.json",
    )
    assert adjusted is None
    assert result.entries_written == 1
    assert result.output_path is not None
    assert result.output_path.exists()


def test_fetch_user_comments_json_paginates(tmp_path, monkeypatch) -> None:
    payloads = [
        {
            "data": {
                "after": "t1_after1",
                "children": [
                    {
                        "kind": "t1",
                        "data": {
                            "name": "t1_a",
                            "permalink": "/r/test/comments/p1/title/a/",
                            "subreddit": "test",
                            "link_id": "t3_p1",
                            "link_title": "T1",
                            "created_utc": 1700000000,
                        },
                    }
                ],
            }
        },
        {
            "data": {
                "after": "",
                "children": [
                    {
                        "kind": "t1",
                        "data": {
                            "name": "t1_b",
                            "permalink": "/r/test/comments/p2/title/b/",
                            "subreddit": "test",
                            "link_id": "t3_p2",
                            "link_title": "T2",
                            "created_utc": 1700000001,
                        },
                    }
                ],
            }
        },
    ]

    calls = {"i": 0}

    def fake_request_json(**_kwargs):
        idx = calls["i"]
        calls["i"] += 1
        return _http_json(payloads[idx])

    monkeypatch.setattr(operations, "request_json", fake_request_json)

    result, adjusted = operations.fetch_user_comments(
        repo_root=tmp_path,
        username="foo",
        source="json",
        limit=100,
        max_total=1000,
        user_agent="ua",
        rate_mode="wait",
        rate_min_remaining=5.0,
        rate_max_sleep_sec=20.0,
        rate_state_path=tmp_path / "state.json",
    )

    assert adjusted["limit"] is None
    assert adjusted["max_total"] is None
    assert result.entries_written == 2
    assert len(result.page_events) == 2
    assert result.output_path is not None and result.output_path.exists()


def test_fetch_threads_writes_nested_comments(tmp_path, monkeypatch) -> None:
    payload = [
        {
            "data": {
                "children": [
                    {
                        "data": {
                            "id": "abc",
                            "subreddit": "test",
                            "title": "Thread",
                            "author": "op",
                            "created_utc": 1700000000,
                            "score": 1,
                            "num_comments": 1,
                            "permalink": "/r/test/comments/abc/thread/",
                            "selftext": "body",
                        }
                    }
                ]
            }
        },
        {
            "data": {
                "children": [
                    {
                        "kind": "t1",
                        "data": {
                            "author": "c1",
                            "score": 1,
                            "created_utc": 1700000100,
                            "body": "hello",
                            "replies": "",
                        },
                    }
                ]
            }
        },
    ]

    monkeypatch.setattr(operations, "request_json", lambda **_: _http_json(payload))

    result = operations.fetch_threads(
        repo_root=tmp_path,
        urls=["https://www.reddit.com/r/test/comments/abc/thread/"],
        overwrite=True,
        comment_sort="best",
        user_agent="ua",
        rate_mode="wait",
        rate_min_remaining=5.0,
        rate_max_sleep_sec=20.0,
        rate_state_path=tmp_path / "state.json",
    )

    assert result.written == 1
    assert result.skipped == 0
    path = result.thread_results[0].output_path
    assert path.exists()
    text = path.read_text(encoding="utf-8")
    assert "## Comments" in text
    assert "u/c1" in text
