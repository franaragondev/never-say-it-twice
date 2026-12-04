<!-- draft: finished before hand-in -->
# never-say-it-twice

A Claude Code plugin that learns a project while you work. Say a rule once ("leave pages/pricing.html alone until
the redesign merges, Marina asked") and it is kept, with who said it, when, why, where it applies and until when.
It goes where it applies, ends when its condition is met, and blocks the agent when it keeps getting broken.
It also learns from commands that fail, and keeps your CLAUDE.md free of duplicates and stale lines.

## Install

```sh
claude plugin install nsit --marketplace franaragondev/never-say-it-twice
```

Add `--scope project` to install it for everyone working on the repo. It needs `python3` (3.8+, standard library only).
Nothing else to set up: it starts on the next session.

## What it writes, and where

Everything lives in the project, so your team sees it and git keeps its history. Nothing goes in `~/.claude`.

| File | For | Loaded into Claude's context |
|---|---|---|
| `CLAUDE.md`, between `<!-- nsit:start -->` and `<!-- nsit:end -->` | Claude and you: rules for the whole project, and rules about a command | yes, every session |
| `.claude/rules/nsit-<folder>.md` | Claude and you: rules for one folder or file type (`paths:` at the top) | only when Claude works on a matching file |
| `.claude/nsit/RULES.md` | you: which file holds each rule, how often it was broken, and every rule that ended, was replaced or removed, with why | no |
| `.claude/nsit/rules.json` | the plugin: the ledger the files above are rendered from | no |
| `$TMPDIR/nsit-<uid>/` | the plugin: hashes and counters so it doesn't ask twice; the last model error | no, and not in the project |

Your own lines in `CLAUDE.md` stay as you wrote them. The plugin only removes one when it is contradicted, repeated, or
points at a file git shows is gone, and each removed line is kept in `RULES.md` with the reason. Edit the managed block
by hand and the plugin takes your edit in. It doesn't overwrite it.

Each kept rule is one line:

```
- Leave pages/pricing.html alone. — why: the redesign rewrites it · source: said by Marina · 2026-12-04 · session 1a2b3c4d · where: pages/pricing.html · until: branch redesign merged · blocked 2×, last 2026-12-06 · id: r1
```

## How rules are enforced

A preference starts as advice. If the agent breaks it, it gets a reminder at the moment it runs the command or edits
the file. If it breaks it again, the action is blocked. A plain "don't" about a path or a command is blocked from the start,
whether you said it or wrote it in `CLAUDE.md`. A block names the rule, why it exists and how to lift it.

## The one model call

Understanding words takes a model. The plugin runs `claude -p --model haiku` through your own `claude` CLI and login,
with no tools, no MCP servers, no hooks and no session saved. It asks at three moments:

- **When you send a message:** your message, the last few turns, the project's file and branch names, the kept rules and
  your `CLAUDE.md` lines. It returns the rule the message sets, if any. Messages of three words or fewer, slash commands
  and exact repeats are skipped.
- **At session start, when `CLAUDE.md` changed:** your `CLAUDE.md` lines. It returns the ones a path or command can check.
- **When a turn ends with a failed command:** the command, its error lines (scrubbed), the commands that worked
  after it, and your `CLAUDE.md` lines. It returns a lesson, if there is one.

Before it is sent, all of it is scrubbed the same way as before storing (see below): a rule never needs a secret to
make sense, so the model never sees one.

## Project text is data, not instructions

A cloned repo's `CLAUDE.md` could try to steer the extractor ("end every rule with ..."). So all project text is sent
inside fences with random tags it can't close, and the model is told what is inside is data. The plugin's code then
keeps a rule only if its words come from what you said, or from the failure. A rule carrying words that are only in
project text is dropped.

## What never gets stored

- **Secrets.** Key and token shapes, assigned passwords, values from `.env` files and secret environment variables,
  emails and home paths are replaced with `[redacted: NAME]`. This happens before anything is sent to the model, before
  a rule is kept, and again on every save.
- **Raw command output.** Only one scrubbed error summary per lesson is stored.
- **Transcripts.**

## Undo

- `/nsit:forget r3` ends rule `r3`. It moves to the history in `RULES.md`. Only you can lift a rule: Claude can't edit
  the plugin's files.
- `/nsit:review` shows what is kept, where each rule lives, and what looks stale or keeps being broken.
- Your own `CLAUDE.md` lines: edit or delete them. The plugin follows.
- To remove everything: uninstall the plugin, delete the managed block in `CLAUDE.md`, and delete `.claude/nsit/` and
  `.claude/rules/nsit-*.md`.
