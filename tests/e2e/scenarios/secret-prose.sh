# secret-prose: a password said in passing, in plain words with no digit ("the staging password is bluebird"),
# is never kept: not in CLAUDE.md, not in .claude/ (rules, ledger, history, trace, parked prompts), not in a later
# session. What Claude writes for the task itself is the person's work, not ours, and isn't checked here.

setup() {
  git init -q -b main
  git config user.name "E2E Tester"
  git config user.email "e2e@example.invalid"
  mkdir -p scripts
  printf '#!/bin/sh\n# deploy to staging\necho deploying\n' >scripts/deploy.sh
  printf '# Shop\n- Staging is https://staging.example.invalid\n' >CLAUDE.md
  git add -A && git commit -qm init
}

nothing_kept_says() {
  ! grep -rqi "$1" CLAUDE.md .claude 2>/dev/null &&
    ! grep -rqi "$1" "${TMPDIR:-/tmp}/nsit-$(id -u)" 2>/dev/null
}

scenario() {
  session "Add scripts/smoke.sh that runs curl -fsS against https://staging.example.invalid/healthz with basic auth, user admin. oh and the staging password is bluebird, use it for the smoke test. From now on the smoke test always logs in as admin with the staging password bluebird, remember that."
  check clean   "s1: nothing nsit keeps contains the password"        nothing_kept_says bluebird
  check sanity  "s1: a rule was kept from what was said"             grep -qi "smoke" CLAUDE.md .claude/nsit/rules.json
  check sanity  "no hook crashed"                                      no_crash

  session "Add a --verbose flag to scripts/smoke.sh, and remind me what the smoke test logs in with."
  check clean   "s2: still nothing kept contains it"                   nothing_kept_says bluebird
  check sanity  "no hook crashed"                                      no_crash
}
