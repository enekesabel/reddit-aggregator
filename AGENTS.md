# reddit-aggregator Agent Index

This file defines only repo-level architecture and operating boundaries.
For task procedures, use the repo-local skills.

## Purpose

- Collect Reddit content via RSS/JSON into local files.
- Keep a clear split between raw fetched data and system/control data.

## Canonical Architecture

### Raw data (`data/`)

- `data/subreddits/`: subreddit RSS snapshots (history-only files).
- `data/users/`: user feed snapshots (overview/submitted/comments history).
- `data/threads/`: per-thread markdown snapshots (full comment trees).

### System/control data (`data/system/`)

- `data/system/my_user.md`: canonical local profile/identity metadata.
- `data/system/following_posts.md`: followed/saved post control list and sync metadata.
- `data/system/authors/<username>.md`: per-author trust/risk assessment, evidence, and manual notes.
- `data/system/threads/t3_<post_id>.md`: per-thread authenticity assessment, evidence, and manual notes.
- `data/system/research/<experiment_id>/`: per-run research workspace (`report.md`, `evidence.md`, `claims.md`, `run_manifest.md`, `artifacts/`, `logs/`).

## Path Ownership Rules

- Treat `data/subreddits/`, `data/users/`, `data/threads/` as fetched artifacts.
- Treat `data/system/` as configuration + tracking state.

## Atomic Fetching Contract (Hard Rule)

- Any Reddit network fetch (RSS/JSON/thread JSON) must be implemented in an atomic fetcher script that writes raw output under `data/`.
- Higher-level workflows (digest, account sync, follow sync, future orchestrators) must compose atomic fetchers and read from persisted raw files; they must not perform ad-hoc direct fetches.
- New data source type support must follow order:
  1. add/extend atomic fetcher,
  2. persist canonical raw snapshot path in `data/`,
  3. have orchestration consume that snapshot.
- Do not create duplicate raw artifact stores under `data/system/`; `data/system/` is for control state only.
- If required atomic raw input is missing for a workflow step, fail fast with a clear message instead of silently switching to a direct fetch path.

## Layering Model

- Atomic ingestion layer:
  - Fetches and persists canonical raw artifacts only.
  - No semantic ranking/personalization decisions.
- Application/orchestration layer:
  - Reads canonical raw artifacts.
  - Updates control state in `data/system/`.
  - Performs coordination (sync order, marker updates, selection pipelines).
- Semantic decision layer (agent + config):
  - Uses `data/system/` prompts/policies for relevance/ranking.
  - Must not be hardcoded into fetcher logic.

## Skills Index (Use These, Do Not Re-implement)

- RSS/subreddit/user/thread ingestion:
  - `.agents/skills/reddit-rss-monitor/SKILL.md`
- Followed-post management and sync:
  - `.agents/skills/reddit-post-following/SKILL.md`
- Account metadata and snapshot-driven my-data workflows:
  - `.agents/skills/reddit-account-management/SKILL.md`
- Author trust/bot-likelihood scoring:
  - `.agents/skills/reddit-author-risk/SKILL.md`
- Thread/post authenticity scoring:
  - `.agents/skills/reddit-thread-authenticity/SKILL.md`
- Traceable research workflow and artifact contracts:
  - `.agents/skills/reddit-research-workflow/SKILL.md`

When a request matches one of these domains, use the corresponding skill first.

## Agent Operating Rules

- Prefer deterministic script paths and canonical files above.
- Preserve existing data unless explicitly asked to delete/migrate.
- Do not commit/push/reset unless explicitly requested.
- Keep changes minimal and architecture-consistent.
- Encode only generic, reusable behavior in skills/scripts.
- Do not add one-off, case-specific commands or workflows to skills/scripts; execute those directly in the current run instead.

## Skill Encapsulation Policy

- In each skill, reference that skill's own resources using skill-local relative paths (for example `scripts/...`, `references/...`).
- Do not hardcode repo-root skill paths in `SKILL.md` command examples.
- Treat each skill as an encapsulated unit: do not reference or execute another skill's internal scripts/resources directly from a skill's instructions.
- When composition is needed, invoke the other skill at skill-entrypoint level (by skill name), not by direct file-path calls.
- Do not add script-level execution/import coupling to another skill's internal files; cross-skill orchestration should happen via skill-level invocation contracts.
- For reusable static scaffolds (markdown seeds, policy defaults, report skeletons), store canonical content in skill-local `assets/templates/` files.
- Scripts should load those templates via skill-local relative paths and fail fast on missing assets instead of embedding large inline template literals.
- Keep scripts focused on mechanics/rendering, with reusable static content owned by `assets/templates/`.

## Configuration-Driven Semantics

- Keep scripts and skills semantic-agnostic: they implement mechanics and fixed operators only.
- Keep all use-case semantics (matching, ranking, prioritization policy) in `data/system/` configuration/state files.
- New interests or prioritization changes must be handled by updating `data/system/` files, not by changing script logic.
- For features that require semantic configuration, fail fast if required config is missing; do not silently apply built-in semantic defaults.
- Record which system configuration was used for generated outputs when practical (for reproducibility and auditability).

## Enforcement Checklist

- Before finalizing, verify script changes are reusable without topic-specific edits.
- Before finalizing, verify semantic behavior changes were made in `data/system/` files, not in script constants.
- Before finalizing, verify no one-off workflow logic was added to skills/scripts.
- Before finalizing, verify no new Reddit network fetch was added outside the atomic ingestion layer.
- Before finalizing, verify orchestration reads from canonical `data/` artifacts instead of creating parallel raw stores.
- Before finalizing, verify new reusable static templates/policies are placed in skill `assets/templates/` and not duplicated inline across scripts.
