# pw fix, README draft, ./check

## Their words

merged #198 #200 #203 #206 #208 and the worklogs. good work, the version field and the secret fix are what i wanted

i red-teamed #208 with 20 new lines it never saw: 18 redacted, all 17 must-stay lines untouched. two still leak:
- "pw is bluebird" (add pw to the password names)
- "staging db: user admin, password bluebird" (password followed straight by the value after a comma or a user, no verb)
small fix, test first, both as leak cases, and keep "the pass rate is 95 percent" and "use pass-through mode for the proxy" as must-stay. own pr, dont stop the final pass for it, its a tiny scrub change

when the final pass ends, report it. then the readme (#50) for real, its the last code-side thing:
- lean, like the kit asks: what it does, how to install (the exact kit command first), what it writes where (full table, everything new: replay, lint, quiet rules, stale values)
- every network/model call explained: capture (one haiku call per message, scrubbed first), the background claude.md read, learn's retry, and replay (two haiku sessions, only on demand)
- the four extensions with how to use each, one line each
- results: the final pass numbers per set, and say plainly that the holdouts were written blind by an agent that never read the plugin. thats our best argument, dont oversell it, just the numbers
- python3 needed, macos and linux, fails open
then ./check on main, every FAIL fixed

## What I did

- pw fix, test first: I added both leak lines (and two close forms) to the secret tests, with "the pass rate is 95 percent", "use pass-through mode for the proxy" and two more as must-stay. I saw the leak lines fail. Then I added `pw` to the password names, and a pattern for a password straight after a comma or a user. Unit suite: 464 OK. Opened #210. The final pass was not stopped.
- README (#50 branch): I merged main into it and rewrote it from the code. It covers what it does, the install command first, the full table of what it writes where (including replay, lint, quiet rules and stale values), and every model call: capture with its one retry, the background CLAUDE.md read, learn's two asks-again, and replay. It also has the four extensions with one line each, python3 3.8+ on macOS and Linux, and fail-open. I checked each claim against the code and corrected one (a hook error doesn't tell the session nsit is off). The blind-holdout sentence follows the commit messages that added them. The results table is left for the final pass numbers.
- ./check on main: one FAIL, "README.md still the challenge brief". On the README branch: all PASS.

## Files changed

- solution/nsit/redact.py, tests/unit/test_redact_shapes.py (fix/secret-pw, #210)
- README.md (docs/readme, not yet pushed)
- this entry

## Where it stands

Not finished. The final pass is still running (about half done). When it ends, I'll report it, put its numbers in the README, push #50, and rerun ./check.
