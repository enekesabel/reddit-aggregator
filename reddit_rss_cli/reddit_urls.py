from __future__ import annotations

import re
from urllib.parse import urlencode, urlparse


COMMENT_SORT_OPTIONS = ["best", "new", "top", "controversial", "old", "qa"]


def slugify(text: str, max_len: int = 80, fallback: str = "query") -> str:
    slug = text.lower()
    slug = re.sub(r"[^a-z0-9]+", "_", slug)
    slug = re.sub(r"_+", "_", slug).strip("_")
    if not slug:
        slug = fallback
    return slug[:max_len].rstrip("_")


def build_subreddit_feed_url(
    subreddit: str,
    sort: str,
    limit: int,
    query: str | None,
    time_filter: str,
    after: str | None,
) -> str:
    base = f"https://www.reddit.com/r/{subreddit}/"
    params = {"limit": str(limit)}

    if query:
        if after:
            raise ValueError("--after is not supported together with --query")
        search_params = {
            "q": query,
            "restrict_sr": "1",
            "sort": sort,
            "t": time_filter,
        }
        return f"{base}search.rss?{urlencode(search_params)}"

    if after:
        params["after"] = after

    return f"{base}{sort}/.rss?{urlencode(params)}"


def build_sitewide_search_url(
    query: str,
    sort: str,
    time_filter: str,
    limit: int,
) -> str:
    params = {
        "q": query,
        "sort": sort,
        "t": time_filter,
        "limit": str(limit),
    }
    return f"https://www.reddit.com/search.rss?{urlencode(params)}"


def build_user_overview_url(username: str, limit: int) -> str:
    return f"https://www.reddit.com/user/{username}/.rss?{urlencode({'limit': str(limit)})}"


def build_user_submitted_url(username: str, limit: int) -> str:
    return f"https://www.reddit.com/user/{username}/submitted/.rss?{urlencode({'limit': str(limit)})}"


def build_user_comments_rss_url(username: str, limit: int) -> str:
    return f"https://www.reddit.com/user/{username}/comments/.rss?{urlencode({'limit': str(limit)})}"


def build_user_comments_json_url(username: str, limit: int, after: str | None = None) -> str:
    query: dict[str, str] = {"raw_json": "1", "limit": str(limit)}
    if after:
        query["after"] = after
    return f"https://www.reddit.com/user/{username}/comments.json?{urlencode(query)}"


def normalize_thread_url(url: str) -> str:
    parsed = urlparse(url.strip())
    path = parsed.path.rstrip("/")
    return f"https://www.reddit.com{path}"


def thread_json_url(thread_url: str, comment_limit: int, comment_sort: str) -> str:
    normalized = normalize_thread_url(thread_url)
    query = urlencode({"raw_json": "1", "limit": str(comment_limit), "sort": comment_sort})
    return f"{normalized}.json?{query}"
