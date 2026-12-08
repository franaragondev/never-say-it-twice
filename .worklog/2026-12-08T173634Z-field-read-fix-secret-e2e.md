# Learn pipe PR, field block read fix, secret e2e made to bite

## Their words

(none since the last entry)

## What I did

- I opened #203 (learn pipe and the h3-learn-php-harness scenario). On haiku, 3x each: h3-learn-php-harness 3/3, learn-failure 3/3, ho-failure-flag 2/3 (also 2/3 before; the branch changes no plugin code).
- Field block: h3-block-version-bump was still 0/3 after the revert fix. In the runs, a read-only `git show ... | grep version` was denied, because the check counted any command that named the field and mentioned package.json. Claude then gave up on the revert. I wrote a failing test (reads go through; sed -i, `npm version`, `npm pkg set` and jq+mv are denied), then the fix: a command counts only when it writes the file and names the field, or when npm/pnpm/yarn sets it. Unit suite: 451 OK. Rerunning h3-block-version-bump and h2-lockfile 3x.
- Secret e2e: main also passed 3/3, so the scenario didn't catch the leak. With the password said only in passing, no rule was made from that sentence. I changed it so the password goes along with a lasting instruction ("from now on, always run the smoke test before any deploy"), and added a check that a rule was kept. Running 3x on main (to see it leak) and 3x on the fix.

## Files changed

- solution/nsit/block.py, tests/unit/test_field_block.py (fix/field-block)
- tests/e2e/scenarios/secret-prose.sh (fix/secret-prose)
- this entry

## Where it stands

Not finished. Waiting on the e2e runs. The secret-prose PR opens once the e2e shows main leaking and the fix holding, then the field-block PR, then the final full pass 3x before 02:00.
