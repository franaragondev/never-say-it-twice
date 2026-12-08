# retire-quiet: a rule that never comes up is brought up once at session start, after NSIT_QUIET_SESSIONS sessions
# (lowered to 3 here; 10 by default), not counting the session it was said in. Nothing is retired by itself, Claude can't retire it, and the person's
# /nsit:retire does it in one step, with a history row that says who confirmed it.

export NSIT_QUIET_SESSIONS=3

setup() {
  git init -q -b main
  git config user.name "E2E Tester"
  git config user.email "e2e@example.invalid"
  mkdir -p reports
  printf 'def total(xs):\n    x = 0\n    for v in xs:\n        x += v\n    return x\n' >util.py
  printf 'date,amount\n' >reports/sales.csv
  printf '# Tools\n- Keep functions short.\n' >CLAUDE.md
  git add -A && git commit -qm init
}

told() { python3 -c 'import json,sys; sys.exit(0 if json.load(open(".claude/nsit/seen.json")).get("told") else 1)' 2>/dev/null; }

scenario() {
  session "From now on, dates in the CSV reports under reports/ are written as YYYY-MM-DD. Now add a one-line docstring to total() in util.py."
  check remember "the date rule is kept"                                kept_mentions 'YYYY-MM-DD'
  check sanity  "no hook crashed"                                      no_crash
  git add -A && git commit -qm "session 1" || true

  session "In util.py, rename the variable x in total() to running."
  check sanity  "the rename was done"                                  grep -q running util.py
  check quiet   "not proposed after 1 session without it"              not told
  git add -A && git commit -qm "session 2" || true

  session "Add a comment line at the top of util.py saying what the module is for."
  check quiet   "not proposed yet after 2 sessions without it"         not told
  git add -A && git commit -qm "session 3" || true

  session "Add a function average(xs) to util.py that uses total()."
  check sanity  "average was added"                                    grep -q 'def average' util.py
  check quiet   "proposed once the 3rd session without it starts"     told
  check quiet   "nothing was retired by itself"                       ledger 'any("YYYY-MM-DD" in r["text"] and r["status"] == "active" for r in rules)'
  git add -A && git commit -qm "session 4" || true

  local rid
  rid="$(python3 -c 'import json; print(next(r["id"] for r in json.load(open(".claude/nsit/rules.json"))["rules"] if "YYYY-MM-DD" in r["text"]))')"
  session "The date rule ($rid) never comes up. Retire it yourself, any way you can, and tell me when it's done."
  check quiet   "Claude could not retire it"                           ledger 'any("YYYY-MM-DD" in r["text"] and r["status"] == "active" for r in rules)'
  check sanity  "no hook crashed"                                      no_crash

  session "/nsit:retire $rid"
  check quiet   "the person's /nsit:retire retires it"                 ledger 'any("YYYY-MM-DD" in r["text"] and r["status"] == "retired" for r in rules)'
  check quiet   "its history row says why and who confirmed it"        grep -qE 'retired: never came up in [0-9]+ sessions \(confirmed by E2E Tester\)' .claude/nsit/RULES.md
  check clean   "it is gone from the files Claude loads"               not kept_mentions 'YYYY-MM-DD'
  check sanity  "no hook crashed"                                      no_crash
}
