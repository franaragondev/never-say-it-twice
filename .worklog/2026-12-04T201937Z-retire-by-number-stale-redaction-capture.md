**Their words:**

> checked #11, every branch tip is in it, fine. merging #11 now, then #12 once it shows base main
>
> after that go ahead: delete the branches you listed, only the ones --merged origin/main shows. then the 4 in your order, line numbers, stale lines check, redaction, capture. capture doesnt merge before redaction

**What I did:**
- After they merged #11 and #12, `git branch -r --merged origin/main` listed the 10 old branches and nothing was unmerged. I deleted those 10 remotely and locally, plus the local copies of the landing, rename and empty retire branches. Only main is left.
- #13: the extractor gets their CLAUDE.md lines numbered and answers a number. Code checks the line is still the text shown (if lines moved, the single line with that text is used) and that the rule shares its subject (at least a third of the line's words). The DECISIONS entry is updated; I first wrote it a line too long and fixed it in a second commit.
- #14 to #16: the stale check, split in three to stay near 300 lines.
  - A line can be rewritten in place, the old one going to history.
  - `stale.py`: a path is gone only if git shows it deleted or renamed; a script only if package.json has scripts and not that one. All references gone: remove; only renamed: rewrite; partly gone or in a code block: flag.
  - It runs at SessionStart and writes nothing when nothing changes.
  - I ran it through a real `claude -p` session. It showed the notice cut off the commit hash, which I fixed.
- #17: redaction.
  - It covers key shapes (the kit's check list and more), assigned passwords, .env values, secret env vars, emails and home paths.
  - It runs in store.add, render and retired-line records, and again on save.
  - The tests run the kit's own check patterns over every file we write.
  - The first version tripped ./check with an example URL in a docstring, which I reworded.
  - #17 and the stale stack both changed claudemd.py and DECISIONS. I merged the stale stack into the redaction branch (a normal merge, conflicts resolved) and stacked #17 on #16, so capture can build on both.
- #18, #19: capture. A wide prefilter, then one haiku call (no tools, no settings, structured JSON, 25 s timeout) with recent turns, files, branches, our rules and their numbered lines, all scrubbed. Code checks every answer.
  - #19 wires it into UserPromptSubmit.
  - Scenario: sonnet 13/14 (52 s, about $0.21); haiku 11/14 and 10/14 (44 s, about $0.01).
  - What's left failing is blocking (haiku edits pricing in the replace-all step) and expiry.

**Files changed:** solution/nsit/claudemd.py, solution/nsit/render.py, solution/nsit/notify.py, solution/nsit/stale.py, solution/nsit/main.py, solution/nsit/redact.py, solution/nsit/store.py, solution/nsit/handedits.py, solution/nsit/capture.py, tests/unit/test_claudemd.py, tests/unit/test_notify.py, tests/unit/test_stale.py, tests/unit/test_session_start.py, tests/unit/test_redact.py, tests/unit/test_capture.py, tests/unit/test_prompt_hook.py, DECISIONS.md, this entry.

**Where it stands:** waiting for them: #13 to #19 open as one chain (#13 on main, each next one on the previous). I'll retarget each to main as its base merges. Next: blocking, then expiry.
