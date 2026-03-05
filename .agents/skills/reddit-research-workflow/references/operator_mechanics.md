# Operator Mechanics

This workflow uses reusable operators. Operators are mechanical; semantics are defined by experiment files.

## 1. Frame

Input:
- research question
- decision target
- scope/constraints

Output:
- `purpose_scope.md` completed enough to execute

## 2. Seed

Input:
- source seeds from `purpose_scope.md`

Output:
- initial candidate set in `artifacts/`

## 3. Probe

Input:
- discovery queries/filters

Output:
- expanded candidate set and optional newly discovered sources in `artifacts/`

## 4. Expand

Input:
- high-signal items (authors/posts/related sources)
- depth and budget caps

Output:
- organic-discovery candidates in `artifacts/`

## 5. Triage

Input:
- merged candidate pool
- inclusion/exclusion criteria

Output:
- shortlist and rejects (with rationale) in `artifacts/`

## 6. Hydrate

Input:
- shortlist IDs/URLs

Output:
- full raw artifacts persisted via source-specific ingestion layer

## 7. Extract

Input:
- hydrated raw artifacts

Output:
- evidence rows in `evidence.md`

## 8. Synthesize

Input:
- evidence register

Output:
- claims and confidence in `claims.md`

## 9. Decide

Input:
- claims + contradictions + confidence

Output:
- final recommendations and unresolved questions in `report.md`

## Saturation Rule

Stop expansion/probing when marginal runs produce mostly duplicates or low-value additions relative to budget.

## Composition Rule

Use skill entrypoints for source operations.
Do not call another skill's internal scripts/resources directly.
