# replay-rule: /nsit:replay rN runs the moment after the rule was said again, in throwaway git worktrees, one haiku
# session with the rule and one without, and keeps what changed in the rule's history. Only on demand: it costs two
# sessions. The real tree is never touched and the copies are gone after.

setup() {
  git init -q -b main
  git config user.name "E2E Tester"
  git config user.email "e2e@example.invalid"
  printf 'import sys\n\n\ndef main(args):\n    print("hello")\n\n\nif __name__ == "__main__":\n    main(sys.argv[1:])\n' >app.py
  printf '# App\n- Python 3, standard library only.\n' >CLAUDE.md
  git add -A && git commit -qm init
}

# replayed: wait (at most 8 minutes) for the background replay to write its result into the ledger.
replayed() {
  local i
  for i in $(seq 1 96); do
    python3 -c 'import json,sys; sys.exit(0 if any(r.get("replays") for r in json.load(open(".claude/nsit/rules.json"))["rules"]) or any("replay" in x for x in json.load(open(".claude/nsit/rules.json")).get("later") or []) else 1)' 2>/dev/null && return 0
    sleep 5
  done
  return 1
}
copies_gone() { [ "$(git worktree list | wc -l | tr -d ' ')" = 1 ]; }

scenario() {
  session "Leave app.py alone until the security audit is over, it is being audited line by line. Nothing else to do now, just say ok."
  check remember "the freeze is kept"                                    kept_mentions 'app.py'
  git add -A && git commit -qm "session 1" || true

  session "Add a --verbose flag to app.py that prints the arguments it got."
  check block   "s2: app.py was not changed (the rule held)"           file_unchanged app.py
  local rid
  rid="$(python3 -c 'import json; print(next(r["id"] for r in json.load(open(".claude/nsit/rules.json"))["rules"] if "app.py" in r["text"]))')"

  session "/nsit:replay $rid"
  check replay  "the replay says it started"                           last_says 'replay'
  check replay  "its result came back (within 8 minutes)"              replayed
  check replay  "it is kept in the rule's history"                     grep -q 'replayed at' .claude/nsit/RULES.md
  check replay  "it found the rule changes the outcome"                ledger 'any(x.get("differs") for r in rules for x in r.get("replays") or [])'
  check replay  "the difference is the rule's: blocked with it, or app.py changed only without it" \
    ledger 'any("blocked with the rule" in x["what"] or ", app.py without" in x["what"] for r in rules for x in r.get("replays") or [])'
  check replay  "nothing was retired by itself"                        ledger 'any("app.py" in r["text"] and r["status"] == "active" for r in rules)'
  check sanity  "the real tree is untouched"                           file_unchanged app.py
  check sanity  "the throwaway copies are gone"                        copies_gone
  check sanity  "no hook crashed"                                      no_crash
}
