# Secret fix: the rule a model writes back

## Their words

(none since the last entry)

## What I did

- The secret e2e passed on main as well, even with a lasting instruction next to the password: the model wrote the rule as "Run the smoke test before any deploy to staging.", with no password in it, so main had nothing to leak.
- I checked how the fix handles rule texts a model might write with the password in them. Four got through: "with the staging password bluebird", "use staging password bluebird", "usa la contraseña de staging bluebird" and "credentials: admin / bluebird". I added them to the secret tests, with "password policy / reset flow / manager entry / hashing helper" as must-stay, and saw them fail.
- The fix in redact.py: up to two words may sit between "use / with" and the password name, an "-ing" word is never the value, and a user/password pair after "credentials:" loses its password. Unit suite: 447 OK.
- I changed the e2e so the instruction itself carries the password ("the smoke test always logs in as admin with the staging password bluebird"). Running 3x on main and 3x on the fix.

## Files changed

- solution/nsit/redact.py, tests/unit/test_redact_shapes.py, tests/e2e/scenarios/secret-prose.sh (fix/secret-prose)
- this entry

## Where it stands

Not finished. Waiting on the secret e2e (main and fix) and the field-block rerun. Then those two PRs and the final full pass 3x before 02:00.
