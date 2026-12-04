**Their words:**

your four additions are all fine, keep them

DECISIONS at 146 is too close. compress now to ~110, merge related entries, same 4 line cap. we still need room for whats left

im not merging #45 to #48 until i see the tables. if the reruns show a regression, report it, dont fix it tonight

while they run, start a README draft as its own pr off main: what it does, one command install, what it writes where (each file, whos it for, loaded or not), the one model call and what it sends, the injection defense, what never gets stored, how to undo (/nsit:forget, /nsit:review). short, plain. it gets finished tuesday

when the tables are done, judge sim on everything, same format as last time plus a column with the previous score so i see the change. then stop, no fixes, no merges. ill read it in the morning

**What I did:**

No helper agents. I did all of this myself.

- **DECISIONS.md:** compressed it from 146 to 87 lines, 29 entries merged into 17. Each entry stays at most 4 lines; I checked that with awk.
  - It's on its own branch stacked on #48, because #45–#48 each add an entry: PR #49.
  - I created that branch from the checkout the reruns use. That leaves the code files untouched.
- **README draft:** PR #50, a draft based on main, written in a separate worktree in the scratchpad so the running scenarios' checkout stayed put.
  - It covers what it does, the install, a table of the files it writes, the model call and what it sends, the injection defense, what is never stored, and undo.
  - I read the code to confirm one point before writing it: the text sent to the model is not scrubbed before the call, only before storing. The README says so, and the PR flags it.
  - `./check` on that branch: the README line passes.
- **Reruns:** still running (haiku on long-project). Sonnet and the judge come after. No fixes and no merges.

**Files changed:**

- DECISIONS.md (branch docs/decisions-compress)
- README.md (branch docs/readme)
- this entry

**Where it stands:**

Not finished. The reruns are still running; the judge simulation and the tables come when they end. PRs #45–#50 are open, waiting for the person.
