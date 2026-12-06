#!/usr/bin/env bash
# test_nsit_hook.sh: the hook entry point fails open and never hangs.
# No model calls, no network. Run: tests/unit/test_nsit_hook.sh
set -u
repo="$(cd "$(dirname "$0")/../.." && pwd)"
hook="$repo/solution/scripts/nsit-hook"
tmp="$(mktemp -d "${TMPDIR:-/tmp}/nsit-unit.XXXXXX")"
trap 'rm -rf "$tmp"' EXIT
# The hook writes its trace into the project: never let that be the folder this runs from.
export CLAUDE_PROJECT_DIR="$tmp/project"
mkdir -p "$CLAUDE_PROJECT_DIR"
fails=0
ok()  { printf '  PASS  %s\n' "$1"; }
bad() { printf '  FAIL  %s\n' "$1"; fails=$((fails + 1)); }

# 1. A normal event reaches the Python dispatcher.
echo '{"hook_event_name":"SessionStart"}' | NSIT_DEBUG_LOG="$tmp/a.log" "$hook"
[ $? -eq 0 ] && grep -q ' SessionStart$' "$tmp/a.log" 2>/dev/null &&
  ok "dispatches an event to python" || bad "dispatches an event to python"

# 2. Bad input: exit 0, no output (no opinion).
out="$(echo 'not json' | "$hook")"
[ $? -eq 0 ] && [ -z "$out" ] && ok "bad input: exit 0, silent" || bad "bad input: exit 0, silent"

# 3. Our own nested extractor call (NSIT_INNER=1) runs no hook at all.
echo '{"hook_event_name":"X"}' | NSIT_INNER=1 NSIT_DEBUG_LOG="$tmp/b.log" "$hook"
[ $? -eq 0 ] && [ ! -e "$tmp/b.log" ] && ok "NSIT_INNER=1 skips the hook" || bad "NSIT_INNER=1 skips the hook"

# 4. A python3 that hangs (like a stub waiting on a dialog) is given up after the timeout.
mkdir -p "$tmp/hang" "$tmp/broken"
printf '#!/bin/sh\nsleep 30\n' >"$tmp/hang/python3"
printf '#!/bin/sh\nexit 1\n' >"$tmp/broken/python3"
chmod +x "$tmp/hang/python3" "$tmp/broken/python3"
start=$(date +%s)
echo '{}' | PATH="$tmp/hang:$PATH" "$hook"
rc=$? took=$(($(date +%s) - start))
[ $rc -eq 0 ] && [ $took -le 6 ] && ok "hanging python3: exit 0 in ${took}s" || bad "hanging python3: exit $rc in ${took}s"

# 5. A python3 that does not run: exit 0, nothing logged.
echo '{"hook_event_name":"X"}' | PATH="$tmp/broken:$PATH" NSIT_DEBUG_LOG="$tmp/c.log" "$hook"
[ $? -eq 0 ] && [ ! -e "$tmp/c.log" ] && ok "broken python3: does nothing" || bad "broken python3: does nothing"

# 6. A module in the current folder can't shadow ours (python runs with -I).
mkdir -p "$tmp/proj"
printf 'raise SystemExit(7)\n' >"$tmp/proj/json.py"
(cd "$tmp/proj" && echo '{"hook_event_name":"SessionStart"}' | NSIT_DEBUG_LOG="$tmp/d.log" "$hook")
[ $? -eq 0 ] && grep -q SessionStart "$tmp/d.log" 2>/dev/null &&
  ok "a json.py in the project is not imported" || bad "a json.py in the project is not imported"

# 7. python is probed once per session, not on every hook call.
real="$(command -v python3)"
mkdir -p "$tmp/count" "$tmp/t7"
printf '#!/bin/sh\necho "$*" >>"%s"\nexec "%s" "$@"\n' "$tmp/count/calls" "$real" >"$tmp/count/python3"
chmod +x "$tmp/count/python3"
for i in 1 2 3; do
  echo '{"session_id":"sess-7","hook_event_name":"PreToolUse"}' | TMPDIR="$tmp/t7" PATH="$tmp/count:$PATH" "$hook"
done
probes="$(grep -c '^-c ' "$tmp/count/calls" 2>/dev/null || true)"
[ "$probes" = 1 ] && ok "3 hook calls, 1 python probe" || bad "3 hook calls, ${probes:-0} python probes"

# 8. A hanging python3 costs its timeout once per session, then nothing.
mkdir -p "$tmp/t8"
echo '{"session_id":"sess-8"}' | TMPDIR="$tmp/t8" PATH="$tmp/hang:$PATH" "$hook"
start=$(date +%s)
for i in 1 2 3; do echo '{"session_id":"sess-8"}' | TMPDIR="$tmp/t8" PATH="$tmp/hang:$PATH" "$hook"; done
took=$(($(date +%s) - start))
[ $took -le 1 ] && ok "hanging python3: later calls in the session take ${took}s" ||
  bad "hanging python3: later calls in the session take ${took}s"

# 9. A session id that isn't a plain name is never used as a file name.
mkdir -p "$tmp/t9"
echo '{"session_id":"../../evil","hook_event_name":"SessionStart"}' | TMPDIR="$tmp/t9" NSIT_DEBUG_LOG="$tmp/e.log" "$hook"
[ ! -e "$tmp/evil" ] && [ -z "$(find "$tmp/t9" -name 'python-*' 2>/dev/null)" ] && grep -q SessionStart "$tmp/e.log" &&
  ok "unsafe session id: no cache file, hook still runs" || bad "unsafe session id: no cache file, hook still runs"

# 10. No working python3: SessionStart says the plugin is off, once; every other hook stays silent.
mkdir -p "$tmp/t10"
start="$(echo '{"session_id":"sess-10","hook_event_name":"SessionStart"}' | TMPDIR="$tmp/t10" PATH="$tmp/broken:$PATH" "$hook")"
rest="$(for e in UserPromptSubmit PreToolUse Stop; do
  echo '{"session_id":"sess-10","hook_event_name":"'$e'"}' | TMPDIR="$tmp/t10" PATH="$tmp/broken:$PATH" "$hook"; done)"
[ "$start" = '{"systemMessage": "nsit is off: no working python3 3.8+ found"}' ] && [ -z "$rest" ] &&
  ok "no python3: one off notice at SessionStart, nothing else" || bad "no python3: notice '$start', rest '$rest'"

[ $fails -eq 0 ] && echo "all passed" || { echo "$fails failed"; exit 1; }
