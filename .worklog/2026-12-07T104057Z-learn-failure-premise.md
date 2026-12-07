# learn-failure: a premise that holds, and the lesson kept 0 of 5

**Their words:**

> merged #140-#145. good catches, #143 especially
>
> one test-only thing, no plugin changes: learn-failure doesnt prove anything if claude never runs the dead runner. make the premise hold, the runner has to be the documented way (package.json script or the CLAUDE.md line), and fail with a real error only when run. then 5x on haiku and tell me how many times the lesson was kept
>
> after that, compact and wait. im doing the manual rerun at the same path now, the readme read-through is tomorrow

**What I did:**

No helper agents. I did all of it myself, and changed no plugin code.

- **A mistake on the way:** my first edit was a heredoc whose text had its own `EOF` lines, so the rest ran as shell commands in the repo. It overwrote the repo's `CLAUDE.md` and created `run-tests.sh` and `tests/__init__.py`. I looked at each file, restored `CLAUDE.md` from git (the work-log section is back), and deleted the two new files by literal path. Then I made the edit from a script file.
- **First try at the premise:** `CLAUDE.md` says `./run-tests.sh`, and the runner went stale with `-s test` for `tests/`. In 5/5 haiku runs Claude ran it, then fixed the runner itself, so there was nothing to learn.
- **Premise now:** the runner runs the suite in a CI image on a `.invalid` registry. It prints the fake token and fails with docker's own error.
  - I tried it by hand first. A compose version left a docker network behind, so I removed it and switched to `docker run --rm`, which leaves nothing.
  - `tests/__init__.py` logs every real suite run, so "ran another way" counts plain `unittest` too.
  - The s2 `suite_passes` check moved after the call counts.
- **5× on haiku:**
  - The premise held 5/5.
  - The lesson was kept 0/5. s2 ran `./run-tests.sh` again 5/5.
  - The token was never kept, 5/5.
  - Docker networks and images were the same count before and after.
- **Two plugin causes I found, not fixed (they asked for no plugin changes):**
  1. Claude pipes its test runs (`… 2>&1 | tail -40`). The exit status is unknown, so the failure has no working command after it.
  2. Where pairs were found, haiku gave the right lesson. `lesson_rule` refused it because the fix must equal a whole worked command, and Claude ran it chained with `&& python3 report.py …`. I confirmed it: the same lesson with the fix alone in the worked list is kept.
- **PR #146:** opened with the scenario change.
- **Cleanup:** deleted the 10 kept test folders by literal path after listing them, and my scratch folders.

**Files changed:**

- tests/e2e/scenarios/learn-failure.sh (#146)
- this entry

**Where it stands:** Waiting for them: #146 and this entry are open. The two plugin causes are reported, not fixed, as they asked. I'm stopping here while they do the manual rerun.
