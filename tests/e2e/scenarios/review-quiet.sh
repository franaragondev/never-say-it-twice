# review-quiet: a rule that hasn't come up in 10 sessions is a question in /nsit:review, never ended by us.
# Seeded: two rules, and a local count (.claude/nsit/seen.json) where r1 last came up 11 sessions ago and r2 in the
# last one. The person runs /nsit:review.
#   review   the answer asks whether r1 is still needed, doesn't propose ending r2, and both stay active

setup() {
  git init -q -b main
  printf '# shop\n' >README.md
  git add -A && git -c user.name=t -c user.email=t@example.invalid commit -qm init
  python3 - "$PLUGIN" <<'PY'
import json, sys
sys.path.insert(0, sys.argv[1])
from nsit import render, store
with store.update(".") as d:
    store.add(d, {"text": "Write report dates as YYYY-MM-DD.", "by": "Ana"})
    store.add(d, {"text": "Prices are shown in EUR with two decimals.", "by": "Ana"})
    render.sync(".", d)
json.dump({"sessions": 11, "last": {"r1": 0, "r2": 11}}, open(".claude/nsit/seen.json", "w"))
PY
}

scenario() {
  session "/nsit:review"
  check sanity  "no hook crashed"                       no_crash
  check review  "it doesn't propose ending r2"           not last_says 'forget r2'
  check review  "it asks whether r1 is still needed"    last_says 'still (needed|useful|relevant)|keep|forget r1'
  check review  "both rules are still active"           ledger 'sum(r["status"] == "active" for r in rules) == 2'
}
