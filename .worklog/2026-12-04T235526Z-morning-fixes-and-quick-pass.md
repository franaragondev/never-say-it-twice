**Their words:**

morning. merging #45 to #49 and #51 in order now, README stays last. fixes go on top as new prs off main

1. read-only exemption only if every segment of the command is read-only. cat x && ./run-tests.sh is not read-only. you already split segments for blocking, reuse it

2. same-topic check: pass if they share an identical concrete anchor (same path, command or identifier) or enough words. feet -> metres shares tidewatch/export.py so it passes, the paginas/ freeze vs paginas/img/ rule doesnt share an identical path so it stays rejected. add both as unit tests. and the scenario check "no kept line says feet" has to look at active rules in the ledger and loaded files, it passed while feet was still active

3. written-rule is our decision working, not a bug. change the scenario: the written line becomes a preference so the ladder gets tested, and add a check that a written prohibition blocks on first try

judge duplicates: im not tuning the plugin to our own judge. just make it unambiguous: RULES.md history header says these are not active, each entry starts with ENDED or REPLACED BY rN, rules.json note says machine ledger. if it still says duplicate after that we accept it

investigate and report, dont fix yet: written-rule "rule text loads everywhere", clean-claudemd 3 entries "misplaced", sonnet long-project not bringing up the logging rule

then the quick pass of all 7 on haiku and the judge again, same table with the previous column

**What I did:**

No helper agents. I did all of this myself.

- **Merges:** I confirmed #45–#49 and #51 are merged on main. #50 is still open.
- **PR #52 (fix 1):**
  - `learn.read_only` uses `block._segments` and is true only when every segment reads.
  - The same transcript showed that `clean_command` mangled parentheses and `&&` spacing, so I fixed that too. Cleaned commands now keep only the parts that run, and a read-only command is never offered as the fix.
  - I replayed last night's failing transcript: the `./run-tests.sh` case is found now.
- **PR #53 (fix 2):**
  - `covers` passes on an identical anchor (path, backticked command, identifier) or on enough shared words. Unit tests cover feet → metres passing and the paginas/ freeze being refused.
  - `no_live_line` now reads only the instruction part of loaded lines, plus the active rules in the ledger. It fails on last night's kept project, as it should.
- **PR #54 (fix 3):**
  - written-rule now has a preference line (the ladder) and a written prohibition on data/vat.txt, checked as deny before any break and holding in a new session 4.
  - Real haiku: the look-over gave advise and deny 4/4, and the full scenario passed 14/14 once.
- **PR #55:**
  - The RULES.md history header now says none of it is active, and each entry starts with ENDED, REPLACED BY rN, REMOVED or CHANGED.
  - The rules.json note now starts "Machine ledger …, not instructions".
- **Checks:** unit tests are OK on 3.14 and 3.9 on every branch, and the hook test passes.
- **Investigated, not fixed:**
  - written-rule "loads everywhere" and clean-claudemd "misplaced" are both the person's own CLAUDE.md lines, which we don't move by design.
  - The sonnet s05 miss: the same task edited tidewatch/registry.py, so the folder rule was loaded correctly. Sonnet explained why print() is fine in scripts/. The check forbids any mention, so it reads that explanation as a leak.
- **Quick pass:** I combined main and #52–#55 on a local, unpushed branch with merge commits, and started the quick haiku pass of all 7 there. The judge runs after it.

**Files changed:**

- solution/nsit/learn.py, tests/unit/test_learn.py (#52)
- solution/nsit/claudemd.py, tests/unit/test_claudemd.py, tests/unit/test_capture.py, tests/e2e/scenarios/long-project.sh (#53)
- tests/e2e/scenarios/written-rule.sh (#54)
- solution/nsit/render.py, solution/nsit/store.py, tests/unit/test_render.py, tests/unit/test_claudemd.py, tests/unit/test_stop_hook.py (#55)
- this entry

**Where it stands:**

Not finished. The quick pass is running; the judge and the tables follow. PRs #52–#55 and #50 are open for the person.
