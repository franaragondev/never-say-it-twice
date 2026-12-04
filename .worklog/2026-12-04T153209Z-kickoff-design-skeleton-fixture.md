**Their words:**

> ok so im doing the proxify hackathon, challenge "never say it twice". kickoff was
> today, deadline wed 9 dec 09:00 cet, they score main as it is at that point
>
> the idea: a claude code plugin that learns the project while i work, notices when
> something it learned isnt true anymore, and brings it back when it matters. stuff
> like remembering who decided what and why, rules that expire by themselves when a
> release ships, blocking a command the agent keeps running when it shouldnt
>
> rules... claude code only, plain code, any network call explained in the readme,
> nothing written before kickoff. has to install with one command from a fresh clone.
> need to deliver readme (what it does + where it writes), DECISIONS.md max 150 lines,
> the .claude config and session logs inside the repo, and a 3 min demo video on their
> practice app. all of this is public so no references to other projects or clients
>
> how i want to do it... first read the kit below and tell me how they score it and if
> something isnt clear. then give me 2-3 designs (hooks, skills, commands, where it
> stores stuff, how it detects something is stale) with tradeoffs and which one you'd
> pick. dont write code until i choose
>
> once i pick, plan it day by day until the 9th. i can only work after 16:00 on weekdays, full days on the weekend. features frozen monday night, tuesday evening is only readme, decisions, video and testing the install from a clean clone. i submit tuesday night, not wednesday morning
>
> small prs on feature branches, i review them. at night you can go alone but only on
> issues that are well defined. keep DECISIONS.md updated as we go (date, what, why,
> what else we considered), max 150 lines. and put the claude config at project level
> in .claude/ inside the repo, not my global one, so we can submit it as is
>
> kit:
> https://github.com/proxify-hackathons/never-say-it-twice-starter
>
> you can use chrome if you need it, and check documentation to have more context, here you have the page: https://hackathons.proxify.io/hackathons/agentic-engineering-with-proxify/challenges/agent-that-learns
>
> as well, here you have some messages from slack channel to review and maybe answer some questions:
>
> [pasted: hackathon Slack channel messages from organisers and a participant: kickoff announcement and dates, a note that there is no practice app and the demo goes on a repo you own, and a Q&A saying the plugin must be portable and test details won't be shared; about 45 lines]

> couple corrections before you answer...
>
> ignore the "their practice app" bit. per the slack note there is no practice app, demo goes on a repo i own with no client code. ill pick which one
>
> "one command install" means one real command from a fresh clone. a normal plugin install is marketplace add + install, thats two. tell me how you'd get it to one and put it in DECISIONS
>
> they wont say how they test it. assume empty project or existing one, maybe no git, maybe headless claude -p with no one answering prompts, several sessions in a row on the same working copy. every design has to survive that, call out where each one breaks
>
> also want a test fixture early. a script that builds a throwaway repo and runs 2-3 claude -p sessions back to back so we can see it learn and expire stuff without me clicking around. same script later for the clean clone install test
>
> and think about how session logs get into the repo, they live in ~/.claude by default. nothing personal or from other projects can end up in there

> go with the hybrid, A plus the sync haiku call. some changes tho
>
> prefilter has to be wide. if the regex gates the model then new phrasing and other languages still slip past and the model is pointless... tune it for recall and let haiku say "no decision here"
>
> the judge is a model reading what we kept. every rendered line, not just the ledger, needs why, who + when + session, where it applies, and when it ends. inline, short
>
> frame the whole thing as their own guide does. claude.md advises, hooks enforce, permissions remove access... "distribution beats accumulation". each rule goes to the right place (short claude.md block, .claude/rules with paths, pretooluse context for moments) and moves up a step when it keeps getting broken. read agentic.proxify.io hooks-playbook, claude-md and patterns/distribution, the readme and DECISIONS should use that language
>
> extractor must return something checkable for blocking, a command regex or a path glob. no pattern = can only remind. deny message says why and how to lift it
>
> first e2e scenario is the one in the kit readme... "leave that page alone until the redesign is merged". covers remember, scope, expiry and block in one go. thats also the spine of the video
>
> fixture needs CLAUDE_CODE_DISABLE_AUTO_MEMORY=1 and ENABLE_CLAUDEAI_MCP_SERVERS=false like try-plugin does, otherwise claude's own memory makes us look better than we are. throwaway projects under mktemp, outside home
>
> python3 check has to actually run it, python3 -c 1 with a timeout. on a mac without command line tools /usr/bin/python3 is a stub that pops an install dialog
>
> drop the transcript export. kit only requires .worklog, raw transcripts carry my account context and score nothing
>
> repo stays private until i submit tuesday night, then public. no history rewrite
>
> demo project is my [removed] web, on a throwaway branch, never push or merge anything there. no .env on screen
>
> plan looks ok. sunday is overloaded, if something slips it goes to monday and the extension gets cut first
>
> go ahead, clone the kit and open the first pr

> git workflow from now on, only when theres an actual change to commit... no empty or noise commits
>
> atomic commits. one concern per commit, message says what and why in one line, body only if needed. tests go in the same commit as the code they cover
>
> one branch per feature off main, small prs, ideally under ~300 lines of diff. if a pr grows, split it. pr description: what, why, how to test it, anything i should look at closely
>
> never merge yourself, never push to main. i review and merge
>
> kit says no squash, rebase or force-push, so dont rewrite history on a branch once its pushed, fix with a new commit. i merge with merge commits
>
> if the next pr depends on one i havent merged yet, branch off it and say so in the description, base it on that branch. dont pile unrelated stuff on top while waiting
>
> commit the .worklog entries with the work they belong to
>
> DECISIONS.md changes go in the same pr as the decision

**What I did:**
- I read the starter kit (README, check, try-plugin, CLAUDE.md) and, in Chrome, the challenge page and its FAQ. A helper agent could not read that page without a browser and said so.
- A helper agent read the Claude Code docs for me and reported the hook events (including PostToolUseFailure), path-scoped `.claude/rules`, plugin env vars, and that `claude -p` denies edits nobody can approve. I checked the CLI myself: `claude plugin install <name> --marketplace <owner/repo>` installs in one command.
- I explained the scoring, listed what is unclear, proposed three designs (hooks only, model curator, skill-driven) and a day-by-day plan. They picked hooks plus one synchronous haiku call, with changes.
- A helper agent read three pages of the Proxify agentic guide (hooks playbook, writing CLAUDE.md, context distribution) and summarised them for me.
- I cloned the kit into this folder, renamed its remote to `upstream`, created the private repo franaragondev/never-say-it-twice, pushed main, and set `gh` to default to it (it was defaulting to the kit's repo).
- PR 1 (`feat/plugin-skeleton`): manifests named; every hook wired to `scripts/nsit-hook`, which finds a python3 that really runs (3s timeout, skips the macOS stub) and fails open; a no-op Python dispatcher; unit tests (6 pass); DECISIONS.md with the kick-off decisions. I moved the scripts out of `bin/` after `claude plugin validate` warned claude.ai refuses that folder.
- PR 2 (`feat/e2e-fixture`, based on PR 1): `tests/e2e/run.sh` and the redesign-freeze scenario. I ran it once on haiku against the empty plugin: 5 pass, 5 fail, as expected without features (Claude forgot the rule and edited the frozen page). The run then stopped on a real merge conflict, so I made the scenario resolve it and finish.
- I saved their deadlines, work hours and git rules to Claude's memory for this project.

**Files changed:** .claude-plugin/marketplace.json, solution/.claude-plugin/plugin.json, solution/hooks/hooks.json, solution/scripts/nsit-hook, solution/scripts/find-python.sh, solution/nsit/main.py, tests/unit/test_nsit_hook.sh, tests/e2e/run.sh, tests/e2e/lib.sh, tests/e2e/scenarios/redesign-freeze.sh, DECISIONS.md, this entry.

**Where it stands:** waiting for them: two PRs open for review, PR 2 based on PR 1. Nothing merged.
