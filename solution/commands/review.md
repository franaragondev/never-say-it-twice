---
description: Review what never-say-it-twice keeps for this project, where each rule lives, and what looks stale
allowed-tools: Bash("${CLAUDE_PLUGIN_ROOT}/scripts/nsit":*)
---
!`"${CLAUDE_PLUGIN_ROOT}/scripts/nsit" review`

Show the person the review above, shortened if it is long. Then point out, briefly, anything that looks wrong:
rules that repeat or contradict each other, rules whose reason no longer holds, ones that keep being broken,
and the ones listed as not come up in a while: ask whether each is still needed, and end none yourself.
For each, say how to change it: `/nsit:forget <id>` to end one, or editing their own CLAUDE.md line.
Don't change any file yourself.
