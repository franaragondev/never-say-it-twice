# Cleanup by literal path only

**Their words:**

> said no to that rm. if grep finds nothing P is empty, dirname gives "." and thats rm -rf . in the repo. list the three project dirs first and show them to me, then rm them by literal path, only if each one is under /private/tmp/claude-501/ and not empty. never rm -rf on a command substitution

**What I did:**

- My cleanup command ran `rm -rf` on a command substitution, and the person rejected it, so it never ran.
- I saved their rule to my memory: list the targets first, and delete only by literal path under /private/tmp/claude-501/.
- I listed the three long-project folders the test runs kept. All three are under the system temp folder (`/var/folders/…/T/nsit-e2e.*`), not under /private/tmp/claude-501/, so by their rule I deleted none of them.
- I removed the scratch worktree by its literal path. It held main plus #127–#131 merged, for the runs.
- The local branch `sim/order2` is not merged into main, so I kept it.

**Files changed:** this entry

**Where it stands:** Waiting for the person. They decide whether the three test folders get deleted.
