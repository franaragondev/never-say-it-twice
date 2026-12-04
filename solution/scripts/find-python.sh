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
