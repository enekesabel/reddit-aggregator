from __future__ import annotations

from reddit_rss_cli.thread_parse import parse_thread_payload


def test_parse_thread_payload_nested_comments() -> None:
    payload = [
        {
            "data": {
                "children": [
                    {
                        "data": {
                            "id": "abc",
                            "subreddit": "test",
                            "title": "Thread title",
                            "author": "op",
                            "created_utc": 1700000000,
                            "score": 5,
                            "num_comments": 2,
                            "permalink": "/r/test/comments/abc/thread_title/",
                            "selftext": "post body",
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
                            "score": 3,
                            "created_utc": 1700000100,
                            "body": "parent",
                            "replies": {
                                "data": {
                                    "children": [
                                        {
                                            "kind": "t1",
                                            "data": {
                                                "author": "c2",
                                                "score": 2,
                                                "created_utc": 1700000200,
                                                "body": "child",
                                                "replies": "",
                                            },
                                        }
                                    ]
                                }
                            },
                        },
                    }
                ]
            }
        },
    ]

    thread = parse_thread_payload("https://www.reddit.com/r/test/comments/abc/thread_title/", payload, "best")
    assert thread["post_id"] == "abc"
    assert thread["subreddit"] == "test"
    tree = thread["comment_tree"]
    assert len(tree) == 1
    assert tree[0]["author"] == "c1"
    assert tree[0]["children"][0]["author"] == "c2"
