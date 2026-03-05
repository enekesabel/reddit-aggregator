---
high_if_hidden_activity_mismatch: true
weight_hidden_activity_mismatch: 70
weight_no_public_activity: 80
weight_one_sided_public_activity: 35
weight_low_public_activity: 15
low_public_activity_threshold: 3
mitigation_both_public_activity: -20
weight_profile_hidden_manual: 35
low_threshold: 30
high_threshold: 70
decision_low: allow
decision_medium: review
decision_high: block
---

# Author Risk Policy

Default scoring policy for:
`.codex/skills/reddit-author-risk/scripts/author_risk.py`

The scorer reads this file by default. You can override with:
`--policy-file <path>`.
