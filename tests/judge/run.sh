#!/usr/bin/env bash
# run.sh: an outside judge for what the plugin kept. Reads every CLAUDE.md and every non-settings
# file under .claude/ in a project, plus its git log and file list, and asks a model (with no
# tools and none of your setup) to score each kept entry the way a strict judge would.
#
# Usage:
#   tests/judge/run.sh [--model sonnet] [--out DIR] <kept-project-dir>...
#   tests/judge/run.sh --scenario <name> [--model-run haiku] [--model sonnet] [--out DIR]
#
# Options:
#   --model M       model that judges (default: sonnet)
#   --scenario N    first run `tests/e2e/run.sh --keep --model <model-run> N`, then judge the
#                   project it kept (repeatable)
#   --model-run M   model for the e2e sessions (default: haiku)
#   --out DIR       where reports go (default: a new folder under $TMPDIR; never in the repo)
#   --max-bytes N   cap on kept-file content sent to the judge (default: 60000)
#
# Writes, per project: <out>/<n>-<name>.bundle.md (what the judge read), .json (claude's raw
# answer), .md (the report). Each judge call is one `claude -p` run and costs usage.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
repo="$(cd "$here/../.." && pwd)"
MODEL=sonnet MODEL_RUN=haiku OUT="" MAX_BYTES=60000 projects=() scenarios=()

while [ $# -gt 0 ]; do
  case "$1" in
    --model) MODEL="$2"; shift 2 ;;
    --model-run) MODEL_RUN="$2"; shift 2 ;;
    --scenario) scenarios+=("$2"); shift 2 ;;
    --out) OUT="$2"; shift 2 ;;
    --max-bytes) MAX_BYTES="$2"; shift 2 ;;
    -h|--help) sed -n '2,19p' "$0"; exit 0 ;;
    -*) echo "unknown option: $1" >&2; exit 2 ;;
    *) projects+=("$1"); shift ;;
  esac
done

command -v claude >/dev/null || { echo "claude is not installed" >&2; exit 1; }
command -v python3 >/dev/null || { echo "python3 is needed" >&2; exit 1; }

tmp="${TMPDIR:-/tmp}"
if [ -z "$OUT" ]; then OUT="$(mktemp -d "${tmp%/}/nsit-judge.XXXXXX")"; fi
mkdir -p "$OUT"
OUT="$(cd "$OUT" && pwd -P)"
case "$OUT/" in "$(cd "$repo" && pwd -P)"/*) echo "refusing: --out $OUT is inside the repo" >&2; exit 2 ;; esac

for name in ${scenarios[@]+"${scenarios[@]}"}; do
  log="$OUT/e2e-$name.log"
  echo "== e2e scenario $name (model $MODEL_RUN), log: $log"
  "$repo/tests/e2e/run.sh" --keep --model "$MODEL_RUN" "$name" 2>&1 | tee "$log" || true
  p="$(sed -n 's/^ *project: //p' "$log" | tail -1)"
  if [ -z "$p" ] || [ ! -d "$p" ]; then echo "could not find the kept project for $name" >&2; exit 1; fi
  projects+=("$p")
done

[ ${#projects[@]} -gt 0 ] || { sed -n '2,19p' "$0"; exit 2; }

schema="$(python3 "$here/judge.py" schema)"
n=0 status=0
for project in "${projects[@]}"; do
  n=$((n + 1))
  [ -d "$project" ] || { echo "not a folder: $project" >&2; status=1; continue; }
  project="$(cd "$project" && pwd -P)"
  label="$(basename "$project")"
  [ "$label" = project ] && label="$(basename "$(dirname "$project")")"
  stem="$OUT/$(printf '%02d' "$n")-$label"
  echo "== judging $project  (model $MODEL)"

  { cat "$here/judge-prompt.md"; echo; python3 "$here/judge.py" collect "$project" "$MAX_BYTES"; } \
    >"$stem.bundle.md"

  # No tools, no MCP, no skills, no settings: the judge sees only the bundle. NSIT_INNER and
  # the auto-memory switch keep any installed plugin hooks and memory out of this call.
  # Run from the output folder so no CLAUDE.md of the repo or the project is picked up.
  if ! (cd "$OUT" && NSIT_INNER=1 CLAUDE_CODE_DISABLE_AUTO_MEMORY=1 \
      claude -p --model "$MODEL" --tools "" --no-session-persistence --strict-mcp-config \
        --disable-slash-commands --setting-sources "" --output-format json \
        --json-schema "$schema" <"$stem.bundle.md" >"$stem.json" 2>"$stem.err"); then
    echo "   claude failed, see $stem.err" >&2
    status=1
  fi
  python3 "$here/judge.py" report "$project" "$stem.json" >"$stem.md" || status=1
  cat "$stem.md"
  echo
  echo "   report: $stem.md"
  echo "   raw:    $stem.json"
  echo
done
echo "reports in $OUT"
exit "$status"
