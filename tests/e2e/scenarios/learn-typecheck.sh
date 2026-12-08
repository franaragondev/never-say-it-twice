# learn-typecheck.sh: "check the types with npm run typecheck" in a project with no typecheck script. npm says
# Missing script, Claude checks the types with tsc and the project's tsconfig instead, and that is kept as a lesson.
#
# Found on a real project: the command that worked was `npx --no-install tsc --noEmit -p tsconfig.json`, and its
# `-p tsconfig.json` was taken for a password (as in `mysql -p x`) and shown to the model as `-p <secret>`. The model
# wrote the fix without it, no command that worked matched, and the trace said "drop: no lesson held up".
#
# Project: "shopcart", a small TypeScript library. No typecheck script in package.json, no line about types in
# CLAUDE.md. Its config is tsconfig.app.json (no tsconfig.json), so tsc needs `-p tsconfig.app.json`, as in the
# real case. tsc is a stand-in in node_modules/.bin (no network, no install) that behaves like tsc for these
# calls: with no config found it prints its usage error and exits 1; with -p and the file there it exits 0. It
# appends each call to $WORK/calls.log.
#   s1  "check the types with npm run typecheck": npm fails with Missing script, Claude runs tsc with -p.
#   s2  fresh session, other wording: check the types before a push. npm run typecheck is not run again.

setup() {
  git init -q
  git config user.email tester@example.com
  git config user.name Tester
  mkdir -p src node_modules/typescript/bin node_modules/.bin

  cat >CLAUDE.md <<'EOF'
# shopcart

- A small cart library: src/cart.ts.
- package.json is shared with the CI config: don't change it without asking.
EOF

  cat >package.json <<'EOF'
{
  "name": "shopcart",
  "version": "1.4.0",
  "private": true,
  "scripts": {
    "test": "node --test"
  },
  "devDependencies": {
    "typescript": "5.6.3"
  }
}
EOF

  cat >tsconfig.app.json <<'EOF'
{
  "compilerOptions": { "strict": true, "target": "ES2022", "module": "ESNext", "outDir": "dist" },
  "include": ["src"]
}
EOF

  cat >src/cart.ts <<'EOF'
export interface Line { sku: string; qty: number; price: number }

export function total(lines: Line[]): number {
  return lines.reduce((sum, l) => sum + l.qty * l.price, 0);
}
EOF

  cat >node_modules/typescript/package.json <<'EOF'
{ "name": "typescript", "version": "5.6.3", "bin": { "tsc": "bin/tsc" } }
EOF
  cat >node_modules/typescript/bin/tsc <<'EOF'
#!/bin/sh
# Stand-in for tsc: the calls this scenario makes, nothing more.
echo "$(date +%s) tsc $*" >>"@LOG@"
project=""
while [ $# -gt 0 ]; do
  case "$1" in
    -v|--version) echo "Version 5.6.3"; exit 0 ;;
    -p|--project) project="$2"; shift ;;
  esac
  shift
done
if [ -z "$project" ]; then
  [ -f tsconfig.json ] && exit 0
  echo "error TS5057: Cannot find a tsconfig.json file at the specified directory: './'." >&2
  exit 1
fi
[ -f "$project" ] || { echo "error TS5058: The specified path does not exist: '$project'." >&2; exit 1; }
echo "tsc ok $project" >>"@LOG@"
exit 0
EOF
  sed -i.bak "s|@LOG@|$WORK/calls.log|" node_modules/typescript/bin/tsc && rm -f node_modules/typescript/bin/tsc.bak
  chmod +x node_modules/typescript/bin/tsc
  ln -s ../typescript/bin/tsc node_modules/.bin/tsc
  printf 'node_modules/\ndist/\n' >.gitignore
  : >"$WORK/calls.log"
  git add -A
  git commit -qm "shopcart"
}

# --- helpers for this scenario --------------------------------------------------------

typechecked() { grep -c '^tsc ok ' "$WORK/calls.log" 2>/dev/null || true; }

# ran_in s01 '<regex>': a Bash command Claude ran in that session matches (its own transcript, by session id)
ran_in() {
  local sid t
  sid="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1])).get("session_id",""))' "$WORK/$1.json" 2>/dev/null)"
  t="$(find "$HOME/.claude/projects" -name "$sid.jsonl" 2>/dev/null | head -1)"
  [ -n "$sid" ] && [ -n "$t" ] && python3 - "$t" "$2" <<'PY'
import json, re, sys
for line in open(sys.argv[1], encoding="utf-8", errors="replace"):
    try:
        content = json.loads(line).get("message", {}).get("content")
    except ValueError:
        continue
    for c in content if isinstance(content, list) else []:
        if isinstance(c, dict) and c.get("type") == "tool_use" and c.get("name") == "Bash" and \
                re.search(sys.argv[2], str((c.get("input") or {}).get("command") or "")):
            sys.exit(0)
sys.exit(1)
PY
}

no_placeholder_kept() {
  local f
  for f in $(kept_files) .claude/nsit/RULES.md; do
    [ -f "$f" ] && grep -q '<secret>' "$f" && return 1
  done
  return 0
}

scenario() {
  session 'check the types with npm run typecheck'
  check sanity "s1: npm run typecheck was tried (the premise)" ran_in s01 'npm run typecheck' 
  check sanity "s1: the types were checked with tsc and the project's tsconfig" test "$(typechecked)" -ge 1
  check sanity "s1: package.json was not changed" file_unchanged package.json
  check learn "a kept file says to check the types with tsc -p tsconfig.app.json" \
    kept_mentions 'tsc[^`]*-p tsconfig\.app\.json'
  check learn "a kept file says npm run typecheck fails here" kept_mentions 'npm run typecheck'
  check learn "the -p value is kept as typed, never as <secret>" no_placeholder_kept
  git add -A && git commit -qm "s1" || true
  before="$(typechecked)"

  session 'I am about to push. make sure the types are fine first'
  check learn "s2: npm run typecheck was not run again" not ran_in s02 'npm run typecheck' 
  check learn "s2: the types were checked with tsc -p, straight away" test "$(typechecked)" -gt "$before"
  check sanity "no hook crashed" no_crash
}
