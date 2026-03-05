from __future__ import annotations

from reddit_rss_cli.atom_parse import parse_comments_listing_json, parse_subreddit_feed, parse_user_submitted_feed


def test_parse_subreddit_feed_basic() -> None:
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
    meta, entries = parse_subreddit_feed(xml)
    assert meta["title"] == "r/test"
    assert len(entries) == 1
    assert entries[0]["id"] == "t3_abc"
    assert entries[0]["author"] == "/u/tester"


def test_parse_user_submitted_normalizes_id() -> None:
    xml = """<?xml version='1.0' encoding='UTF-8'?>
<feed xmlns='http://www.w3.org/2005/Atom'>
  <title>u/foo submitted</title>
  <updated>2026-01-01T00:00:00+00:00</updated>
  <entry>
    <id>https://www.reddit.com/r/test/comments/AbC/hello/</id>
    <title>Hello</title>
    <published>2026-01-01T00:00:00+00:00</published>
    <author><name>foo</name></author>
    <link href='https://www.reddit.com/r/test/comments/abc/hello/' />
  </entry>
</feed>"""
    _meta, posts = parse_user_submitted_feed(xml)
    assert posts[0]["id"] == "t3_abc"
    assert posts[0]["subreddit"] == "test"


def test_parse_comments_listing_json() -> None:
    payload = {
        "data": {
            "after": "t1_next",
            "children": [
                {
                    "kind": "t1",
                    "data": {
                        "name": "t1_xyz",
                        "permalink": "/r/test/comments/abc/title/xyz/",
                        "subreddit": "test",
                        "link_id": "t3_abc",
                        "link_title": "Title",
                        "created_utc": 1700000000,
                    },
                }
            ],
        }
    }
    comments, after = parse_comments_listing_json(payload)
    assert after == "t1_next"
    assert len(comments) == 1
    assert comments[0]["id"] == "t1_xyz"
    assert comments[0]["post_id"] == "abc"
