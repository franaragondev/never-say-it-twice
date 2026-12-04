**Their words:**

scrub before sending too. same redaction on everything that goes to haiku, message, turns, CLAUDE.md lines, failure lines. a rule never needs a secret to make sense. own small pr on top of #49, with a test that a planted key never reaches the model call (fake the claude binary and check its input). update the README draft to say both, scrubbed before sending and before storing

merge order when the tables are fine: #45 to #49, then the scrub pr, README last. still no merges or fixes from you tonight, just the tables when theyre done

**What I did:**

No helper agents. I did all of this myself.

- **Scrub before sending:** `capture.ask_model`, which every haiku call goes through, now scrubs the whole text before calling claude. The grounding sources are scrubbed too.
  - I worked in a separate worktree on top of #49, so the running scenarios' code stayed unchanged.
- **Test:** the new test fakes the claude binary, records its arguments, plants a GitHub key and an AWS key in the message, a turn, a CLAUDE.md line and a failure, and runs all three hook moments.
  - I ran it without the fix: it fails, because the lesson call sent the CLAUDE.md line with the AWS key raw.
  - With the fix it passes. The full unit suites pass on 3.14 and 3.9, and the hook test passes.
- DECISIONS: the secrets entry is updated (88 lines).
- PR #51 is stacked on #49.
- **README draft (#50):** it now says scrubbed before sending and before storing. I left a comment on #50 that it merges after #51.
- **Reruns:** still running; 14 of 21 haiku runs have output. They test the #48/#49 code, not #51.
- No merges.

**Files changed:**

- solution/nsit/capture.py (branch fix/scrub-before-sending)
- tests/unit/test_scrub_before_sending.py (branch fix/scrub-before-sending)
- DECISIONS.md (branch fix/scrub-before-sending)
- README.md (branch docs/readme)
- this entry

**Where it stands:**

Waiting. The reruns are still going; the tables and the judge come when they end. Merge order, the person's: #45 to #49, then #51, then #50.
