**Their words:**

> merged #160 #161 #164. good work, the interactive results are what i wanted to see
>
> #162: merge main into it, fix the render.py conflict, tell me when its clean and ill merge
>
> then four things, small:
>
> 1. the judge sim is scoring the wrong thing on where. the real one "checks that it says why, where it came from, and where it applies". it doesnt care if claude loads the file. so a RULES.md row that says "applies to src/components/hero/**" is a 2, loaded or not. change the sim prompt to match that sentence, nothing more, and rerun the before/after table on long-project. i dont want to tune against a sim that measures something else
>
> 2. the 15s wait on the first prompt. confirm it only waits when CLAUDE.md changed since the last read (hash or mtime vs the ledger). a second session on an unchanged CLAUDE.md must not wait at all. show me the trace timing for session 2 of written-rule
>
> 3. after #162 is on main: full regression, all scenarios, 3 tries on haiku, plus long-project 3x with the fixed judge. one table vs the last run. this is the number we ship with
>
> 4. the deny reason is the first thing a person reads, and claude code labels it "hook error". make the reason's first line read clearly as a block not a crash, like "nsit: blocked on purpose by rule r3 (leave the hero alone, said by fran). to lift it: /nsit:forget r3". keep it short
>
> after that we freeze code. only real bugs from now on. tomorrow is readme, video, public repo

**What I did:**

- #162: I merged main into it (no rebase). The `render.source_text` conflict kept both sides: "written in CLAUDE.md by X" and "said by X, decided by Y". 378 unit tests and the hook tests pass, and GitHub says MERGEABLE / CLEAN.
- Item 1 (#167): I changed only the scope bullet of `tests/judge/judge-prompt.md`: where it applies, loaded or not. Then I ran long-project 3× with the fixed judge, before and after #162.
  - Overall why / source / where: before 1.40 / 1.36 / 1.60, after 1.47 / 1.49 / 1.65.
  - RULES.md rows, after: 1.92 / 2.00 / 2.00.
- Item 2 (#165): I read the code. The prompt waits only while a background read's marker exists, and that read starts only when `written.due()` sees a new CLAUDE.md hash.
  - A real written-rule trace: session 2's SessionStart took 34 ms and started no look, and its UserPromptSubmit took 3.6 s, which is capture's model call. There was one `nsit-look` in the whole run.
  - I added a test that locks this in. I checked it fails with the hash check removed and passes restored.
- Item 4 (#166): failing tests first. Then the deny reason's first line became "nsit: blocked on purpose by rule r1 ("…", said by X). To lift it: /nsit:forget r1", with the detail on the next line. On a real interactive screen it shows like that.
- Item 3 is not started: it waits for #162 on main.
- I removed my worktrees and 8 nsit-e2e folders by literal path.

**Files changed:**

- #162: solution/nsit/render.py (merge).
- #165: tests/unit/test_session_start_never_waits.py.
- #166: solution/nsit/block.py, tests/unit/test_pretooluse_hook.py, tests/unit/test_written.py.
- #167: tests/judge/judge-prompt.md.
- This entry.

**Where it stands:** Waiting for them. #162 is clean to merge. #165, #166 and #167 are open. The full regression (item 3) runs once #162 is on main, ideally with #166 and #167 too.
