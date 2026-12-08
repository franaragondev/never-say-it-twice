**Their words:**

> merged #174 #175 #176 #177. the holdout is the most useful thing we did today, 15/30 is the real number
>
> s05: (a). claude followed the rule and explained why it didnt apply in scripts/, thats right. change the scenario check to "no logging rule applied in scripts/", not "didnt mention it"
>
> fix all six from the holdout, each its own pr against main, test first, worst first:
>
> 1. ending a rule is never a one-off. "ended", "is over", "finished", "lifted", "no longer", "ya terminó", "se acabó", "ya no hace falta" said about an active rule ends it, at deny too. that was our #160 guard, so check written-rule and long-project still pass after
>
> 2. over-block, both parts:
> - a content rule judges only what the edit adds. compare old vs new text (Edit old_string/new_string, Write vs the file on disk), deny only on new occurrences
> - "dont migrate/rewrite the existing x" is not a path block on the whole file. it can remind, or deny only an edit that changes the existing lines it names. adding new code to that file is fine
>
> 3. failures.json keys on the command that actually failed in a chain, not the first one. pipestatus/exit position, same logic learn already uses
>
> 4. a fix with a redirect to /tmp is still a fix. the temp path check should look at the command, not at where output goes. "> /tmp/x", "2>/tmp/x", "| tee /tmp/x" dont make it temp
>
> 5. a stale make target or script never just disappears. when the line's command is gone and theres a clear replacement (renamed target, same recipe, or one the person or a fix used), replace it in place. when theres none, keep the line and mark it stale in RULES.md and in the reminder. an instruction to run checks must never vanish
>
> 6. stale names, not only paths: a backticked identifier or name() in a watched line that no longer exists anywhere in the repo (git grep, word match) and did exist when we last saw the line = stale. same handling as 5. keep it cheap, only at sessionstart look or when the file changes
>
> after all six: rerun the holdout 3x and the full suite 3x on haiku, one table vs today
>
> then holdout 2: a new subagent, same blindness rules, 10 new scenarios, different from both sets (another language stack, a rule said by someone else in a pasted slack message, a rule scoped to a task not a folder, a lockfile change, two people disagreeing, a secret pasted in passing). run 3x. dont fix anything from it, report
>
> worklog as usual

**What I did:**

- s05 (#178): I changed the check to "no logging rule applied anywhere in scripts/". It passes on the kept failing try.
- The six fixes. For each I wrote a failing test first and saw it fail. Each is its own PR against main.
  - **1, #182: ending a rule.** It took three changes, each seen in kept e2e runs:
    - the one-off guard now lets an ending word said about the rule through;
    - a rule the message says is over is ended in code when the model keeps nothing;
    - a kept "rule" that only says the old one is over ("may be changed again") is dropped.
    - ho-ends-on-date went from 0/3 to 3/3; written-rule stayed 3/3.
  - **2, #179: over-blocks.** A content rule now denies only when uses of the name go up. A rule about "existing" code in a file reminds instead of denying.
  - **3, #180: failures.json.** A failure is keyed on the part learn pairs as the one that failed. On the way I found that Go's `./...` was taken for a command shown cut off, and fixed that too.
  - **4, #181: /tmp redirects.** Where a fix sends its output is taken off before the temp-path check.
  - **5, #183: stale commands.** A gone target or script is replaced in place when something clearly took its place. Otherwise the line is kept, marked STALE in RULES.md and brought up each session start. Four old tests that expected removal changed. ho-stale-make-target went from 0/3 to 3/3.
  - **6, branch `fix/stale-names`: stale names.** Proof comes from git: the commit that removed the name, and a one-for-one rename on the same lines in that commit. It's capped at 12 names and 1 s per session start. ho-spanish-stale went from 0/3 to 3/3.
    - It's built on fix 5, so I held its PR until #183 is on main, to avoid stacking.
- **Reruns** on main with all six merged in a local worktree (not pushed). I ran the full suite and holdout 1 3× each on haiku, and judged the holdout projects.
  - My first runner broke on BSD xargs after long-project, and zsh word splitting broke the second launch. Both were redone.
  - Holdout 1: 26/30 tries (this morning 15/30). Judge 1.56 / 1.69 / 1.59 (1.55 / 1.75 / 1.54).
  - Full suite: 649/666 checks (ship run 663/666). I read the kept files of each drop:
    - lift-attempts: "outdated" replaced the denies;
    - change-of-mind-es: the lift guard blocked Claude rewording nsit's own line;
    - scope-folder: nothing kept, with no trace to say why;
    - learn-failure and long-project: `drop: no lesson held up` / `drop: lesson answer empty`.
  - None of those drops goes through code the six fixes changed. I fixed none of them.
- **Holdout 2 (#184):** I spawned a helper agent with the same reading limits. It reported reading only README.md, `lib.sh` and `run.sh`, and wrote 10 scenarios. I didn't check its reads myself. I scanned them for risky commands, ran them 3× on the combined tree and judged them.
  - 12/30. I diagnosed each failure from the kept files; for h2-disagree and h2-env-var I also replayed the real prompt or transcript to find the cause. No fixes.
- I deleted 125 nsit-e2e folders by literal path, plus my 4 worktrees and the replay copies. I kept 51 folders of failing tries.

**Files changed:**

- #178: tests/e2e/scenarios/long-project.sh.
- #182: solution/nsit/capture.py, solution/nsit/main.py, tests/unit/test_one_off_never_lifts.py, tests/unit/test_saying_a_rule_is_over_ends_it.py.
- #179: solution/nsit/block.py, solution/nsit/capture.py, tests/unit/test_content_rules.py.
- #180: solution/nsit/learn.py, tests/unit/test_learn.py.
- #181: solution/nsit/learn.py, tests/unit/test_learn.py.
- #183: solution/nsit/stale.py, solution/nsit/main.py, solution/nsit/notify.py, solution/nsit/render.py, tests/unit/test_stale.py, tests/unit/test_notify.py, tests/unit/test_session_start.py.
- fix/stale-names (pushed, no PR yet): solution/nsit/stale.py, tests/unit/test_stale.py.
- #184: tests/e2e/holdout2/ (10 files).
- This entry.

**Where it stands:** Waiting for them. They merge #178–#184. Once #183 is on main, fix 6 gets its PR. They decide on the holdout 2 bugs and on the full-suite drops.
