#!/usr/bin/env python3
"""Initialize and validate research experiment structure."""

from __future__ import annotations

import argparse
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

DEFAULT_ROOT = Path("data/system/research/experiments")
SKILL_ROOT = Path(__file__).resolve().parent.parent
TEMPLATE_DIR = SKILL_ROOT / "assets" / "templates"

REQUIRED_FILES = {
    "purpose_scope.md": [
        "# Purpose & Scope",
        "## Research Question",
        "## Decision Target",
        "## Scope",
        "## Seeds",
        "## Inclusion Criteria",
        "## Exclusion Criteria",
        "## Constraints",
        "## Stop Condition",
    ],
    "report.md": [],
    "evidence.md": [
        "# Evidence Register",
        "| evidence_id | source_type | source_ref | raw_path | excerpt | note |",
    ],
    "claims.md": [
        "# Claims",
        "| claim_id | claim | support_evidence_ids | contradict_evidence_ids | confidence |",
    ],
    "run_manifest.md": [
        "# Run Manifest",
        "## Inputs",
        "## Operators Run",
        "## Source Snapshots Used",
        "## Output Artifacts",
    ],
}

REQUIRED_DIRS = ["artifacts", "logs"]


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def write_file(path: Path, text: str, force: bool) -> str:
    if path.exists() and not force:
        return f"Skipped existing: {path}"
    path.write_text(text)
    return f"Wrote: {path}"


def load_template(filename: str) -> str:
    template_path = TEMPLATE_DIR / filename
    if not template_path.exists() or not template_path.is_file():
        raise RuntimeError(f"Missing template file: {template_path}")
    return template_path.read_text()


def init_experiment(root: Path, experiment_id: str, force: bool) -> int:
    exp = root / experiment_id
    exp.mkdir(parents=True, exist_ok=True)

    messages: list[str] = [f"Experiment: {exp}"]

    for dirname in REQUIRED_DIRS:
        d = exp / dirname
        d.mkdir(parents=True, exist_ok=True)
        messages.append(f"Ensured dir: {d}")

    for filename, _headings in REQUIRED_FILES.items():
        path = exp / filename
        messages.append(write_file(path, load_template(filename), force))

    log_file = exp / "logs" / f"run__{utc_now()}.md"
    log_body = (
        "# Run Log\n\n"
        f"- created_at_utc: {utc_now()}\n"
        "- note: initialized experiment scaffold\n"
    )
    messages.append(write_file(log_file, log_body, force=False))

    print("\n".join(messages))
    return 0


def read_text(path: Path) -> str:
    try:
        return path.read_text()
    except OSError as exc:
        raise RuntimeError(f"Cannot read {path}: {exc}") from exc


def parse_markdown_ids(content: str, pattern: re.Pattern[str]) -> set[str]:
    return {match.group(0) for match in pattern.finditer(content)}


def validate_experiment(root: Path, experiment_id: str) -> int:
    exp = root / experiment_id
    if not exp.exists() or not exp.is_dir():
        print(f"ERROR: experiment not found: {exp}")
        return 2

    errors: list[str] = []
    warnings: list[str] = []

    for dirname in REQUIRED_DIRS:
        d = exp / dirname
        if not d.exists() or not d.is_dir():
            errors.append(f"Missing directory: {d}")

    file_content: dict[str, str] = {}
    for filename, required_headings in REQUIRED_FILES.items():
        path = exp / filename
        if not path.exists() or not path.is_file():
            errors.append(f"Missing file: {path}")
            continue
        content = read_text(path)
        file_content[filename] = content
        for heading in required_headings:
            if heading not in content:
                warnings.append(f"Missing expected heading/text in {filename}: {heading}")

    evidence_content = file_content.get("evidence.md", "")
    claims_content = file_content.get("claims.md", "")

    evidence_ids = parse_markdown_ids(evidence_content, re.compile(r"\bE\d{3}\b"))
    claim_ids = parse_markdown_ids(claims_content, re.compile(r"\bC\d{3}\b"))
    claim_refs = parse_markdown_ids(claims_content, re.compile(r"\bE\d{3}\b"))

    if not evidence_ids:
        warnings.append("No evidence IDs found in evidence.md (expected E###).")
    if not claim_ids:
        warnings.append("No claim IDs found in claims.md (expected C###).")

    unresolved = sorted(ref for ref in claim_refs if ref not in evidence_ids)
    if unresolved:
        errors.append(
            "Claims reference unknown evidence IDs: " + ", ".join(unresolved)
        )

    print(f"Validated: {exp}")
    print(f"- evidence_ids: {len(evidence_ids)}")
    print(f"- claim_ids: {len(claim_ids)}")

    for warning in warnings:
        print(f"WARNING: {warning}")

    if errors:
        for error in errors:
            print(f"ERROR: {error}")
        return 1

    print("OK: structure and ID traceability checks passed")
    return 0


def parse_args(argv: Iterable[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Research experiment scaffold/validator")
    sub = parser.add_subparsers(dest="command", required=True)

    init_p = sub.add_parser("init", help="Initialize experiment files/folders")
    init_p.add_argument("--experiment-id", required=True)
    init_p.add_argument("--root", default=str(DEFAULT_ROOT))
    init_p.add_argument("--force", action="store_true", help="Overwrite managed files")

    val_p = sub.add_parser("validate", help="Validate experiment files/folders")
    val_p.add_argument("--experiment-id", required=True)
    val_p.add_argument("--root", default=str(DEFAULT_ROOT))

    return parser.parse_args(list(argv))


def main(argv: Iterable[str]) -> int:
    args = parse_args(argv)
    root = Path(args.root)

    if args.command == "init":
        return init_experiment(root=root, experiment_id=args.experiment_id, force=args.force)
    if args.command == "validate":
        return validate_experiment(root=root, experiment_id=args.experiment_id)

    print(f"Unknown command: {args.command}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
