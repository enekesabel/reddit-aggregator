---
name: reddit-research-workflow
description: Run structured, evidence-linked research experiments with repeatable mechanics and traceable artifacts. Use when the user asks to investigate a question, compare options, validate hypotheses, map patterns, or produce a research report from persisted source data. This skill is domain-agnostic: it standardizes workflow mechanics while leaving semantic judgment to the agent.
---

# Reddit Research Workflow

## Overview

Use this skill to run research as a reproducible experiment under `data/system/research/experiments/<experiment_id>/`.

This skill encodes mechanics (structure, operators, traceability). The agent owns semantic interpretation.

## Required Inputs

Collect these before running:

- `experiment_id`
- `research_question`
- `decision_target`
- `scope` (time window, included/excluded sources)
- `source_seeds`
- `inclusion_criteria`
- `exclusion_criteria`

## Optional Inputs

- `operators_enabled` (default: frame, seed, probe, expand, triage, hydrate, extract, synthesize, decide)
- `budget_limits` (request/depth/time caps)
- `evidence_quality_threshold`
- `persist_intermediates` (default: true)

## Initialize Experiment

Run from this skill folder.

```bash
python3 scripts/research_run.py init --experiment-id <experiment_id>
```

Optional custom root:

```bash
python3 scripts/research_run.py init \
  --experiment-id <experiment_id> \
  --root data/system/research/experiments
```

Then fill `purpose_scope.md` with the required inputs.

## Operator Pipeline

Run these operators in order unless the user requests a different order.

1. `frame`: lock question, decision, scope, stop condition.
2. `seed`: collect first candidate set from known sources.
3. `probe`: run query discovery to find additional candidates/sources.
4. `expand`: organic discovery from high-signal items with explicit depth/budget limits.
5. `triage`: coarse relevance filter.
6. `hydrate`: load full raw artifacts only for shortlisted candidates.
7. `extract`: capture evidence items with links to raw artifacts.
8. `synthesize`: form claims, counterclaims, confidence.
9. `decide`: produce recommendation and unresolved questions.

Read `references/operator_mechanics.md` for operator contracts.

## Artifact Contract

Required per experiment:

- `purpose_scope.md`
- `report.md`
- `evidence.md`
- `claims.md`
- `run_manifest.md`
- `artifacts/`
- `logs/`

Read `references/file_contract.md` for exact structure and field expectations.

## Validation

Run structural and traceability checks:

```bash
python3 scripts/research_run.py validate --experiment-id <experiment_id>
```

Validation checks:

- required files/folders exist
- required headings exist
- evidence IDs and claim IDs are parseable
- referenced evidence IDs in claims exist in `evidence.md`

## Composition Rules

- Use source-specific skills for ingestion.
- Do not call another skill's internal scripts/resources directly.
- For Reddit-source refresh in this repo, invoke `$reddit-rss-monitor`.
- Keep scripts semantic-agnostic and reusable.
- Keep use-case semantics in experiment files (scope/criteria/claims), not in script constants.

## Guardrails

- Do not auto-promote recommendations into saved/followed state without explicit user request.
- Keep all intermediate/generated files under `artifacts/` and execution logs under `logs/`.
- Keep every claim evidence-linked.
- Fail fast when required inputs are missing.

## Resources

- `scripts/research_run.py`: initialize and validate experiment structure.
- `assets/templates/*.md`: canonical experiment file templates copied by `research_run.py init`.
- `references/file_contract.md`: required files and folder contract.
- `references/operator_mechanics.md`: generic operator mechanics and outputs.
