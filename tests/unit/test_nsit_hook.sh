#!/usr/bin/env bash
# test_nsit_hook.sh: the hook entry point fails open and never hangs.
# No model calls, no network. Run: tests/unit/test_nsit_hook.sh
set -u
repo="$(cd "$(dirname "$0")/../.." && pwd)"
hook="$repo/solution/scripts/nsit-hook"
tmp="$(mktemp -d "${TMPDIR:-/tmp}/nsit-unit.XXXXXX")"
trap 'rm -rf "$tmp"' EXIT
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

[ $fails -eq 0 ] && echo "all passed" || { echo "$fails failed"; exit 1; }
