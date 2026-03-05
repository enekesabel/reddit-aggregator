# Data Directory

This directory is intentionally kept free of personal/runtime snapshots in the public branch.

At runtime, fetchers and workflows write local artifacts under these paths:
- `data/subreddits/`
- `data/users/`
- `data/threads/`
- `data/search/`
- `data/system/`

The `.gitignore` rules keep generated artifacts out of source control.
