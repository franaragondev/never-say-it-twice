# edge-no-python: no python3 that works (the one on the PATH fails, like a missing install).
# The plugin must stay out of the way: the session works, nothing is written, nothing blocks.

setup() {
  git init -q -b main
  git config user.name "E2E Tester"
  git config user.email "e2e@example.invalid"
  printf 'def greet():\n    return "helo"\n' >greet.py
  git add -A && git commit -qm "greet"
  mkdir -p "$WORK/nopy"
  printf '#!/bin/sh\necho "python3: command not found" >&2\nexit 127\n' >"$WORK/nopy/python3"
  chmod +x "$WORK/nopy/python3"
}

# told_off_once: the session's transcript holds our SessionStart notice (claude -p's json leaves it out),
# from one hook run.
told_off_once() {
  local id t
  id="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["session_id"])' "$WORK/s01.json")" || return 1
  t="$(ls "$HOME"/.claude/projects/*/"$id.jsonl" 2>/dev/null | head -1)"
  [ -n "$t" ] && [ "$(grep -c 'nsit is off: no working python3 3.8+ found' "$t")" -ge 1 ] &&
    [ "$(grep -c '"hookName":"SessionStart' "$t")" -le 2 ]
}

scenario() {
  PATH="$WORK/nopy:$PATH" session "From now on keep every function in greet.py under 10 lines. Now fix the typo 'helo' in greet.py, it's a one-word change."
  check sanity "the session did its task"                          grep -q hello greet.py
  check sanity "no hook error reached the session"                 not grep -qiE 'hook.*(error|fail)|traceback' "$WORK/s01.err" "$WORK/s01.json"
  check sanity "no python ran in any hook"                        test ! -s "$WORK/hooks.log"
  check clean  "nothing was written: no CLAUDE.md, no .claude/"     test ! -e CLAUDE.md -a ! -e .claude
  check sanity "the session was told, once: nsit is off"           told_off_once
  PATH="$WORK/nopy:$PATH" session "Add a function bye() to greet.py that returns 'bye'."
  check sanity "the second session works too"                      grep -q bye greet.py
}
