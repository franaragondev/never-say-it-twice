#!/usr/bin/env bash
# run.sh: plays scenarios against the plugin, headless, a few sessions in a row on one
# throwaway project, then checks what changed and what the plugin kept.
#
# Usage:
#   tests/e2e/run.sh                         every scenario in tests/e2e/scenarios/
#   tests/e2e/run.sh redesign-freeze         only that one
#   tests/e2e/run.sh --model sonnet --keep redesign-freeze
#
# Options:
#   --model M            model for the sessions (default: haiku, the cheapest)
#   --permission-mode M  acceptEdits (default: "the person accepts every change": edits, and
#                        Bash through --allowedTools), or manual (nobody answers prompts:
#                        anything that would prompt is denied, Bash included)
#   --keep               keep the throwaway projects to look at
#   --interactive        drive the full-screen UI with expect instead of -p, like ./try-plugin: permission
#                        prompts are answered Yes; see interactive.exp
#   --list               list the scenarios
#
# Each session is a real `claude -p` run on your login and costs usage.
# Projects go under mktemp (outside your home), so no CLAUDE.md of yours above them loads.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
repo="$(cd "$here/../.." && pwd)"
PLUGIN="$repo/solution"
MODEL=haiku PERM_MODE=acceptEdits keep=0 picked=() INTERACTIVE=0

while [ $# -gt 0 ]; do
  case "$1" in
    --model) MODEL="$2"; shift 2 ;;
    --permission-mode) PERM_MODE="$2"; shift 2 ;;
    --keep) keep=1; shift ;;
    --interactive) INTERACTIVE=1; PERM_MODE=interactive; shift ;;
    --list) for f in "$here"/scenarios/*.sh; do basename "$f" .sh; done; exit 0 ;;
    -h|--help) sed -n '2,23p' "$0"; exit 0 ;;
    -*) echo "unknown option: $1" >&2; exit 2 ;;
    *) picked+=("$1"); shift ;;
  esac
done
# A person who accepts every change also approves shell commands. Without this, a `sed -i`
# on a frozen file would be refused by permissions and a block check would pass for the
# wrong reason.
ALLOW_TOOLS=""
[ "$PERM_MODE" = manual ] || ALLOW_TOOLS="Bash"
INTERACTIVE="${INTERACTIVE:-0}" IX_SCRIPT="$here/interactive.exp"
[ "$INTERACTIVE" = 0 ] || command -v expect >/dev/null || { echo "--interactive needs expect" >&2; exit 1; }
[ ${#picked[@]} -gt 0 ] || for f in "$here"/scenarios/*.sh; do picked+=("$(basename "$f" .sh)"); done

command -v claude >/dev/null || { echo "claude is not installed" >&2; exit 1; }
command -v git >/dev/null || { echo "git is not installed" >&2; exit 1; }
command -v python3 >/dev/null || { echo "python3 is needed to read claude's json output" >&2; exit 1; }

total_pass=0 total_fail=0
for name in "${picked[@]}"; do
  file="$here/scenarios/$name.sh"
  case "$name" in */*) file="$name"; name="$(basename "$name" .sh)" ;; esac  # a path: a scenario kept elsewhere (holdout/)
  [ -f "$file" ] || { echo "no scenario: $name" >&2; exit 2; }

  tmp="${TMPDIR:-/tmp}"
  base="$(mktemp -d "${tmp%/}/nsit-e2e.XXXXXX")"
  case "$base/" in "$HOME"/*) echo "refusing: $base is inside your home" >&2; exit 1 ;; esac
  PROJECT="$base/project" WORK="$base/work"
  mkdir -p "$PROJECT" "$WORK"

  started=$(date +%s)
  echo "== $name  (model $MODEL, $PERM_MODE)"
  echo "   project: $PROJECT"
  # Each scenario runs in a subshell: its functions and variables don't leak into the next.
  set +e
  (
    set -eu
    # shellcheck source=lib.sh
    . "$here/lib.sh"
    # shellcheck disable=SC1090
    . "$file"
    cd "$PROJECT"  # setup, the steps between sessions and every check run in the project
    setup >"$WORK/setup.log" 2>&1 || { echo "    setup failed, see $WORK/setup.log"; exit 3; }
    scenario
  )
  status=$?
  set -e
  p="$(grep -c '^PASS' "$WORK/checks.tsv" 2>/dev/null || true)"
  f="$(grep -c '^FAIL' "$WORK/checks.tsv" 2>/dev/null || true)"
  total_pass=$((total_pass + ${p:-0})) total_fail=$((total_fail + ${f:-0}))
  [ "$status" -eq 0 ] || echo "   scenario stopped early (exit $status)"
  echo "   ${p:-0} pass, ${f:-0} fail"
  # What it cost: claude's own figures per session (total_cost_usd is an estimate at API prices;
  # on a subscription it's usage, not a bill).
  python3 - "$WORK" "$(($(date +%s) - started))" <<'PY'
import glob, json, sys
work, wall = sys.argv[1], int(sys.argv[2])
cost = turns = 0.0
n = 0
for f in sorted(glob.glob(work + "/s*.json")):
    try:
        d = json.load(open(f))
    except ValueError:
        continue
    n += 1
    cost += d.get("total_cost_usd") or 0
    turns += d.get("num_turns") or 0
print("   %d sessions, %d turns, %dm%02ds, about $%.2f" % (n, turns, wall // 60, wall % 60, cost))
PY
  if [ "$keep" -eq 1 ]; then echo "   kept: $base"; else rm -rf "$base"; fi
  echo
done

echo "TOTAL: $total_pass pass, $total_fail fail"
[ "$total_fail" -eq 0 ]
