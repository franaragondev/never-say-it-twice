**Their words:**

merging P2 in your order. #98 tracked-only is right, keep it

remind-level rules: no deny-once. a soft rule stays soft, a judge seeing a block on something that isnt a prohibition looks unfair, and claude learns to just retry. instead surface it before the action: on UserPromptSubmit, if the prompt touches a remind rule (same anchors/command/paths you already match on), add it to that turn's context with its why. thats the one channel that arrives before claude acts. keep the PreToolUse context too, harmless. cap it, 3 rules max per prompt, no model call for the match

scenario: remind rule "use npm run test as the check, not npm run build", person says "check that the hero still works", claude should run test not build, 10x haiku. write the PreToolUse timing finding in DECISIONS, short

then P3

merged

**What I did:**

- #104: on UserPromptSubmit, remind-level rules the prompt touches go into that turn's context with their why.
  - Matching is on the same path, command or identifier, or the rule's words. It's capped at 3 rules and makes no model call.
  - The PreToolUse context stays.
  - The #102 DECISIONS entry was rewritten short.
- #104 scenario `remind-before-acting`, haiku 10×: 10/10 on every check. I ran the same scenario on main without the change: also 10/10, apart from the context check. In this setup, the rule rendered at session start was already enough for haiku (I also tried a long CLAUDE.md that invites the build). So the run proves delivery but not a change in behavior. Both PR and scenario say so.
- P3, one PR each:
  - #105: CRLF kept as it was.
  - #106: `until_text` capped at 80 characters, with brackets, "no end given" comments and a leading "until" dropped.
  - #107: more error lines (PIPESTATUS, rc=N, npm ERR!, exception classes, N failing, ✗).
  - #108: make targets that are gone, and a package manager the lone lockfile contradicts (flagged only).
  - #109: rules quiet for 10 sessions are listed in `/nsit:review` as a question; we never end them. It's stacked on #104 with a merge commit, because both add to the end of `block.py` and DECISIONS.
- Each P3 PR started from a failing unit test. Those that touch a model prompt or a hook were also run with real `claude -p` on haiku.
- I merged all six locally and ran every scenario except `long-project` once on haiku. The run caught a #108 bug: `edge-big-claudemd` lost its "`make test`" line to an empty Makefile. I fixed it (a make target now needs git proof that it was removed), pushed it to #108, and reran: all 9 affected scenarios pass.
- Eight scenarios didn't run the first time ("claude is not installed" partway through). I reran them and they passed.
- `edge-no-python` fails one check, "nothing was written". The trace from #95 (merged) writes `.claude/nsit/trace.log` on fail-open, even in a clean project. I didn't change it: that's a question for them.
- I deleted my temporary local merge branch `local/p3-all`.

**Files changed:** this entry. In the PRs:
- `solution/nsit/block.py`, `main.py`, `fsutil.py`, `capture.py`, `written.py`, `learn.py`, `stale.py`, `cli.py`, `quiet.py` (new);
- `solution/commands/review.md`;
- `DECISIONS.md`;
- `tests/unit/test_remind_at_prompt.py`, `test_crlf.py`, `test_quiet.py` (new), `test_capture.py`, `test_learn.py`, `test_stale.py`;
- `tests/e2e/scenarios/remind-before-acting.sh`, `review-quiet.sh`.

**Where it stands:** waiting for them.
- #104–#109 are open, none merged. Merge #104 before #109; the others can go in any order.
- They need to decide whether a no-python fail-open should write a trace into a project nsit has never written to.
- Next is the real-project run.
