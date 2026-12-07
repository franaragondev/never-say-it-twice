**Their words:**

[pasted: their next instructions, about 20 lines, quoted below]

merged #111-#116, github says #117 conflicts with main (merges clean locally, its the stacking). merge main into fix/whole-bullet with a merge commit, no rebase, push, rerun unit + hook tests, and do the same for any of #118-#126 that github shows as conflicting after that. tell me when all are green and mergeable and i finish the merge in number order

then, one PR each, failing test first:

1. why must never be the models filler. "The user stated it as a standing requirement for that folder" scores nothing and looks invented. why comes from the persons words or the failure. if they gave no reason, leave it empty and render "why: not given". validate it in code, drop any why that just describes the remark itself

2. scope cant be luck. sonnet left the data-folder rule unscoped one run out of two. if the remark names a path or folder that exists in the repo and the model returns no paths, code adds them. same check for written lines

3. replacing a line of theirs: rewrite it in place, in its own section, with our marker at the end, not delete + add to our block at the bottom. the old text goes to RULES.md history like now. a reader of quality gates must still see how tests run. keep the limits we already have on editing their CLAUDE.md, and hand edits still taken in via hash

4. #112 background read of CLAUDE.md: make sure it locks rules.json against the hooks while it writes, and that it never leaves a process behind if the session ends first. test both

delete fix/files-the-remark-names, its my own project, fine

then a last real CLI pass, haiku and sonnet, on a clone, same 8 items

(and in a question I asked: "Bounded, then gone (Recommended)")

**What I did:**

- **Getting #117–#126 mergeable:**
  - I merged main into `fix/whole-bullet` (#117) with a merge commit and pushed it. Then I merged the updated #117 into #121, which is stacked on it.
  - Unit and hook tests pass on python 3.14 and 3.9.
  - GitHub showed all nine open PRs as mergeable. Merging them locally on top of main in number order, each merge was clean and the tests passed.
- I deleted `fix/files-the-remark-names` locally and on GitHub, as they said.
- I fixed each of their four items with a failing test first, one PR each:
  - **#127:** a why with more than one word the person didn't use is dropped, and empty renders "why: not given". The "said in session" fallback is gone.
  - **#128:** a path the rule names as its place, and that exists, becomes its scope when the model gave none. A written line forbidding edits to an existing folder gets it as its block path.
  - **#129:** a rule that replaces their line is written in its place. It's kept current, hand edits are taken in by hash, Claude can't reword it, and their line comes back when the rule ends.
  - **#130:** every model call runs in its own process group, killed whole on timeout. The background look drops an answer about lines that changed meanwhile. A test proves it already waited for the ledger lock.
- I asked them about item 4's trade-off (stopping the look when the session ends means short `claude -p` sessions never finish it). They chose "bounded, then gone".
- I moved #128's test so it no longer collided with #127's in the same file.
- **The last real CLI pass,** sonnet and haiku in parallel on fresh safe clones, items 1–8:
  - The first pass showed the model's filler why still getting through: file and branch names had supplied its words. I fixed that on #127 (the why is checked against the message and turns only), with the test reproducing it first.
  - Then I ran both models again:
    - SessionStart takes 245–390 ms, and no process was left behind.
    - The build deny quotes their line.
    - Sonnet's sed on the hero CSS module was denied by the hook.
    - The hero rule ended at the merge.
    - The tests line was rewritten in place.
    - Every why was their words or empty.
    - The data-folder rule was scoped on both models.
- I deleted every clone. The original project is untouched: clean `git status`, `node_modules` intact.

**Files changed:**

- `solution/nsit/capture.py`, `claudemd.py`, `render.py`, `handedits.py`, `block.py`, `main.py`, `notify.py`, `written.py`, `DECISIONS.md`.
- Tests: `tests/unit/test_prompt_hook.py`, `test_written.py`, `test_render.py`, `test_capture.py`, `test_claudemd.py`, `test_notify.py`, `test_session_start_never_waits.py`.
- This entry.

**Where it stands:** waiting for them. #117–#126 and #127–#130 are open and mergeable. #127–#130 are based on main plus #117–#126, so they come after those in number order.
