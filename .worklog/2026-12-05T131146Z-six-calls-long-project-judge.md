**Their words:**

merging #57 #58 #60 #59 #61 in that order now, README last

calls

1. manual mode: a permission refusal is not a failure. ignore those like we ignore our own hook denies, and drop any "keeps failing" lesson built only from refusals. unit test with the real refusal text, plus rerun the manual mode edge case

2. no python3: the plugin being off has to show. nsit-hook prints one line at SessionStart from bash, no python needed: "nsit is off: no working python3 3.8+ found". once per session, not on every hook

3. "part of" only applies to content inside a file. a prohibited command is always whole, so the pip install ban denies. unit test

4. spanish metres remark keeping nothing 1 in 3: run that exact remark 5x and tell me why before changing anything. if the prompt only has english examples, add a spanish one and thats it

5. long-project "new decision kept" check looks at the rule text of active rules, not the why. its matching metres in the old rule's reason

6. empty final answer in s10, ignore unless it shows again

after that the full long-project 3x haiku and 1x sonnet plus the judge, same table. then we stop adding and i start testing it by hand on my own project

**What I did:**

No helper agents. I did all of it myself.

- **PR #62:** permission refusals are skipped like hook denies. The unit test uses the real refusal texts from the manual-mode run. Manual-mode edge case rerun: 6/6.
- **PR #63:** without a working python3, nsit-hook prints the off notice at SessionStart only. Hook test case 10 passes. I also fixed my no-python scenario's remark, which needed python to follow. Rerun: 6/6.
- **PR #64:** a command pattern is never "part", so a ban on running a command denies. Unit tests for a remark and for a written line.
- **PR #65:**
  - The cause, from 5 logged runs: haiku wrote the rule in English 4/5. The grounding check then refused words taken from the old rule ("feet, harbour, heights"), and the retry sometimes came back in English again.
  - The prompt had only English examples, so I added one Spanish example.
  - After: Spanish 3/5 on the first answer, kept 5/5 with the retry.
- **PR #66:** s08's check reads the text of active rules. It fails on the earlier false pass and passes on a good run.
- **Runs:** I combined main and #62–#66 on a local, unpushed branch and ran long-project 3× haiku and 1× sonnet, then the judge.
  - Haiku: no check fails all 3 runs; 9 checks are flaky.
  - Sonnet: 36/45.
  - Judge (average per entry): 1.10, 1.35 and 1.16 on haiku, 1.13 on sonnet. The first judge call on the sonnet project failed with "claude: command not found", and the rerun worked.
- **Found, not fixed:**
  - Feet decision not kept: haiku sometimes returns no rule for it, and sometimes the grounding check refuses the ordinary verb "write".
  - Their "standard library only" line is marked ended while it's still in CLAUDE.md (2 of 4 runs).
  - The learned runner line is long.
  - The s08 feet check fails on "no en pies".
- The empty s10 answer did not show again.

**Files changed:**

- solution/nsit/learn.py, tests/unit/test_learn.py (#62)
- solution/scripts/nsit-hook, tests/unit/test_nsit_hook.sh, tests/e2e/scenarios/edge-no-python.sh (#63)
- solution/nsit/capture.py, solution/nsit/written.py, tests/unit/test_capture.py, tests/unit/test_written.py (#64)
- solution/nsit/capture.py (#65)
- tests/e2e/scenarios/long-project.sh (#66)
- this entry

**Where it stands:**

Waiting for the person. PRs #62–#66 are open, and README #50 goes last. The new findings are reported, not fixed. Next, the person tests it by hand.
