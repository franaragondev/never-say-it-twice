---
description: Back a rule with your linter (ruff banned-api, eslint no-restricted-imports). Shows the change; "yes" makes it. Only the person can run it.
argument-hint: <rule id, like r3> [yes]
disable-model-invocation: true
allowed-tools: Bash("${CLAUDE_PLUGIN_ROOT}/scripts/nsit":*)
---
!`"${CLAUDE_PLUGIN_ROOT}/scripts/nsit" lint $ARGUMENTS`

Tell the person, in one or two lines, what the output above says (show any diff as it is). Don't change any file yourself.
