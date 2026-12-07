**Their words:**

checked the stack locally, the false hits are gone (15 normal lines incl "Password is hashed with bcrypt", "API key is read from process.env...", AGENTS.md 0 hits). but the word-made exemption now leaks prose passwords, these come out untouched:

"the password is [removed]"
"la contraseña es [removed]"
"password is [removed]"

thats the classic "here's the staging password" line, and a kept secret scores 0, so it beats a false hit

split by name kind:
- after a password-type name (pass, pwd, password, passphrase, contraseña, clave, secret) any value with a digit gets redacted, word-made or not. a single plain lowercase word with no digit ("hashed", "optional", "required") passes
- after key/token/auth keep the word-made exemption as it is, thats where the false hits were
- keep the correcthorsebattery rule, fine by me

add those three to SECRETS and keep all the PLAIN lines passing. new commit on #74, merge down into #76/#75/#77 like before, no rebase. merging #73 and #79 now

**What I did:**

No helper agents. I did all of it myself and ran every test mentioned here.

- **#74:**
  - Added the three prose passwords to SECRETS and saw the test fail.
  - Then one commit: the prose form is split by the kind of name.
    - After pass, pwd, password, passphrase, secret, contraseña or clave, only one plain lowercase word with no digit passes, and the correcthorsebattery rule stays.
    - After key, token or auth, the word-made exemption is unchanged.
- **Checks:**
  - All PLAIN lines pass, all secret cases are redacted, and the red-team 40-case list is fully redacted.
  - On their AGENTS.md, read in place with only the count printed: still 0 scrub changes.
- **Stack:** I merged #74 into #76 and #75, then #76 into #77, all with merge commits. On each branch, unit tests pass on both pythons and the hook tests pass.

**Files changed:**

- solution/nsit/redact.py, tests/unit/test_redact_shapes.py (#74, merged down into #75, #76 and #77)
- this entry

**Where it stands:**

Waiting for them to look at #74–#77 before merging. P1 is next.
