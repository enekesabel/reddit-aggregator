#!/usr/bin/env python3
"""Score Reddit thread authenticity using persisted raw artifacts and author risk files."""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

SCRIPT_PATH = Path(__file__).resolve()
FALLBACK_REPO_ROOT = SCRIPT_PATH.parents[4]
if str(FALLBACK_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(FALLBACK_REPO_ROOT))

from reddit_rss_cli.operations import fetch_threads
from reddit_rss_cli.rate_limit import format_rate_line, resolve_rate_state_path

DEFAULT_USER_AGENT = "reddit-thread-authenticity/0.1"
SKILL_ROOT = Path(__file__).resolve().parents[1]
TEMPLATE_DIR = SKILL_ROOT / "assets" / "templates"

DEFAULT_POLICY = {
    "low_threshold": "35",
    "high_threshold": "70",
    "decision_low": "allow",
    "decision_medium": "review",
    "decision_high": "avoid",
    "weight_op_high_risk": "35",
    "weight_op_medium_risk": "15",
    "weight_no_comments": "20",
    "weight_low_commenter_diversity": "10",
    "low_commenter_diversity_threshold": "2",
    "weight_high_deleted_comment_ratio": "12",
    "high_deleted_comment_ratio_threshold_pct": "35",
    "weight_high_risk_commenter_ratio": "30",
    "high_risk_commenter_ratio_threshold_pct": "40",
    "weight_medium_risk_commenter_ratio": "10",
    "medium_risk_commenter_ratio_threshold_pct": "60",
    "weight_high_unknown_commenter_ratio": "10",
    "high_unknown_commenter_ratio_threshold_pct": "70",
    "min_commenters_for_ratio": "3",
    "weight_shallow_discussion": "8",
    "shallow_depth_threshold": "1",
    "min_comments_for_shallow_signal": "3",
    "mitigation_high_commenter_diversity": "-10",
    "high_commenter_diversity_threshold": "6",
    "max_participants_in_report": "40",
}

THREAD_FRONTMATTER_KEYS = [
    "post_id",
    "thread_url",
    "thread_file",
    "subreddit",
    "title",
    "op_author",
    "authenticity_score",
    "authenticity_label",
    "decision",
    "confidence",
    "first_scored_at_utc",
    "last_scored_at_utc",
    "total_comments",
    "max_comment_depth",
    "commenter_count",
    "known_author_count",
    "unknown_author_count",
    "high_risk_author_count",
    "medium_risk_author_count",
    "deleted_comment_ratio_pct",
    "signals",
    "policy_source",
]

EVIDENCE_COLUMNS = [
    "observed_at_utc",
    "metric",
    "value",
    "source",
]

PARTICIPANT_COLUMNS = [
    "role",
    "username",
    "risk_label",
    "risk_score",
    "decision",
    "last_scored_at_utc",
    "source",
]


@dataclass
class AuthorRisk:
    username: str
    risk_label: str
    risk_score: int | None
    decision: str
    last_scored_at_utc: str
    source: str


@dataclass
class ThreadComment:
    path_label: str
    depth: int
    author: str
    score: int | None
    created_utc: str
    body: str


@dataclass
class ThreadData:
    post_id: str
    thread_url: str
    thread_file: Path
    subreddit: str
    title: str
    op_author: str
    comments: list[ThreadComment]


def now_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def resolve_repo_root() -> Path:
    return FALLBACK_REPO_ROOT


def default_policy_path() -> Path:
    return Path(__file__).resolve().parents[1] / "references" / "thread_auth_policy.md"


def thread_system_dir(repo_root: Path) -> Path:
    return repo_root / "data/system/threads"


def parse_int(value: str, default: int) -> int:
    try:
        return int(value.strip())
    except (AttributeError, ValueError):
        return default


def parse_float(value: str, default: float) -> float:
    try:
        return float(value.strip())
    except (AttributeError, ValueError):
        return default


def read_frontmatter(text: str) -> tuple[dict[str, str], str]:
    lines = text.splitlines()
    if len(lines) < 3 or lines[0].strip() != "---":
        return {}, text
    end_idx = None
    for idx in range(1, len(lines)):
        if lines[idx].strip() == "---":
            end_idx = idx
            break
    if end_idx is None:
        return {}, text

    meta: dict[str, str] = {}
    for line in lines[1:end_idx]:
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        meta[key.strip()] = value.strip()
    body = "\n".join(lines[end_idx + 1 :]).lstrip("\n")
    return meta, body


def render_frontmatter(meta: dict[str, str]) -> str:
    lines = ["---"]
    for key in THREAD_FRONTMATTER_KEYS:
        if key in meta:
            lines.append(f"{key}: {meta[key]}")
    lines.append("---")
    return "\n".join(lines) + "\n"


def load_template(filename: str) -> str:
    template_path = TEMPLATE_DIR / filename
    if not template_path.exists() or not template_path.is_file():
        raise RuntimeError(f"Missing template file: {template_path}")
    return template_path.read_text(encoding="utf-8")


def ensure_default_policy(path: Path) -> None:
    if path.exists():
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(load_template("thread_auth_policy.md"), encoding="utf-8")


def load_policy(path: Path) -> dict[str, str]:
    ensure_default_policy(path)
    text = path.read_text(encoding="utf-8")
    frontmatter, _ = read_frontmatter(text)
    policy = dict(DEFAULT_POLICY)
    policy.update(frontmatter)
    return policy


def sanitize_cell(value: str) -> str:
    return value.replace("|", "/").replace("\n", " ").strip()


def render_table(columns: list[str], rows: list[dict[str, str]]) -> str:
    header = "| " + " | ".join(columns) + " |"
    divider = "|" + "|".join("---" for _ in columns) + "|"
    lines = [header, divider]
    for row in rows:
        values = [sanitize_cell(row.get(col, "")) for col in columns]
        lines.append("| " + " | ".join(values) + " |")
    return "\n".join(lines) + "\n"


def parse_markdown_table(text: str, expected_columns: list[str]) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped.startswith("|"):
            continue
        if "---" in stripped:
            continue
        cells = [c.strip() for c in stripped.strip("|").split("|")]
        if cells == expected_columns:
            continue
        if len(cells) != len(expected_columns):
            continue
        rows.append({col: cells[idx] for idx, col in enumerate(expected_columns)})
    return rows


def extract_section(body: str, heading: str) -> str:
    lines = body.splitlines()
    start = None
    end = None
    for idx, line in enumerate(lines):
        if line.strip() == heading:
            start = idx + 1
            continue
        if start is not None and line.startswith("## "):
            end = idx
            break
    if start is None:
        return ""
    return "\n".join(lines[start:end]) if end is not None else "\n".join(lines[start:])


def extract_notes(body: str) -> str:
    return extract_section(body, "## Notes").strip("\n")


def extract_evidence_rows(body: str) -> list[dict[str, str]]:
    chunk = extract_section(body, "## Evidence")
    return parse_markdown_table(chunk, EVIDENCE_COLUMNS)


def normalize_username(username: str) -> str:
    clean = username.strip()
    if clean.lower().startswith("u/"):
        clean = clean[2:]
    return clean.strip()


def normalize_post_id(raw: str) -> str:
    value = raw.strip().lower()
    if value.startswith("t3_"):
        return value
    return f"t3_{value}"


def plain_post_id(post_id: str) -> str:
    value = post_id.strip().lower()
    return value[3:] if value.startswith("t3_") else value


def extract_post_id_from_url(url: str) -> str | None:
    match = re.search(r"/comments/([a-z0-9]+)/", url)
    if match:
        return normalize_post_id(match.group(1))
    return None


def extract_post_id_from_path(path: Path) -> str | None:
    match = re.search(r"__([a-z0-9]+)\.md$", path.name.lower())
    if match:
        return normalize_post_id(match.group(1))
    return None


def relative_to_repo(path: Path, repo_root: Path) -> str:
    try:
        return str(path.resolve().relative_to(repo_root))
    except ValueError:
        return str(path.resolve())


def find_thread_file_by_post_id(repo_root: Path, post_id: str) -> Path | None:
    short_id = plain_post_id(post_id)
    candidates = sorted((repo_root / "data/threads").glob(f"*/**/*__{short_id}.md"), key=lambda p: p.stat().st_mtime)
    if not candidates:
        return None
    return candidates[-1]


def fetch_thread_via_atomic(
    repo_root: Path,
    thread_url: str,
    refresh_thread: bool,
    user_agent: str,
    thread_comment_sort: str,
) -> Path:
    result = fetch_threads(
        repo_root=repo_root,
        urls=[thread_url],
        overwrite=refresh_thread,
        comment_sort=thread_comment_sort,
        user_agent=user_agent,
        rate_mode="wait",
        rate_min_remaining=5.0,
        rate_max_sleep_sec=20.0,
        rate_state_path=resolve_rate_state_path(repo_root, None),
    )
    for event in result.pause_events:
        print(event)
    for rate_event in result.rate_events:
        print(format_rate_line(rate_event.info, rate_event.url))

    if not result.thread_results:
        raise RuntimeError("Atomic thread fetch returned no thread results")

    snapshot = result.thread_results[0]
    if snapshot.skipped:
        print(f"Skipped existing: {snapshot.output_path}")
    else:
        print(f"Wrote: {snapshot.output_path}")
    return snapshot.output_path


def parse_int_or_none(value: str) -> int | None:
    try:
        return int(value.strip())
    except (ValueError, AttributeError):
        return None


def parse_thread_markdown(repo_root: Path, thread_path: Path) -> ThreadData:
    if not thread_path.exists():
        raise FileNotFoundError(f"Thread file not found: {thread_path}")

    text = thread_path.read_text(encoding="utf-8")
    lines = text.splitlines()

    title = ""
    metadata: dict[str, str] = {}
    comments: list[ThreadComment] = []

    in_comments = False
    current: ThreadComment | None = None
    body_lines: list[str] = []

    comment_heading = re.compile(
        r"^#{3,6}\s+([0-9]+(?:\.[0-9]+)*)\.\s+u/(\S+)\s+\(score:\s*([-0-9]+),\s*created:\s*([^)]+)\)$"
    )

    def flush_current() -> None:
        nonlocal current, body_lines
        if current is None:
            return
        current.body = "\n".join(body_lines).strip()
        comments.append(current)
        current = None
        body_lines = []

    for line in lines:
        if line.startswith("# ") and not title:
            title = line[2:].strip()
            continue

        if line.startswith("- ") and ": " in line and not in_comments:
            key, value = line[2:].split(": ", 1)
            metadata[key.strip()] = value.strip()
            continue

        if line.strip() == "## Comments":
            in_comments = True
            continue

        if in_comments and line.startswith("## ") and not line.startswith("###"):
            flush_current()
            in_comments = False
            continue

        if not in_comments:
            continue

        match = comment_heading.match(line.strip())
        if match:
            flush_current()
            label = match.group(1)
            author = normalize_username(match.group(2))
            current = ThreadComment(
                path_label=label,
                depth=len(label.split(".")),
                author=author,
                score=parse_int_or_none(match.group(3)),
                created_utc=match.group(4).strip(),
                body="",
            )
            continue

        if current is not None:
            body_lines.append(line)

    flush_current()

    thread_url = metadata.get("Thread URL", "")
    post_id = extract_post_id_from_url(thread_url) or extract_post_id_from_path(thread_path)
    if post_id is None:
        raise ValueError(f"Could not determine post id for thread file: {thread_path}")

    subreddit = metadata.get("Subreddit", "").removeprefix("r/").strip().lower()
    op_author = normalize_username(metadata.get("Author", ""))

    return ThreadData(
        post_id=post_id,
        thread_url=thread_url,
        thread_file=thread_path.resolve(),
        subreddit=subreddit,
        title=title,
        op_author=op_author,
        comments=comments,
    )


def read_author_file(path: Path, repo_root: Path) -> AuthorRisk | None:
    if not path.exists():
        return None
    text = path.read_text(encoding="utf-8")
    meta, _ = read_frontmatter(text)
    username = normalize_username(meta.get("username", path.stem))
    label = meta.get("risk_label", "unknown")
    score_raw = meta.get("risk_score", "")
    decision = meta.get("decision", "")
    last_scored = meta.get("last_scored_at_utc", "")
    score = parse_int_or_none(score_raw)
    return AuthorRisk(
        username=username,
        risk_label=label,
        risk_score=score,
        decision=decision,
        last_scored_at_utc=last_scored,
        source=relative_to_repo(path, repo_root),
    )


def load_author_risks(repo_root: Path, usernames: set[str]) -> dict[str, AuthorRisk]:
    out: dict[str, AuthorRisk] = {}
    base = repo_root / "data/system/authors"
    for username in usernames:
        lowered = normalize_username(username).lower()
        if not lowered:
            continue
        path = base / f"{lowered}.md"
        risk = read_author_file(path, repo_root)
        if risk is not None:
            out[lowered] = risk
    return out


def is_deleted_comment(comment: ThreadComment) -> bool:
    author_deleted = comment.author.lower() in {"[deleted]", "deleted", "[removed]"}
    body_deleted = comment.body.strip().lower() in {"[deleted]", "[removed]"}
    return author_deleted or body_deleted


def label_for_score(policy: dict[str, str], score: int) -> str:
    low_threshold = parse_int(policy.get("low_threshold"), 35)
    high_threshold = parse_int(policy.get("high_threshold"), 70)
    if score >= high_threshold:
        return "high"
    if score >= low_threshold:
        return "medium"
    return "low"


def decision_for_label(policy: dict[str, str], label: str) -> str:
    defaults = {"low": "allow", "medium": "review", "high": "avoid"}
    return policy.get(f"decision_{label}", defaults[label])


def add_signal(signals: list[str], score: int, name: str, weight: int) -> int:
    if weight == 0:
        return score
    signals.append(name)
    return score + weight


def confidence_for_coverage(commenter_count: int, known_count: int, op_known: bool) -> str:
    if commenter_count == 0:
        return "low"
    coverage = known_count / commenter_count if commenter_count else 0.0
    if coverage >= 0.8 and op_known:
        return "high"
    if coverage >= 0.4:
        return "medium"
    return "low"


def render_thread_file(
    meta: dict[str, str],
    signals: list[str],
    participant_rows: list[dict[str, str]],
    evidence_rows: list[dict[str, str]],
    notes: str,
) -> str:
    lines = [
        render_frontmatter(meta).rstrip(),
        "",
        f"# Thread Authenticity: {meta.get('post_id', '')}",
        "",
        "## Signals",
    ]
    if not signals:
        lines.append("- none")
    else:
        for signal in signals:
            lines.append(f"- {signal}")

    lines.extend(
        [
            "",
            "## Participant Health",
            "",
            render_table(PARTICIPANT_COLUMNS, participant_rows).rstrip(),
            "",
            "## Evidence",
            "",
            render_table(EVIDENCE_COLUMNS, evidence_rows).rstrip(),
            "",
            "## Notes",
            "",
            notes.rstrip() if notes.strip() else "_No manual notes yet._",
            "",
        ]
    )
    return "\n".join(lines)


def read_existing_thread(path: Path) -> tuple[dict[str, str], list[dict[str, str]], str]:
    if not path.exists():
        return {}, [], ""
    text = path.read_text(encoding="utf-8")
    meta, body = read_frontmatter(text)
    evidence = extract_evidence_rows(body)
    notes = extract_notes(body)
    return meta, evidence, notes


def write_thread_file(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def score_single_thread(
    repo_root: Path,
    policy: dict[str, str],
    policy_path: Path,
    thread_url: str | None,
    thread_file: Path | None,
    post_id: str | None,
    refresh_thread: bool,
    thread_user_agent: str,
    thread_comment_sort: str,
    author_mode: str,
    author_stale_hours: float,
    max_author_refresh: int,
    author_user_agent: str,
    author_submitted_limit: int,
    author_comments_limit: int,
    author_comments_max_total: int,
    note: str,
) -> int:
    resolved_post_id = normalize_post_id(post_id) if post_id else None

    if thread_file is None:
        if resolved_post_id:
            thread_file = find_thread_file_by_post_id(repo_root, resolved_post_id)
            if thread_file is None and thread_url is None:
                print(
                    f"Missing raw thread file for {resolved_post_id}. Provide --url or ingest via atomic fetcher first.",
                    file=sys.stderr,
                )
                return 2

        if thread_url:
            id_from_url = extract_post_id_from_url(thread_url)
            if id_from_url and resolved_post_id is None:
                resolved_post_id = id_from_url
            if thread_file is None and resolved_post_id:
                thread_file = find_thread_file_by_post_id(repo_root, resolved_post_id)

            if thread_file is None or refresh_thread:
                try:
                    thread_file = fetch_thread_via_atomic(
                        repo_root=repo_root,
                        thread_url=thread_url,
                        refresh_thread=refresh_thread,
                        user_agent=thread_user_agent,
                        thread_comment_sort=thread_comment_sort,
                    )
                except RuntimeError as err:
                    if thread_file is None:
                        print(str(err), file=sys.stderr)
                        return 2
                    print(f"WARNING using existing thread file due to fetch failure: {err}", file=sys.stderr)

    if thread_file is None:
        print("Could not resolve thread file. Provide --thread-file, --post-id, or --url.", file=sys.stderr)
        return 2

    thread_path = thread_file.resolve()
    thread = parse_thread_markdown(repo_root, thread_path)

    participants_raw = {normalize_username(thread.op_author)}
    for comment in thread.comments:
        participants_raw.add(normalize_username(comment.author))

    participants = {
        u.lower()
        for u in participants_raw
        if u
        and u.lower() not in {"[deleted]", "deleted", "[removed]", "automoderator"}
    }

    if author_mode != "reuse":
        print(
            "author-mode refresh is disabled in this script. "
            "Run reddit-author-risk scoring first, then rerun with --author-mode reuse.",
            file=sys.stderr,
        )
        return 2
    known = load_author_risks(repo_root, participants)

    comments_total = len(thread.comments)
    deleted_count = sum(1 for c in thread.comments if is_deleted_comment(c))
    deleted_ratio = (deleted_count / comments_total * 100.0) if comments_total else 0.0
    max_depth = max((c.depth for c in thread.comments), default=0)

    commenter_usernames = {
        normalize_username(c.author).lower()
        for c in thread.comments
        if normalize_username(c.author)
        and normalize_username(c.author).lower() not in {"[deleted]", "deleted", "[removed]", "automoderator"}
    }
    commenter_count = len(commenter_usernames)

    high_commenters = 0
    medium_commenters = 0
    known_commenters = 0
    unknown_commenters = 0

    for username in commenter_usernames:
        risk = known.get(username)
        if risk is None:
            unknown_commenters += 1
            continue
        known_commenters += 1
        if risk.risk_label == "high":
            high_commenters += 1
        elif risk.risk_label == "medium":
            medium_commenters += 1

    high_ratio = (high_commenters / commenter_count * 100.0) if commenter_count else 0.0
    medium_ratio = (medium_commenters / commenter_count * 100.0) if commenter_count else 0.0
    unknown_ratio = (unknown_commenters / commenter_count * 100.0) if commenter_count else 0.0

    op_key = normalize_username(thread.op_author).lower()
    op_risk = known.get(op_key)

    score = 0
    signals: list[str] = []

    if op_risk is not None and op_risk.risk_label == "high":
        score = add_signal(signals, score, "op_high_risk", parse_int(policy.get("weight_op_high_risk"), 35))
    elif op_risk is not None and op_risk.risk_label == "medium":
        score = add_signal(signals, score, "op_medium_risk", parse_int(policy.get("weight_op_medium_risk"), 15))

    if comments_total == 0:
        score = add_signal(signals, score, "no_comments", parse_int(policy.get("weight_no_comments"), 20))

    if commenter_count < parse_int(policy.get("low_commenter_diversity_threshold"), 2):
        score = add_signal(
            signals,
            score,
            "low_commenter_diversity",
            parse_int(policy.get("weight_low_commenter_diversity"), 10),
        )

    if deleted_ratio >= parse_float(policy.get("high_deleted_comment_ratio_threshold_pct"), 35.0):
        score = add_signal(
            signals,
            score,
            "high_deleted_comment_ratio",
            parse_int(policy.get("weight_high_deleted_comment_ratio"), 12),
        )

    min_ratio_commenters = parse_int(policy.get("min_commenters_for_ratio"), 3)
    if commenter_count >= min_ratio_commenters and high_ratio >= parse_float(
        policy.get("high_risk_commenter_ratio_threshold_pct"), 40.0
    ):
        score = add_signal(
            signals,
            score,
            "high_risk_commenter_ratio",
            parse_int(policy.get("weight_high_risk_commenter_ratio"), 30),
        )

    if commenter_count >= min_ratio_commenters and medium_ratio >= parse_float(
        policy.get("medium_risk_commenter_ratio_threshold_pct"), 60.0
    ):
        score = add_signal(
            signals,
            score,
            "medium_risk_commenter_ratio",
            parse_int(policy.get("weight_medium_risk_commenter_ratio"), 10),
        )

    if commenter_count >= min_ratio_commenters and unknown_ratio >= parse_float(
        policy.get("high_unknown_commenter_ratio_threshold_pct"), 70.0
    ):
        score = add_signal(
            signals,
            score,
            "high_unknown_commenter_ratio",
            parse_int(policy.get("weight_high_unknown_commenter_ratio"), 10),
        )

    if comments_total >= parse_int(policy.get("min_comments_for_shallow_signal"), 3) and max_depth <= parse_int(
        policy.get("shallow_depth_threshold"), 1
    ):
        score = add_signal(
            signals,
            score,
            "shallow_discussion",
            parse_int(policy.get("weight_shallow_discussion"), 8),
        )

    if commenter_count >= parse_int(policy.get("high_commenter_diversity_threshold"), 6):
        score = add_signal(
            signals,
            score,
            "high_commenter_diversity_mitigation",
            parse_int(policy.get("mitigation_high_commenter_diversity"), -10),
        )

    score = max(0, min(100, score))
    label = label_for_score(policy, score)
    decision = decision_for_label(policy, label)
    confidence = confidence_for_coverage(
        commenter_count=commenter_count,
        known_count=known_commenters,
        op_known=op_risk is not None,
    )

    participant_rows: list[dict[str, str]] = []

    def row_from_author(role: str, username: str) -> dict[str, str]:
        risk = known.get(username.lower())
        if risk is None:
            return {
                "role": role,
                "username": username,
                "risk_label": "unknown",
                "risk_score": "",
                "decision": "",
                "last_scored_at_utc": "",
                "source": "",
            }
        return {
            "role": role,
            "username": risk.username,
            "risk_label": risk.risk_label,
            "risk_score": "" if risk.risk_score is None else str(risk.risk_score),
            "decision": risk.decision,
            "last_scored_at_utc": risk.last_scored_at_utc,
            "source": risk.source,
        }

    if thread.op_author:
        participant_rows.append(row_from_author("op", thread.op_author))

    max_rows = parse_int(policy.get("max_participants_in_report"), 40)
    commenter_rows = [row_from_author("commenter", username) for username in sorted(commenter_usernames)]
    commenter_rows = sorted(commenter_rows, key=lambda r: (r["risk_label"] != "high", r["risk_label"] != "medium", r["username"]))

    if max_rows > 0 and len(commenter_rows) > max_rows:
        displayed = commenter_rows[:max_rows]
        displayed.append(
            {
                "role": "commenter",
                "username": f"... +{len(commenter_rows) - max_rows} more",
                "risk_label": "",
                "risk_score": "",
                "decision": "",
                "last_scored_at_utc": "",
                "source": "",
            }
        )
        commenter_rows = displayed

    participant_rows.extend(commenter_rows)

    out_dir = thread_system_dir(repo_root)
    out_path = out_dir / f"{thread.post_id}.md"

    existing_meta, evidence_rows, notes = read_existing_thread(out_path)
    now = now_utc()
    first_scored = existing_meta.get("first_scored_at_utc", now)

    if note.strip():
        line = f"- {now}: {note.strip()}"
        if notes.strip():
            notes = notes.rstrip() + "\n" + line
        else:
            notes = line

    evidence_rows.extend(
        [
            {
                "observed_at_utc": now,
                "metric": "authenticity_score",
                "value": str(score),
                "source": "derived",
            },
            {
                "observed_at_utc": now,
                "metric": "label",
                "value": label,
                "source": "derived",
            },
            {
                "observed_at_utc": now,
                "metric": "decision",
                "value": decision,
                "source": "derived",
            },
            {
                "observed_at_utc": now,
                "metric": "commenter_count",
                "value": str(commenter_count),
                "source": relative_to_repo(thread.thread_file, repo_root),
            },
            {
                "observed_at_utc": now,
                "metric": "known_author_count",
                "value": str(known_commenters),
                "source": "data/system/authors/*.md",
            },
            {
                "observed_at_utc": now,
                "metric": "high_risk_commenter_ratio_pct",
                "value": f"{high_ratio:.1f}",
                "source": "data/system/authors/*.md",
            },
            {
                "observed_at_utc": now,
                "metric": "unknown_commenter_ratio_pct",
                "value": f"{unknown_ratio:.1f}",
                "source": "data/system/authors/*.md",
            },
            {
                "observed_at_utc": now,
                "metric": "deleted_comment_ratio_pct",
                "value": f"{deleted_ratio:.1f}",
                "source": relative_to_repo(thread.thread_file, repo_root),
            },
            {
                "observed_at_utc": now,
                "metric": "max_comment_depth",
                "value": str(max_depth),
                "source": relative_to_repo(thread.thread_file, repo_root),
            },
        ]
    )

    meta = {
        "post_id": thread.post_id,
        "thread_url": thread.thread_url,
        "thread_file": relative_to_repo(thread.thread_file, repo_root),
        "subreddit": thread.subreddit,
        "title": thread.title,
        "op_author": thread.op_author,
        "authenticity_score": str(score),
        "authenticity_label": label,
        "decision": decision,
        "confidence": confidence,
        "first_scored_at_utc": first_scored,
        "last_scored_at_utc": now,
        "total_comments": str(comments_total),
        "max_comment_depth": str(max_depth),
        "commenter_count": str(commenter_count),
        "known_author_count": str(known_commenters),
        "unknown_author_count": str(unknown_commenters),
        "high_risk_author_count": str(high_commenters),
        "medium_risk_author_count": str(medium_commenters),
        "deleted_comment_ratio_pct": f"{deleted_ratio:.1f}",
        "signals": ",".join(signals),
        "policy_source": relative_to_repo(policy_path.resolve(), repo_root),
    }

    content = render_thread_file(
        meta=meta,
        signals=signals,
        participant_rows=participant_rows,
        evidence_rows=evidence_rows,
        notes=notes,
    )
    write_thread_file(out_path, content)

    print(
        f"THREAD_SCORED post_id={thread.post_id} score={score} label={label} decision={decision} "
        f"confidence={confidence} commenters={commenter_count} known={known_commenters} file={out_path}"
    )
    return 0


def cmd_score_thread(args: argparse.Namespace) -> int:
    repo_root = args.repo_root.resolve()
    policy_path = args.policy_file.resolve()
    policy = load_policy(policy_path)

    return score_single_thread(
        repo_root=repo_root,
        policy=policy,
        policy_path=policy_path,
        thread_url=args.url,
        thread_file=args.thread_file.resolve() if args.thread_file else None,
        post_id=args.post_id,
        refresh_thread=args.refresh_thread,
        thread_user_agent=args.thread_user_agent,
        thread_comment_sort=args.thread_comment_sort,
        author_mode=args.author_mode,
        author_stale_hours=args.author_stale_hours,
        max_author_refresh=args.max_author_refresh,
        author_user_agent=args.author_user_agent,
        author_submitted_limit=args.author_submitted_limit,
        author_comments_limit=args.author_comments_limit,
        author_comments_max_total=args.author_comments_max_total,
        note=args.note,
    )


def cmd_score_batch(args: argparse.Namespace) -> int:
    repo_root = args.repo_root.resolve()
    policy_path = args.policy_file.resolve()
    policy = load_policy(policy_path)

    items: list[dict[str, object]] = []
    for value in args.thread_file:
        items.append({"thread_file": value.resolve(), "post_id": None, "url": None})
    for value in args.post_id:
        items.append({"thread_file": None, "post_id": value, "url": None})
    for value in args.url:
        items.append({"thread_file": None, "post_id": None, "url": value})

    if not items:
        print("score-batch requires at least one --thread-file, --post-id, or --url", file=sys.stderr)
        return 2

    failures = 0
    for item in items:
        rc = score_single_thread(
            repo_root=repo_root,
            policy=policy,
            policy_path=policy_path,
            thread_url=item["url"],
            thread_file=item["thread_file"],
            post_id=item["post_id"],
            refresh_thread=args.refresh_thread,
            thread_user_agent=args.thread_user_agent,
            thread_comment_sort=args.thread_comment_sort,
            author_mode=args.author_mode,
            author_stale_hours=args.author_stale_hours,
            max_author_refresh=args.max_author_refresh,
            author_user_agent=args.author_user_agent,
            author_submitted_limit=args.author_submitted_limit,
            author_comments_limit=args.author_comments_limit,
            author_comments_max_total=args.author_comments_max_total,
            note=args.note,
        )
        if rc != 0:
            failures += 1

    print(f"THREAD_BATCH_DONE total={len(items)} failures={failures}")
    return 1 if failures else 0


def cmd_list_threads(args: argparse.Namespace) -> int:
    base = thread_system_dir(args.repo_root.resolve())
    if not base.exists():
        print("No thread authenticity files yet.")
        return 0
    files = sorted(base.glob("t3_*.md"))
    print(f"THREADS {len(files)}")
    for path in files:
        meta, _ = read_frontmatter(path.read_text(encoding="utf-8"))
        print(
            f"{meta.get('post_id', path.stem)}\t"
            f"score={meta.get('authenticity_score', '')}\t"
            f"label={meta.get('authenticity_label', '')}\t"
            f"decision={meta.get('decision', '')}\t"
            f"last={meta.get('last_scored_at_utc', '')}"
        )
    return 0


def cmd_show_thread(args: argparse.Namespace) -> int:
    post_id = normalize_post_id(args.post_id)
    path = thread_system_dir(args.repo_root.resolve()) / f"{post_id}.md"
    if not path.exists():
        print(f"Thread authenticity file not found: {path}", file=sys.stderr)
        return 1
    print(path.read_text(encoding="utf-8"))
    return 0


def add_score_flags(p: argparse.ArgumentParser) -> None:
    p.add_argument("--thread-file", type=Path, default=None, help="Path to raw thread markdown snapshot")
    p.add_argument("--post-id", default=None, help="Post id (e.g., 1ree8z2 or t3_1ree8z2)")
    p.add_argument("--url", default=None, help="Reddit thread URL")
    p.add_argument(
        "--refresh-thread",
        action=argparse.BooleanOptionalAction,
        default=False,
        help="When --url is supplied, refresh raw thread via atomic fetcher",
    )
    p.add_argument(
        "--thread-user-agent",
        default=DEFAULT_USER_AGENT,
        help="User-Agent for atomic thread fetcher",
    )
    p.add_argument(
        "--thread-comment-sort",
        choices=["best", "new", "top", "controversial", "old", "qa"],
        default="best",
        help="Comment ordering when hydrating a thread via atomic fetcher",
    )
    p.add_argument(
        "--author-mode",
        choices=["reuse", "refresh-missing", "refresh-stale", "refresh-all"],
        default="reuse",
        help="Author risk mode (use 'reuse'; refresh modes are disabled here)",
    )
    p.add_argument("--author-stale-hours", type=float, default=168.0, help="Stale age for refresh-stale mode")
    p.add_argument(
        "--max-author-refresh",
        type=int,
        default=0,
        help="Max authors refreshed per thread run (0 means no cap)",
    )
    p.add_argument(
        "--author-user-agent",
        default=DEFAULT_USER_AGENT,
        help="User-Agent passed to reddit-author-risk skill",
    )
    p.add_argument("--author-submitted-limit", type=int, default=10, help="Submitted limit per author refresh")
    p.add_argument("--author-comments-limit", type=int, default=10, help="Comments page limit per author refresh")
    p.add_argument("--author-comments-max-total", type=int, default=20, help="Comments max total per author refresh")
    p.add_argument("--note", default="", help="Optional manual note appended to Notes")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Score Reddit thread authenticity and persist per-thread system files.")
    parser.add_argument("--repo-root", type=Path, default=resolve_repo_root(), help="Repository root")
    parser.add_argument(
        "--policy-file",
        type=Path,
        default=default_policy_path(),
        help="Policy markdown path (frontmatter weights/thresholds)",
    )

    sub = parser.add_subparsers(dest="command", required=True)

    p_score = sub.add_parser("score-thread", help="Score one thread and write data/system/threads/<post_id>.md")
    add_score_flags(p_score)
    p_score.set_defaults(func=cmd_score_thread)

    p_batch = sub.add_parser("score-batch", help="Score multiple threads")
    p_batch.add_argument("--thread-file", type=Path, action="append", default=[], help="Thread markdown file (repeatable)")
    p_batch.add_argument("--post-id", action="append", default=[], help="Post id (repeatable)")
    p_batch.add_argument("--url", action="append", default=[], help="Thread URL (repeatable)")
    p_batch.add_argument(
        "--refresh-thread",
        action=argparse.BooleanOptionalAction,
        default=False,
        help="When --url is supplied, refresh raw thread via atomic fetcher",
    )
    p_batch.add_argument(
        "--thread-user-agent",
        default=DEFAULT_USER_AGENT,
        help="User-Agent for atomic thread fetcher",
    )
    p_batch.add_argument(
        "--thread-comment-sort",
        choices=["best", "new", "top", "controversial", "old", "qa"],
        default="best",
        help="Comment ordering when hydrating a thread via atomic fetcher",
    )
    p_batch.add_argument(
        "--author-mode",
        choices=["reuse", "refresh-missing", "refresh-stale", "refresh-all"],
        default="reuse",
        help="Author risk mode (use 'reuse'; refresh modes are disabled here)",
    )
    p_batch.add_argument("--author-stale-hours", type=float, default=168.0, help="Stale age for refresh-stale mode")
    p_batch.add_argument(
        "--max-author-refresh",
        type=int,
        default=0,
        help="Max authors refreshed per thread run (0 means no cap)",
    )
    p_batch.add_argument(
        "--author-user-agent",
        default=DEFAULT_USER_AGENT,
        help="User-Agent passed to reddit-author-risk skill",
    )
    p_batch.add_argument("--author-submitted-limit", type=int, default=10, help="Submitted limit per author refresh")
    p_batch.add_argument("--author-comments-limit", type=int, default=10, help="Comments page limit per author refresh")
    p_batch.add_argument("--author-comments-max-total", type=int, default=20, help="Comments max total per author refresh")
    p_batch.add_argument("--note", default="", help="Optional manual note appended to Notes")
    p_batch.set_defaults(func=cmd_score_batch)

    p_list = sub.add_parser("list-threads", help="List stored thread authenticity files")
    p_list.set_defaults(func=cmd_list_threads)

    p_show = sub.add_parser("show-thread", help="Print a thread authenticity file")
    p_show.add_argument("--post-id", required=True, help="Post id (e.g., t3_1ree8z2)")
    p_show.set_defaults(func=cmd_show_thread)

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
