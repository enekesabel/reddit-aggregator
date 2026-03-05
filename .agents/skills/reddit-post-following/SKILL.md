---
name: reddit-post-following
description: Follow specific Reddit threads as a durable tracked-post list and keep them refreshed with full comment trees. Use when the user asks to save/follow/unfollow/pause/resume tracked posts, sync followed posts, or review/update data in data/system/following_posts.md.
---

# Reddit Post Following

Use this skill to maintain a deterministic followed-posts list and refresh tracked threads.

## Canonical Data Paths

- Follow list: `data/system/following_posts.md`
- Stored thread snapshots: `data/threads/<subreddit>/<slug>__<post_id>.md`

The follow list schema is fixed:

`id | url | subreddit | title | status | check_mode | added_at_utc | last_checked_at_utc | last_seen_comments | thread_file | reason`

## Workflow

1. Follow/add a post:
   - Run `scripts/following_posts.py add --url ... --reason ...`
   - This fetches the thread via `reddit-rss-monitor` and stores max comments.
   - It upserts one row in `data/system/following_posts.md`.

2. Sync followed posts:
   - Run `scripts/following_posts.py sync`
   - It refreshes all `status=active` posts and updates:
     - `last_checked_at_utc`
     - `last_seen_comments`
     - `thread_file` (path to refreshed snapshot)

3. Pause/resume/complete:
   - Run `scripts/following_posts.py set-status --id t3_xxx --status paused|active|done`

4. Inspect:
   - Run `scripts/following_posts.py list`
   - Optional filter: `--status active|paused|done`

## Commands

Run from this skill folder:

```bash
python3 scripts/following_posts.py init
```

```bash
python3 scripts/following_posts.py \
  add \
  --url "https://www.reddit.com/r/webdev/comments/1r9ubwa/e2e_testing_for_frontend_developers_whats/" \
  --reason "Track practical E2E ROI discussion"
```

```bash
python3 scripts/following_posts.py sync
```

```bash
python3 scripts/following_posts.py \
  set-status --id t3_1r9ubwa --status paused
```

## Guardrails

- Do not commit, push, or reset git state from this skill.
- Keep `check_mode` fixed to `full_tree`.
- Keep the follow list path deterministic (`data/system/following_posts.md`).
- Prefer updating existing rows by `id` instead of creating duplicates.

## Resource

- `scripts/following_posts.py`: Initializes, upserts, lists, status-updates, and syncs followed Reddit posts.
