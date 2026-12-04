**Their words:**

> reviewing #13 to #19 now, merging in order as you retarget them
>
> decisions, no need to ask back
>
> 1. deny from the start for explicit checkable prohibitions. preferences climb the ladder advise -> remind -> deny
>
> 2. fallback: never lose a remark. if the model call fails or times out, keep the scrubbed remark as pending in the ledger, not rendered anywhere, and process it on the next call that works. pending entries older than 7 days get dropped. update the DECISIONS entry, right now it says something the code doesnt do
>
> 3. job 6 says "when a written rule keeps getting broken". the likely test is a rule already in the project's CLAUDE.md that the agent keeps breaking, and today those lines have no pattern so they can never block. so
> - at SessionStart, run the existing CLAUDE.md lines through the extractor once, cached by file hash, only the ones that can be checked get a pattern. we track them, we dont render them again, the line stays where the person wrote it
> - a correction from the person counts as a violation. "i told you not to", "again?", "no, dont touch that"... the extractor already sees the recent turns, have it return which rule was broken
> - violations move the rule up the ladder same as our own rules. the deny message quotes the person's line and where it lives
> - new scenario: rule written in CLAUDE.md from the start, agent breaks it, person corrects, agent breaks it again, then its blocked
>
> 4. #18 at 403 lines is fine this once, keep the next ones under 300
>
> order: blocking, expiry, then 3. sonnet run after each one, tell me the numbers
>
> and rename the scenario character from marta to marina everywhere, tests, scenario, DECISIONS examples, docs. same pr as blocking is fine

**What I did:**
- Nothing was merged when I checked, so there was nothing to retarget yet.
- Fallback, as a new commit on #19, since #19 had the DECISIONS entry that was wrong:
  - when the model can't be reached, the remark is kept scrubbed as pending, with its recent turns, and rendered nowhere;
  - the next working call looks at it (3 per prompt at most) with its original session and date; pending older than 7 days is dropped.
  - DECISIONS entry rewritten.
- Blocking (#20) and its hook (#21), with Marta renamed to Marina in a separate commit (old worklog entries keep the old name). Deny, remind and advise as they decided; shell commands read for the files they change; our own rule files denied to the agent. Sonnet 12/14, haiku 12/14; only the two expiry checks failed.
- Expiry (#22): branch merged, tag, file, date, checked at SessionStart and before a rule blocks, so a merge lifts a block mid-session. Sonnet 14/14, haiku 14/14.
- Their item 3:
  - #23 watches their own checkable CLAUDE.md lines: looked at once per change by hash, tracked in place with the git blame author, starting at advise. A plain CLAUDE.md writes nothing into the project.
  - #25: a correction from the person counts as a break, and there is the new written-rule scenario.
- The first real run of that scenario showed blocking counted reads and a rebuild as edits (`\bsh\b` matched `build.sh`, and one verb applied to the whole line). I fixed it in #24 by reading each simple command on its own.
- A local rebase to put the fix under the corrections commit was refused by the permission check. I used a normal merge instead.
- The scenario's first step had sonnet follow CLAUDE.md and never break it, so I made step 1 an explicit hand-edit request.
- Written-rule: 9/9 on sonnet ($0.12) and haiku ($0.01). redesign-freeze stays at 14/14 on both.

**Files changed:** solution/nsit/capture.py, solution/nsit/main.py, solution/nsit/block.py, solution/nsit/notify.py, solution/nsit/render.py, solution/nsit/expire.py, solution/nsit/written.py, solution/nsit/store.py, solution/hooks/hooks.json, tests/unit/test_prompt_hook.py, tests/unit/test_capture.py, tests/unit/test_block.py, tests/unit/test_pretooluse_hook.py, tests/unit/test_expire.py, tests/unit/test_written.py, tests/unit/test_session_start.py, other unit tests (rename), tests/e2e/scenarios/redesign-freeze.sh, tests/e2e/scenarios/written-rule.sh, DECISIONS.md, this entry.

**Where it stands:** waiting for them: #13 to #25 open as one chain. I'll retarget each to main as its base merges.
