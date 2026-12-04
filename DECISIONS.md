# Decisions

Newest last. Each: date, what, why, what else we considered. Kept under 150 lines.

## 2026-12-04 · Distribution beats accumulation: a rule lives where it applies
- **What:** every rule the plugin learns goes to one place, the narrowest that still reaches the agent in time.
  Project-wide → a short managed block in `CLAUDE.md`. One folder or file type → `.claude/rules/nsit-*.md`
  with `paths:` (Claude Code loads it only when a matching file is touched). One command or moment →
  `PreToolUse` context, shown at that moment only. Each rule lives in one layer: no copies.
- **Why:** `CLAUDE.md` is loaded every session and every line costs attention; a rule in the wrong place
  is as bad as no rule. This is the routing idea of the Proxify guide (Context Distribution, Writing CLAUDE.md).
- **Considered:** everything in `CLAUDE.md` (what the brief calls the problem); skills per rule (loaded on
  the model's choice, so not reliable for "don't").

## 2026-12-04 · The enforcement ladder: a rule moves up a step when it keeps getting broken
- **What:** `CLAUDE.md` / rules advise → `PreToolUse` reminds at the moment → `PreToolUse` denies.
  A rule starts at the lowest step that fits; each recorded violation moves it up one. The deny message
  says which rule, why, and how to lift it.
- **Why:** the guide's ladder: CLAUDE.md is a polite request, a hook is a locked door. Blocking on the
  first try is rude; reminding forever is what the brief asks us to stop.
- **Considered:** writing `permissions.deny` as a top step. Not now: permissions are for absolute access
  control and don't expire, while our rules mostly have an end condition, which is conditional logic: a hook.

## 2026-12-04 · Hooks do the work, one narrow model call understands the words
- **What:** deterministic hooks do capture, storage, recall, expiry, staleness checks and blocking.
  One synchronous `claude -p --model haiku` call, on `UserPromptSubmit`, turns a remark into a structured
  rule (text, why, who, where, until, what it replaces, a checkable pattern). On timeout or error: a
  plain-text fallback, never a lost remark.
- **Why:** we're scored on unseen scenarios, three tries each. Code gives the same answer three times;
  only the language part needs a model. A synchronous call means the rule exists before the next session.
- **Considered:** (B) a model curator after the session: understands best, but back-to-back sessions
  start before it finishes, and `SessionEnd` has a 1.5s default timeout. (C) Claude writes its own
  memory through a skill: in headless `-p` its edits are denied, and compliance varies between tries.
  The guide prefers `Stop` for learning hooks; we use `UserPromptSubmit` so the rule already applies
  to the turn in which it was said.

## 2026-12-04 · Wide prefilter, the model says "no decision here"
- **What:** the cheap filter in front of the model is tuned for recall, not precision: any prompt that
  could hold a rule, reason, preference or correction goes to haiku, which may answer "none".
- **Why:** if a regex gates the model, new phrasing and other languages slip past it and the model is
  pointless. A missed rule costs more than a 1-2s call.
- **Considered:** a precise regex gate (cheaper, misses unseen wording); calling the model on every prompt
  (simplest, but pays for "run the tests").

## 2026-12-04 · Only checkable rules can block
- **What:** the extractor must return a command regex or a path glob for a rule to be enforceable.
  No pattern → the rule can only advise and remind, never deny.
- **Why:** a deny must be predictable and explainable. A hook can't judge free text, and must never block
  on a guess.

## 2026-12-04 · Every kept line says why, who, when, where and until
- **What:** rendered rules carry their provenance inline, short, e.g.
  `- Leave pages/pricing.html alone. — why: redesign rewrites it, edits conflict · by: Marta · 2026-12-04 · session 1a2b3c4d · where: pages/pricing.html · until: branch redesign merged`
  The ledger (`.claude/nsit/`) holds the same facts for the code; the markdown is what agents and people read.
- **Why:** the judge is a model reading what we kept: it checks each entry says why, where it came from
  and where it applies. So does a teammate who opens `CLAUDE.md`.

## 2026-12-04 · Everything the plugin keeps lives in the project, written by hook scripts
- **What:** `CLAUDE.md`, `.claude/rules/`, `.claude/nsit/`. Never `~/.claude` or `${CLAUDE_PLUGIN_DATA}`.
  Hook scripts write the files themselves, not Claude's Edit tool.
- **Why:** the scorer reads what the plugin kept, on another machine; the team shares it through git.
  In headless `claude -p` nothing answers permission prompts, so edits through Claude's tools are denied.
- **Considered:** plugin data dir (invisible to the judge and the team, lost on uninstall).

## 2026-12-04 · Runtime: python3 standard library, and the plugin fails open
- **What:** hooks are a bash entry (`scripts/nsit-hook`) and Python 3.8+ stdlib, run with `-I`. The entry
  runs python3 once with a 3s timeout before trusting it; on macOS it skips `/usr/bin/python3` when there
  are no Command Line Tools (that stub opens an install dialog). No working python3, or any error: exit 0,
  no output. Scripts live in `scripts/`, not `bin/`.
- **Why:** no install step, nothing to download. A broken plugin must never block someone's session.
  `-I` keeps files in the user's project from shadowing our modules. `claude plugin validate` warns that
  claude.ai refuses plugins with files in `bin/`.
- **Considered:** Node (not there with Claude Code's native installer), pure bash plus jq (jq is often missing).

## 2026-12-04 · One command to install
- **What:** `claude plugin install never-say-it-twice --marketplace franaragondev/never-say-it-twice`
  (add `--scope project` to share it with the team through `.claude/settings.json`). From a clone:
  the same command with the clone's path as `--marketplace`.
- **Why:** the brief asks for one command. `--marketplace` adds the marketplace if needed, then installs:
  one command, not "marketplace add" + "install".
- **Considered:** a setup script (more to read and trust); `--plugin-dir` (per session, not an install).

## 2026-12-04 · No session transcripts in the repo
- **What:** we hand in `.worklog/` as the kit asks, and not the raw Claude Code transcripts.
- **Why:** the kit doesn't require them; they carry account context and paths, and score nothing.
- **Considered:** a hook that copies and scrubs each transcript (one missed pattern leaks).

## 2026-12-04 · Test the way we're scored: headless sessions in a row on a throwaway project
- **What:** `tests/e2e/run.sh` builds a git project under `mktemp` (outside home), then runs `claude -p`
  sessions one after another with only our plugin: `env -i`, auto memory and claude.ai connectors off,
  `--setting-sources project,local`. It checks files, not vibes. Default `--permission-mode acceptEdits`
  ("the person accepts every change"); `manual` for the nobody-answers case. First scenario: the brief's
  "leave that page alone until the redesign is merged" (remember, scope, block, expire).
- **Why:** they won't say how they test; this is the hardest version we can run cheaply. Claude's own
  memory or our setup leaking in would make the plugin look better than it is.
- **Considered:** clicking through sessions by hand (slow, not repeatable); `claude plugin eval` (single
  session per case, no state carried between sessions).
