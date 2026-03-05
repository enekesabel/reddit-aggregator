from __future__ import annotations

from datetime import datetime, timezone


def iso_from_utc(ts: float | int | None) -> str:
    if ts is None:
        return ""
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%SZ")


def collect_all_comments_tree(nodes: list) -> list[dict]:
    tree: list[dict] = []
    for node in nodes:
        if node.get("kind") != "t1":
            continue

        data = node.get("data", {})
        body = (data.get("body", "") or "").strip()
        if not body:
            continue

        item = {
            "author": data.get("author", ""),
            "score": data.get("score", 0),
            "created": iso_from_utc(data.get("created_utc")),
            "body": body,
            "children": [],
        }

        replies = data.get("replies")
        if isinstance(replies, dict):
            reply_nodes = replies.get("data", {}).get("children", [])
            if reply_nodes:
                item["children"] = collect_all_comments_tree(reply_nodes)

        tree.append(item)

    return tree


def parse_thread_payload(thread_url: str, payload: list, comment_sort: str) -> dict[str, object]:
    if not isinstance(payload, list) or len(payload) < 2:
        raise ValueError("Unexpected Reddit JSON structure for thread payload.")

    post_children = payload[0].get("data", {}).get("children", [])
    if not post_children:
        raise ValueError("No post data found in thread payload.")

    post = post_children[0].get("data", {})
    post_id = post.get("id", "")
    subreddit = post.get("subreddit", "unknown")
    title = (post.get("title", "") or "").strip()
    author = post.get("author", "")
    created = iso_from_utc(post.get("created_utc"))
    score = post.get("score", 0)
    num_comments = post.get("num_comments", 0)
    permalink = post.get("permalink", "")
    selftext = (post.get("selftext", "") or "").strip()

    comments_children = payload[1].get("data", {}).get("children", [])
    comment_tree = collect_all_comments_tree(comments_children)

    return {
        "post_id": post_id,
        "subreddit": str(subreddit).lower(),
        "title": title,
        "author": author,
        "created": created,
        "score": score,
        "num_comments": num_comments,
        "thread_url": thread_url,
        "permalink": permalink,
        "selftext": selftext,
        "comment_sort": comment_sort,
        "comment_tree": comment_tree,
    }
