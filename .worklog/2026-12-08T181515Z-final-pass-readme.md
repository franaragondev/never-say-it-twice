# Final pass done, README pushed

## Their words

(none since the last entry)

## What I did

- The final pass finished. The one run lost to a missing claude binary was rerun and passed (12/12). Per set, 3x on haiku:
  - scenarios: 81/81 runs, 825/825 checks;
  - holdout 1: 28/30, 310/312;
  - holdout 2: 27/30, 237/240;
  - holdout 3: 21/30, 310/333.
- I ran h3-clean-commit-prefix and h3-long-rota 3x on the old tree and 3x on the new one, side by side. Old: 1/3 and 2/3. New: 2/3 and 3/3. So their 0/3 in the pass was haiku variance, not a regression.
- I put the final pass numbers in the README as they came out, with one line on the rerun and one on the holdout-3 misses: five of the nine missing runs failed only on a check that wants a denial, where Claude didn't try the action.
- I pushed the README to #50 and rewrote its description. `./check` on the branch: all PASS.

## Files changed

- README.md (#50)
- this entry

## Where it stands

Done, waiting for them: #50, #210 and the worklog PRs are open for review.
