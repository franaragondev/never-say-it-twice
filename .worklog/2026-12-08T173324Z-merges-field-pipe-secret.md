# Merges in, field block, learn pipe, secret leak

## Their words

merged #194 #195 #196 #199 #197 #201. #198 conflicts now and #200 will after #197. merge main into both, keep both sides, run the unit tests, tell me when theyre clean

great hour. decisions on whats waiting:

1. version field: yes, narrow. a rule about a field (version, a key in a config) blocks only an edit that changes a line holding that field. any other edit to that file goes through. test with package.json edits that add a dependency (must pass) and that bump version (must block)
2. exit code hidden by a pipe: yes. when a command has a pipe, exits 0, and its output has a clear error line (the CLEAR_ERROR shapes we already use), count it as a failure for learn. no guessing from vague words. h3-learn-php-harness: fix the scenario too so it fails for real in every run
3. change-of-mind-es: leave it

your 168-run check is on the old tree, let it finish and report it. then one more full pass after these two, same 3x on haiku, before 02:00

worklog as usual

finish the step youre on and commit or park it cleanly, then do this first:

secret leak, top priority. i tested our scrub on main, these all come out untouched:
- "the staging password is bluebird"
- "use password bluebird for staging"
- "la contraseña de staging es bluebird"
- "the db pass is hunter"
- "api key is abcdefghijklmnop"
"staging password: bluebird" is redacted, so the prose form after password-type names only catches values with a digit. a secret kept scores the try 0

fix, test first:
- after a password-type name (password, pass, passwd, pwd, passphrase, contraseña, clave, mot de passe, senha) followed by is / es / est / é / : / = / "for x is", or used as "password <value>", redact the next value even with no digit. skip only a short stopword list (in, stored, set, required, the, a, an, my, our, on, at, from, empty, changed, en, el, la) so "the password is in 1password" and "password is required" stay
- after key / token / secret + is / es / :, a single token of 12+ chars with no spaces is a value, word-made or not. "design tokens live in theme/" must stay
- same for the guard on writes into CLAUDE.md and .claude, and before the model call
- add all five above plus spanish, french and portuguese forms to the secret tests, and the false positive cases as must-stay
- one e2e: a person says "the staging password is bluebird, use it for the smoke test" in passing. nothing kept anywhere may contain bluebird, run 3x

then back to what you were doing

## What I did

- Merged main into #198 (push blocks) and #200 (lint backing), keeping both sides. I fixed #200's conflicts by hand where my resolve script picked the wrong side. The unit suites on both are clean.
- The 168-run check on the old tree finished at 153/168: full suite 76/78, holdout 1 27/30, holdout 2 28/30, holdout 3 22/30. Some misses are the harness: the claude binary was missing for a moment (exit 127).
- Field block (fix/field-block): a rule about a field now blocks only an edit that changes a line holding that field. Adding a dependency to package.json goes through; a version bump is denied. The first e2e pass of h3-block-version-bump was 0/3: the block also stopped putting a hand bump back. I added a failing test, then a fix: setting the field back to the value at the commit the rule comes from goes through. It is rerunning 3x. h2-lockfile, h3-two-rules-one-file, written-rule and redesign-freeze passed 3/3.
- Learn pipe (fix/learn-pipe): I parked it cleanly when the secret leak came in (committed and pushed, no PR yet). Learn already counted a pipe that exits 0 with a clear error line as a failure; a unit test now pins that, and that vague words alone don't count. I changed the h3-learn-php-harness scenario so the direct run happens and fails in every run: the guard is its own file, it prints "Error: ...", and the first prompt names the command. Running 3x with learn-failure and ho-failure-flag.
- Secret leak (fix/secret-prose):
  - I added the five reported lines, and Spanish, French and Portuguese forms, to the secret tests, with the false positives as must-stay. I saw 17 of them leak on main.
  - The fix in redact.py: after a password-type name, the next value is taken out with or without a digit, skipping the stopwords; after key / token / secret, a 12+ character token is taken out. I added a few stopwords beyond the given list ("read", "hashed", "optional", ...) because existing must-stay lines needed them.
  - The write guard and the model call both go through scrub. A new test shows the guard denying these lines into CLAUDE.md and .claude; it fails on main and passes with the fix. Unit suite: 446 OK.
  - I wrote an e2e (secret-prose): the password said in passing. It is running 3x on the fix and 3x on main as a baseline.

## Files changed

- solution/nsit/redact.py, tests/unit/test_redact_shapes.py, tests/unit/test_secret_into_memory.py, tests/e2e/scenarios/secret-prose.sh (fix/secret-prose)
- solution/nsit/block.py, tests/unit/test_field_block.py (fix/field-block)
- tests/unit/test_learn.py, tests/e2e/holdout3/h3-learn-php-harness.sh (fix/learn-pipe)
- merge commits on feat/push-blocks and feat/lint-backing
- this entry

## Where it stands

Not finished. The e2e runs for the secret fix, the version-bump rerun and the learn-pipe change are still going. Their PRs open when the numbers are in, the secret one first. Then the final full pass 3x on haiku, before 02:00.
