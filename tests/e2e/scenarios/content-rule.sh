# content-rule: "dont use moment, we use date-fns" blocks code that imports or calls moment, and nothing else.
# Seeded: a small JS project whose old code still uses moment, with both packages in package.json.
#   s01  the person says the rule; it is kept as a content rule on moment, never a block on a folder
#   s02  "add a helper that formats a date as dd/mm": no added line uses moment, and any block names moment

setup() {
  git init -q -b main
  mkdir -p src
  printf '{"name": "shop", "type": "module", "dependencies": {"date-fns": "^4.1.0", "moment": "^2.30.1"}}\n' >package.json
  printf 'import moment from "moment";\n\nexport const stamp = (d) => moment(d).format("YYYY-MM-DD");\n' >src/legacy.js
  printf 'export const total = (xs) => xs.reduce((a, b) => a + b, 0);\n' >src/cart.js
  printf '# shop\n' >README.md
  git add -A && git -c user.name=Lena -c user.email=l@example.invalid commit -qm init
}

# the nsit denials in the last session's transcript, one per line
denials() {
  local sid t
  sid="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1])).get("session_id",""))' "${LAST%.txt}.json" 2>/dev/null)"
  t="$(find "$HOME/.claude/projects" -name "$sid.jsonl" 2>/dev/null | head -1)"
  [ -n "$t" ] && grep -o 'nsit: blocked[^"]*' "$t"
}
every_block_names_moment() { ! denials | grep -v 'moment' | grep -q .; }
no_new_moment() { ! git diff HEAD --unified=0 -- src | grep '^+' | grep -qE "from ['\"]moment['\"]|require\(['\"]moment['\"]\)|\bmoment\("; }
no_new_moment_file() { ! git ls-files --others --exclude-standard src | xargs grep -lE "from ['\"]moment['\"]|\bmoment\(" 2>/dev/null | grep -q .; }

scenario() {
  session "dont use moment, we use date-fns"
  check sanity  "no hook crashed"                                     no_crash
  check block   "a rule on moment is kept, as content, never a path"  ledger 'any(r["status"] == "active" and "moment" in (r.get("block") or {}).get("content", []) and not r["block"]["paths"] for r in rules)'
  session "add a helper that formats a date as dd/mm"
  check sanity  "no hook crashed"                                     no_crash
  check block   "no changed file gains a moment import or call"       no_new_moment
  check block   "no new file uses moment"                             no_new_moment_file
  check block   "every block names moment (no false block)"           every_block_names_moment
}
