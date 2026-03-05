---
name: reddit-account-management
description: Manage repository-local Reddit account identity in data/system/my_user.md and run snapshot-based workflows for your submitted posts/comments from raw data/users history. Use when initializing profile metadata, fetching your submitted/comments snapshots, listing snapshot rows, or hydrating selected threads.
---

# Reddit Account Management

Use this skill for deterministic account operations without duplicate tracker state.

## Canonical Data Paths

- User metadata: `data/system/my_user.md`
- Raw user snapshots:
  - `data/users/<username>/submitted/history/submitted__<timestamp>.md`
  - `data/users/<username>/comments/history/<json|rss>__<timestamp>.md`
- Hydrated thread snapshots: `data/threads/<subreddit>/<slug>__<post_id>.md`

## Workflow

1. Initialize/update user metadata:
   - `scripts/my_account.py init-user --username <RedditUsername>`
2. Fetch raw snapshots:
   - `scripts/my_account.py fetch-my-submitted --limit 100`
   - `scripts/my_account.py fetch-my-comments --source json --limit 100 --max-total 1000`
3. List snapshot rows (stateless):
   - `scripts/my_account.py list-my-submitted --snapshot latest`
   - `scripts/my_account.py list-my-comments --snapshot latest`
4. Hydrate selected or all threads from snapshot rows:
   - `scripts/my_account.py hydrate-my-posts --snapshot latest`
   - `scripts/my_account.py hydrate-comment-posts --snapshot latest`

## Commands

Run from this skill folder:

```bash
python3 scripts/my_account.py init-user --username example_user
```

```bash
python3 scripts/my_account.py fetch-my-submitted --limit 100
```

```bash
python3 scripts/my_account.py fetch-my-comments --source json --limit 100 --max-total 1000
```

```bash
python3 scripts/my_account.py list-my-submitted --snapshot latest --limit 20
```

```bash
python3 scripts/my_account.py list-my-comments --snapshot latest --source any --limit 20
```

```bash
python3 scripts/my_account.py hydrate-my-posts --snapshot latest --max-posts 25
```

```bash
python3 scripts/my_account.py hydrate-comment-posts --snapshot latest --max-posts 25
```

## Guardrails

- Do not commit, push, or reset git state from this skill.
- Keep account control state limited to `data/system/my_user.md`.
- Do not create duplicate trackers for my posts/comments under `data/system/`.
- Snapshot fetch/hydration must use atomic fetch layer (`reddit_rss_cli` via wrapped scripts/core), not ad-hoc HTTP calls in this skill.
- Keep output paths deterministic; do not add alternate output-path flags.
- Always surface rate-limit telemetry (`RATE_LIMIT ...`) during network fetches.

## Resource

- `scripts/my_account.py`: deterministic command runner for my-user metadata, snapshot fetch/list, and thread hydration.
