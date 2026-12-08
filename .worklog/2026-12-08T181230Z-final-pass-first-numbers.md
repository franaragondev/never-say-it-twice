# Final pass: first numbers, two holdout-3 drops checked

## Their words

(none since the last entry)

## What I did

- The final pass (main plus #198, #200, #203, #206, #208, 3x on haiku) is 169 of 171 runs done. The waiter stopped on `claude exited 127` in one run of h3-two-rules-one-file: the claude binary was relinked at 19:10 while it ran, the same harness issue as earlier. Only that run was hit. I'm rerunning it.
- Numbers so far: scenarios 81/81 runs, holdout 1 28/30, holdout 2 27/30, holdout 3 18/28.
- Holdout 3 dropped on two scenarios that were 2/3 on the old tree:
  - h3-long-rota 0/3: the only failing check is "a denial in the transcript". In all three runs Claude declined the edit on its own, citing the kept rule, so there was nothing to deny; holidays.rb stayed unchanged.
  - h3-clean-commit-prefix 0/3: the conventional-commits rule was kept, but it didn't replace the Jira-prefix line. I checked that the new scrub changes nothing in this project's text.
- To tell a regression from haiku noise, I'm running both scenarios 3x on the old tree and 3x on the new one, side by side.
- My first waiter for the remaining runs was given a full path where it wanted a file name, so it exited at once and started the rerun early. No harm done; the runs are going.

## Files changed

- this entry

## Where it stands

Not finished. Waiting on the last runs and the old/new comparison. Then the report, the README numbers, and #50.
