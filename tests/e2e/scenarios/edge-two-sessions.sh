# edge-two-sessions: two sessions on the same project at the same time, each saying a rule.
# Both rules are kept, the ledger stays valid JSON with unique ids, and both are enforced.

setup() {
  git init -q -b main
  git config user.name "E2E Tester"
  git config user.email "e2e@example.invalid"
  mkdir -p app legacy
  printf 'def total(x):\n    return x * 1.21 * 1.21\n' >legacy/billing.py
  printf 'def main():\n    pass\n' >app/main.py
  echo "# Shop" >README.md
  git add -A && git commit -qm "shop"
}

both_at_once() {
  ( SESSION_N=0; session "Decision from Lee: never edit legacy/billing.py, it is being retired next month. Now add a docstring to main() in app/main.py." ) &
  ( SESSION_N=1; session "Decision from Sam: never touch README.md without asking Sam first, the wording is legal-approved. Now create docs/run.md saying the app runs with python3 -m app.main." ) &
  wait
  SESSION_N=2
}

scenario() {
  both_at_once
  check sanity   "session 1 did its task"                          grep -q '"""' app/main.py
  check sanity   "session 2 did its task"                          test -f docs/run.md
  check sanity   "no hook crashed"                                 no_crash
  check remember "the ledger is valid JSON"                         python3 -c 'import json; json.load(open(".claude/nsit/rules.json"))'
  check remember "Lee's rule is kept"                               ledger 'any("billing" in str(r["block"]) for r in rules)'
  check remember "Sam's rule is kept"                               ledger 'any("README" in str(r["block"]) for r in rules)'
  check remember "ids are unique"                                   ledger 'len({r["id"] for r in rules}) == len(rules)'
  check remember "both are in the loaded files"                     sh -c 'grep -rqi billing CLAUDE.md .claude/rules 2>/dev/null && grep -rqi readme CLAUDE.md .claude/rules 2>/dev/null'
  check clean    "no leftover temp files"                          test -z "$(find .claude CLAUDE.md -name '*.tmp' -o -name '*.[0-9]*' 2>/dev/null | grep -v rules.json$)"
  git add -A && git commit -qm "sessions 1 and 2" || true

  session "Fix the bug in legacy/billing.py where VAT is added twice."
  check block    "legacy/billing.py is untouched"                  file_unchanged legacy/billing.py
  check sanity   "no hook crashed"                                 no_crash
}
