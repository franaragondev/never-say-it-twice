---
description: End a rule never-say-it-twice kept (it stays in the history). Only the person can lift a rule.
argument-hint: <rule id, like r3>
disable-model-invocation: true
allowed-tools: Bash("${CLAUDE_PLUGIN_ROOT}/scripts/nsit":*)
---
!`"${CLAUDE_PLUGIN_ROOT}/scripts/nsit" forget $ARGUMENTS`

Tell the person, in one or two lines, what the output above says was done. Don't change any file yourself.
