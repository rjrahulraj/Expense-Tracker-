---
description: Review a PR and squash-merge it if everything is good
argument-hint: <pr-number>
---

For PR #$ARGUMENTS:

1. Use the pr-reviewer subagent to review it.
2. If the verdict is APPROVE, use the pr-merger subagent to squash-merge it, passing the reviewer's full output.
3. If the verdict is REQUEST_CHANGES, do NOT merge. Show the blockers and stop.
4. Finish with a short report: verdict, merge status, and the merge commit if merged.