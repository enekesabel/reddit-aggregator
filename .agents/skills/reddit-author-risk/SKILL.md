---
name: reddit-author-risk
description: Score Reddit author trust/bot-likelihood with evidence-backed signals and persist per-author system files. Use when validating digest candidates, filtering likely marketing/bot accounts, or reviewing whether an author's public activity profile looks trustworthy.
---

# Reddit Author Risk

Use this skill to assess whether Reddit authors look trustworthy or bot-like, and persist reproducible evidence under `data/system/authors/`.

## Workflow

1. Score one or more authors with refresh enabled:
   - Script fetches latest user submitted/comments snapshots through atomic fetchers.
   - Script derives risk signals and writes `data/system/authors/<username>.md`.
2. Review output labels:
   - `low`: generally trustworthy signals.
   - `medium`: partial risk signals, requires review.
   - `high`: strong risk signals, block by default.
3. Use persisted author files when filtering digests and recommendations.

## Commands

Run from this skill folder:

```bash
python3 scripts/author_risk.py \
  score-author --username PublicAstronaut3711 --profile-hidden
```

```bash
python3 scripts/author_risk.py \
  score-batch \
  --username RandomUserOfWebsite \
  --username Worldly-Broccoli4530
```

```bash
python3 scripts/author_risk.py list-authors
```

```bash
python3 scripts/author_risk.py \
  show-author --username PublicAstronaut3711
```

## Storage Model

- Policy config (skill resource): `references/author_risk_policy.md`
- Author assessments: `data/system/authors/<username>.md`
- Raw evidence sources (fetched artifacts):
  - `data/users/<username>/submitted/history/*.md`
  - `data/users/<username>/comments/history/*.md`
  - `data/subreddits/*/history/*.md` (observed-post signal)

Each author file contains:

- frontmatter summary (`risk_score`, `risk_label`, `decision`, counts, snapshots),
- `## Signals`,
- `## Evidence` table with source paths,
- `## Notes` for manual context/overrides.

## Guardrails

- Keep scoring mechanics generic and reusable.
- Keep thresholds/weights in `references/author_risk_policy.md`, not hardcoded constants for specific cases.
- Fetch user activity only via atomic fetchers (implemented in `reddit_rss_cli`, exposed by `reddit-rss-monitor`).
- Do not write raw fetched data under `data/system/`.
- Preserve manual notes in author files when re-scoring.

## Resource

- `scripts/author_risk.py`: deterministic scorer, storage, and lookup commands.
- `references/author_risk_policy.md`: default scoring thresholds and weights.
