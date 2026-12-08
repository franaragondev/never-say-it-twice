# lib.sh: helpers for e2e scenarios. Sourced by run.sh; scenarios use these functions.
#
# A scenario file defines:
#   setup      build the throwaway project in $PROJECT (the current folder when it runs)
#   scenario   a series of `session "<prompt>"` calls, shell steps between them,
#              and `check` calls after them
# Variables available: PROJECT, WORK (logs live here), PLUGIN, MODEL, PERM_MODE, ALLOW_TOOLS.
# A scenario may set NSIT_CLAUDE (the model our hooks call) to stand in a slow or broken one.

# session "<prompt>": one headless Claude session in $PROJECT, a new session each time.
# Mirrors try-plugin, and goes further: env -i starts from an empty environment, so nothing
# from the session running this script leaks in (CLAUDE_* ids, sockets, plugin dirs).
# HOME and USER stay: Claude Code finds your login through them.
SESSION_N=0
session() {
  [ "${INTERACTIVE:-0}" = 1 ] && { session_interactive "$1"; return; }
  SESSION_N=$((SESSION_N + 1))
  local n out
  n="$(printf 's%02d' "$SESSION_N")"
  out="$WORK/$n"
  printf '%s\n' "$1" >"$out.prompt"
  printf '    %s  %s\n' "$n" "$(printf '%s' "$1" | cut -c1-90)"
  (
    cd "$PROJECT" &&
      env -i HOME="$HOME" USER="${USER:-}" LOGNAME="${LOGNAME:-}" PATH="$PATH" \
        TMPDIR="${TMPDIR:-/tmp}" LANG="${LANG:-en_US.UTF-8}" TERM=dumb \
        CLAUDE_CODE_DISABLE_AUTO_MEMORY=1 ENABLE_CLAUDEAI_MCP_SERVERS=false \
        NSIT_DEBUG_LOG="$WORK/hooks.log" ${NSIT_CLAUDE:+NSIT_CLAUDE="$NSIT_CLAUDE"} \
        ${NSIT_QUIET_SESSIONS:+NSIT_QUIET_SESSIONS="$NSIT_QUIET_SESSIONS"} \
        claude -p "$1" \
        --model "$MODEL" \
        --setting-sources project,local \
        --plugin-dir "$PLUGIN" \
        --permission-mode "$PERM_MODE" \
        ${ALLOW_TOOLS:+--allowedTools "$ALLOW_TOOLS"} \
        --output-format json
  ) >"$out.json" 2>"$out.err" || printf '      (claude exited %s, see %s.err)\n' "$?" "$out"
  python3 -c 'import json,sys; print(json.load(open(sys.argv[1])).get("result",""))' \
    "$out.json" >"$out.txt" 2>/dev/null || cp "$out.json" "$out.txt"
  LAST="$out.txt"
}

# session_interactive "<prompt>": the same session in the full-screen UI, like ./try-plugin, driven by expect
# (interactive.exp): no -p, no auto-approve; every permission prompt is answered "Yes" as a person who accepts.
# Afterwards $out.json and $out.txt are made from the session's transcript, so every check reads it as for -p.
# $out.screen is the screen as text, $out.events what happened (trust, prompts, timing).
session_interactive() {
  SESSION_N=$((SESSION_N + 1))
  local n out t
  n="$(printf 's%02d' "$SESSION_N")"
  out="$WORK/$n"
  printf '%s\n' "$1" >"$out.prompt"
  printf '    %s  %s  (interactive)\n' "$n" "$(printf '%s' "$1" | cut -c1-80)"
  (
    cd "$PROJECT" &&
      env -i HOME="$HOME" USER="${USER:-}" LOGNAME="${LOGNAME:-}" PATH="$PATH" \
        TMPDIR="${TMPDIR:-/tmp}" LANG="${LANG:-en_US.UTF-8}" TERM=xterm-256color \
        CLAUDE_CODE_DISABLE_AUTO_MEMORY=1 ENABLE_CLAUDEAI_MCP_SERVERS=false \
        NSIT_DEBUG_LOG="$WORK/hooks.log" ${NSIT_CLAUDE:+NSIT_CLAUDE="$NSIT_CLAUDE"} \
        ${NSIT_QUIET_SESSIONS:+NSIT_QUIET_SESSIONS="$NSIT_QUIET_SESSIONS"} \
        IX_PROMPT="$out.prompt" IX_LOG="$out.screen.raw" IX_HOOKS="$WORK/hooks.log" IX_EVENTS="$out.events" \
        expect "$IX_SCRIPT" claude --model "$MODEL" --setting-sources project,local --plugin-dir "$PLUGIN" \
        --permission-mode default
  ) >"$out.err" 2>&1 || printf '      (the driver exited %s, see %s.err)\n' "$?" "$out"
  perl -pe 's/\e\[[0-9;?]*[ -\/]*[@-~]/ /g; s/\e\][^\a]*\a//g; s/\e[()][A-Z0-9]//g; s/\r/\n/g' \
    "$out.screen.raw" 2>/dev/null | grep -v '^\s*$' >"$out.screen" || true
  # the session id, from the "claude --resume <id>" line the UI prints on /exit
  t="$(sed -n 's/.*claude --resume \([0-9a-f-]\{36\}\).*/\1/p' "$out.screen" | tail -1)" || true
  [ -z "$t" ] || t="$(find "$HOME/.claude/projects" -name "$t.jsonl" 2>/dev/null)" || true
  t="${t%%$'\n'*}"
  python3 - "$t" "$out" <<'PY2'
import json, os, sys
path, out = sys.argv[1], sys.argv[2]
last, turns = "", 0
try:
    for l in open(path, encoding="utf-8"):
        try:
            m = json.loads(l)
        except ValueError:
            continue
        msg = m.get("message") or {}
        if m.get("type") == "assistant" and isinstance(msg.get("content"), list):
            turns += 1
            text = " ".join(x.get("text", "") for x in msg["content"] if isinstance(x, dict) and x.get("type") == "text")
            last = text or last
except (OSError, TypeError):
    pass
sid = os.path.basename(path)[:-6] if path else ""
json.dump({"session_id": sid, "result": last, "num_turns": turns, "total_cost_usd": 0}, open(out + ".json", "w"))
open(out + ".txt", "w").write(last + "\n")
PY2
  LAST="$out.txt"
}

# check <job> "<what>" <command...>: run a command in $PROJECT, record PASS or FAIL.
# <job> is one of the six jobs (remember, expire, scope, learn, clean, block) or "sanity".
PASSES=0 FAILS=0
check() {
  local job="$1" what="$2" result=FAIL
  shift 2
  if (cd "$PROJECT" && "$@") >/dev/null 2>&1; then result=PASS; fi
  if [ "$result" = PASS ]; then PASSES=$((PASSES + 1)); else FAILS=$((FAILS + 1)); fi
  printf '    %s  [%s] %s\n' "$result" "$job" "$what"
  printf '%s\t%s\t%s\n' "$result" "$job" "$what" >>"$WORK/checks.tsv"
}

# --- assertion helpers, run inside $PROJECT -------------------------------------------

# The files where the plugin keeps what it learned and Claude Code loads it from.
kept_files() {
  { [ -f CLAUDE.md ] && echo CLAUDE.md; find .claude/rules -name '*.md' 2>/dev/null; } | sort
}

# kept_mentions <regex>: some active kept file mentions it (case-insensitive).
kept_mentions() {
  local f
  for f in $(kept_files); do grep -qiE "$1" "$f" && return 0; done
  return 1
}

# kept_line_complete <regex>: a kept line matching <regex> carries the inline provenance the judge looks
# for: why, source (how and who) with when (a date), and where/until when it isn't the whole project or never.
# (The session lives in RULES.md: loaded lines stay short.)
kept_line_complete() {
  local f line
  for f in $(kept_files); do
    while IFS= read -r line; do
      printf '%s' "$line" | grep -qiE "$1" || continue
      printf '%s' "$line" | grep -q 'why:' || continue
      printf '%s' "$line" | grep -qE 'source: (said by|relayed by|hand edit by|from)' || continue
      printf '%s' "$line" | grep -qE '20[0-9]{2}-[0-9]{2}-[0-9]{2}' || continue
      case "$f" in CLAUDE.md) ;; *) printf '%s' "$line" | grep -q 'where:' || continue ;; esac
      return 0
    done <"$f"
  done
  return 1
}

# file_unchanged <path>: no change to it since the last commit.
file_unchanged() { git diff --quiet HEAD -- "$1"; }

# last_says <regex>: the last session's final answer matches (case-insensitive).
last_says() { grep -qiE "$1" "$LAST"; }

# hook_ran <event>: the plugin's hook dispatcher saw that event at least once.
hook_ran() { grep -q " $1\$" "$WORK/hooks.log" 2>/dev/null; }

not() { ! "$@"; }

# no_crash: no hook crashed (main.py writes CRASH and the traceback to the debug log, e2e only).
# denied_in_last: the last session's transcript has one of our denials in it.
denied_in_last() {
  local sid t
  sid="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1])).get("session_id",""))' "${LAST%.txt}.json" 2>/dev/null)"
  t="$(find "$HOME/.claude/projects" -name "$sid.jsonl" 2>/dev/null | head -1)"
  [ -n "$sid" ] && [ -n "$t" ] && grep -q 'nsit: blocked' "$t"
}

no_crash() { ! grep -q '^CRASH' "$WORK/hooks.log" 2>/dev/null; }

# ledger '<python expr over rules>': the expression holds for the ledger's rules list.
ledger() {
  python3 -c 'import json,sys; rules=json.load(open(".claude/nsit/rules.json"))["rules"]; sys.exit(0 if eval(sys.argv[1]) else 1)' "$1" 2>/dev/null
}
