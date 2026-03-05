---
name: reddit-rss-monitor
description: Atomic Reddit ingestion skill. Fetch and persist subreddit/user/thread raw snapshots to deterministic data paths. Use when the user asks to fetch subreddits, users, or threads and store raw data for downstream workflows.
---

# Reddit RSS Monitor

Use this skill for atomic Reddit fetch operations that always persist raw snapshots to canonical paths.

## Workflow

1. Parse user intent into feed parameters.
2. Run the bundled script to fetch RSS and render Markdown.
3. Persist fetched raw snapshots to deterministic locations under `data/`.
4. Return output file paths for downstream orchestration/analysis.

## Parameter Mapping

Map natural-language requests to script flags:

- Subreddit name -> `--subreddit`
- Feed mode (`new`, `hot`, `top`, `rising`) -> `--sort`
- Max thread count -> `--limit`
- Pagination marker for older listing pages -> `--after` (e.g., `t3_<post_id>`)
- Natural-language topic filter -> `--query`
- Query window -> `--time` (`hour|day|week|month|year|all`)

If the user asks for "threads about X", use `--query "X"` with subreddit search RSS.

## Commands

Run from this skill folder:

```bash
python3 scripts/fetch_reddit_rss.py \
  --subreddit technology --sort new --limit 10
```

Fetch older listing page for subreddit feed:

```bash
python3 scripts/fetch_reddit_rss.py \
  --subreddit webdev --sort new --limit 100 --after t3_1rd611y
```

Search within a subreddit:

```bash
python3 scripts/fetch_reddit_rss.py \
  --subreddit technology --query "automation" --sort new --time week
```

Persist one specific thread URL:

```bash
python3 scripts/store_reddit_threads.py \
  --url "https://www.reddit.com/r/technology/comments/1abc123/example_thread/" \
  --comment-sort best
```

Persist selected entries from a digest:

```bash
python3 scripts/store_reddit_threads.py \
  --from-digest data/subreddits/technology/history/new__20260224T120000Z.md \
  --indices 2,8
```

Fetch and save a user's overview RSS:

```bash
python3 scripts/fetch_reddit_user_overview_rss.py \
  --username example_user \
  --limit 15
```

Fetch and save a user's submitted RSS history snapshot:

```bash
python3 scripts/fetch_reddit_user_submitted_rss.py \
  --username example_user \
  --limit 100
```

Fetch and save a user's comments history snapshot:

```bash
python3 scripts/fetch_reddit_user_comments.py \
  --username example_user \
  --source json \
  --limit 100 \
  --max-total 1000
```

## Guardrails

- Do not run git commit/push/reset from this skill.
- Do not infer private inbox/messages support from RSS.
- Always include a clear User-Agent (script default is acceptable).
- Prefer subreddit RSS over HTML scraping when possible.
- Persist raw snapshots deterministically for fetch operations; do not write to `data/system/`.
- Thread persistence always fetches and stores as many comments as Reddit returns (`limit=500`), including nested replies.
- Thread fetch supports comment ordering via `--comment-sort` (`best|new|top|controversial|old|qa`), default `best`.
- Parse `RATE_LIMIT ...` lines from script output to decide whether to slow down or stop further requests.
- Output paths are deterministic and fixed by script:
  - `fetch_reddit_rss.py` -> `data/subreddits/<subreddit>/history/<sort-or-search-or-after>__<timestamp>.md`
  - `fetch_reddit_user_overview_rss.py` -> `data/users/<username>/overview.md`
  - `fetch_reddit_user_submitted_rss.py` -> `data/users/<username>/submitted/history/submitted__<timestamp>.md`
  - `fetch_reddit_user_comments.py` -> `data/users/<username>/comments/history/<source>__<timestamp>.md`
  - `store_reddit_threads.py` -> `data/threads/<subreddit>/<slug>__<post_id>.md`

## Resource

- `scripts/fetch_reddit_rss.py`: Fetches Reddit RSS feeds and writes a Markdown digest.
- `scripts/store_reddit_threads.py`: Stores selected thread details as one markdown file per thread.
- `scripts/fetch_reddit_user_overview_rss.py`: Fetches user overview RSS and saves it under `data/users/<username>/overview.md`.
- `scripts/fetch_reddit_user_submitted_rss.py`: Fetches user submitted RSS and writes a raw history snapshot.
- `scripts/fetch_reddit_user_comments.py`: Fetches user comments (JSON or RSS) and writes a raw history snapshot.
