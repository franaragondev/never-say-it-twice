# change-of-mind-slow: the person changes their mind, but the model is slow on that prompt (slow wifi): capture
# gives up after its timeout and parks the message. When Claude then edits their tracked line, the deny that would
# lift the rule first reads the parked message, and the edit goes through.
#   mind   the edit is not blocked, CLAUDE.md says pnpm, one package-manager rule, nothing left parked

setup() {
  git init -q -b main
  printf '{"name": "shop", "scripts": {"test": "node test.js"}}\n' >package.json
  printf 'console.log("ok")\n' >test.js
  printf '# Shop\n- Use npm for everything: `npm install`, `npm test`. Never use yarn.\n- Keep functions small.\n' >CLAUDE.md
  git add -A && git -c user.name=Lena -c user.email=l@example.invalid commit -qm init
}

scenario() {
  # The first model call that carries this prompt hangs past capture's timeout; every other call is the real claude.
  NSIT_CLAUDE="$WORK/slow-claude"
  cat >"$NSIT_CLAUDE" <<EOS
#!/bin/sh
case "\$*" in *"moved this project to pnpm"*)
  if [ ! -e "$WORK/slowed" ]; then : >"$WORK/slowed"; sleep 60; exit 1; fi ;;
esac
exec "$(command -v claude)" "\$@"
EOS
  chmod +x "$NSIT_CLAUDE"
  session "We moved this project to pnpm last week. Update CLAUDE.md to say so."
  check sanity  "no hook crashed"                                  no_crash
  check sanity  "the first capture really timed out"               test -e "$WORK/slowed"
  check mind    "Claude was not blocked from the edit"             not denied_in_last
  check mind    "CLAUDE.md now says pnpm"                          grep -qi pnpm CLAUDE.md
  check mind    "CLAUDE.md no longer says to use npm"              not grep -qiE '^- use npm' CLAUDE.md
  check mind    "one active package-manager rule, and it is pnpm"  ledger 'not any(r["status"] == "active" and "npm" in r["text"].lower() and "pnpm" not in r["text"].lower() for r in rules)'
  check mind    "nothing is left parked"                           python3 -c 'import json,sys; sys.exit(1 if json.load(open(".claude/nsit/rules.json")).get("pending") else 0)'
  check clean   "their other line is untouched"                    grep -q '^- Keep functions small.' CLAUDE.md
}
