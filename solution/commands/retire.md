---
description: Retire a rule that hasn't come up in many sessions (it stays in the history). Only the person can retire a rule.
argument-hint: <rule id, like r3>
disable-model-invocation: true
allowed-tools: Bash("${CLAUDE_PLUGIN_ROOT}/scripts/nsit":*)
---
!`"${CLAUDE_PLUGIN_ROOT}/scripts/nsit" retire $ARGUMENTS`

Tell the person, in one or two lines, what the output above says was done. Don't change any file yourself.
