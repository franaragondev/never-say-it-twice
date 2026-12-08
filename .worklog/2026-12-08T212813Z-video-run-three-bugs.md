# Three bugs from the video recording

## Their words

recorded the video, two real bugs showed up. fix both, then we rerecord.

1. capture timed out on a normal prompt: trace "UserPromptSubmit parked 15462ms model error", and the person sees "nsit: couldn't reach the model (error)". the look had finished 30s before, nothing else running. the project's CLAUDE.md is a 26KB AGENTS.md symlink, and we send all its lines with every message. first prompt took 6.9s, second hit the 15s cap. find out if prompt size is the cause. if so, send only what capture needs (cap or trim the claude-md lines, e.g. only ones sharing words with the message). and dont tell the person "couldnt reach the model" for a timeout that gets picked up at Stop anyway, only say it if that retry also fails.

2. learn dropped a real lesson: "Stop drop: lesson answer empty", both asks. the failure was npm run typecheck -> Missing script. the command that worked was:
npx --no-install tsc --noEmit --incremental false > "<tmpdir>/tsc.log" 2>&1; echo "exit $?"; grep -c 'error TS' "<tmpdir>/tsc.log"; head -30 "<tmpdir>/tsc.log"
claude does this redirect + inspect pattern a lot. before asking the model, reduce a chain like that to its real command (drop redirects to temp files and the echo/grep/head/tail/cat that only read them back), and match the lesson against that. add it to learn-typecheck as a second variant, run it 3 times.

one pr each, tests first. unit tests, ./check, learn scenarios once each. then stop and report.

after the two fixes, a third one. found it while trying to show stale values in the video.

CLAUDE.md here is a symlink to AGENTS.md (very common). facts.found excludes CLAUDE.md by name, but git grep returns AGENTS.md, so the instruction file itself is stored as one of the places the value lives. repro: line in AGENTS.md says `NEWS_PG_TEST_URL`, the test file uses it. a branch renames it to NEWS_TEST_DATABASE_URL in the test file only, merge, new session: nothing. facts.state sees the value still in AGENTS.md and says fine.
exclude the real files behind CLAUDE.md too: resolve symlinks, and also files pulled in with @imports. check the same hole in the path, script and name staleness checks. e2e scenario with a CLAUDE.md -> AGENTS.md symlink and an env var rename, expect the line rewritten in place.

one pr, tests first. then the same checks as before and report.

## What I did

- Bug 1, PR #222. I timed capture's real model call on a synthetic project (a made-up 26KB AGENTS.md behind a CLAUDE.md symlink, nothing from the real project) against a 1KB CLAUDE.md, six calls each with rule-bearing messages: 6.8 s vs 6.0 s on average, none near 15 s, no error. Size is not the cause, so as they asked ("if so") I did not trim the lines. The trace said "model error", not "model timeout", which I couldn't reproduce. Then, test first: the prompt hook no longer says "couldn't reach the model"; Stop says it, once per message, only if its own read fails too. README table updated.
- Bug 2, PR #223. Asked the case 3 times: the model answered nothing once. The candidate kept the redirect to the temp log. The e2e variant also found a second form, `LOG="${TMPDIR:-/tmp}/x.log"; npm run typecheck > "$LOG"`, where main blamed the LOG= assignment in its lesson. Test first, then output to a temp place (and a variable set to one, with its assignment) is dropped before the model sees the call, and a copied chain fix is reduced the same way. New variant learn-typecheck-log, 3 runs: 10/10 each on the branch, main 0 of 3 kept the real command. My first version of its prompt had an apostrophe that broke the file; I fixed it and reran.
- Bug 3, PR #224. Test first: claudemd.instruction_files() gives the symlink target and @imports; facts and the name check leave them out, facts.state also ignores them in values kept before. The path, script and make checks don't grep, so no hole there. New scenario stale-agents-symlink, 3 runs: 8/8 each on the branch, line rewritten 0 of 3 on main.
- On a local tree with all three merged into main (not pushed): unit tests OK, ./check all good, the 10 scenarios with learn checks plus stale-agents-symlink and change-of-mind-slow once each: 11 passed everything, ho-failure-flag missed one check (Claude ran `tool.py --help` without --config first in s3; it was 2/3 before these fixes too).
- I deleted every kept run folder by literal path.

## Files changed

- PR #222: solution/nsit/main.py, tests/unit/test_prompt_hook.py, README.md
- PR #223: solution/nsit/learn.py, tests/unit/test_learn.py, tests/e2e/scenarios/learn-typecheck-log.sh (new)
- PR #224: solution/nsit/claudemd.py, solution/nsit/facts.py, solution/nsit/stale.py, tests/unit/test_stale_values.py, tests/unit/test_stale.py, tests/e2e/scenarios/stale-agents-symlink.sh (new)
- this entry

## Where it stands

Waiting for them: PRs #222, #223, #224 and this worklog PR. Stopped, as asked.
