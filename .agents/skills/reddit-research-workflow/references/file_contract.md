# File Contract

Each experiment lives under:

- `data/system/research/experiments/<experiment_id>/`

## Required Files

- `purpose_scope.md`
  - Defines question, decision target, scope, constraints, stop condition.
- `report.md`
  - Human-facing final output.
- `evidence.md`
  - Evidence register (`E###`) with source links and raw artifact paths.
- `claims.md`
  - Claims (`C###`) with supporting/contradicting evidence IDs and confidence.
- `run_manifest.md`
  - Operator-level run record: inputs, outputs, source snapshots used.

## Required Directories

- `artifacts/`
  - Intermediate/generated artifacts (candidate pools, triage tables, hydration manifests, temporary helper files).
- `logs/`
  - Chronological execution logs.

## Traceability Rules

- Every claim must cite at least one evidence ID.
- Every evidence item must include source reference and raw file path.
- Claims may include contradictory evidence IDs.
- Keep intermediate/debug artifacts out of experiment root; place them in `artifacts/`.

## Naming

- Use lowercase IDs with hyphens for experiment folder names.
- Keep file names deterministic and stable.
