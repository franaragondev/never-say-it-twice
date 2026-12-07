**Their words:**

> merged #162 #166 #167 #163 #168. all on main now
>
> one small thing before the ship run. the judge reads failures.json as kept entries and scores them 0/1/0. its ours, so make it score like everything else:
> - drop a failure record once its paired with a fix and the lesson is written. the lesson is the real entry, the record is just scaffolding
> - unpaired records that stay get the same three things, short: why its kept (waiting to pair with a fix), source (the failed command, session, date), where (that command in this repo)
> - never any output text in there that the secret guard didnt pass, same as now
> test first, one pr
>
> dont touch the projects own CLAUDE.md lines to please the judge. we didnt keep them, we dont rewrite them
>
> then the ship run on main: all scenarios 3x on haiku, long-project 3x with the fixed judge. one table vs the last run, per scenario and per field. if anything drops vs last run, show me the kept files of that run before fixing anything
>
> after that, code freeze

**What I did:**

- failures.json (#169): I read the judge's own reports. Three of the four records it scored 0/1/0 came from `learn.signature` keeping the shell around a command ("sh tools/runtests.sh; echo", "cd <temp path> &&", "cat x.py &&"). So the lesson for `sh tools/runtests.sh` never matched its record and the record stayed.
  - Failing tests first. Then `signature` takes the first real part of a command, so the existing drop works once the lesson is written.
  - A record still waiting says why, source (command, session, date) and where. `error` still comes only through the secret guard.
  - I didn't touch the project's own CLAUDE.md lines.
- Ship run: I ran #169's branch tip, which is current main plus #169. All 21 scenarios ran 3× on haiku, and long-project 3× with the fixed judge, on Claude Code 2.1.337.
  - Scenarios: 663/666, against 650/666 last run. No scenario dropped: learn-failure went 2/3 → 3/3, written-rule 1/3 → 3/3, long-project stayed 2/3.
  - The long-project miss is now s08: capture kept nothing for the lasting Spanish switch to metres, with no skip note in the trace. Plus s05's scope answer, seen in both runs. I didn't fix it, because of the freeze. I kept that run's folder to look at.
  - Judge: why 1.47 → 1.51, source 1.49 → 1.57, where 1.65 → 1.75. failures.json had no entries left in any run.
- I removed my worktree and 65 nsit-e2e folders by literal path.

**Files changed:**

- #169: solution/nsit/learn.py, tests/unit/test_learn.py.
- This entry.

**Where it stands:** Waiting for them to merge #169. The numbers above are from its tree. After that, code freeze. The s08 miss is open for them to decide on.
