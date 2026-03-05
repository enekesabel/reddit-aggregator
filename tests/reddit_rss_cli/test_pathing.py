from __future__ import annotations

from pathlib import Path

from reddit_rss_cli.pathing import subreddit_history_path, thread_path, user_comments_history_path


def test_subreddit_path_with_query() -> None:
    repo = Path("/repo")
    out = subreddit_history_path(repo, "Technology", "new", "ui testing", "week", None, timestamp="20260101T000000Z")
    assert out == Path("/repo/data/subreddits/technology/history/search__ui_testing__new__week__20260101T000000Z.md")


def test_subreddit_path_with_after_marker() -> None:
    repo = Path("/repo")
    out = subreddit_history_path(repo, "webdev", "new", None, "week", "t3_abc123", timestamp="20260101T000000Z")
    assert out == Path("/repo/data/subreddits/webdev/history/new__after__t3_abc123__20260101T000000Z.md")


def test_thread_path_uses_slug_and_post_id() -> None:
    repo = Path("/repo")
    out = thread_path(repo, "frontend", "Hello, World!", "1abc")
    assert out == Path("/repo/data/threads/frontend/hello_world__1abc.md")


def test_user_comments_history_path() -> None:
    repo = Path("/repo")
    out = user_comments_history_path(repo, "FooBar", "json", timestamp="20260101T000000Z")
    assert out == Path("/repo/data/users/foobar/comments/history/json__20260101T000000Z.md")
