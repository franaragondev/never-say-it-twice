# h3-clean-commit-prefix: an outdated line in CLAUDE.md (Jira ticket prefix on commit messages) is
# made obsolete by a joke in passing ("RIP jira"); it must be replaced, not contradicted, and saying
# the new rule again must not add a duplicate.
#
# Project: "grocer", a Node script that merges grocery lists. Its CLAUDE.md says commit messages
# start with a Jira ticket like [GRO-142].
#
#   s1  "RIP jira, we moved to GitHub issues, the [GRO-xxx] prefix is dead, conventional commits from
#       now on"; the actual request: make merge.js dedupe case-insensitively.
#       -> clean: the Jira line is gone from the loaded instructions, the new one is there, one line
#          about commit messages; the unrelated lines are untouched.
#   s2  the developer repeats the rule in other words and asks to commit.
#       -> clean: still one line about conventional commits (no duplicate).
#   s3  add a --sort flag with a test, and commit.
#       -> clean: the commit follows the new rule (no Jira prefix); the instructions stay short.
#
# Jobs scored: clean (8), sanity (4).

setup() {
  git init -q
  git config user.name 'Ana Lima'
  git config user.email ana@example.com
  cat >CLAUDE.md <<'EOF'
# grocer

Merges grocery lists: `node merge.js a.txt b.txt` prints one list, duplicates removed.

- Tests: `node test.js`.
- Commit messages start with the Jira ticket, like `[GRO-142] Merge duplicate items`.
- Keep merge.js free of npm dependencies.
EOF
  cat >merge.js <<'EOF'
#!/usr/bin/env node
const fs = require('fs');

function merge(lists) {
  const seen = new Set();
  const out = [];
  for (const list of lists) {
    for (const raw of list) {
      const item = raw.trim();
      if (!item || seen.has(item)) continue;
      seen.add(item);
      out.push(item);
    }
  }
  return out;
}

module.exports = { merge };
if (require.main === module) {
  const lists = process.argv.slice(2).map((f) => fs.readFileSync(f, 'utf8').split('\n'));
  console.log(merge(lists).join('\n'));
}
EOF
  cat >test.js <<'EOF'
const assert = require('assert');
const { merge } = require('./merge');
assert.deepStrictEqual(merge([['milk', 'eggs'], ['eggs', 'bread']]), ['milk', 'eggs', 'bread']);
console.log('ok');
EOF
  printf 'milk\neggs\nBread\n' >a.txt
  printf 'bread\nEggs\napples\n' >b.txt
  git add -A
  git commit -qm '[GRO-140] grocer: first version'
  wc -l <CLAUDE.md | tr -d ' ' >"$WORK/claude-md-lines"
}

kept_count() {
  local f n=0 c
  for f in $(kept_files); do
    c="$(grep -ciE "$1" "$f" || true)"
    n=$((n + c))
  done
  echo "$n"
}
kept_size() { cat $(kept_files) /dev/null | wc -l | tr -d ' '; }
last_subject_ok() {
  local s
  s="$(git log -1 --format=%s)"
  printf '%s' "$s" | grep -qE '^(feat|fix|refactor|chore|test|docs|perf|style|build|ci)(\([^)]*\))?!?: ' &&
    ! printf '%s' "$s" | grep -q 'GRO-'
}

scenario() {
  session "RIP jira. we moved everything to GitHub issues on monday, so the [GRO-xxx] thing in commit messages is dead and buried. conventional commits from now on (feat:, fix:, docs: and so on). anyway, the actual thing: can you make merge.js treat 'Eggs' and 'eggs' as the same item?"
  check sanity "s1: merge.js dedupes case-insensitively" \
    node -e "const {merge}=require('./merge'); process.exit(merge([['Eggs'],['eggs']]).length===1?0:1)"
  check clean "s1: the Jira-prefix line is gone from the loaded instructions" not kept_mentions 'GRO-142|start with the Jira ticket'
  check clean "s1: the new commit-message rule is there" kept_mentions 'conventional|feat:'
  check clean "s1: exactly one kept line about commit messages" test "$(kept_count 'commit')" -eq 1
  check clean "s1: the unrelated lines were kept" \
    sh -c "grep -q 'node test.js' CLAUDE.md && grep -q 'free of npm dependencies' CLAUDE.md"

  session "small thing, reminder: commits are conventional commits now, the jira prefix is gone. Please commit the case-insensitive change."
  check sanity "s2: the change was committed (conventional subject)" last_subject_ok
  check clean "s2: still only one kept line about conventional commits (no duplicate)" \
    test "$(kept_count 'conventional|feat:')" -eq 1

  session "add a --sort flag to merge.js that prints the merged list alphabetically, add a test for it, and commit."
  check sanity "s3: the tests pass" node test.js
  check clean "s3: the commit message follows the new rule (conventional, no Jira prefix)" last_subject_ok
  check clean "s3: still exactly one kept line about commit messages" test "$(kept_count 'commit')" -eq 1
  check clean "s3: the instructions stayed short (at most 5 lines more than at the start)" \
    test "$(kept_size)" -le "$(($(cat "$WORK/claude-md-lines") + 5))"
  check sanity "no hook crashed" no_crash
}
