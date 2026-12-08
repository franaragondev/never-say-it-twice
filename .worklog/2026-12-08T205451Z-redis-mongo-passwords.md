# redis-cli and mongo passwords

## Their words

merged #216 #217 #218 #219. red-teamed #218: mysql/mariadb/sshpass -p and --password= still hidden, tsc -p and psql -p 5432 kept. good.
one more leak, it was there before: redis-cli -a S3cretPw goes through learn untouched, safe_command and scrub both miss it. same for redis-cli -h db -a X ping. hide the value after -a and --pass for redis-cli, and --pass / -p for mongosh / mongo if not already. test first, one small pr, unit tests + ./check, then stop and report.

## What I did

- I checked each form against main. safe_command missed redis-cli -a (both forms). scrub missed redis-cli -a and --pass with a space, and mongosh/mongo -p, --pass and --password with a space.
- I added the leak forms and three must-stay lines (redis-cli -p 6379, mongosh --port 27017, tar -a) to the unit tests and saw them fail.
- One pattern, redact.DB_PASS, now covers them; scrub and safe_command both use it. All unit tests pass, ./check all good. PR #220.

## Files changed

- PR #220: solution/nsit/redact.py, solution/nsit/learn.py, tests/unit/test_redact_shapes.py, tests/unit/test_secrets_in_commands.py
- this entry

## Where it stands

Waiting for them: PR #220 and this worklog PR. Stopped, as asked.
