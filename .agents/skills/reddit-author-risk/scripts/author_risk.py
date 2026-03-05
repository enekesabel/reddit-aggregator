#!/usr/bin/env python3
"""Assess Reddit author bot-likelihood and persist per-author risk files."""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

SCRIPT_PATH = Path(__file__).resolve()
FALLBACK_REPO_ROOT = SCRIPT_PATH.parents[4]
if str(FALLBACK_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(FALLBACK_REPO_ROOT))

from reddit_rss_cli.operations import fetch_user_comments, fetch_user_submitted
from reddit_rss_cli.rate_limit import format_rate_line, resolve_rate_state_path


DEFAULT_USER_AGENT = "reddit-author-risk/0.1"
SKILL_ROOT = Path(__file__).resolve().parents[1]
TEMPLATE_DIR = SKILL_ROOT / "assets" / "templates"

DEFAULT_POLICY = {
    "high_if_hidden_activity_mismatch": "true",
    "weight_hidden_activity_mismatch": "70",
    "weight_no_public_activity": "80",
    "weight_one_sided_public_activity": "35",
    "weight_low_public_activity": "15",
    "low_public_activity_threshold": "3",
    "mitigation_both_public_activity": "-20",
    "weight_profile_hidden_manual": "35",
    "low_threshold": "30",
    "high_threshold": "70",
    "decision_low": "allow",
    "decision_medium": "review",
    "decision_high": "block",
}

AUTHOR_FRONTMATTER_KEYS = [
    "username",
    "risk_score",
    "risk_label",
    "confidence",
    "decision",
    "first_seen_at_utc",
    "last_scored_at_utc",
    "submitted_count",
    "comments_count",
    "observed_post_count",
    "signals",
    "submitted_snapshot",
    "comments_snapshot",
]

EVIDENCE_COLUMNS = [
    "observed_at_utc",
    "signal",
    "value",
    "source",
]


@dataclass
class SnapshotResult:
    count: int | None
    path: Path | None
    error: str | None


def now_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def resolve_repo_root() -> Path:
    return FALLBACK_REPO_ROOT


def default_policy_path() -> Path:
    # .../.codex/skills/reddit-author-risk/scripts/author_risk.py
    return Path(__file__).resolve().parents[1] / "references" / "author_risk_policy.md"


def authors_dir(repo_root: Path) -> Path:
    return repo_root / "data/system/authors"


def normalize_username(username: str) -> str:
    return username.strip().removeprefix("u/").strip()


def parse_bool(value: str, default: bool = False) -> bool:
    lowered = value.strip().lower()
    if lowered in {"1", "true", "yes", "on"}:
        return True
    if lowered in {"0", "false", "no", "off"}:
        return False
    return default


def parse_int(value: str, default: int) -> int:
    try:
        return int(value.strip())
    except (TypeError, ValueError, AttributeError):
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
    for key in AUTHOR_FRONTMATTER_KEYS:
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
    path.write_text(load_template("author_risk_policy.md"), encoding="utf-8")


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


def extract_notes(body: str) -> str:
    lines = body.splitlines()
    start = None
    for idx, line in enumerate(lines):
        if line.strip() == "## Notes":
            start = idx + 1
            break
    if start is None:
        return ""
    notes = "\n".join(lines[start:]).strip("\n")
    return notes


def extract_evidence_rows(body: str) -> list[dict[str, str]]:
    lines = body.splitlines()
    start = None
    end = None
    for idx, line in enumerate(lines):
        stripped = line.strip()
        if stripped == "## Evidence":
            start = idx + 1
            continue
        if start is not None and stripped.startswith("## "):
            end = idx
            break
    if start is None:
        return []
    chunk = "\n".join(lines[start:end]) if end is not None else "\n".join(lines[start:])
    return parse_markdown_table(chunk, EVIDENCE_COLUMNS)


def find_latest_snapshot(directory: Path, pattern: str) -> Path | None:
    if not directory.exists():
        return None
    files = sorted(directory.glob(pattern), key=lambda p: p.stat().st_mtime)
    if not files:
        return None
    return files[-1]


def parse_entries_count(path: Path) -> int | None:
    text = path.read_text(encoding="utf-8")
    for line in text.splitlines():
        if line.startswith("- Entries: "):
            try:
                return int(line.split(": ", 1)[1].strip())
            except ValueError:
                return None
    return None


def emit_operation_progress(result) -> None:
    for event in result.pause_events:
        print(event)
    for event in result.page_events:
        print(event)
    for rate_event in result.rate_events:
        print(format_rate_line(rate_event.info, rate_event.url))


def fetch_or_load_submitted(
    repo_root: Path,
    username: str,
    refresh: bool,
    limit: int,
    user_agent: str,
) -> SnapshotResult:
    if refresh:
        try:
            result, adjusted_limit = fetch_user_submitted(
                repo_root=repo_root,
                username=username,
                limit=limit,
                user_agent=user_agent,
                rate_mode="wait",
                rate_min_remaining=5.0,
                rate_max_sleep_sec=20.0,
                rate_state_path=resolve_rate_state_path(repo_root, None),
            )
        except Exception as err:
            return SnapshotResult(count=None, path=None, error=str(err))

        emit_operation_progress(result)
        if adjusted_limit is not None:
            print(f"WARNING submitted_limit_clamped username={username} limit={adjusted_limit}")
        if result.output_path is None:
            return SnapshotResult(count=None, path=None, error="Core fetch returned no output path")
        if result.entries_written is not None:
            print(f"Wrote {result.entries_written} entries to {result.output_path}")
        return SnapshotResult(count=result.entries_written, path=result.output_path, error=None)

    hist = repo_root / "data/users" / username.lower() / "submitted" / "history"
    latest = find_latest_snapshot(hist, "submitted__*.md")
    if latest is None:
        return SnapshotResult(count=None, path=None, error="No submitted snapshot found")
    return SnapshotResult(count=parse_entries_count(latest), path=latest, error=None)


def fetch_or_load_comments(
    repo_root: Path,
    username: str,
    refresh: bool,
    limit: int,
    max_total: int,
    user_agent: str,
) -> SnapshotResult:
    if refresh:
        try:
            result, adjusted = fetch_user_comments(
                repo_root=repo_root,
                username=username,
                source="json",
                limit=limit,
                max_total=max_total,
                user_agent=user_agent,
                rate_mode="wait",
                rate_min_remaining=5.0,
                rate_max_sleep_sec=20.0,
                rate_state_path=resolve_rate_state_path(repo_root, None),
            )
        except Exception as err:
            return SnapshotResult(count=None, path=None, error=str(err))

        emit_operation_progress(result)
        if adjusted.get("limit") is not None:
            print(f"WARNING comments_limit_clamped username={username} limit={adjusted['limit']}")
        if adjusted.get("max_total") is not None:
            print(f"WARNING comments_max_total_clamped username={username} max_total={adjusted['max_total']}")
        if result.output_path is None:
            return SnapshotResult(count=None, path=None, error="Core fetch returned no output path")
        if result.entries_written is not None:
            print(f"Wrote {result.entries_written} entries to {result.output_path}")
        return SnapshotResult(count=result.entries_written, path=result.output_path, error=None)

    hist = repo_root / "data/users" / username.lower() / "comments" / "history"
    latest = find_latest_snapshot(hist, "json__*.md")
    if latest is None:
        latest = find_latest_snapshot(hist, "rss__*.md")
    if latest is None:
        return SnapshotResult(count=None, path=None, error="No comments snapshot found")
    return SnapshotResult(count=parse_entries_count(latest), path=latest, error=None)


def observed_posts_for_author(repo_root: Path, username: str) -> tuple[int, list[str]]:
    username_cmp = username.lower().removeprefix("u/")
    post_ids: set[str] = set()
    history_files = sorted((repo_root / "data/subreddits").glob("*/history/*.md"))

    for path in history_files:
        current_id = ""
        current_author = ""
        in_entry = False
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.startswith("### "):
                if in_entry and current_id and current_author == username_cmp:
                    post_ids.add(current_id.lower())
                in_entry = True
                current_id = ""
                current_author = ""
                continue
            if not in_entry:
                continue
            if line.startswith("- ID: "):
                current_id = line.split(": ", 1)[1].strip()
            elif line.startswith("- Author: "):
                current_author = line.split(": ", 1)[1].strip().lower().removeprefix("/u/")

        if in_entry and current_id and current_author == username_cmp:
            post_ids.add(current_id.lower())

    sample = sorted(post_ids)[:5]
    return len(post_ids), sample


def score_author(
    policy: dict[str, str],
    submitted_count: int | None,
    comments_count: int | None,
    observed_post_count: int,
    profile_hidden: bool,
) -> tuple[int, list[str]]:
    signals: list[str] = []
    score = 0
    submitted = submitted_count if submitted_count is not None else 0
    comments = comments_count if comments_count is not None else 0
    total_public = submitted + comments

    hidden_mismatch = observed_post_count > 0 and submitted == 0
    if hidden_mismatch:
        signals.append("hidden_activity_mismatch")
        score += parse_int(policy.get("weight_hidden_activity_mismatch"), 70)
        if parse_bool(policy.get("high_if_hidden_activity_mismatch", "true"), True):
            score = max(score, parse_int(policy.get("high_threshold"), 70))

    if submitted == 0 and comments == 0:
        signals.append("no_public_activity")
        score += parse_int(policy.get("weight_no_public_activity"), 80)
    elif submitted == 0 or comments == 0:
        signals.append("one_sided_public_activity")
        score += parse_int(policy.get("weight_one_sided_public_activity"), 35)
    else:
        score += parse_int(policy.get("mitigation_both_public_activity"), -20)

    if total_public < parse_int(policy.get("low_public_activity_threshold"), 3):
        signals.append("low_public_activity")
        score += parse_int(policy.get("weight_low_public_activity"), 15)

    if profile_hidden:
        signals.append("profile_hidden_manual")
        score += parse_int(policy.get("weight_profile_hidden_manual"), 35)

    score = max(0, min(100, score))
    return score, signals


def label_for_score(policy: dict[str, str], score: int) -> str:
    low_threshold = parse_int(policy.get("low_threshold"), 30)
    high_threshold = parse_int(policy.get("high_threshold"), 70)
    if score >= high_threshold:
        return "high"
    if score >= low_threshold:
        return "medium"
    return "low"


def decision_for_label(policy: dict[str, str], label: str) -> str:
    return policy.get(f"decision_{label}", {"low": "allow", "medium": "review", "high": "block"}[label])


def confidence_from_snapshots(submitted: SnapshotResult, comments: SnapshotResult) -> str:
    both_ok = submitted.count is not None and comments.count is not None
    one_ok = submitted.count is not None or comments.count is not None
    if both_ok:
        return "high"
    if one_ok:
        return "medium"
    return "low"


def render_author_file(
    username: str,
    meta: dict[str, str],
    signals: list[str],
    evidence_rows: list[dict[str, str]],
    notes: str,
) -> str:
    lines = [
        render_frontmatter(meta).rstrip(),
        "",
        f"# Author Risk: u/{username}",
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


def read_existing_author(path: Path) -> tuple[dict[str, str], list[dict[str, str]], str]:
    if not path.exists():
        return {}, [], ""
    text = path.read_text(encoding="utf-8")
    meta, body = read_frontmatter(text)
    evidence = extract_evidence_rows(body)
    notes = extract_notes(body)
    return meta, evidence, notes


def write_author_file(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def append_evidence_row(rows: list[dict[str, str]], row: dict[str, str]) -> None:
    rows.append(row)


def relative_to_repo(path: Path | None, repo_root: Path) -> str:
    if path is None:
        return ""
    try:
        return str(path.resolve().relative_to(repo_root))
    except ValueError:
        return str(path.resolve())


def score_single_author(
    repo_root: Path,
    policy: dict[str, str],
    username_raw: str,
    refresh: bool,
    submitted_limit: int,
    comments_limit: int,
    comments_max_total: int,
    profile_hidden: bool,
    user_agent: str,
    note: str | None,
) -> int:
    username = normalize_username(username_raw)
    username_lc = username.lower()
    if not username:
        print("Username is required.", file=sys.stderr)
        return 2

    submitted = fetch_or_load_submitted(
        repo_root=repo_root,
        username=username,
        refresh=refresh,
        limit=submitted_limit,
        user_agent=user_agent,
    )
    comments = fetch_or_load_comments(
        repo_root=repo_root,
        username=username,
        refresh=refresh,
        limit=comments_limit,
        max_total=comments_max_total,
        user_agent=user_agent,
    )
    observed_count, observed_sample = observed_posts_for_author(repo_root, username)

    score, signals = score_author(
        policy=policy,
        submitted_count=submitted.count,
        comments_count=comments.count,
        observed_post_count=observed_count,
        profile_hidden=profile_hidden,
    )
    label = label_for_score(policy, score)
    decision = decision_for_label(policy, label)
    confidence = confidence_from_snapshots(submitted, comments)

    author_file = authors_dir(repo_root) / f"{username_lc}.md"
    existing_meta, evidence_rows, notes = read_existing_author(author_file)

    now = now_utc()
    first_seen = existing_meta.get("first_seen_at_utc", now)
    if note:
        addition = f"- {now}: {note.strip()}"
        if notes.strip() and addition not in notes:
            notes = notes.rstrip() + "\n" + addition
        elif not notes.strip():
            notes = addition

    submitted_path_rel = relative_to_repo(submitted.path, repo_root)
    comments_path_rel = relative_to_repo(comments.path, repo_root)

    append_evidence_row(
        evidence_rows,
        {
            "observed_at_utc": now,
            "signal": "submitted_count",
            "value": str(submitted.count if submitted.count is not None else ""),
            "source": submitted_path_rel or submitted.error or "n/a",
        },
    )
    append_evidence_row(
        evidence_rows,
        {
            "observed_at_utc": now,
            "signal": "comments_count",
            "value": str(comments.count if comments.count is not None else ""),
            "source": comments_path_rel or comments.error or "n/a",
        },
    )
    append_evidence_row(
        evidence_rows,
        {
            "observed_at_utc": now,
            "signal": "observed_post_count",
            "value": str(observed_count),
            "source": "data/subreddits/*/history/*.md",
        },
    )
    if observed_sample:
        append_evidence_row(
            evidence_rows,
            {
                "observed_at_utc": now,
                "signal": "observed_post_sample",
                "value": ",".join(observed_sample),
                "source": "data/subreddits/*/history/*.md",
            },
        )
    for signal in signals:
        append_evidence_row(
            evidence_rows,
            {
                "observed_at_utc": now,
                "signal": signal,
                "value": "true",
                "source": "derived",
            },
        )

    meta = {
        "username": username,
        "risk_score": str(score),
        "risk_label": label,
        "confidence": confidence,
        "decision": decision,
        "first_seen_at_utc": first_seen,
        "last_scored_at_utc": now,
        "submitted_count": str(submitted.count if submitted.count is not None else ""),
        "comments_count": str(comments.count if comments.count is not None else ""),
        "observed_post_count": str(observed_count),
        "signals": ",".join(signals),
        "submitted_snapshot": submitted_path_rel,
        "comments_snapshot": comments_path_rel,
    }

    content = render_author_file(username=username, meta=meta, signals=signals, evidence_rows=evidence_rows, notes=notes)
    write_author_file(author_file, content)

    print(
        f"SCORED username={username} score={score} label={label} confidence={confidence} "
        f"decision={decision} signals={','.join(signals)} file={author_file}"
    )
    if submitted.error:
        print(f"WARNING submitted_feed_error username={username} detail={submitted.error}")
    if comments.error:
        print(f"WARNING comments_feed_error username={username} detail={comments.error}")
    return 0


def cmd_score_author(args: argparse.Namespace) -> int:
    repo_root = args.repo_root.resolve()
    policy = load_policy(args.policy_file.resolve())
    return score_single_author(
        repo_root=repo_root,
        policy=policy,
        username_raw=args.username,
        refresh=args.refresh,
        submitted_limit=args.submitted_limit,
        comments_limit=args.comments_limit,
        comments_max_total=args.comments_max_total,
        profile_hidden=args.profile_hidden,
        user_agent=args.user_agent,
        note=args.note,
    )


def cmd_score_batch(args: argparse.Namespace) -> int:
    repo_root = args.repo_root.resolve()
    policy = load_policy(args.policy_file.resolve())
    failures = 0
    for username in args.username:
        rc = score_single_author(
            repo_root=repo_root,
            policy=policy,
            username_raw=username,
            refresh=args.refresh,
            submitted_limit=args.submitted_limit,
            comments_limit=args.comments_limit,
            comments_max_total=args.comments_max_total,
            profile_hidden=args.profile_hidden,
            user_agent=args.user_agent,
            note=args.note,
        )
        if rc != 0:
            failures += 1
    print(f"BATCH_DONE total={len(args.username)} failures={failures}")
    return 1 if failures else 0


def cmd_list_authors(args: argparse.Namespace) -> int:
    root = args.repo_root.resolve()
    base = authors_dir(root)
    if not base.exists():
        print("No investigated authors yet.")
        return 0
    files = sorted(base.glob("*.md"))
    print(f"AUTHORS {len(files)}")
    for path in files:
        meta, _ = read_frontmatter(path.read_text(encoding="utf-8"))
        username = meta.get("username", path.stem)
        label = meta.get("risk_label", "")
        score = meta.get("risk_score", "")
        decision = meta.get("decision", "")
        last = meta.get("last_scored_at_utc", "")
        print(f"{username}\tscore={score}\tlabel={label}\tdecision={decision}\tlast={last}")
    return 0


def cmd_show_author(args: argparse.Namespace) -> int:
    root = args.repo_root.resolve()
    username = normalize_username(args.username).lower()
    path = authors_dir(root) / f"{username}.md"
    if not path.exists():
        print(f"Author file not found: {path}", file=sys.stderr)
        return 1
    print(path.read_text(encoding="utf-8"))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Assess Reddit author bot-likelihood and persist evidence.")
    parser.add_argument("--repo-root", type=Path, default=resolve_repo_root(), help="Repository root")
    parser.add_argument(
        "--policy-file",
        type=Path,
        default=default_policy_path(),
        help="Policy markdown path (frontmatter with weights/thresholds)",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    def add_score_flags(p: argparse.ArgumentParser) -> None:
        p.add_argument("--refresh", action=argparse.BooleanOptionalAction, default=True, help="Refresh user snapshots via atomic fetchers")
        p.add_argument("--submitted-limit", type=int, default=10, help="Submitted feed request limit")
        p.add_argument("--comments-limit", type=int, default=10, help="Comments feed per-page limit")
        p.add_argument("--comments-max-total", type=int, default=10, help="Comments max total")
        p.add_argument("--profile-hidden", action="store_true", help="Manual signal: profile appears hidden")
        p.add_argument("--user-agent", default=DEFAULT_USER_AGENT, help="HTTP User-Agent")
        p.add_argument("--note", default="", help="Optional manual note appended to Notes")

    p_score = sub.add_parser("score-author", help="Score one author and write data/system/authors/<username>.md")
    p_score.add_argument("--username", required=True, help="Reddit username")
    add_score_flags(p_score)
    p_score.set_defaults(func=cmd_score_author)

    p_batch = sub.add_parser("score-batch", help="Score multiple authors")
    p_batch.add_argument("--username", action="append", required=True, help="Reddit username (repeatable)")
    add_score_flags(p_batch)
    p_batch.set_defaults(func=cmd_score_batch)

    p_list = sub.add_parser("list-authors", help="List investigated authors")
    p_list.set_defaults(func=cmd_list_authors)

    p_show = sub.add_parser("show-author", help="Print stored author file")
    p_show.add_argument("--username", required=True, help="Reddit username")
    p_show.set_defaults(func=cmd_show_author)

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
