# reddit-aggregator

This is a Reddit workspace for coding agents.

Use it with Cursor, Claude Code, Codex, or similar tools.  
It is not meant to be used as a manual CLI product.

## Agent Compatibility

- Core instructions live in `AGENTS.md` and `.agents/skills/`.
- For Claude Code compatibility, this repo also includes:
  - `CLAUDE.md` -> symlink to `AGENTS.md`
  - `.claude/` -> symlink to `.agents/`

## How To Use

1. Open this repo in your coding agent.
2. Ask the agent to follow [`AGENTS.md`](AGENTS.md).
3. Give high-level requests in plain language.
4. Review and commit the `data/` updates you want to keep.

## What You Can Ask

- `Fetch latest posts from r/technology.`
- `Follow this Reddit post: <url>.`
- `Refresh followed posts.`
- `Score author risk for u/<username>.`
- `Check authenticity for this thread: <url>.`
- `Run research on <topic> from local Reddit data.`

## Data Layout (Simple)

- `data/` stores Reddit snapshots (raw collected content).
- `data/system/` stores control files (tracking, scoring, workflow state).

In short:
- raw Reddit content -> `data/...`
- workflow/config state -> `data/system/...`

## Optional Local Setup

Only needed if you want to run scripts/tests directly:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e '.[dev]'
pytest -q
```
