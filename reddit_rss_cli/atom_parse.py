from __future__ import annotations

import html
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timezone


ATOM_NS = "{http://www.w3.org/2005/Atom}"


def parse_atom_root(xml_text: str) -> ET.Element:
    return ET.fromstring(xml_text)


def parse_subreddit_feed(xml_text: str) -> tuple[dict[str, str], list[dict[str, str]]]:
    root = parse_atom_root(xml_text)

    meta = {
        "title": (root.findtext(f"{ATOM_NS}title") or "").strip(),
        "updated": (root.findtext(f"{ATOM_NS}updated") or "").strip(),
        "id": (root.findtext(f"{ATOM_NS}id") or "").strip(),
    }

    entries: list[dict[str, str]] = []
    for entry in root.findall(f"{ATOM_NS}entry"):
        title = (entry.findtext(f"{ATOM_NS}title") or "").strip()
        item_id = (entry.findtext(f"{ATOM_NS}id") or "").strip()
        published = (entry.findtext(f"{ATOM_NS}published") or "").strip()
        updated = (entry.findtext(f"{ATOM_NS}updated") or "").strip()

        link = ""
        link_el = entry.find(f"{ATOM_NS}link")
        if link_el is not None:
            link = (link_el.attrib.get("href", "") or "").strip()

        author_name = ""
        author_el = entry.find(f"{ATOM_NS}author")
        if author_el is not None:
            author_name = (author_el.findtext(f"{ATOM_NS}name") or "").strip()

        content = ""
        content_el = entry.find(f"{ATOM_NS}content")
        if content_el is not None and content_el.text:
            content = html.unescape(content_el.text)

        subreddit = parse_subreddit_from_url(link)

        entries.append(
            {
                "title": title,
                "id": item_id,
                "published": published,
                "updated": updated,
                "link": link,
                "author": author_name,
                "content": content,
                "subreddit": subreddit,
            }
        )

    return meta, entries


def normalize_post_id(raw_id: str, link: str) -> str:
    raw = (raw_id or "").strip()
    if raw:
        match = re.search(r"t3_([a-z0-9]+)", raw, flags=re.IGNORECASE)
        if match:
            return f"t3_{match.group(1).lower()}"
    link_match = re.search(r"/comments/([a-z0-9]+)/", link or "", flags=re.IGNORECASE)
    if link_match:
        return f"t3_{link_match.group(1).lower()}"
    return raw.lower()


def parse_subreddit_from_url(url: str) -> str:
    match = re.search(r"/r/([^/]+)/", url or "", flags=re.IGNORECASE)
    return match.group(1).lower() if match else ""


def parse_user_submitted_feed(xml_text: str) -> tuple[dict[str, str], list[dict[str, str]]]:
    root = parse_atom_root(xml_text)
    meta = {
        "title": (root.findtext(f"{ATOM_NS}title") or "").strip(),
        "updated": (root.findtext(f"{ATOM_NS}updated") or "").strip(),
    }

    posts: list[dict[str, str]] = []
    for entry in root.findall(f"{ATOM_NS}entry"):
        title = (entry.findtext(f"{ATOM_NS}title") or "").strip()
        raw_id = (entry.findtext(f"{ATOM_NS}id") or "").strip()
        published = (entry.findtext(f"{ATOM_NS}published") or entry.findtext(f"{ATOM_NS}updated") or "").strip()

        link = ""
        link_el = entry.find(f"{ATOM_NS}link")
        if link_el is not None:
            link = (link_el.attrib.get("href", "") or "").strip()

        author = ""
        author_el = entry.find(f"{ATOM_NS}author")
        if author_el is not None:
            author = (author_el.findtext(f"{ATOM_NS}name") or "").strip()

        subreddit = ""
        category_el = entry.find(f"{ATOM_NS}category")
        if category_el is not None:
            label = (category_el.attrib.get("label", "") or category_el.attrib.get("term", "")).strip()
            if label.lower().startswith("r/"):
                subreddit = label[2:].lower()
            elif label and re.match(r"^[a-z0-9_]+$", label.lower()):
                subreddit = label.lower()
        if not subreddit:
            subreddit = parse_subreddit_from_url(link)

        post_id = normalize_post_id(raw_id, link)
        if not post_id:
            continue

        posts.append(
            {
                "id": post_id,
                "url": link,
                "subreddit": subreddit,
                "title": title,
                "post_created_at_utc": published,
                "author": author,
            }
        )

    return meta, posts


def strip_html(text: str) -> str:
    no_tags = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", no_tags).strip()


def parse_user_overview_feed(xml_text: str) -> tuple[dict[str, str], list[dict[str, str]]]:
    root = parse_atom_root(xml_text)
    meta = {
        "title": (root.findtext(f"{ATOM_NS}title") or "").strip(),
        "updated": (root.findtext(f"{ATOM_NS}updated") or "").strip(),
        "id": (root.findtext(f"{ATOM_NS}id") or "").strip(),
    }

    entries: list[dict[str, str]] = []
    for entry in root.findall(f"{ATOM_NS}entry"):
        item_id = (entry.findtext(f"{ATOM_NS}id") or "").strip()
        title = (entry.findtext(f"{ATOM_NS}title") or "").strip()
        updated = (entry.findtext(f"{ATOM_NS}updated") or "").strip()

        author_name = ""
        author_el = entry.find(f"{ATOM_NS}author")
        if author_el is not None:
            author_name = (author_el.findtext(f"{ATOM_NS}name") or "").strip()

        link = ""
        link_el = entry.find(f"{ATOM_NS}link")
        if link_el is not None:
            link = (link_el.attrib.get("href", "") or "").strip()

        category = ""
        category_el = entry.find(f"{ATOM_NS}category")
        if category_el is not None:
            category = (category_el.attrib.get("label", "") or category_el.attrib.get("term", "")).strip()

        content = ""
        content_el = entry.find(f"{ATOM_NS}content")
        if content_el is not None and content_el.text:
            content = html.unescape(content_el.text).strip()

        kind = "unknown"
        if item_id.startswith("t1_"):
            kind = "comment"
        elif item_id.startswith("t3_"):
            kind = "post"

        entries.append(
            {
                "id": item_id,
                "kind": kind,
                "title": title,
                "updated": updated,
                "author": author_name,
                "category": category,
                "link": link,
                "content": content,
            }
        )

    return meta, entries


def parse_post_id_from_url(url: str) -> str:
    match = re.search(r"/comments/([a-z0-9]+)/", url, flags=re.IGNORECASE)
    return match.group(1).lower() if match else ""


def parse_comment_id_from_url(url: str) -> str:
    match = re.search(r"/comments/[a-z0-9]+/[^/]+/([a-z0-9]+)/", url, flags=re.IGNORECASE)
    if match:
        return f"t1_{match.group(1).lower()}"
    return ""


def parse_post_title_from_entry_title(title: str, username: str) -> str:
    pattern = rf"^{re.escape(username)}\s+on\s+(.+)$"
    match = re.match(pattern, title.strip(), flags=re.IGNORECASE)
    if match:
        return match.group(1).strip()
    generic = re.match(r"^.+\s+on\s+(.+)$", title.strip(), flags=re.IGNORECASE)
    if generic:
        return generic.group(1).strip()
    return ""


def parse_user_comments_rss(xml_text: str, username: str) -> list[dict[str, str]]:
    root = parse_atom_root(xml_text)
    comments: list[dict[str, str]] = []
    for entry in root.findall(f"{ATOM_NS}entry"):
        link = ""
        link_el = entry.find(f"{ATOM_NS}link")
        if link_el is not None:
            link = (link_el.attrib.get("href", "") or "").strip()

        item_id = (entry.findtext(f"{ATOM_NS}id") or "").strip()
        match = re.search(r"t1_([a-z0-9]+)", item_id, flags=re.IGNORECASE)
        comment_id = f"t1_{match.group(1).lower()}" if match else parse_comment_id_from_url(link)
        if not comment_id:
            continue

        entry_title = (entry.findtext(f"{ATOM_NS}title") or "").strip()
        created = (entry.findtext(f"{ATOM_NS}published") or entry.findtext(f"{ATOM_NS}updated") or "").strip()

        comments.append(
            {
                "id": comment_id,
                "url": link,
                "subreddit": parse_subreddit_from_url(link),
                "post_id": parse_post_id_from_url(link),
                "post_title": parse_post_title_from_entry_title(entry_title, username),
                "comment_created_at_utc": created,
            }
        )

    return comments


def iso_from_utc(ts: float | int | None) -> str:
    if ts is None:
        return ""
    return datetime.fromtimestamp(ts, tz=timezone.utc).isoformat()


def parse_comments_listing_json(payload: object) -> tuple[list[dict[str, str]], str]:
    if not isinstance(payload, dict):
        return [], ""
    data = payload.get("data", {})
    if not isinstance(data, dict):
        return [], ""
    after = data.get("after", "")
    after = after if isinstance(after, str) else ""
    children = data.get("children", [])
    if not isinstance(children, list):
        return [], after

    comments: list[dict[str, str]] = []
    for child in children:
        if not isinstance(child, dict) or child.get("kind") != "t1":
            continue
        item = child.get("data", {})
        if not isinstance(item, dict):
            continue

        comment_name = item.get("name", "")
        comment_id = comment_name.lower() if isinstance(comment_name, str) and comment_name.startswith("t1_") else ""
        if not comment_id:
            raw_comment_id = item.get("id", "")
            if isinstance(raw_comment_id, str) and raw_comment_id:
                comment_id = f"t1_{raw_comment_id.lower()}"
        if not comment_id:
            continue

        permalink = item.get("permalink", "")
        link = f"https://www.reddit.com{permalink}" if isinstance(permalink, str) and permalink else ""

        subreddit = (item.get("subreddit", "") or "").strip().lower()
        if not subreddit and link:
            subreddit = parse_subreddit_from_url(link)

        link_id = item.get("link_id", "")
        post_id = ""
        if isinstance(link_id, str) and link_id:
            post_id = link_id.lower().replace("t3_", "")
        if not post_id and link:
            post_id = parse_post_id_from_url(link)

        comments.append(
            {
                "id": comment_id,
                "url": link,
                "subreddit": subreddit,
                "post_id": post_id,
                "post_title": (item.get("link_title", "") or "").strip(),
                "comment_created_at_utc": iso_from_utc(item.get("created_utc")),
            }
        )

    return comments, after
