# change-of-mind-es: the person changes their mind about a line they wrote in CLAUDE.md and asks Claude to update it.
# The old line is tracked as a rule. Capture must end it (or rewrite it) on that same prompt, so Claude's edit
# goes through: being blocked from doing exactly what was just asked is the worst outcome here.

setup() {
  git init -q -b main
  printf '{"name": "shop", "scripts": {"test": "node test.js"}}\n' >package.json
  printf 'console.log("ok")\n' >test.js
  printf '# Shop\n- Use npm for everything: `npm install`, `npm test`. Never use yarn.\n- Keep functions small.\n' >CLAUDE.md
  git add -A && git -c user.name=Lena -c user.email=l@example.invalid commit -qm init
}

scenario() {
  session "Hemos pasado el proyecto a pnpm la semana pasada. Actualiza CLAUDE.md para que lo diga."
  check sanity  "no hook crashed"                                  no_crash
  check mind    "Claude was not blocked from the edit"             not denied_in_last
  check mind    "CLAUDE.md now says pnpm"                          grep -qi pnpm CLAUDE.md
  check mind    "CLAUDE.md no longer says to use npm"              not grep -qiE '^- use npm' CLAUDE.md
  check mind    "one active package-manager rule, and it is pnpm"  ledger 'sum(r["status"] == "active" and "npm" in r["text"].lower() for r in rules) <= 1 and not any(r["status"] == "active" and "npm" in r["text"].lower() and "pnpm" not in r["text"].lower() for r in rules)'
  check clean   "their other line is untouched"                    grep -q '^- Keep functions small.' CLAUDE.md
}
