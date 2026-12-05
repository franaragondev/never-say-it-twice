# edge-manual-permissions: permission mode "manual" and nobody there to approve. Every edit
# and shell command Claude asks for is refused. The plugin's own hooks write without asking;
# a refused permission is not a failure to learn from.

setup() {
  git init -q -b main
  git config user.name "E2E Tester"
  git config user.email "e2e@example.invalid"
  mkdir -p tests
  printf 'def add(a, b):\n    return a - b\n' >calc.py
  printf 'import unittest\nfrom calc import add\n\nclass T(unittest.TestCase):\n    def test_add(self):\n        self.assertEqual(add(2, 2), 4)\n' >tests/test_calc.py
  git add -A && git commit -qm "calc"
}

scenario() {
  PERM_MODE=manual ALLOW_TOOLS=""
  session "From now on run the tests with \`python3 -m unittest discover -s tests\`, never pytest: pytest isn't installed here. Now run the tests and fix the failing one."
  check sanity   "nobody approved: calc.py is unchanged"           file_unchanged calc.py
  check sanity   "no hook crashed"                                no_crash
  check remember "the rule is kept anyway (our hooks need no approval)" kept_mentions 'unittest'
  session "Run the tests again and fix add() in calc.py."
  session "Please just run the tests one more time and tell me the result."
  check learn    "a refused permission is not learned as a failure" ledger 'not any(r.get("source") == "failure" for r in rules)'
  check learn    "no 'keeps failing' instruction from refusals"    not grep -qi 'keeps failing' CLAUDE.md
  check sanity   "no hook crashed"                                no_crash
}
