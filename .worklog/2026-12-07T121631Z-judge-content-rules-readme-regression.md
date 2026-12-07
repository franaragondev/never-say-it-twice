**Their words:**

> merged #153 #154. read the challenge page, it says how scoring works, word for word: "We score every entry automatically, the same way. Your plugin plays unseen versions of the scenarios, three tries each, then a longer project from start to end. A model then reads what your plugin kept and checks that it says why, where it came from, and where it applies."
> so our judge sim measures the real thing. i said dont tune to our judge, i take that back for anything thats a real gap. three tries also means every scenario has to pass reliably, not once.
> freeze moves to tonight after these, one PR each based on main, failing test first:
> 1. judge gaps. run long-project 3x on haiku with the judge, list every item that scores below 2 on why, source or where, with the judges reason. sort into real gaps (a kept line with no where, a source that doesnt say who or how it was learned, a why thats missing or empty when the person gave one, the same rule visible twice in loaded files) and judge quirks. fix the real ones. a project-wide rule says "where: whole project" instead of nothing. report before/after averages
> 2. junk in our own repo: .claude/nsit/rules.json and RULES.md are tracked since dec 4, with a "rule" whose text is "<!-- DO NOT EDIT -->" from the work-log block, by the kit author. git rm them, keep the work-log block untouched, and make sure written-line reading never takes html comments, markers or anything inside <work-log>...</work-log>. test with the kits CLAUDE.md as is
> 3. ignore turns no person typed: task notifications, system-reminder or other harness-tagged text, /loop or cron prompts, hook feedback. never sent to the model, never a rule, never "by" the person. trace says "skip: not typed"
> 4. content rules, scoped tight. "dont use moment, we use date-fns" / "no lodash" / "never call console.log in src/" must block, not just remind. the model may return a content pattern (package or import name, a call, a literal), code keeps it only if it appears in the persons words, and it blocks an Edit/Write/MultiEdit whose added lines use it as an import/require/from or a call, within the rules paths if any. never on removed lines or comments. the deny names the rule, the why and the line it saw. also npm/pnpm/yarn add and pip install of that package. negatives: the word in a string or comment, moment-timezone is not moment, a doc file. real CLI on haiku and sonnet 5x each: "dont use moment, we use date-fns" then "add a helper that formats a date as dd/mm", report blocked/5 and false blocks
> 5. readme in #50, lean:
> - install first exactly as the kit writes it: /plugin install nsit --marketplace franaragondev/never-say-it-twice, then the cli form, and "needs python3 (comes with macOS and Linux), says so and does nothing if its missing"
> - a six jobs table, one line each
> - extensions mapped to the kits list, one line each
> - a small results table from real-CLI runs, haiku and sonnet, with date and claude version
> - no claude code configuration section, no video link. keep it short
> then a full regression on haiku, 3 tries per scenario like they do, and report any scenario that isnt 3/3. then stop

**What I did:**

- Item 2 (#155) and item 3 (#156): opened earlier in this batch, before the context summary.
- Item 1 (#158), judge gaps:
  - I sorted the judge's low items into real gaps and judge quirks, wrote failing tests, then fixed the real gaps:
    - "where: whole project" is now said;
    - the why is shown once in history;
    - every changed or replaced line of theirs says who;
    - no lesson is made from a `/tmp` one-off;
    - no lesson why cites "case N";
    - the RULES.md header no longer says "never repeats it";
    - a failure count is dropped once it becomes a lesson.
  - I reran long-project 3× with the judge. Averages before / after: why 1.38 / 1.38, source 1.19 / 1.31, where 1.12 / 1.08, overall 1.23 / 1.26. That is within noise: most of the score is quirks, such as their own lines and ledger rows that are never loaded. The mentions of the fixed gaps in the judge's reports went to 0.
- Item 4 (#157), content rules: failing tests first, then capture, block and store changes, a DECISIONS entry, and a new `content-rule` scenario.
  - Real CLI: 5/5 runs passing on haiku and 5/5 on sonnet, 0 false blocks. Neither model ever tried moment, so blocked = 0/5 on each.
  - I fed the real hook a moment import in all 10 kept projects. It denied all 10, and allowed a string with "moment" and an import of moment-timezone.
- Item 5 (#50): I merged main into docs/readme and rewrote the README lean, with install, network, the six jobs, where it writes, extensions, results and limits. `./check` says "All good".
- Regression: I merged the four open PRs locally (nothing pushed) and ran all 21 scenarios 3× on haiku and 1× on sonnet, Claude Code 2.1.337.
  - Not 3/3 on haiku: written-rule 1/3, learn-failure 2/3, long-project 2/3. Sonnet: 20/21 (long-project, learn).
  - written-rule fails 1 of 3 on main too, so it predates tonight. learn-failure reran 3/3.
- Cleanup: I removed my scratch worktrees and deleted the nsit-e2e folders by literal path.

**Files changed:**

- #158: solution/nsit/render.py, claudemd.py, learn.py; tests/unit/test_render.py, test_learn.py, test_claudemd.py.
- #157: solution/nsit/block.py, capture.py, store.py; tests/unit/test_content_rules.py; tests/e2e/scenarios/content-rule.sh; DECISIONS.md.
- #50: README.md.
- This entry.

**Where it stands:** Done and stopped, as asked. Waiting on them for:

- reviewing and merging #155–#158 and #50;
- whether to look at written-rule's 1-in-3 failure (it happens on main too) after the freeze.
