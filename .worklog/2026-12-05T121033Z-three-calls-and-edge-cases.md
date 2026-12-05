**Their words:**

merging #52 to #56 in order now, README still last

three calls on the new findings

1. runner lesson: the other segments of the same call are fix candidates too, not only the calls after it. code still checks the pattern matches the failing segment and not the fix

2. preference that climbs to deny: right that it blocks, job 6 asks for it, but nothing visible says so. our block gets one line pointing at their line, not repeating it: "enforces CLAUDE.md L7, blocks since 2026-12-05 after 2 breaks". their line stays untouched

3. over-block: deny only when the pattern covers exactly what was prohibited. "leave the column order alone" in export.py is part of a file, so it becomes a reminder when editing that file, never a deny. extractor says whether the pattern covers the whole prohibition, code decides. unit test with this exact case. an over-block in their run looks worse than a missed one

then stop fine tuning. rest of today is edge cases, one scenario each, 1x haiku: empty folder, no git, manual permission mode with nobody approving, a 300 line CLAUDE.md, two sessions writing at the same time, no python3. report what breaks before fixing

**What I did:**

No helper agents. I did all of it myself and ran every test mentioned here.

- **PR #57 (call 1):**
  - The other parts of the same call are fix candidates. The failing part is the one whose program name the error lines mention.
  - The unit test uses the scenario's exact call.
  - Real haiku, 3 runs: 2 lessons (both replace L4), 1 declined.
- **PR #58 (call 2):**
  - When one of their lines climbs to deny, our block gets a pointer line: "Enforces CLAUDE.md L3, blocks since … after 2 breaks". Hand-edit reading skips it.
  - written-rule: 15/15 with a new check for that line.
- **PR #60 (call 3):**
  - The extractor gives `covers_all`. Part of a file reminds, never counts or climbs, never denies.
  - My first version also froze preferences, which broke written-rule's ladder. I narrowed it to prohibitions.
  - I also use the "where" file as the reminder trigger.
  - Real haiku extraction, 3× each: column order → remind 3/3; the freeze → deny 3/3; a folder ban → deny 3/3.
  - Scenarios: redesign-freeze 14/14, written-rule 14/14. long-project 39/45: the column order was reminded 4× and kept. The fails are the runner lesson, which isn't on that branch, and one empty answer.
  - DECISIONS ladder entry updated.
- **PR #59 (edge cases, against main):**
  - Six scenarios: 55/57.
  - Manual mode breaks: permission refusals are learned as "keeps failing", which puts a remind block on the very command the person asked for. Not fixed.
  - My 300-line generator first wrote 243 lines. I fixed it and reran: 9/9.
  - Added crash logging for e2e only.
- **Also found, not fixed:** on main, the Spanish "metres now" remark keeps no rule 1 time in 3. long-project's s08 "new decision is kept" check can pass falsely, because the feet rule's why mentions metres.
- Removed the edge worktree.

**Files changed:**

- solution/nsit/learn.py, tests/unit/test_learn.py (#57)
- solution/nsit/block.py, solution/nsit/render.py, solution/nsit/handedits.py, tests/unit/test_render.py, tests/e2e/scenarios/written-rule.sh (#58)
- solution/nsit/capture.py, solution/nsit/written.py, solution/nsit/store.py, solution/nsit/block.py, solution/nsit/main.py, tests/unit/test_capture.py, tests/unit/test_written.py, tests/unit/test_prompt_hook.py, DECISIONS.md (#60)
- solution/nsit/main.py, tests/e2e/lib.sh, tests/e2e/scenarios/edge-*.sh (#59)
- this entry

**Where it stands:**

Waiting for the person. PRs #57, #58, #60 and #59 are open, and README #50 goes last. The manual-mode refusal bug is reported, not fixed.
