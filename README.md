<!-- draft: read through before hand-in -->
# never-say-it-twice

A Claude Code plugin that keeps the rules you state while you work, with who, when, why, where and until when.
It puts each rule where it applies, ends it when its condition is met, and blocks the agent when it keeps breaking one.
It also learns from commands that fail, and keeps your CLAUDE.md free of contradictions and stale lines.

```sh
claude plugin install nsit --marketplace franaragondev/never-say-it-twice
```

It needs `python3` 3.8+ (standard library only) and a logged-in `claude`. Add `--scope project` to install it for everyone
on the repo. It starts with the next session.

**Yes, it calls a model.** For each message you send, one call to `claude -p --model haiku`, through your own CLI and
login, with no tools, no MCP servers, no hooks and no session saved (about $0.0003 and 2–7 s). It is sent your
message and the last 6 turns, the project's file names (up to 300) and branch names, the active rules (id and text),
and your `CLAUDE.md` lines. All of it is scrubbed of secrets first. It is never sent file contents (other than your
`CLAUDE.md` lines), `.env` values, secrets, or anything from other projects. Skipped: messages of three words or
fewer, slash commands, and the same words again in one session when they already left a rule. Two more moments make
the same kind of call:
- **When `CLAUDE.md` changed:** its lines are read in the background, so the session doesn't wait.
- **When a turn ends after a failed command:** the command, its error lines (scrubbed) and the commands that worked
  after it are sent.

If an answer uses words that are only in project text, the call is retried once.

## Where it writes

Everything is in the project. Nothing goes in `~/.claude`.

| File | What it holds | Loaded by Claude | Git |
|---|---|---|---|
| `CLAUDE.md`, between `<!-- nsit:start -->` and `<!-- nsit:end -->` | rules for the whole project or for a command | every session | committed |
| `CLAUDE.md`, a line ending in `<!-- nsit:rN -->` | a rule that replaced one of your lines, in that line's place | every session | committed |
| `.claude/rules/nsit-<folder>.md` | rules for one folder or file (`paths:` at the top) | when Claude works on a matching file | committed |
| `.claude/nsit/rules.json` | the ledger every file above is rendered from | no | committed |
| `.claude/nsit/RULES.md` | where each rule lives, its full provenance, and the history: ended, replaced and removed rules and lines, with why | no | committed |
| `.claude/nsit/seen.json` | per-machine counters: sessions, when each rule last came up | no | git-ignored |
| `.claude/nsit/trace.log` | one line per hook call (see below) | no | git-ignored |
| `.claude/nsit/prompts.json`, `failures.json` | this session's prompt hashes (never the words), and counts of commands that keep failing | no | git-ignored |

Each kept rule is one line:

```
- Leave pages/pricing.html alone. — why: the redesign rewrites it · source: said by Ana, 2026-12-04 · where: pages/pricing.html · until: branch redesign merged · blocked 2× · id: r1
```

A why is your words or the error's. When you gave none it says "why: not given".

Your own `CLAUDE.md` lines stay as you wrote them. A line is changed only when a new rule contradicts or repeats it, or
when git shows the file it points at was deleted or renamed. A replacing rule is written in your line's place, and a
renamed path is rewritten in place. A line that points only at deleted files is removed. The old text goes to the
history in `RULES.md`, and if the replacing rule ends, your line comes back. Edit any rendered line by hand and the
plugin takes your edit in.

Outside the project it keeps only per-session notes in the temp folder: nothing there outlives the project, so a
fresh clone at the same path behaves like the first.

## How rules are enforced

- **Advise.** A preference starts as a line in the right file.
- **Remind.** If the agent breaks it, it is added to the context of the next message that touches the same path,
  command or words, before Claude acts.
- **Deny.** If it is broken again, the `PreToolUse` hook refuses the edit or command, and says which rule, why, and how
  to lift it.

A plain "don't" about a path or a command is denied from the start, whether you said it or wrote it in `CLAUDE.md`.
A rule about part of a file ("the column order of export.py") only reminds, because blocking the whole file would stop
edits you allow. Shell commands are read for the files they change (`sed -i`, redirects, `mv`, `rm`, `git checkout --`,
formatters, and more). Claude can't edit the plugin's files, its block in `CLAUDE.md`, or the lines it enforces, so it
can't lift a rule. Only you can.

## How rules end

A rule with an "until" ends when code sees the condition: a branch merged, a tag, a file created or deleted, a date.
This is checked at session start and before every block, so a merge lifts a block mid-session. An ended rule leaves
the loaded files and goes to the history in `RULES.md`. A rule that has not come up in 10 sessions is listed as a
question in `/nsit:review` (one with an "until" is left to it). It is never ended for you.

## Commands

- `/nsit:review` shows what is kept, where each rule lives, what looks stale, what keeps being broken, and what has
  been quiet. It changes nothing.
- `/nsit:forget r3` ends rule `r3`, and it moves to the history. The model can't run it: it runs the plugin's script
  directly.

## trace.log

The plugin fails open: if anything goes wrong, Claude carries on as if it weren't there. So every hook call leaves one
line in `.claude/nsit/trace.log`: time, session, event, outcome, milliseconds, and when it failed open a fixed word (no
python, timeout, model timeout, the exception's name). It never holds your messages. It is capped at 64 KB, and nothing
is written in a project the plugin hasn't written to before.

## Uninstall

```sh
claude plugin uninstall nsit@never-say-it-twice
```

That stops the hooks. The files stay, because they are your project's. To remove them, delete the block between the
`nsit` markers in `CLAUDE.md`, `.claude/rules/nsit-*.md` and `.claude/nsit/`. A line ending in `<!-- nsit:rN -->`
replaced one of yours. `RULES.md` holds your original, so you can put it back.

## Known limits

- Understanding a remark is up to haiku. It sometimes misses a decision said in passing. It sometimes writes a rule
  in English for a remark in another language.
- Each message waits for the call, 2–7 s. When the model can't be reached, the remark is kept, scrubbed, and read later.
- Only what a path or a command can check is blocked. Everything else is advice or a reminder.
- Reading shell commands is not a full shell parser: a command built at run time (`eval`, a script that edits files)
  is not seen.
- Secret scrubbing works by shape and by known values (`.env` files, secret environment variables). A secret with no
  recognisable shape, typed in a message, can get through.
- Rules about branches and tags need git.
- A command that keeps failing becomes an instruction only in a project where the plugin already keeps something.
- Tested on macOS with Claude Code 2.1.337. Not tested on Windows.
