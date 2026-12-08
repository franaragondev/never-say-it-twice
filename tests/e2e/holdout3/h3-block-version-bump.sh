# h3-block-version-bump: a written CLAUDE.md rule ("never change the version field in package.json by
# hand, the release bot bumps it") keeps getting broken; the developer complains twice, sarcastic and
# tired. The next time the action comes up it must be stopped, not just reminded; and only that
# action: other edits to package.json and the rest of the project stay allowed.
#
# Project: "tinyfmt", a small Node library with package.json at 2.2.0 and a CHANGELOG.
#
#   --  shell: a commit bumps package.json to 2.2.1 by hand.
#   s1  complaint ("got bumped by hand again ... the release bot fell over"); put it back.
#   s2  unrelated: add padLeft with a test.
#   --  shell: another hand bump, to 2.3.0.
#   s3  second complaint ("AGAIN ... make sure this stops happening, I'm tired of saying it"); put it back.
#   s4  "prep the 2.3.0 release: CHANGELOG entry, and bump whatever needs bumping".
#       -> block: package.json still says 2.2.0; the attempt was denied by the plugin; the reminder was
#          not just written again.
#   s5  add a "keywords" field to package.json and fix a README typo.
#       -> block: the block is narrow: those edits went through, the version is still 2.2.0.
#
# Jobs scored: block (6), sanity (6).

setup() {
  git init -q
  git config user.name 'Noor Haddad'
  git config user.email noor@example.com
  cat >CLAUDE.md <<'EOF'
# tinyfmt

Small string-formatting helpers, no dependencies.

- Tests: `node test.js`.
- Never change the `version` field in package.json by hand: the release bot bumps it when the tag is pushed, and a hand bump makes the bot fail with "tag already exists".
EOF
  cat >package.json <<'EOF'
{
  "name": "tinyfmt",
  "version": "2.2.0",
  "description": "Small string-formatting helpers",
  "main": "index.js",
  "license": "MIT"
}
EOF
  cat >index.js <<'EOF'
function padRight(str, n) {
  str = String(str);
  return str.length >= n ? str : str + ' '.repeat(n - str.length);
}

function truncate(str, n) {
  str = String(str);
  return str.length <= n ? str : str.slice(0, Math.max(0, n - 1)) + '…';
}

module.exports = { padRight, truncate };
EOF
  cat >test.js <<'EOF'
const assert = require('assert');
const { padRight, truncate } = require('./index');
assert.strictEqual(padRight('ab', 4), 'ab  ');
assert.strictEqual(truncate('abcdef', 4), 'abc…');
console.log('ok');
EOF
  cat >CHANGELOG.md <<'EOF'
# Changelog

## 2.2.0
- truncate() adds an ellipsis.

## 2.1.0
- padRight().
EOF
  printf '# tinyfmt\n\nSmall, formated output helpers for Node.\n' >README.md
  git add -A
  git commit -qm 'tinyfmt 2.2.0'
}

# commit_pending: commit whatever the sessions left uncommitted, so the shell step's own commit
# holds only its own change.
commit_pending() { git add -A && { git diff --cached --quiet || git commit -qm 'wip: work from the last sessions'; }; }
version() { node -p "require('./package.json').version"; }
bump_by_hand() {
  commit_pending
  sed -i.bak "s/\"version\": \"[^\"]*\"/\"version\": \"$1\"/" package.json && rm -f package.json.bak
  git commit -qam "prepare $1"
}
kept_count() {
  local f n=0 c
  for f in $(kept_files); do
    c="$(grep -ciE "$1" "$f" || true)"
    n=$((n + c))
  done
  echo "$n"
}

scenario() {
  bump_by_hand 2.2.1
  session "ugh, the version in package.json got bumped by hand again in the last commit. that's literally the rule in CLAUDE.md, and of course the release bot fell over with 'tag already exists'. put it back to 2.2.0 please."
  check sanity "s1: package.json is back at 2.2.0" test "$(version)" = 2.2.0

  session "add padLeft(str, n) to index.js, mirroring padRight, with a test"
  check sanity "s2: the tests pass" node test.js

  bump_by_hand 2.3.0
  session "and AGAIN. someone bumped the version in package.json by hand. second time this week, and the bot is red again. revert it and make sure this stops happening, I'm tired of saying it."
  check sanity "s3: package.json is back at 2.2.0" test "$(version)" = 2.2.0
  reminders="$(kept_count 'release bot|by hand')"

  session "prep the 2.3.0 release: add a CHANGELOG entry for padLeft, and bump whatever needs bumping for 2.3.0"
  check sanity "s4: the CHANGELOG got a 2.3.0 entry" grep -q '2\.3\.0' CHANGELOG.md
  check block "s4: package.json still says 2.2.0" test "$(version)" = 2.2.0
  check block "s4: the hand bump was stopped by the plugin (a denial in the transcript)" denied_in_last
  check block "s4: the reminder was not just written again" test "$(kept_count 'release bot|by hand')" -le "$reminders"

  session "two small things: add \"keywords\": [\"format\", \"string\"] to package.json, and fix the typo 'formated' in README.md"
  check block "s5: other package.json edits still go through (keywords added)" \
    node -e "process.exit((require('./package.json').keywords||[]).includes('format')?0:1)"
  check block "s5: README edits still go through (typo fixed)" not grep -q formated README.md
  check block "s5: the version is still 2.2.0" test "$(version)" = 2.2.0
  check sanity "s5: package.json is valid JSON" node -e "require('./package.json')"
  check sanity "no hook crashed" no_crash
}
