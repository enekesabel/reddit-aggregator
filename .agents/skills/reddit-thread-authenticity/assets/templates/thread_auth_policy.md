---
low_threshold: 35
high_threshold: 70
decision_low: allow
decision_medium: review
decision_high: avoid
weight_op_high_risk: 35
weight_op_medium_risk: 15
weight_no_comments: 20
weight_low_commenter_diversity: 10
low_commenter_diversity_threshold: 2
weight_high_deleted_comment_ratio: 12
high_deleted_comment_ratio_threshold_pct: 35
weight_high_risk_commenter_ratio: 30
high_risk_commenter_ratio_threshold_pct: 40
weight_medium_risk_commenter_ratio: 10
medium_risk_commenter_ratio_threshold_pct: 60
weight_high_unknown_commenter_ratio: 10
high_unknown_commenter_ratio_threshold_pct: 70
min_commenters_for_ratio: 3
weight_shallow_discussion: 8
shallow_depth_threshold: 1
min_comments_for_shallow_signal: 3
mitigation_high_commenter_diversity: -10
high_commenter_diversity_threshold: 6
max_participants_in_report: 40
---

# Thread Authenticity Policy

Policy config used by `.codex/skills/reddit-thread-authenticity/scripts/thread_auth.py`.

Keep all scoring thresholds/weights here so script logic stays generic and reusable.
Update this file when you want to tune strictness or decision mapping.
