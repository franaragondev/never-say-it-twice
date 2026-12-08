---
description: Replay the moment a rule came from, with and without it (two haiku sessions in a throwaway copy of the repo), to see if it changes what Claude does. Only the person can run it.
argument-hint: <rule id, like r3>
disable-model-invocation: true
allowed-tools: Bash("${CLAUDE_PLUGIN_ROOT}/scripts/nsit":*)
---
!`"${CLAUDE_PLUGIN_ROOT}/scripts/nsit" replay $ARGUMENTS`

Tell the person, in one or two lines, what the output above says. Don't change any file yourself.
