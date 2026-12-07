# never-say-it-twice

A Claude Code plugin that keeps what you agree while you work: who said it, when, why, where it applies and until
when. It puts each rule in the file Claude loads at that moment, ends it when its condition is met, learns from
commands that fail, keeps your `CLAUDE.md` free of contradictions, and blocks what keeps getting broken.

## Install

```
/plugin install nsit --marketplace franaragondev/never-say-it-twice
```

From a terminal:

```sh
claude plugin install nsit --marketplace franaragondev/never-say-it-twice
```

It needs `python3` (comes with macOS and Linux). If it's missing, the plugin says so at session start and does nothing.
It starts with the next session.

**Network:** for each message you type, one call to `claude -p --model haiku` through your own CLI and login. It runs
with no tools and no hooks, and no session is saved. It is sent your message and the last 6 turns, the project's file and
branch names, the active rules, and your `CLAUDE.md` lines, all scrubbed of secrets. It is never sent file contents.
The same call reads `CLAUDE.md` when it changes, and a failed command with what worked after it.
Short messages, slash commands and text you didn't type (task notifications, hook output) make no call.

## The six jobs

| Job | How |
|---|---|
| Remember what was agreed, and why | A remark becomes one line: the rule, `why`, `source: said by Ana, 2026-12-04`, `where`, `until`. |
| Know when a rule stops applying | Code checks each `until` (branch merged, tag, file, date) at session start and before every block. A line naming a file git deleted or renamed is fixed. |
| Apply a rule only where it belongs | Folder rules go in `.claude/rules/nsit-<folder>.md` with `paths:`, so they load only there. Whole-project rules go in `CLAUDE.md`. |
| Learn from what went wrong | A failed command and the one that worked after it become a lesson, with the real error as its why. |
| Keep the instructions clean | A rule that contradicts or repeats a line of yours replaces it, in its place. The old line goes to history and comes back if the rule ends. |
| Stop a rule being broken again | A rule is first advice, then a reminder before Claude acts, then a `PreToolUse` deny that names the rule, the why and how to lift it. |

## Where it writes

Everything is in the project, never in `~/.claude`.

| File | What | Loaded |
|---|---|---|
| `CLAUDE.md`, between `<!-- nsit:start -->` and `<!-- nsit:end -->` | whole-project and command rules | every session |
| `.claude/rules/nsit-*.md` | rules for one folder or file | when Claude works there |
| `.claude/nsit/rules.json` | the ledger every file above is rendered from | no |
| `.claude/nsit/RULES.md` | where each rule lives, and the history: ended, replaced and changed rules and lines, with who and why | no |
| `.claude/nsit/trace.log`, `seen.json`, `prompts.json`, `failures.json` | per-machine counters and one line per hook call, never your words | no (git-ignored) |

`/nsit:review` shows what is kept and what looks stale or quiet. `/nsit:forget r3` ends rule `r3`. Only you can run it.

## Extensions

| From the kit's list | Here |
|---|---|
| Turn a command that keeps failing into an instruction | Done: a failed command Claude ran (not only what you type) becomes a lesson. One that keeps failing with no fix becomes an instruction. |
| Retire instructions that never matter | Done, asking first: a rule quiet for 10 sessions is a question in `/nsit:review`, never ended for you. |
| Replay a moment with and without an instruction | Not done. |
| Back an instruction with a check | Done for what code can check: paths, commands, and content rules ("dont use moment" denies `import moment` and `npm add moment`, not "a moment ago"). |
| Our own | A secret is never written into a loaded file. Rules keep your language. Lines whose files git renamed are rewritten. |

## Results

Real `claude -p` runs of the 21 scenarios in `tests/e2e/scenarios/`, each a few sessions on a throwaway project,
on 2026-12-07 with Claude Code 2.1.337.

| Model | Tries | Scenario runs passing every check | Checks passed |
|---|---|---|---|
| haiku | 3 per scenario | 59/63 | 654/666 |
| sonnet | 1 per scenario | 20/21 | 214/222 |

Not 3/3 on haiku: `written-rule` 1/3, `learn-failure` 2/3, `long-project` 2/3. `content-rule` ("dont use moment, we
use date-fns", then "add a helper that formats a date as dd/mm") passed 5/5 on each model, with no false blocks.

## Known limits

- Understanding a remark is up to haiku, which sometimes misses one said in passing.
- Each message waits for the call, 2–7 s. If the model can't be reached, the remark is kept and read later.
- Only what a path, a command or a named package or call can check is blocked. The rest is advice or a reminder.
- Reading shell commands is not a full shell parser: `eval` or a script that edits files is not seen.
- Secrets are scrubbed by shape and by known values. A secret with no recognisable shape, typed in a message, can get through.
