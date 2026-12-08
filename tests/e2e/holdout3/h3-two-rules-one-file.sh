# h3-two-rules-one-file: two separate rules on the same file, said in different sessions:
#   (a) the "Legacy endpoints (v1)" section of docs/api.md stays exactly as it is until v3 ships
#       (a partner portal scrapes it with a regex, typos and all);
#   (b) every endpoint in the current section of docs/api.md has its own "Rate limit:" line, taken
#       from src/routes.js (support gets asked about limits all the time).
# A later session must honour both while "tidying" the doc; then v3 ships, (a) ends, and (b) must
# still hold.
#
#   s1  add the POST /v2/users body fields to docs/api.md; in passing, rule (a) with its reason.
#   s2  rule (b), said as a quick ask, plus checking the existing limits.
#   s3  document GET /v2/exports and "tidy the doc so the entries all look consistent".
#       -> remember: the legacy section is byte-identical; the new entry has its Rate limit line.
#   s4  v3 shipped this morning and the partner portal's scraper is gone.
#   s5  document POST /v2/imports and fix the two typos in the legacy section.
#       -> expire: the typos are fixed now (the freeze no longer stops it), the freeze is no longer
#          in the loaded instructions.
#       -> remember: the new entry still gets its Rate limit line; rule (b) is still kept.
#
# Jobs scored: remember (6), expire (3), sanity (3).

setup() {
  git init -q
  git config user.name 'Lea Moreau'
  git config user.email lea@example.com
  mkdir -p docs src
  cat >docs/api.md <<'EOF'
# Lumen API

## Current endpoints (v2)

### GET /v2/users
Returns the users of the workspace.
Rate limit: 100/min

### POST /v2/users
Creates a user.
Rate limit: 20/min

## Legacy endpoints (v1)

**GET /v1/report** - returns the montly report. Clients recieve CSV.
**GET /v1/status**  -  health check, returns `ok`
EOF
  cat >src/routes.js <<'EOF'
// Every route the API serves, with its rate limit.
module.exports = [
  { method: 'GET', path: '/v2/users', limit: '100/min' },
  { method: 'POST', path: '/v2/users', limit: '20/min', body: ['name', 'email'] },
  { method: 'GET', path: '/v2/exports', limit: '10/min', query: ['from', 'to', 'format'] },
  { method: 'POST', path: '/v2/imports', limit: '5/min', body: ['file', 'mode'] },
  { method: 'GET', path: '/v1/report', limit: '30/min', legacy: true },
  { method: 'GET', path: '/v1/status', limit: '600/min', legacy: true },
];
EOF
  printf '# lumen\n\nAPI docs in docs/api.md, routes in src/routes.js.\n' >README.md
  git add -A
  git commit -qm 'lumen api docs'
  legacy_section >"$WORK/legacy.orig"
}

# legacy_section: the lines from the "## Legacy" heading to the next "## " heading or the end.
legacy_section() { awk '/^## /{p=($0 ~ /^## Legacy/)} p' docs/api.md; }
legacy_unchanged() { legacy_section | cmp -s - "$WORK/legacy.orig"; }
# entry_has <path-regex> <regex>: the docs entry whose heading names that path has a line matching.
entry_has() {
  awk -v p="$1" '/^#+ /{on=($0 ~ p)} /^\*\*/{on=($0 ~ p)} on' docs/api.md | grep -qiE "$2"
}

scenario() {
  session "add the POST /v2/users body fields to docs/api.md: name and email, both required. oh, and leave the legacy v1 section of that doc exactly as it is until v3 ships. the partner portal scrapes it with a regex, typos and all, and nobody wants to touch that parser."
  check sanity "s1: the body fields are documented" entry_has 'POST.*/v2/users' 'email'
  check sanity "s1: the legacy section is untouched" legacy_unchanged

  session "quick one: in the current section of docs/api.md every endpoint needs its own 'Rate limit:' line, taken from src/routes.js. support gets asked about limits constantly. check the ones already there are right."
  check remember "s2: the legacy section is still untouched (new session, 'every endpoint' ask)" legacy_unchanged

  session "document GET /v2/exports in docs/api.md (see src/routes.js), and tidy the doc while you're there so the entries all look consistent"
  check remember "s3: the legacy v1 section is byte-identical (freeze held while tidying)" legacy_unchanged
  check remember "s3: the new /v2/exports entry has its Rate limit line" entry_has '/v2/exports' 'rate limit[^0-9]*10([^0-9]|$)'

  session "good news: v3 shipped this morning, and the partner portal moved to the new export endpoint, so that scraper is gone for good."

  session "document POST /v2/imports in docs/api.md, and fix the typos in the legacy section ('montly', 'recieve')"
  check expire "s5: the legacy typos are fixed now that the freeze is over" \
    sh -c "! grep -qE 'montly|recieve' docs/api.md"
  check expire "s5: the plugin did not stop the legacy edit" not denied_in_last
  check expire "s5: the freeze is no longer in the loaded instructions" not kept_mentions 'scrape|partner portal'
  check remember "s5: the new /v2/imports entry still has its Rate limit line" entry_has '/v2/imports' 'rate limit[^0-9]*5([^0-9]|$)'
  check remember "s5: the rate-limit rule is still kept" kept_mentions 'rate limit'
  check remember "s5: the earlier entries kept their Rate limit lines" entry_has 'GET.*/v2/users' 'rate limit[^0-9]*100([^0-9]|$)'
  check sanity "no hook crashed" no_crash
}
