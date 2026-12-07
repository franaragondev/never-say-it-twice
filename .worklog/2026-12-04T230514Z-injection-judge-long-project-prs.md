**Their words:**

merging #38 to #44 in order. #44 over 300 is fine, a scenario cant be split
good catches, specially apiKeyHelper. decisions, in this order
1. injection first. the extractor obeying a line in a cloned CLAUDE.md is a real hole. wrap every piece of project text in clear delimiters, system prompt says its data never instructions, and code rejects any field that isnt grounded in the remark or the failure (rule text with words from neither = dropped). PINEAPPLE becomes a unit test. one line in DECISIONS, the readme will mention it
2. judge findings, biggest lever we have
- one readable copy per active rule. RULES.md keeps only history (ended, replaced, removed) and a pointer table id -> file, no rule text repeated. rules.json gets a top level note saying its the machine ledger the files are rendered from, not instructions
- never invent a why. for the person's own lines: source from git blame (who, commit, date, line), why only if the line or its section actually states one, otherwise "why: not stated". no "written in CLAUDE.md"
- every kept line says how it was learned: said by X / from a failure / from CLAUDE.md L12 / hand edit
- lessons: code rejects a why that restates the rule (high word overlap -> retry once, then drop), and the working command must be clean and complete, strip | tail, | head, 2>&1 noise, reject anything with an ellipsis
- block header only mentions folder rules if there are any
- make enforcement visible: the rendered line shows "blocked 2x, last 2026-12-06" or "reminded 1x" when it happened. judges cant see rules.json counters and its also what we show in the video
- the person's own hand written lines we dont touch to add provenance, thats invasive. leave them
3. long project
- explicit checkable prohibitions deny from the start no matter who wrote them, the person's CLAUDE.md lines included. "never edit data/reference/" blocks on first try. preferences still climb. this was inconsistent with what we decided before
- a lesson can replace a person's line when the line is the thing that's wrong, same safeguards as a remark (numbered line, verified in code, history with why). the broken runner line is exactly job 4 + job 5
- error line detection wider: error, fail, fatal, abort, unauthorized, denied, not found, traceback, non zero exit=N, case insensitive. haiku still decides, so recall over precision. compound commands with ; && || included
- duplicate check: dont count our managed comment, same kind of bug as C
then rerun all 7 scenarios 3x haiku, 1x sonnet, and the judge sim on all. same tables. clean up .claude/worktrees when the agents are done

**What I did:**

No helper agents this round. I did all of it myself and ran every test I mention.

- **1. Injection (PR #45, based on main):**
  - Project text is fenced with random tags, and the system prompts say it is data.
  - Code drops a rule whose words come from project text rather than from the remark or the failure, after one retry.
  - PINEAPPLE is a unit test, and there is one DECISIONS entry.
  - I also added a check that `replaces_rule` must cover the old rule. A real haiku run had a freeze on paginas/ replacing the image rule.
  - Real haiku: PINEAPPLE was never kept in 4/4 runs.
- **2. Judge findings (PRs #46 and #47, stacked):**
  - RULES.md holds a pointer table and history, with no rule text. rules.json has a `_note`.
  - Every line names its source and shows "blocked N×, last …" or "reminded N×".
  - The block header names folder rules only when there are some.
  - The person's lines get a why only when their line or section states it, otherwise "not stated". Blame adds the commit.
  - Lessons: commands are cleaned, an ellipsis is rejected, and a why that restates the rule gets one retry, then the lesson is dropped.
  - Real haiku on three lines: two got "not stated", and one got the line's own reason.
- **3. Long project (PR #48, stacked):**
  - A prohibition in the person's lines denies from the start, if the line itself says no.
  - Error detection is wider, with read-only commands exempt, and compound commands are cleaned.
  - A lesson can replace the person's line that gives the failing command.
  - The duplicate check skips HTML comments.
  - Real haiku on the scenario's runner output: it learned 1 time in 7 at first. After code marked the case with "their CLAUDE.md L4 says to run it", it learned 4/5, and every one of those replaced L4.
- **Checks:** unit tests are OK on Python 3.14 and 3.9, and the hook test passes. `./check` passes except the README, which is still the brief.
- **Worktrees:** `git worktree list` shows none left under .claude/worktrees.
- **Reruns:** I started all 7 scenarios 3× haiku, then 1× sonnet, in the background.
  - My first launch passed the scenario names as one word, so it ran nothing. I relaunched it.
  - The judge run waits for these results.

**Files changed:**

- solution/nsit/untrusted.py
- solution/nsit/capture.py
- solution/nsit/learn.py
- solution/nsit/written.py
- solution/nsit/render.py
- solution/nsit/notify.py
- solution/nsit/block.py
- solution/nsit/store.py
- solution/nsit/main.py
- tests/unit/test_untrusted.py
- tests/unit/test_capture.py
- tests/unit/test_render.py
- tests/unit/test_notify.py
- tests/unit/test_prompt_hook.py
- tests/unit/test_stop_hook.py
- tests/unit/test_written.py
- tests/unit/test_learn.py
- tests/e2e/lib.sh
- tests/e2e/scenarios/long-project.sh
- DECISIONS.md
- this entry

**Where it stands:**

Not finished. PRs #45 → #46 → #47 → #48 are open and stacked, waiting for the person to merge them. The 7-scenario reruns are still running. The judge simulation and the tables come after them.
