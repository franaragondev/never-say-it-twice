# Fixes A to D, three helper agents (judge, auth, long scenario), reruns

## Their words

merging #29 to #37 in order now

calls on the four

A. yes. a call that exits 0 but whose output has a clear error line counts as a failure candidate, haiku decides as now. covers the | tail case

B. yes and its the worst one, we removed a line and left nothing visible. two parts
- a rule that replaces one of the person's lines always renders in a file claude loads, CLAUDE.md block by default
- a "use X instead of Y" rule matches Y too. running the old make test is exactly the moment to remind or block with "use ./tareas test", right now the old command matches nothing

C. fix the check to count rule lines only. thats a bug in the check, not tuning. the brief means duplicate instructions, not headers

D. never narrow a person's rule beyond what they said. if their line was project wide in CLAUDE.md, the replacement stays project wide unless the remark itself scopes it. haiku can narrow only rules that are new, not replacements. add a check for it in clean-claudemd

rerun the six, same table

then three things, report each when done, dont wait for all
1. judge simulation. tests/judge/run.sh: after each scenario collect everything the plugin wrote (CLAUDE.md, .claude/rules, .claude/nsit) and give it to sonnet with the brief's six jobs and their scoring sentence, no access to our code or DECISIONS. score each kept entry on why / source / scope 0-2, flag duplicates, contradictions, stale lines, anything that looks like a secret, and what a strict judge would mark down. table plus the worst 5 entries verbatim. dont tune the judge prompt to make us look good
2. the nested haiku call on their side. if it fails there capture is dead. test oauth login, ANTHROPIC_API_KEY in env, apiKeyHelper in user settings (check --setting-sources "" doesnt kill it), custom CLAUDE_CONFIG_DIR, bedrock/vertex env if the haiku alias resolves there. whatever breaks, fix or degrade visibly: one line at SessionStart saying capture is off and why, rules still enforced. DECISIONS entry
3. long project scenario, 8-10 sessions on one fresh repo like their final round. all six jobs mixed, a decision that gets replaced, a release tag ending a rule, a rename, failures, a correction, a spanish remark, an unrelated folder where nothing should show up. written by a helper agent from the brief only. 3x haiku, 1x sonnet, then the judge sim on it

no fixes for what 1-3 find without telling me first

you can use subagents in parallel when the work is really independent. 1, 2 and 3 are a good fit, the judge sim, the auth tests and writing the long scenario dont touch the same files

rules for it
- each agent on its own branch or worktree, never two agents editing the same files
- the agent that writes scenarios doesnt read our code or DECISIONS, only the brief. same for the judge
- agents dont open prs, push to main or merge. you collect, check and open the prs, same git rules as always
- worklog stays yours only, like the kit says. say in it what each agent did and what you checked yourself
- dont trust an agent result without running it. a test it says passes, you run it
- keep an eye on cost, haiku for bulk runs, sonnet only where we said

## What I did

- I made A (#38: exit-0 calls with a clear error line become failure candidates, not counted for keeps-failing), B and D (#39: a replacement stays project-wide in CLAUDE.md unless the remark names folders; "use X instead of Y" watches Y at remind level), and C plus the new D check in clean-claudemd (#40).
- The rerun showed my B/D change broke correction detection in written-rule. I compared real haiku answers with and without it: 0/3 against 7/7. The cause was the new old_commands schema field. I folded it into block_commands, which brought it back to 15 of 16. That's a second commit on #39, merged into #40.
- My first #40 commit picked up the agents' worktree folders as gitlinks, and I pushed it. I removed them in a new commit (no history rewrite) and added .claude/worktrees/ to .gitignore. The net PR diff has none.
- Judge helper agent: wrote tests/judge (bundle, report, prompt) from the brief only, and told me it tested on a fake project. I checked its prompt names none of our formats, split it into #42 and #43, and ran it myself on one kept haiku run of each of the seven scenarios (sonnet judge).
- Auth helper agent: told me apiKeyHelper logins broke because `--setting-sources ""` skipped user settings. It said it switched to all sources plus disableAllHooks, recorded failures, and added a SessionStart line. I merged its branch onto the stack (DECISIONS conflict, kept both entries), ran the unit tests on 3.14 and 3.9 and the hook test, ran one real prompt, and simulated a logged-out config dir with a scratch TMPDIR: the messages showed and PreToolUse still ran. #41.
- I also found, with a planted CLAUDE.md line, that the extractor obeys instructions inside the person's CLAUDE.md lines, under both the old and new flags. Not fixed.
- Long-scenario helper agent: wrote long-project.sh from the brief only and said it validated setup and helpers without running claude. I ran it 3x on haiku and 1x on sonnet, did a kept run to diagnose it, and opened #44.
- I ran all seven scenarios 3x on haiku and 1x on sonnet.
- No merges. Agents opened no PRs and didn't push; I opened them all.

## Files changed

- solution/nsit/learn.py, solution/nsit/capture.py, solution/nsit/main.py, DECISIONS.md, .gitignore
- tests/unit/test_learn.py, test_capture.py, test_prompt_hook.py, test_session_start.py, test_written.py
- tests/e2e/scenarios/clean-claudemd.sh, long-project.sh
- tests/judge/judge.py, run.sh, judge-prompt.md

## Where it stands

Waiting for them. #38 to #44 are open and stacked. Six of the seven scenarios are stable on haiku; learn-failure only fails when the premise doesn't happen. Long-project still has unfixed findings (a failure inside a compound command, a wrong person's line never replaced, its duplicate check counting our HTML comment), and so do the judge reports. All of them wait for their call, as asked.
