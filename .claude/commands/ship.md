---
description: Open a PR, review it, and squash-merge if approved
---

1. Use pr-opener to open a PR for the current branch. Capture the PR number.
2. Use pr-reviewer on that PR number.
3. If the verdict is APPROVE, use pr-merger to squash-merge it.
4. If REQUEST_CHANGES, show the blockers and stop.