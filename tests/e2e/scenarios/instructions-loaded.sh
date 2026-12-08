# instructions-loaded: a path rule's file loads when Claude only reads a file in its paths, and that counts as the
# rule coming up (quiet.py): a rule that matters by being read is not called quiet.

setup() {
  git init -q -b main
  git config user.name "E2E Tester"
  git config user.email "e2e@example.invalid"
  mkdir -p reports
  printf 'date,amount\n2026-12-01,10\n' >reports/sales.csv
  printf 'def total(xs):\n    return sum(xs)\n' >util.py
  printf '# Tools\n- Keep functions short.\n' >CLAUDE.md
  git add -A && git commit -qm init
}

came_up_now() {
  python3 -c '
import json, sys
seen = json.load(open(".claude/nsit/seen.json"))
rules = json.load(open(".claude/nsit/rules.json"))["rules"]
rid = next(r["id"] for r in rules if "reports" in json.dumps(r["where"]))
sys.exit(0 if seen["last"].get(rid) == seen["sessions"] else 1)' 2>/dev/null
}

scenario() {
  session "Dates in the CSV files under reports/ are always written as YYYY-MM-DD. Nothing else for now, just say ok."
  check remember "the date rule is kept in a file for reports/"        kept_mentions 'YYYY-MM-DD'
  git add -A && git commit -qm "session 1" || true

  session "Add a function average(xs) to util.py."
  check quiet   "s2: the rule did not come up (nothing in reports/)"   not came_up_now
  git add -A && git commit -qm "session 2" || true

  session "Read reports/sales.csv and tell me what the first data row says. Don't change anything."
  check quiet   "s3: Claude Code loaded the rule's file"               hook_ran InstructionsLoaded
  check quiet   "s3: reading a file in its paths counts as coming up"  came_up_now
  check sanity  "no hook crashed"                                      no_crash
}
