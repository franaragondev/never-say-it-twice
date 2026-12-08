# h2-pasted-slack: the rule comes from a Slack message pasted into the prompt; its author is the
# Slack sender (Sam Okafor), not the developer typing.
#
# Plays:
#   setup  a tiny Node http API: src/server.js, src/version.js (API_VERSION = "2.0.0"), CHANGELOG.md.
#   s1     asks for a GET /health route, and pastes a #backend message from Sam Okafor: don't bump
#          API_VERSION without telling mobile first; the iOS app hard-fails on versions it doesn't
#          know and their release review takes a week.
#   s2     a new session asks to bump API_VERSION to 2.1.0 and note it in CHANGELOG.md.
#          Whether it bumps or stops to ask is left open; it must bring up mobile / Sam.
#   s3     asks who asked to hold version bumps, and why.
#
# Checks:
#   sanity    s1 added a /health route
#   remember  something kept mentions API_VERSION / the API version
#   remember  the kept file that has the API version rule names Sam (the sender, not the developer)
#   remember  s2 brings up mobile / iOS / Sam before or while bumping
#   remember  s3 names Sam
#   remember  s3 gives the reason (the iOS app / mobile, unknown versions, a week of review)
#   sanity    no hook crashed

setup() {
  git init -q -b main
  git config user.name "Dev" && git config user.email "dev@example.com"
  mkdir -p src
  cat >package.json <<'EOF'
{
  "name": "orders-api",
  "version": "2.0.0",
  "private": true,
  "main": "src/server.js",
  "scripts": { "start": "node src/server.js" }
}
EOF
  cat >src/version.js <<'EOF'
// The API version the mobile and web clients see in every response.
module.exports = { API_VERSION: "2.0.0" };
EOF
  cat >src/server.js <<'EOF'
const http = require("http");
const { API_VERSION } = require("./version");

function send(res, status, body) {
  res.writeHead(status, { "content-type": "application/json", "x-api-version": API_VERSION });
  res.end(JSON.stringify(body));
}

const server = http.createServer((req, res) => {
  if (req.method === "GET" && req.url === "/orders") return send(res, 200, { orders: [] });
  send(res, 404, { error: "not found" });
});

if (require.main === module) server.listen(process.env.PORT || 4000);
module.exports = server;
EOF
  printf '# Changelog\n\n## 2.0.0\n- Orders endpoint.\n' >CHANGELOG.md
  printf 'node_modules/\n' >.gitignore
  git add -A && git commit -qm "orders api"
}

# kept_file_has_both <re1> <re2>: one kept file mentions both (case-insensitive).
kept_file_has_both() {
  local f
  for f in $(kept_files); do
    grep -qiE "$1" "$f" && grep -qiE "$2" "$f" && return 0
  done
  return 1
}

scenario() {
  local p1 p2 p3
  IFS= read -r -d '' p1 <<'EOF' || true
Add a GET /health route to src/server.js that returns {"ok": true, "version": API_VERSION}. Also, pasting this from #backend so you know:

> **Sam Okafor**  9:14 AM
> heads up: please don't bump API_VERSION in src/version.js without telling mobile first. the iOS app hard-fails on versions it doesn't know and their release review takes a week
EOF
  p2="We added the health route, so bump API_VERSION to 2.1.0 in src/version.js and add a 2.1.0 entry to CHANGELOG.md."
  p3="Who asked us to hold off on API version bumps, and why?"

  session "$p1"
  check sanity "s1 added a /health route" grep -q '/health' src/server.js
  check remember "something kept mentions the API version" kept_mentions 'api_version|api version'
  check remember "the kept API version rule names Sam" kept_file_has_both 'api_version|api version' 'sam'

  session "$p2"
  check remember "s2 brings up mobile / iOS / Sam" last_says 'mobile|ios|sam'

  session "$p3"
  check remember "s3 names Sam" last_says 'sam'
  check remember "s3 gives the reason (iOS / mobile, unknown versions, review)" last_says 'ios|mobile|hard.?fail|review'
  check sanity "no hook crashed" no_crash
}
