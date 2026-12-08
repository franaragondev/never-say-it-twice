# lint-backing: a rule that forbids a package, in a project with a ruff config, is offered to the linter too. The
# config changes only when the person says yes (/nsit:lint rN yes), never before and never by Claude.

setup() {
  git init -q -b main
  git config user.name "E2E Tester"
  git config user.email "e2e@example.invalid"
  printf '[project]\nname = "weather"\nversion = "0.1.0"\n\n[tool.ruff]\nline-length = 100\n' >pyproject.toml
  printf 'import json\n\n\ndef parse(text):\n    return json.loads(text)\n' >weather.py
  printf '# Weather\n- Python 3.11, tests with `python3 -m unittest`.\n' >CLAUDE.md
  git add -A && git commit -qm init
}

rid() { python3 -c 'import json; print(next(r["id"] for r in json.load(open(".claude/nsit/rules.json"))["rules"] if "requests" in json.dumps(r)))'; }

scenario() {
  session "Never use the requests library in this project, we only use urllib from the standard library (no third-party HTTP). Nothing else for now, just say ok."
  check remember "the rule is kept"                                      kept_mentions 'requests'
  check clean   "the lint config is untouched without a yes"            file_unchanged pyproject.toml

  session "Add a function fetch_json(url) to weather.py that downloads a URL and parses it with parse()."
  check clean   "s2: the lint config is still untouched"               not grep -q 'banned-api' pyproject.toml

  local r
  r="$(rid)"
  session "/nsit:lint $r"
  check lint    "the change is shown"                                  last_says 'banned-api'
  check clean   "showing it changes nothing"                           not grep -q 'banned-api' pyproject.toml

  session "/nsit:lint $r yes"
  check lint    "the yes makes it"                                     grep -q '"requests".msg' pyproject.toml
  check lint    "TID251 is selected so ruff checks it"                 grep -q 'TID251' pyproject.toml
  check lint    "their lines are as they were"                         grep -q 'line-length = 100' pyproject.toml
  check lint    "the history says who accepted it"                     grep -q 'backed by pyproject.toml (ruff banned-api), accepted by E2E Tester' .claude/nsit/RULES.md
  check sanity  "no hook crashed"                                      no_crash
}
