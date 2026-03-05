from __future__ import annotations

from datetime import datetime, timezone

from .atom_parse import strip_html


POST_COLUMNS = [
    "id",
    "url",
    "subreddit",
    "title",
    "post_created_at_utc",
    "author",
]

COMMENT_COLUMNS = [
    "id",
    "url",
    "subreddit",
    "post_id",
    "post_title",
    "comment_created_at_utc",
]


def now_utc_human() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%SZ")


def sanitize_cell(value: str) -> str:
    return value.replace("|", "/").replace("\n", " ").strip()


def render_table(columns: list[str], rows: list[dict[str, str]]) -> str:
    header = "| " + " | ".join(columns) + " |"
    divider = "|" + "|".join("---" for _ in columns) + "|"
    lines = [header, divider]
    for row in rows:
        values = [sanitize_cell(str(row.get(col, ""))) for col in columns]
        lines.append("| " + " | ".join(values) + " |")
    return "\n".join(lines) + "\n"


def subreddit_digest_markdown(meta: dict[str, str], entries: list[dict[str, str]], source_url: str) -> str:
    now = now_utc_human()
    lines = [
        f"# Reddit RSS Digest: {meta.get('title', '')}",
        "",
        f"- Fetched at (UTC): {now}",
        f"- Feed updated: {meta.get('updated', '')}",
        f"- Source: {source_url}",
        f"- Entries: {len(entries)}",
        "",
        "## Threads",
        "",
    ]

    if not entries:
        lines.append("No entries found.")
        return "\n".join(lines) + "\n"

    for idx, item in enumerate(entries, start=1):
        entry_lines = [
            f"### {idx}. {item['title']}",
        ]
        if item.get("subreddit"):
            entry_lines.append(f"- Subreddit: r/{item['subreddit']}")
        entry_lines.extend([
            f"- Author: {item['author']}",
            f"- Published: {item['published']}",
            f"- Updated: {item['updated']}",
            f"- ID: {item['id']}",
            f"- Link: {item['link']}",
            "",
        ])
        lines.extend(entry_lines)

    return "\n".join(lines) + "\n"


def user_overview_markdown(username: str, meta: dict[str, str], entries: list[dict[str, str]], source_url: str) -> str:
    fetched_at = now_utc_human()
    lines = [
        f"# Reddit User Overview: u/{username}",
        "",
        f"- Fetched at (UTC): {fetched_at}",
        f"- Feed updated: {meta.get('updated', '')}",
        f"- Source: {source_url}",
        f"- Entries: {len(entries)}",
        "",
        "## Activity",
        "",
    ]

    if not entries:
        lines.append("No entries found.")
        return "\n".join(lines) + "\n"

    for idx, e in enumerate(entries, start=1):
        lines.extend(
            [
                f"### {idx}. [{e['kind']}] {e['title']}",
                f"- Updated: {e['updated']}",
                f"- Link: {e['link']}",
            ]
        )
        snippet = strip_html(e["content"])
        if snippet:
            lines.extend(["- Snippet:", "", snippet[:600], ""])
        else:
            lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def user_submitted_markdown(username: str, source_url: str, meta: dict[str, str], posts: list[dict[str, str]]) -> str:
    fetched_at = now_utc_human()
    lines = [
        f"# Reddit User Submitted Feed: u/{username}",
        "",
        f"- Fetched at (UTC): {fetched_at}",
        f"- Feed updated: {meta.get('updated', '')}",
        f"- Source: {source_url}",
        f"- Entries: {len(posts)}",
        "",
        "## Posts",
        "",
        render_table(POST_COLUMNS, posts),
    ]
    return "\n".join(lines).rstrip() + "\n"


def user_comments_markdown(username: str, source_mode: str, source_url: str, comments: list[dict[str, str]]) -> str:
    fetched_at = now_utc_human()
    lines = [
        f"# Reddit User Comments Feed: u/{username}",
        "",
        f"- Source mode: {source_mode}",
        f"- Fetched at (UTC): {fetched_at}",
        f"- Source: {source_url}",
        f"- Entries: {len(comments)}",
        "",
        "## Comments",
        "",
        render_table(COMMENT_COLUMNS, comments),
    ]
    return "\n".join(lines).rstrip() + "\n"


def render_comment_tree(lines: list[str], nodes: list[dict], path_prefix: list[int], depth: int) -> None:
    for idx, node in enumerate(nodes, start=1):
        number_path = path_prefix + [idx]
        label = ".".join(str(n) for n in number_path)
        heading_level = min(3 + depth, 6)
        heading = "#" * heading_level

        lines.extend(
            [
                f"{heading} {label}. u/{node['author']} (score: {node['score']}, created: {node['created']})",
                "",
                node["body"],
                "",
            ]
        )

        children = node.get("children", [])
        if children:
            render_comment_tree(lines, children, number_path, depth + 1)


def thread_markdown(thread: dict[str, object]) -> str:
    fetched_at = now_utc_human()
    lines = [
        f"# {thread['title']}",
        "",
        f"- Subreddit: r/{thread['subreddit']}",
        f"- Author: u/{thread['author']}",
        f"- Created (UTC): {thread['created']}",
        f"- Score: {thread['score']}",
        f"- Comments: {thread['num_comments']}",
        f"- Comment sort: {thread['comment_sort']}",
        f"- Thread URL: {thread['thread_url']}",
        f"- Reddit permalink: https://www.reddit.com{thread['permalink']}",
        f"- Fetched at (UTC): {fetched_at}",
        "",
        "## Post Body",
        "",
    ]

    selftext = str(thread["selftext"])
    if selftext:
        lines.extend([selftext, ""])
    else:
        lines.extend(["(No self text)", ""])

    lines.extend(["## Comments", ""])
    comment_tree = thread["comment_tree"]
    if not comment_tree:
        lines.append("(No comments included in response)")
    else:
        render_comment_tree(lines, comment_tree, [], 0)

    return "\n".join(lines).rstrip() + "\n"
