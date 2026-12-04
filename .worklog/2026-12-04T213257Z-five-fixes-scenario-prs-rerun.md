# Five fixes, the scenario PRs, and the rerun

## Their words

merging #26 #27 #28 in order now

great report. the pattern in all 3 failing scenarios is the agent did the right thing but we didnt keep it, and they score what we keep. fixes, in this order

1. learning must ignore failures caused by our own deny. right now our block becomes a second rule with no end and outlives the merge. thats a regression from job 4, fix first

2. prefilter goes. send every prompt to the model except trivial ones, 3 words or less, slash commands, exact repeats. ~$0.0003 and ~2.5s per prompt, nothing slips past in any language. DECISIONS entry and it goes in the readme later

3. failure pairing is too strict. give haiku every successful command in the next 5 calls as candidates plus anything the error line names, let it pick. code still checks the pattern matches the failure and not the fix

4. stale lines: if a path was renamed and git knows the new one, rewrite it in place even if the line also has live paths. only flag when a path was deleted with no rename

5. written-rule flakiness is the scenario, say which price in the prompt. dont touch the code for it

push the 4 scenarios as one pr per scenario, stacked is fine. then rerun all 6 scenarios 3x on haiku and once on sonnet after the fixes, same table

## What I did

- I checked that #26, #27 and #28 were merged into main, then branched from main.
- I made the five fixes, one stacked PR each: #29 (learning skips calls a hook refused), #30 (no word prefilter; DECISIONS entry, old entry marked replaced), #31 (haiku picks the fix from every command that worked and what the error names), #32 (renamed paths rewritten even beside live ones; DECISIONS stale entry updated), #33 (scenario prompt names the Pro price, no code change). Unit tests pass on both Pythons. I tried #30 and #31 with real haiku.
- I pushed the four scenarios as #34 to #37, stacked on #33. #34 also carries last night's worklog entry.
- I ran all 6 scenarios 3 times on haiku and once on sonnet from the top of the stack. Then I did kept runs and direct haiku calls to find why learn-failure and clean-claudemd still fail. I did not fix those; I report them.
- No merges.

## Files changed

- solution/nsit/learn.py, solution/nsit/capture.py, solution/nsit/main.py, solution/nsit/stale.py, DECISIONS.md
- tests/unit/test_learn.py, tests/unit/test_capture.py, tests/unit/test_prompt_hook.py, tests/unit/test_stale.py
- tests/e2e/scenarios/written-rule.sh, scope-folder.sh, learn-failure.sh, clean-claudemd.sh, stale-rename.sh
- .worklog (last night's entry, and this one)

## Where it stands

Waiting for them. #29 to #37 are open. Four scenarios now pass every check on haiku and sonnet. Three causes remain: a failure hidden by `| tail` isn't seen as a failure; a replacement rule scoped only to a command renders in no loaded file, so the person's line is retired and nothing replaces it where Claude Code reads it; and the duplicate check counts the rules file's header lines. Each needs their call before I change anything.
