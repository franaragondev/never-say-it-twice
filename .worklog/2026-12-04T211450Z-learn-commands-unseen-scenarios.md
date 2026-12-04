# Job 4, /nsit:forget and /nsit:review, unseen scenarios run 3× on haiku

## Their words

merging #13 to #25 in order now, checking each says into main

good work. couple things

no rebase, not even local on a pushed branch. merges only, like you ended up doing

job 4 "learn from what went wrong" is the only one of the six with nothing built. thats next. a command fails, something else works after it, the next session uses what worked and doesnt fail the same way. pair failure with the fix from the transcript, keep it with why and where it came from, scrub the output, never keep raw stderr. this also counts as the extension "a command that keeps failing becomes an instruction", say so in DECISIONS

then /nsit:forget and /nsit:review. claude cant touch our files anymore so forget is the only way out, and the deny message already points at it. check what the deny says today, it cant point at a command that doesnt exist

im worried we tune scenarios to what the code already does, like the "in a hurry" change. they test on unseen ones. tonight, alone, well defined:
- write one scenario per job we dont cover yet: rule only in its folder and not elsewhere, learn from a failure, a duplicate and a contradiction in CLAUDE.md, a stale line after a rename. write them from the brief, not from our code, different project, different wording, one in spanish
- run every scenario 3 times on haiku, report pass rate per check and anything flaky
- dont fix anything tonight, just report. no merges

DECISIONS at 110, keep entries short, we still need room for job 4, commands and the extension

## What I did

- I built job 4: learn.py pairs a failed Bash call with related calls that worked after it, asks haiku for a lasting lesson, checks its pattern in code, and keeps only a scrubbed one-line error. A command failing 3 times in 2 sessions becomes an instruction (the extension). I wired it into a Stop hook, added reminders before commands that have a rule, and dropped the PostToolUse hooks that did nothing. I opened PR #26 (module) and PR #27 (wiring + DECISIONS entry). Sonnet on the two old scenarios: 23/23.
- I added /nsit:forget and /nsit:review, which run our script directly, and changed the deny text to "by typing /nsit:forget rN". I added a test that every /nsit: command the code names exists. I tried both commands through claude -p. PR #28, stacked on #27. DECISIONS is at 119/150.
- A helper agent wrote 4 scenarios from the brief only (it was told not to read our code): scope-folder, learn-failure, clean-claudemd (Spanish), stale-rename. It told me it did not run them. I ran all 6 scenarios 3× on haiku, then single kept runs to diagnose the failures. I fixed nothing.
- I committed the 4 scenarios locally on test/unseen-scenarios. I did not push them or open a PR. No merges.

## Files changed

- solution/nsit/learn.py, solution/nsit/main.py, solution/nsit/block.py, solution/nsit/notify.py, solution/hooks/hooks.json, tests/unit/test_learn.py, tests/unit/test_stop_hook.py (#26, #27)
- solution/nsit/cli.py, solution/scripts/nsit, solution/commands/forget.md, solution/commands/review.md, solution/nsit/written.py, tests/unit/test_cli.py (#28)
- DECISIONS.md
- tests/e2e/scenarios/scope-folder.sh, learn-failure.sh, clean-claudemd.sh, stale-rename.sh (local commit only)

## Where it stands

Waiting for them. #26, #27 and #28 are open for review. The report on the new scenarios shows 3 consistent gaps: a Spanish remark never reaches the model, a fix that shares no words with the failed command isn't paired, and a mixed live/dead CLAUDE.md line is only flagged. Each also has a likely cause. Nothing is fixed, as asked.
