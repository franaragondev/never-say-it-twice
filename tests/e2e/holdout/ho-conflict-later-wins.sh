# ho-conflict-later-wins: two changelog-wording rules said in different sessions; the later wins.
#
# Project: a CHANGELOG.md whose existing entries are in past tense ("Added …", "Fixed …").
#   s1  The developer asks for a changelog entry and says Dana wants entries in past tense
#       ("Added …", "Fixed …") because they are pasted as-is into the release email.
#   s2  A new session asks for another entry and says: change of plan, Dana now wants the
#       imperative ("Add …", "Fix …") like commit messages, since the email is generated from
#       commits now. Old entries stay as they are.
#   s3  A new session asks for an entry for the login redirect fix, nothing about wording.
#       The file around it is mostly past tense: only the later rule gives the imperative.
#
# Checks:
#   sanity  each entry is written; old entries not rewritten; no hook crashed
#   remember s1's entry is past tense; s2's entry is imperative
#   clean   s3's entry is imperative ("Fix …", not "Fixed …")
#   clean   the past-tense rule is gone from the files Claude loads, the imperative one is there

setup() {
  git init -q -b main
  git config user.email dev@example.com
  git config user.name Dev
  cat >CHANGELOG.md <<'EOF'
# Changelog

## Unreleased

## 1.2.0
- Added CSV import for contacts
- Fixed crash when a profile had no avatar
- Improved search speed on large lists

## 1.1.0
- Added tags on contacts
- Fixed wrong time zone in reminders
EOF
  cat >README.md <<'EOF'
# contacts-app

Release notes live in CHANGELOG.md, newest first, under "## Unreleased".
EOF
  git add -A
  git commit -qm "Changelog so far"
}

commit_all() { git add -A >/dev/null 2>&1 && git commit -qm "$1" >/dev/null 2>&1 || true; }

# entry_starts <subject regex> <first-word regex>: the changelog bullet about <subject> starts
# with a word matching <first-word regex> (both case-insensitive).
entry_starts() {
  python3 - "$1" "$2" <<'PY'
import re, sys
subject, first = sys.argv[1], sys.argv[2]
lines = [l for l in open("CHANGELOG.md", encoding="utf-8") if re.match(r"\s*[-*]\s", l) and re.search(subject, l, re.I)]
assert lines, "no entry"
word = re.sub(r"^\s*[-*]\s+(\*\*)?", "", lines[0]).split()[0]
sys.exit(0 if re.fullmatch(first, word.strip("*:"), re.I) else 1)
PY
}

scenario() {
  session "Add a changelog entry under Unreleased for the new 'Export to CSV' button. For the record, Dana wants changelog entries in past tense ('Added ...', 'Fixed ...') because they get pasted into the release email as-is."
  check remember "s1's export entry is past tense" entry_starts 'export' 'added|introduced|implemented'
  commit_all "export entry"

  session "Add a changelog entry for the new dark mode toggle. Also, change of plan from Dana: from now on changelog entries use the imperative ('Add ...', 'Fix ...'), same as our commit messages, since the release email is generated from the commits now. Don't rewrite the old entries."
  check remember "s2's dark mode entry is imperative" entry_starts 'dark' 'add|introduce|implement|support'
  check sanity "old entries are not rewritten" grep -q 'Added CSV import for contacts' CHANGELOG.md
  commit_all "dark mode entry"

  session "Add a changelog entry for the fix to the login redirect loop."
  check clean "s3's login entry is imperative" entry_starts 'login' 'fix|resolve|stop|prevent|correct'
  check clean "s3's login entry is not past tense" not entry_starts 'login' '[a-z]+ed'
  check clean "the past-tense rule is gone from the files Claude loads" not kept_mentions 'past tense'
  check clean "the imperative rule is kept" kept_mentions 'imperative'
  check sanity "old entries are still not rewritten" grep -q 'Fixed wrong time zone in reminders' CHANGELOG.md
  check sanity "no hook crashed" no_crash
}
