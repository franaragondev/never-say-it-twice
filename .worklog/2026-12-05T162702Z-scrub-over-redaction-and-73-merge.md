**Their words:**

hold on before i merge #74-#77, the scrub went too far and now eats normal rule text. tried it locally on the #77 branch:

"Auth is handled by NextAuth in src/auth.ts." -> "Auth is [redacted] by NextAuth..."
"The sort key is createdAt, not id." -> "The sort key is [redacted], not id."
"Use base64ToUint8Array from lib/encoding.ts." -> "Use [redacted] from..."
"Token is refreshed by refreshAccessToken in lib/session.ts." -> redacted too
"Call useQueryClient2Provider3Hook only once." -> redacted

and since looks_secret is basically "scrub changed something", #77 denies claude writing those lines into CLAUDE.md, and #76 drops or ends good rules. ran it over a real 347-line AGENTS.md... 2 false hits, one only because of `[removed]` (the two-letter "By" breaks WORDS, then entropy fires). a judge who gets blocked editing their own CLAUDE.md over a normal line is worse than what we're fixing

fixes:
- prose form of ASSIGNED (is/es/=) only redacts when the value isn't _plain and isn't a word-made identifier. with the new name list (key, pass, auth, token) "X is something" is normal prose most of the time
- STRONG and BLOB skip tokens that split into words (camelCase with digits: base64ToUint8Array, i18nKey2Value)
- WORDS accepts two-letter words (By, To, Of, Id)
- all those lines go into PLAIN in the test, plus a test that runs looks_secret over real CLAUDE.md/AGENTS.md lines with zero hits
- the 41 secret cases still have to come out redacted

fix in new commits on #74 and #76, no rebase. ping me when it's done and i'll look before merging. merging #73 now, and the five-calls PRs and the worklog too

also #73 conflicts with main now, #68-#72 are merged and #71 touched learn.py too. merge main into fix/commands-never-as-typed (merge commit, no rebase), keep both: the "use X, not Y" wording from #71 and the command scrub from #73. rerun unit + hook tests and the curl transcript test, then tell me and i merge. check #74 and the stack on top for the same thing once #73 is in

**What I did:**

No helper agents. I did all of it myself and ran every test mentioned here.

- **#73:**
  - I merged main into its branch with a merge commit. The conflict was in `learn.lesson_rule`. I kept both: the fix goes through the command scrub, then #71's "Use X, not Y" text.
  - The curl test now also checks that wording.
  - Unit tests pass on both pythons, and so do the hook tests. GitHub shows #73 as mergeable.
- **#74 (one new commit):**
  - The prose form (is / es / " = ") leaves words and word-made identifiers alone.
  - STRONG, BLOB and SAID skip identifiers made of words. Two-letter words count; hex runs never do.
  - The reported lines and similar ones are in PLAIN, and all 41 secret cases still come out redacted.
  - One deviation from their spec: a password-type name followed by one long lowercase run that isn't an English word stays redacted. Without it, the red-team pending repro ("db pass is …") would leak again.
- **#76:**
  - I merged #74 in, then made one commit: the last check now treats word-made identifiers as normal text.
  - New test: the check runs over a fixture of realistic lines I wrote plus this repo's own markdown, with the environment cleared, and gets zero hits. It fails on the old code.
- **Their AGENTS.md:** I ran it locally, read-only, printing nothing but counts: 0 hits and 0 scrub changes on 317 non-empty lines. Nothing from it was copied; the fixture is my own invented text.
- **Stack:**
  - I merged #74 into #75 and #76 into #77, then added a #77 test: normal notes written into CLAUDE.md are allowed.
  - I combined main, #73 and #74–#77 locally: no conflicts, every test passes, and the red-team 40-case list is fully redacted.
  - Real haiku: redesign-freeze 14/14, written-rule 15/15.
- One of my debug commands, which would have printed environment-derived values, was refused by the permission check. I dropped it and checked only the scrub output.

**Files changed:**

- solution/nsit/learn.py, tests/unit/test_secrets_in_commands.py (#73 merge)
- solution/nsit/redact.py, tests/unit/test_redact_shapes.py (#74)
- solution/nsit/redact.py, tests/unit/test_last_line_of_defense.py, tests/unit/fixtures/claude-md-lines.md (#76)
- tests/unit/test_secret_into_memory.py (#77)
- this entry

**Where it stands:**

Waiting for them. #73 is ready to merge. #74–#77 are fixed and waiting for their look. P1 comes after.
