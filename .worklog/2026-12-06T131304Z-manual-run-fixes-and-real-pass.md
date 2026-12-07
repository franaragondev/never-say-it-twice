**Their words:**

[pasted: their manual-run report, about 30 lines, quoted below with private identifiers removed]

merged #104-#110. no-python trace: go with yours, dont write the trace when .claude/nsit doesnt exist yet

before the real-project run i did one by hand, ./try-plugin on a clone of a real project. one big hole and a few things a judge would see. these go first, then the automated real-project run

1. deny bypass, top priority. r5 is deny on [removed], this went through, PreToolUse "silent": [removed] macos sed -i '' with a newline inside the script. find which part breaks the parse (the empty '' suffix, the escaped newline, or both), repro as a unit test first, then fix. add every in-place form we can think of to the tests: -i '', -i.bak, -i -e, -E -i, gsed, perl -pi, multi-line scripts

2. SessionStart waits 25s on the model and times out every time, both sessions: "SessionStart message 25275ms model timeout", and it prints "capture is off (no answer in 25 s)". thats false, capture worked right after (UserPromptSubmit context 4-13s). a judge waits 25s per session and reads that the plugin is off. why is there a model call at SessionStart at all? if its a probe or parked messages it must not block startup, and one timeout must not say capture is off. find why it times out there and not in UserPromptSubmit (nested claude -p starting while the main one starts?)

3. i restated an existing written rule ("dont use npm run build to check things, use npm run test") and it said r1 "was broken (you corrected it: Ran npm run build as a routin…, 1× now)". claude never ran build. a remark that just restates an active rule is not a violation, count one only when the session actually ran it. that 1× then shows up in review and RULES.md

4. "leave the hero component alone until [removed] is merged, marina is redoing it" got "by": "Marina". marina is who redoes it, the person who said it is the author. by is always the person speaking, a name in the remark goes into why

5. first deny on the pnpm change was a sed -i on [removed], the message said "it changes .claude/nsit/, .claude/rules/nsit-/". wrong reason. the second deny was right (r1 line, /nsit:forget r1). the message has to name what it actually touches

6. written lines get cut mid-bullet. r2 r3 r4 are fragments because the bullet wraps over several lines in [removed], review flagged it itself. take the whole bullet with its continuation lines

7. RULES.md "Details of active rules" only has "r5: session [removed]". put why, by, date, until and the paths there, thats what a judge reads

each one as a failing test first, one PR each. then a real CLI pass on a clone of a real repo, and only then the automated real-project run

**What I did:**

- I fixed each item with a failing test first, one PR each:
  - #111: multi-line sed scripts and gsed.
  - #112: no model call at SessionStart; one timeout no longer says capture is off.
  - #114: a break counts only when the session did it.
  - #115: `by` is the speaker.
  - #116: a deny names what it actually touches.
  - #117: whole bullets and paragraphs.
  - #118: RULES.md details.
  - #119: no trace in a project we never wrote to.
- I found and fixed #113 along the way: "never edit X by hand" now forbids all of X.
- I stacked #115 on #113 and #117 on #112 and #113, with merge commits, because they touch the same lines. Each of those PRs says so.
- I did a real CLI pass, with `claude -p` sessions on a clone of a real Next.js project. I followed your safety setup:
  - no remote;
  - no env files, `.vercel` or local settings;
  - an `env -i` environment;
  - `node_modules` symlinked;
  - nothing that builds, seeds or deploys.
- The real pass found four more bugs, each now a PR with a failing test first:
  - #117 (extended): a wrapped plain paragraph became a fragment.
  - #120: who and when fell back to the git user and today on a symlinked CLAUDE.md.
  - #121: a section heading became a rule's text.
  - #122: a lift deny now says what each rule is, so Claude can tell the person.
- On the real ledger I fed the hook 12 in-place forms against the denied file. All 12 are denied with the fixes; on main, 5 got through (multi-line scripts and gsed).
- I ran the automated real-project run, items 1–8, on sonnet and on haiku, each on a fresh clone.
  - The first sonnet run lost three remarks. The model was shown only the first 300 files of about 1,300, so the hero file was never in the list and grounding refused the rule.
    - Fixed in #124. I first opened #123, but it named a component from the demo project, so I closed it for #124 with generic names.
  - The second run showed that a rule on a component's `.tsx` let the session edit its CSS module. Fixed in #125, stacked on #114.
  - The third run, on both models:
    - SessionStart takes 250–400 ms. The look of the person's lines runs in the background (14–30 s).
    - The build line from the person's file is kept whole and denies `npm run build`, quoting the line.
    - The component rule covers all its files and ends when its branch is merged.
    - Restating a rule counted no break.
    - `by` is the git user.
- An auto-mode check stopped one of my commands because a commit message quoted a heading from the demo project. I rewrote it with a generic example before anything was pushed.
- I deleted every clone at the end. The original project's `git status` is clean, and its `node_modules` is intact.

**Files changed:**

- On the PR branches: `solution/nsit/block.py`, `capture.py`, `claudemd.py`, `main.py`, `render.py`, `trace.py`, `written.py`, `solution/scripts/nsit-hook`, `DECISIONS.md`.
- Tests: `tests/unit/test_block.py`, `test_capture.py`, `test_claude_cannot_lift.py`, `test_prompt_hook.py`, `test_render.py`, `test_session_start.py`, `test_session_start_never_waits.py`, `test_trace.py`, `test_written.py`.
- This entry.

**Where it stands:** waiting for them.
- #111–#122, #124 and #125 are open. #123 is closed.
- They merge together cleanly locally, and every test passes on python 3.14 and 3.9.
- The old branch `fix/files-the-remark-names` still holds a demo-project component name in one commit. Deleting it is their call, since it isn't merged.
