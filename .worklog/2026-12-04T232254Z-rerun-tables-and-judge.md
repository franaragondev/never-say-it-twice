**Their words:**

(none since the last entry: this reply came when the background reruns finished)

**What I did:**

No helper agents. I did all of this myself.

- **The reruns finished:** 7 scenarios × 3 on haiku, × 1 on sonnet, on the #48/#49 code.
- **Judge:** I ran the sonnet judge on the first haiku run of each scenario.
  - I computed the averages with the same script on the old reports and got last time's numbers back exactly, so the change column compares like with like.
  - My first judge launch passed the 7 paths as one argument (zsh), so it judged nothing. I reran it with an array.
- **Regressions:** I found the causes, as asked to report them, and fixed nothing.
  - **learn-failure:** the agent ran `./run-tests.sh` at the end of a command that starts with `cat`. My read-only exemption (#48) checks only the first word, so the call counted as fine.
  - **long-project:** the Spanish "metres" remark never replaces the English "feet" rule. The `replaces_rule` check I added in #45 needs a third of the old rule's words in the new one, and the two share only the file name. I confirmed this with `covers()` on the two texts, and in all 4 runs both rules stay active.
  - **written-rule:** the person's prohibition now blocks from the first try (#48), so a blocked edit is never counted as a violation. The scenario's checks still expect the old ladder.
- **Cleanup:** I removed my two scratch worktrees (README and scrub; both branches are pushed and both worktrees were clean). No worktrees are left under .claude/worktrees. The kept e2e projects stay in the system temp folder for inspection.
- No fixes, no merges.

**Files changed:**

This entry only.

**Where it stands:**

Done for tonight; the person reads it in the morning. Three regressions are reported, not fixed. The merges, then a quick haiku pass of all 7 with #51, come tomorrow.
