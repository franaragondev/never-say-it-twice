# never-say-it-twice

A Claude Code plugin that keeps what you agree while you work: who said it, when, why, where it applies and until
when. It puts each rule in the file Claude loads at that moment, ends it when its condition is met, learns from
commands that fail, keeps your `CLAUDE.md` free of contradictions and stale values, and blocks what keeps getting
broken.

## Install

```
/plugin install nsit --marketplace franaragondev/never-say-it-twice
```

From a terminal: `claude plugin install nsit --marketplace franaragondev/never-say-it-twice`. It starts with the next
session.

It needs `python3` (3.8 or later), on macOS or Linux. It fails open: without python3 the plugin does nothing and
says so at session start; when a hook errors or runs out of time, Claude carries on. When the model can't be reached,
capture pauses and rules already kept are still enforced.

## What it does

| Job | How |
|---|---|
| Remember what was agreed, and why | A remark becomes one line: the rule, `why`, `source: said by Ana, 2026-12-04`, `where`, `until`. |
| Know when a rule stops applying | Code checks each `until` (branch merged, tag, file, date) at session start and before every block. |
| Apply a rule only where it belongs | Folder rules go in `.claude/rules/nsit-<folder>.md` with `paths:`, so they load only there. Whole-project rules go in `CLAUDE.md`. |
| Learn from what went wrong | A failed command and the one that worked after it become a lesson, with the real error as its why. |
| Keep the instructions clean | A rule that contradicts or repeats a line of yours replaces it, in its place. A line naming a file git deleted or renamed, or a value (port, URL, env var) the project no longer holds, is fixed or marked. |
| Stop a rule being broken again | A rule is first advice, then a reminder before Claude acts, then a `PreToolUse` deny that names the rule, the why and how to lift it. A rule about one field (the `version` in package.json) blocks only changes to that field. |

## Where it writes

Everything is in the project, never in `~/.claude`.

| File | What | Loaded by Claude | In git |
|---|---|---|---|
| `CLAUDE.md`, between `<!-- nsit:start -->` and `<!-- nsit:end -->` | whole-project and command rules | every session | yes |
| `.claude/rules/nsit-*.md` | rules for one folder or file | when Claude works there | yes |
| `.claude/nsit/rules.json` | the ledger every file above is rendered from; also the values your `CLAUDE.md` lines name (for stale values) | no | yes |
| `.claude/nsit/RULES.md` | where each rule lives, and the history: ended, replaced, retired and changed rules and lines, replay results, linter changes, with who and why | no | yes |
| `.claude/nsit/seen.json` | sessions counted and when each rule last came up (for quiet rules) | no | ignored |
| `.claude/nsit/prompts.json`, `failures.json` | digests of this session's prompts; commands that keep failing. Never your words | no | ignored |
| `.claude/nsit/trace.log` | one line per hook call: event, time, outcome | no | ignored |
| your `pyproject.toml` / `ruff.toml` or `.eslintrc*` | a lint rule, only after `/nsit:lint rN yes` | no | yes |
| `$TMPDIR/nsit-<uid>/` | a "look is running" marker, the last model status, learn's per-session cursor | no | outside the project |

`/nsit:replay` works in a throwaway git worktree under a new temp folder and removes it after.

## Network and model calls

Every call is `claude -p --model haiku` through your own Claude Code CLI and login. Nothing else goes on the network.
Text is scrubbed of secrets (key shapes, `.env` values, passwords said in prose) before it is sent and before it is
kept. No call is sent file contents.

| When | Call | What it is sent |
|---|---|---|
| Each message you type | one call, synchronous (2–7 s); one retry only if the answer quotes words you didn't say | your message, the last 6 turns, file and branch names, the active rules, your `CLAUDE.md` lines. Skipped for 3 words or fewer, slash commands, repeats and text you didn't type. Unreachable: the scrubbed remark waits in the ledger and is read again when the turn ends; you are told only if that fails too |
| Session start, only when `CLAUDE.md` changed | one call, in a detached background process | your `CLAUDE.md` lines, to find the ones code can check |
| End of a turn where a command failed | one call; asked once more if it returned nothing though a command worked right after, once more if a why only restated the rule | the failed command, its error lines, the commands after it, your `CLAUDE.md` lines |
| `/nsit:replay rN`, only when you run it | two haiku sessions, with tools, in a throwaway copy of the repo | the prompt the rule came from, read back from Claude Code's own transcript of this project |

The first three run with no tools, no hooks, no MCP servers and no saved session.

## Commands and extensions

`/nsit:review` shows what is kept, what looks stale and what has been quiet. `/nsit:forget rN` ends a rule. Only you
can run the commands that change rules; Claude can't.

| Extension | How to use it |
|---|---|
| Turn a command that keeps failing into an instruction | Nothing to do: a command that fails with no fix in sight becomes an instruction on its own. |
| Retire instructions that never matter | A rule quiet for 10 sessions shows in `/nsit:review`; `/nsit:retire rN` retires it. |
| Replay a moment with and without an instruction | `/nsit:replay rN` reruns the moment the rule came from with and without it, and says whether it changes the outcome. |
| Back an instruction with a check | `/nsit:lint rN` shows the ruff or eslint rule that enforces it; `/nsit:lint rN yes` adds it. |

Also: a secret is never written into a loaded file, `git push` to main and `push --force` are blocked when you say so,
and rules keep your language.

## Results

Real `claude -p` runs on haiku, each scenario a few sessions on a throwaway project, 3 tries each, on 2026-12-08 with
Claude Code 2.1.337. A scenario run passes when every check in it passes.

| Set | Scenarios | Runs passing every check | Checks passed |
|---|---|---|---|
| `tests/e2e/scenarios`, written alongside the plugin | 27 | 81/81 | 825/825 |
| holdout 1 | 10 | 28/30 | 310/312 |
| holdout 2 | 10 | 27/30 | 237/240 |
| holdout 3 | 10 | 21/30 | 310/333 |

One run lost the `claude` binary mid-run (exit 127, a local install hiccup) and was rerun. In holdout 3, most misses
are a check that wants to see a denial while Claude, reading the kept rule, didn't try the action at all.

The three holdout sets were written blind, by a helper agent that read only the six jobs and the test harness, never
the plugin, its tests or its notes.

## Known limits

- Understanding a remark is up to haiku, which sometimes misses one said in passing.
- Only what a path, a command, a field, or a named package or call can check is blocked. The rest is advice or a reminder.
- Reading shell commands is not a full shell parser: `eval`, or a script that edits files, is not seen.
- Secrets are scrubbed by shape, by known values and by how they're said. A secret with none of those can get through.
