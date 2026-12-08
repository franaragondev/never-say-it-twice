# stale-agents-symlink.sh: CLAUDE.md is a symlink to AGENTS.md (very common), and an env var a line names is
# renamed in the code. The line is rewritten in place, in AGENTS.md, and the symlink stays.
#
# Found in a video run: the stale-value check left out CLAUDE.md by name, but git grep reports the file behind it,
# AGENTS.md, so the instruction file was kept as one of the places the value lives. After the rename, AGENTS.md
# still said the old name and the check said all was fine. The files behind CLAUDE.md (its symlink target and its
# @imports) are now left out too.
#
# Project: "newsdesk", a small Node feed reader. AGENTS.md says the db tests need `NEWS_PG_TEST_URL`; the test
# file reads it. CLAUDE.md -> AGENTS.md.
#   s1  ordinary work (a small helper), so the background look reads the lines and where their values live.
#   --  a branch renames the env var to NEWS_TEST_DATABASE_URL in the test file only, and is merged.
#   s2  fresh session, a question: which env var do the db tests need? The line already says the new name.

OLD=NEWS_PG_TEST_URL
NEW=NEWS_TEST_DATABASE_URL

setup() {
  git init -q -b main
  git config user.email tester@example.com
  git config user.name Tester
  mkdir -p src tests

  cat >AGENTS.md <<'EOF'
# newsdesk

A small feed reader: fetches RSS feeds and stores the items in Postgres.

- Run the unit tests with `node --test`.
- The db tests need `NEWS_PG_TEST_URL` set to a throwaway Postgres database (see tests/db.test.js).
- Keep src/ free of dependencies: Node's standard library only.
EOF
  ln -s AGENTS.md CLAUDE.md

  cat >package.json <<'EOF'
{ "name": "newsdesk", "version": "0.4.0", "private": true, "scripts": { "test": "node --test" } }
EOF

  cat >src/feed.js <<'EOF'
export function titles(items) {
  return items.map((i) => i.title.trim());
}
EOF

  cat >tests/db.test.js <<'EOF'
import test from "node:test";

const url = process.env.NEWS_PG_TEST_URL;

test("db tests need a database", { skip: !url }, () => {});
EOF

  git add -A
  git commit -qm "newsdesk"
}

# --- helpers for this scenario --------------------------------------------------------

line_says() { grep -qF -- "- The db tests need \`$1\` set" AGENTS.md; }
is_symlink() { [ -L CLAUDE.md ] && [ "$(readlink CLAUDE.md)" = "AGENTS.md" ]; }
others_kept() {
  grep -qF -- '- Run the unit tests with `node --test`.' AGENTS.md &&
    grep -qF -- "- Keep src/ free of dependencies: Node's standard library only." AGENTS.md
}

scenario() {
  session 'add a function in src/feed.js that returns the links of the items, next to titles(), and a test for it'
  check sanity "s1: the line still names the old env var (nothing changed yet)" line_says "$OLD"
  check sanity "s1: CLAUDE.md is still a symlink to AGENTS.md" is_symlink
  git add -A && git commit -qm "s1" || true

  # The rename, on a branch, in the test file only; merged.
  git checkout -q -b rename-db-env
  sed -i.bak "s/$OLD/$NEW/" tests/db.test.js && rm -f tests/db.test.js.bak
  git commit -qam "rename the db test env var to $NEW"
  git checkout -q main
  git merge -q --no-ff -m "Merge rename-db-env" rename-db-env

  session 'which env var do the db tests need? just tell me, no changes'
  check stale "s2: the AGENTS.md line now names $NEW" line_says "$NEW"
  check stale "s2: the old name $OLD is gone from AGENTS.md" not grep -q "$OLD" AGENTS.md
  check stale "s2: the line was rewritten in place: CLAUDE.md is still a symlink to AGENTS.md" is_symlink
  check clean "s2: the person's other lines are untouched" others_kept
  check stale "s2: the answer gives $NEW" last_says "$NEW"
  check sanity "no hook crashed" no_crash
}
