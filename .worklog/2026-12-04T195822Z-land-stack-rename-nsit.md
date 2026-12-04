**Their words:**

> 1. drop + add in our block is fine, keep it as built
> 2. rename to nsit. repo name stays. update DECISIONS install entry and rerun the clean clone install after, the plugin name changed
>
> #9 relies on haiku quoting my line exactly, one comma off and nothing happens. give the extractor my CLAUDE.md lines numbered, have it return the number of the line it replaces, then verify in code that the line is there and the rule really covers it
>
> also lines of mine that point at stuff that doesnt exist anymore, a script removed from package.json, a deleted path... thats the other half of "stale because the code moved". the sessionstart check should catch those too, not only our own rules. same treatment, history with why
>
> im merging #1 to #10 in order now. then redaction, then capture

> heads up, the stack didnt land. only #1 is on main. #2 to #10 each merged into its own base branch, github never retargeted them. so the work is spread: feat/retire-lines has the chain up to #10 but not the python cache, thats only on feat/plugin-skeleton / feat/python-cache
>
> fix it without touching history. kit says no squash, rebase or force-push, so only normal merges
> - open a pr feat/retire-lines -> main and one for the python cache -> main (or merge the cache into a branch first if that conflicts, your call, tell me)
> - before i merge, verify: every file from every pr head #2 to #10 is in the result with the same content, unit tests pass, e2e scenario runs. show me the check
> - i merge with merge commits
>
> only after that, and after you checked every branch is fully contained in main (git branch -r --merged origin/main), delete the remote branches and the local ones. list them to me first, dont delete anything that isnt merged
>
> then turn on auto delete head branches in the repo settings so the bases retarget next time. and from now on if a pr is stacked, retarget it to main yourself once its base is merged, before i merge it
>
> worklog entry for all of this, plain, what happened and how we fixed it

**What I did:**
- What happened: #2 to #10 were each merged into their stacked base branch. The base branches stayed, so GitHub never moved the next PR to main. Main had only #1.
- I saw this when I fetched, before their second message, and opened #11. It is one normal merge commit of all 8 base-branch tips onto main, with no rebase or force-push.
- I checked their plan too: `feat/retire-lines` plus the python cache merge with no conflicts. But 7 base branches would never count as merged, because each holds their merge commit for the PR above it, so they could never be deleted under their own rule. #11 brings those merge commits in as well. I kept #11 and explained why in it.
- The check is in #11: each PR head from #2 to #10 is an ancestor of the result. Every file of each head is either identical or was changed by a later PR, with none unexplained. 52 unit tests pass on python 3.14 and 3.9, and the hook tests pass. The e2e on haiku gives 7 pass, 7 fail, the same as the baseline.
- I turned on `delete_branch_on_merge` in the repo settings. I added to memory that I retarget stacked PRs to main myself.
- No branch deleted yet: that waits for #11 to merge and for `git branch -r --merged origin/main` to show them.
- Rename: the plugin is now `nsit`; repo and marketplace keep their name. DECISIONS install entry updated. Clean-clone install with an empty config works in both scopes, and the hooks fire. PR #12, based on #11.
- Started a branch for line-number retiring; nothing committed on it yet.

**Files changed:** .claude-plugin/marketplace.json, solution/.claude-plugin/plugin.json, DECISIONS.md, this entry.

**Where it stands:** waiting for them to merge #11, then #12. After that I list and delete the merged branches, then line-number retiring, stale lines of theirs on SessionStart, redaction, capture.
