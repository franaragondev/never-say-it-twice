# find-python.sh: sourced by nsit-hook. Finds a python3 that really runs.
#
# "python3 is on the PATH" is not enough. On a Mac without the Command Line Tools,
# /usr/bin/python3 is a stub: running it opens an install dialog and fails. So:
#   1. on macOS, skip /usr/bin/python3 when xcode-select reports no developer tools
#      (we never run the stub, so no dialog);
#   2. run the candidate once, with a hard timeout, and require Python 3.8 or newer.
# NSIT_PYTHON, when set, is tried first.

# nsit_run_with_timeout SECONDS CMD...: run CMD with no input or output, kill it after
# SECONDS. Returns CMD's exit status, or 124 on timeout. Plain bash: macOS has no `timeout`.
nsit_run_with_timeout() {
  local secs="$1" ticks=0 pid
  shift
  "$@" </dev/null >/dev/null 2>&1 &
  pid=$!
  while kill -0 "$pid" 2>/dev/null; do
    if [ "$ticks" -ge $((secs * 10)) ]; then
      kill -9 "$pid" 2>/dev/null
      wait "$pid" 2>/dev/null
      return 124
    fi
    sleep 0.1
    ticks=$((ticks + 1))
  done
  wait "$pid"
}

# nsit_find_python: print the path of a working python3 (3.8+), or return 1.
nsit_find_python() {
  local name path
  for name in "${NSIT_PYTHON:-}" python3; do
    [ -n "$name" ] || continue
    path="$(command -v "$name" 2>/dev/null)" || continue
    if [ "$(uname -s)" = Darwin ] && [ "$path" = /usr/bin/python3 ] &&
       ! xcode-select -p >/dev/null 2>&1; then
      continue
    fi
    if nsit_run_with_timeout 3 "$path" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)'; then
      printf '%s\n' "$path"
      return 0
    fi
  done
  return 1
}

# --- one probe per session --------------------------------------------------------------
# Every Edit or Bash call fires two hooks. Probing python each time would double the python
# runs, and a hanging python3 would cost 3s on every tool call. So the result of the probe,
# a path or "none", is cached per session in a private folder: ${TMPDIR}/nsit-<uid>/.

# nsit_session_id JSON: the hook input's session_id, only when it is a safe file name.
nsit_session_id() {
  printf '%s' "$1" |
    sed -n 's/.*"session_id"[[:space:]]*:[[:space:]]*"\([A-Za-z0-9_-]\{1,128\}\)".*/\1/p' |
    head -n 1
}

# nsit_cache_dir: print our private cache folder, creating it (mode 700). Returns 1 if it
# can't be made, or isn't a real folder owned by us: then we don't cache at all.
nsit_cache_dir() {
  local d="${TMPDIR:-/tmp}"
  d="${d%/}/nsit-$(id -u)"
  [ -d "$d" ] || (umask 077 && mkdir "$d") 2>/dev/null || return 1
  [ -d "$d" ] && [ ! -L "$d" ] && [ -O "$d" ] || return 1
  printf '%s\n' "$d"
}

# nsit_python_for_session JSON: like nsit_find_python, but probes once per session.
nsit_python_for_session() {
  local id dir file="" cached py status
  id="$(nsit_session_id "$1")"
  if [ -n "$id" ] && dir="$(nsit_cache_dir)"; then
    file="$dir/python-$id"
    if [ -f "$file" ] && [ ! -L "$file" ]; then
      cached="$(cat "$file" 2>/dev/null)"
      [ "$cached" = none ] && return 1
      if [ -n "$cached" ] && [ -x "$cached" ]; then printf '%s\n' "$cached"; return 0; fi
    fi
  fi
  if py="$(nsit_find_python)"; then status=0; else py=none status=1; fi
  if [ -n "$file" ]; then
    printf '%s\n' "$py" >"$file.$$" 2>/dev/null && mv -f "$file.$$" "$file" 2>/dev/null
    find "$dir" -name 'python-*' -mtime +1 -delete 2>/dev/null  # old sessions
  fi
  [ "$status" -eq 0 ] && printf '%s\n' "$py"
  return "$status"
}
