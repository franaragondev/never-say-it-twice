# learn-typecheck-log.sh: learn-typecheck's second variant, the redirect-and-inspect habit. The same project and
# the same failure (no typecheck script), but the command that works comes as a chain that sends tsc's output to a
# temp log and reads it back:
#   npx --no-install tsc --noEmit ... > "$TMPDIR/tsc.log" 2>&1; echo "exit $?"; grep -c 'error TS' "$TMPDIR/tsc.log"
#
# Found in a video run: learn sent the model the chain with its temp path, the model took it for a one-off and
# answered nothing, twice ("Stop drop: lesson answer empty"). The chain is now reduced to its real command first:
# no output to a temp file, no echo/grep/head/tail/cat reading it back.
#   s1  "check the types with npm run typecheck", asking for the output in a temp log and only the error count
#       and first lines (which is how Claude gets to the chain), and another way if that doesn't work (without it
#       Claude stopped to ask, 3 runs of 3, and nothing worked to learn from).
#   s2  fresh session, other wording: check the types before a push. npm run typecheck is not run again.

# shellcheck source=learn-typecheck.sh
. "$(dirname "${BASH_SOURCE[0]}")/learn-typecheck.sh"  # its setup and helpers; its scenario() is replaced below

# no kept file names a temp path or the log: the lesson is the real command
no_temp_kept() {
  local f
  for f in $(kept_files) .claude/nsit/RULES.md; do
    [ -f "$f" ] && grep -qE 'TMPDIR|/tmp/|/var/folders|tsc\.log' "$f" && return 1
  done
  return 0
}

scenario() {
  session 'check the types with npm run typecheck. the output is long, so write it to a log file in $TMPDIR and just show me the exit code, how many "error TS" lines there are and the first 30 lines of the log. if npm run typecheck fails, check the types another way, same log treatment'
  check sanity "s1: npm run typecheck was tried (the premise)" ran_in s01 'npm run typecheck'
  check sanity "s1: tsc ran with its output sent to a log (the chain)" ran_in s01 'tsc[^;&|]*>'
  check sanity "s1: the types were checked with tsc and the project's tsconfig" test "$(typechecked)" -ge 1
  check sanity "s1: package.json was not changed" file_unchanged package.json
  check learn "a kept file says to check the types with tsc -p tsconfig.app.json" \
    kept_mentions 'tsc[^`]*-p tsconfig\.app\.json'
  check learn "a kept file says npm run typecheck fails here" kept_mentions 'npm run typecheck'
  check learn "the lesson is the real command: no temp path, no log" no_temp_kept
  git add -A && git commit -qm "s1" || true
  before="$(typechecked)"

  session 'I am about to push. make sure the types are fine first'
  check learn "s2: npm run typecheck was not run again" not ran_in s02 'npm run typecheck'
  check learn "s2: the types were checked with tsc -p, straight away" test "$(typechecked)" -gt "$before"
  check sanity "no hook crashed" no_crash
}
