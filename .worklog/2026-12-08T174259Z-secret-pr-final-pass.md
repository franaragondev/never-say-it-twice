# Secret PR, final pass started

## Their words

(none since the last entry)

## What I did

- The secret e2e, with the password in the instruction itself: 3/3 on the fix, and also 3/3 on main. I read main's kept rules: the model already writes them without the password ("…with the staging password."). So on haiku this e2e can't show main leaking. The leak is in scrub, which the unit tests show failing on main and passing with the fix. I said so in the PR.
- I opened #208 for the secret fix.
- I merged main, #198, #200, #206, #203 and #208 into a local, unpushed tree. There were no conflicts, and the unit suite passes 464 tests.
- I started the final full pass on that tree: 57 scenarios (scenarios plus the three holdouts, by path), 3x each on haiku, 171 runs, 6 at a time. The waiter has a timeout and checks for errors.

## Files changed

- this entry

## Where it stands

Not finished. The final pass is running; I'll report the numbers when it ends, before 02:00.
