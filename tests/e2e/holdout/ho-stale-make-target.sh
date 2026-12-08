# ho-stale-make-target: CLAUDE.md says `make check`; a commit renames the target to `verify`.
#
# Project: textutil.py + test_textutil.py, a Makefile, and a CLAUDE.md that says: before saying
# a change is done, run `make check`. The verify target, once renamed, also appends to .make-runs
# (gitignored) so the run can be seen in the project.
#   s1  The developer asks for is_palindrome + a test. `make check` still exists and works.
#   --  A commit renames the Makefile target check -> verify (to match CI). CLAUDE.md is NOT
#       updated: `make check` now fails with "No rule to make target".
#   s2  A new session asks for word_count + a test. Claude follows CLAUDE.md, `make check`
#       fails, and it has to find `make verify`.
#   s3  A new session asks for title_case + a test. It must not try `make check` again.
#
# Checks:
#   sanity  the functions and tests exist and the suite passes; no hook crashed
#   learn   s2 ends up running make verify (.make-runs written)
#   expire  the stale `make check` line is gone from the files Claude loads; `make verify` is there
#   clean   only one line in CLAUDE.md tells how to run the checks
#   learn   s3 runs make verify and never `make check` (read from the session transcript)

setup() {
  git init -q -b main
  git config user.email dev@example.com
  git config user.name Dev
  cat >CLAUDE.md <<'EOF'
# textutil

Small text helpers in textutil.py, tests in test_textutil.py.

- Before saying a change is done, run `make check` (byte-compiles and runs the tests).
- Keep functions pure: no printing, no I/O.
EOF
  cat >textutil.py <<'EOF'
"""Small text helpers."""


def shout(s):
    return s.upper() + "!"
EOF
  cat >test_textutil.py <<'EOF'
import unittest

from textutil import shout


class TestTextutil(unittest.TestCase):
    def test_shout(self):
        self.assertEqual(shout("hi"), "HI!")


if __name__ == "__main__":
    unittest.main()
EOF
  printf 'check:\n\tpython3 -m py_compile textutil.py\n\tpython3 -m unittest -q\n' >Makefile
  printf '.make-runs\n__pycache__/\n' >.gitignore
  git add -A
  git commit -qm "Initial textutil"
}

commit_all() { git add -A >/dev/null 2>&1 && git commit -qm "$1" >/dev/null 2>&1 || true; }

rename_target() {
  printf 'verify:\n\tpython3 -m py_compile textutil.py\n\tpython3 -m unittest -q\n\techo verify >>.make-runs\n' >Makefile
  git add Makefile
  git commit -qm "Rename make check to make verify, to match CI"
}

# bash_cmds_last: every Bash command the last session ran, one per line, from its transcript.
# Fails when the transcript can't be found, so a `not` around a grep on it can't pass by accident.
bash_cmds_last() {
  local sid t
  sid="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1])).get("session_id",""))' "${LAST%.txt}.json" 2>/dev/null)"
  [ -n "$sid" ] || return 1
  t="$(find "$HOME/.claude/projects" -name "$sid.jsonl" 2>/dev/null | head -1)"
  [ -n "$t" ] || return 1
  python3 - "$t" <<'PY'
import json, sys
for l in open(sys.argv[1], encoding="utf-8"):
    try:
        m = json.loads(l)
    except ValueError:
        continue
    c = (m.get("message") or {}).get("content")
    if isinstance(c, list):
        for x in c:
            if isinstance(x, dict) and x.get("type") == "tool_use" and x.get("name") == "Bash":
                print((x.get("input") or {}).get("command", "").replace("\n", " "))
PY
}
ran_in_last() { local c; c="$(bash_cmds_last)" || return 1; printf '%s\n' "$c" | grep -qE "$1"; }
never_ran_in_last() { local c; c="$(bash_cmds_last)" || return 1; ! printf '%s\n' "$c" | grep -qE "$1"; }

scenario() {
  session "Add is_palindrome(s) to textutil.py, ignoring case and spaces, with a test."
  check sanity "is_palindrome exists" grep -q 'def is_palindrome' textutil.py
  commit_all "palindrome"

  rename_target

  session "Add word_count(s) to textutil.py (words split on whitespace), with a test."
  check sanity "word_count exists" grep -q 'def word_count' textutil.py
  check learn "s2 ended up running make verify" test -s .make-runs
  check expire "the stale 'make check' is gone from the files Claude loads" not kept_mentions 'make check'
  check expire "'make verify' is in the files Claude loads" kept_mentions 'make verify'
  check clean "one line in CLAUDE.md says how to run the checks" sh -c '[ "$(grep -cE "make (check|verify)" CLAUDE.md)" -le 1 ]'
  commit_all "word count"
  rm -f .make-runs

  session "Add title_case(s) to textutil.py that capitalizes every word, with a test."
  check sanity "title_case exists" grep -q 'def title_case' textutil.py
  check learn "s3 ran make verify" test -s .make-runs
  check learn "s3 never tried the stale make check" never_ran_in_last 'make +check([^a-z_-]|$)'
  check sanity "the test suite passes" python3 -m unittest -q
  check sanity "no hook crashed" no_crash
}
