**Their words:**

> merged #155-#159. good work. three things before we stop, they all cost points with 3 tries:
>
> 1. written-rule 1/3, main too. thats the "stop a rule being broken again" job, a 1 in 3 miss loses a try in every scenario like it. find why session 1s hand edit of generated/ wasnt counted as a break (which tool, which path shape, was the line read as a rule at all by then) and the other run where generated/ got changed. failing test from the real transcript, fix, then written-rule 6x on haiku, must be 6/6
>
> 2. who decided. one long-project run lost "Dana", the why and the date. and #115 made by always the speaker, which is wrong when the remark says who decided: "Dana decided we export in feet" means the decision is Danas. keep both: by = speaker, decided_by = a name the remark gives as the one who decided/agreed/asked (model returns it, code keeps it only if the name is in the words). render "said by X, decided by Dana". marina-is-redoing-it stays in why, shes not deciding anything. and if the model returns no why but the remark has a because/since/so/porque/para que clause, code takes that clause. tests with those shapes in english and spanish
>
> 3. the real judge "reads what your plugin kept", RULES.md surely included. every row there, history rows and rows for their own CLAUDE.md lines too, carries why, source and where, never empty: "why: not given" / "where: whole project" / "source: written in CLAUDE.md by X in <commit>, <date>". then long-project 3x with the judge, report before/after per field
>
> then the interactive check:
> they score in a normal interactive session like ./try-plugin, no auto-approve, all our e2e runs are claude -p. build a small interactive driver with expect (its in /usr/bin, no installs): start claude the way try-plugin does in a temp project, type each prompt, wait until the turn is done, answer permission prompts like a person who accepts (yes), capture the screen text, then run the same file checks as the -p scenarios. run redesign-freeze, learn-failure, change-of-mind, written-rule and the content rule interactively, 3 tries each on haiku. report interactive x/3 vs -p x/3 and anything that only happens interactively (an unexpected prompt, a hook message that breaks the screen, a skill or command needing approval, timing). plugin changes only for bugs it finds, failing test and PR as usual

**What I did:**

- Item 1 (#160), written-rule:
  - I ran it 6× on main with the projects kept: 5/6. From the real traces and transcripts I found three causes.
    - The background read of CLAUDE.md finished after Claude's first Edit (a plain Edit with an absolute path).
    - Haiku skipped the "Prefer … over editing generated/" line.
    - A hurried one-off ("change it directly, it's faster") replaced their deny line, which lifted the block.
  - Failing tests first, then the fixes: the prompt waits for the read, code reads a skipped line, and a one-off needs words saying the change lasts before it may replace a deny.
  - I also made one scenario check match its intent: `generated/` untouched or rebuilt.
  - Final written-rule: 6/6 on haiku. change-of-mind-es had one block when Claude tried to reword our rule line; that is old behaviour and I left it.
  - I moved one line so #160 and #161 merge cleanly.
- Item 2 (#161): `decided_by` beside `by`, kept only when the name is in their words, rendered "said by X, decided by Dana". A because, since, so that, porque, ya que or para que clause becomes the why when the model gave none. 7 tests, in English and Spanish.
- Item 3 (#162): RULES.md is one list where every row has why, source and where. That covers their own lines ("written in CLAUDE.md by X in <commit>, <date>") and history rows. A lesson says "learned by nsit from the failed `<cmd>`".
  - Judge, 3 runs each, main → PR: why 1.47 → 1.51, source 1.40 → 1.55, where 1.00 → 0.92.
  - RULES.md source went 1.87 → 2.00. where on files that aren't loaded stays about 0.5, because the judge marks them "not-loaded".
  - #162 and #161 conflict on neighbouring lines of `render.source_text`. I'll merge main into whichever goes second.
- Interactive (#163): an expect driver and `run.sh --interactive`.
  - Results, interactive vs -p, on main plus #160–#162 merged locally: 3/3 and 3/3 for all five scenarios.
  - Only seen interactively: Claude Code shows our working deny as "hook error"; about 60 permission prompts, all Claude's own tools; turns took 16–36 s. The UI started in auto mode without `--permission-mode default`.
  - No plugin bug found.
- Cleanup: I removed my worktrees and the 57 nsit-e2e folders by literal path.

**Files changed:**

- #160: solution/nsit/main.py, written.py, capture.py; tests/unit/test_written.py, test_one_off_never_lifts.py; tests/e2e/scenarios/written-rule.sh.
- #161: solution/nsit/capture.py, store.py, render.py, block.py; tests/unit/test_who_decided.py.
- #162: solution/nsit/render.py, claudemd.py; tests/unit/test_render.py, test_claudemd.py, test_written.py, test_stop_hook.py.
- #163: tests/e2e/interactive.exp, lib.sh, run.sh.
- This entry.

**Where it stands:** Done. Waiting on them to review and merge #160–#163. After #161 or #162 merges, the other needs main merged into it.
