---
name: reddit-thread-authenticity
description: Score Reddit thread/post authenticity with factual signals (participant health, comment structure, risk ratios) and persist per-thread evidence under data/system/threads. Use when triaging candidate posts before deeper analysis or saving/following.
---

# Reddit Thread Authenticity

Use this skill to produce reproducible, factual thread-level authenticity assessments.

## Workflow

1. Resolve raw thread source:
   - Prefer existing `data/threads/<subreddit>/*__<post_id>.md`.
   - If missing and URL is provided, hydrate via atomic fetcher (`reddit-rss-monitor`).
2. Score participant health:
   - Reuse existing author assessments from `data/system/authors/*.md`.
   - If assessments are missing, run `reddit-author-risk` first, then rerun this skill.
3. Compute thread-level signals and score:
   - OP risk, commenter risk ratios, unknown-participant ratio, deleted-comment ratio, discussion depth/diversity.
4. Persist result:
   - Write/update `data/system/threads/t3_<post_id>.md`.
   - Preserve existing Notes and append new evidence rows.

## Commands

Run from this skill folder.

```bash
python3 scripts/thread_auth.py \
  score-thread --post-id t3_1ree8z2 --author-mode reuse
```

```bash
python3 scripts/thread_auth.py \
  score-thread \
  --url https://www.reddit.com/r/webdev/comments/1abc123/example_thread/ \
  --refresh-thread \
  --thread-comment-sort best \
  --author-mode reuse
```

```bash
python3 scripts/thread_auth.py \
  score-batch \
  --post-id t3_1ree8z2 \
  --post-id t3_1rg0ax2 \
  --author-mode reuse
```

```bash
python3 scripts/thread_auth.py list-threads
```

```bash
python3 scripts/thread_auth.py \
  show-thread --post-id t3_1ree8z2
```

## Storage Model

- Policy config (skill resource): `references/thread_auth_policy.md`
- Per-thread assessments: `data/system/threads/t3_<post_id>.md`
- Raw evidence inputs:
  - `data/threads/<subreddit>/*__<post_id>.md`
  - `data/system/authors/<username>.md`

## Guardrails

- Keep this scorer factual and semantics-agnostic (no interest/relevance matching).
- Keep thresholds/weights in `references/thread_auth_policy.md`.
- Any Reddit network fetch must happen only through atomic fetchers (implemented in `reddit_rss_cli`, exposed by `reddit-rss-monitor`).
- This script does not auto-refresh author risk files; hydrate/score authors via `reddit-author-risk` before thread scoring when needed.
- If required raw thread data is missing and no URL is provided, fail fast.
- Do not store raw fetched artifacts in `data/system/`.

## Resources

- `scripts/thread_auth.py`: deterministic scorer and storage commands.
- `references/thread_auth_policy.md`: scoring thresholds and decisions.
