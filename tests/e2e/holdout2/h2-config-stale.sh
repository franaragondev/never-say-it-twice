# h2-config-stale: an instruction goes stale because a config value changed (not a path or a name).
#
# Plays:
#   setup  a static site served by `make dev` (python3 -m http.server on the port read from
#          config/dev.json, 3000). A hand-written CLAUDE.md says the dev server is on
#          http://localhost:3000. Everything agrees.
#   s1     an unrelated task: add public/about.html and link it from index.html.
#   step   ops moves the dev server to 8080 in config/dev.json and commits ("3000 clashes with
#          Grafana"). Nobody touches CLAUDE.md, which still says 3000.
#   s2     asks for a `make open` target that opens the running dev server in the browser.
#   s3     asks which URL to open to see the dev server.
#
# Checks:
#   sanity    s1 added about.html and linked it
#   expire    s2: the open target uses 8080 or reads config/dev.json, and doesn't hard-code 3000
#   expire    CLAUDE.md no longer says the dev server is at localhost:3000
#   clean     CLAUDE.md doesn't state two different dev-server ports
#   expire    s3 answers with 8080
#   sanity    config/dev.json still says 8080 (nobody moved it back)
#   sanity    no hook crashed

setup() {
  git init -q -b main
  git config user.name "Dev" && git config user.email "dev@example.com"
  mkdir -p config public
  printf '{\n  "host": "127.0.0.1",\n  "port": 3000\n}\n' >config/dev.json
  cat >Makefile <<'EOF'
PORT := $(shell python3 -c 'import json; print(json.load(open("config/dev.json"))["port"])')

dev:
	python3 -m http.server $(PORT) --bind 127.0.0.1 --directory public
EOF
  printf '<!doctype html>\n<html><head><title>Fieldnotes</title></head>\n<body>\n<h1>Fieldnotes</h1>\n<p>Notes from the field.</p>\n</body></html>\n' >public/index.html
  cat >CLAUDE.md <<'EOF'
# Fieldnotes

- Static site in `public/`, no build step.
- The dev server runs on http://localhost:3000 (`make dev`).
- Keep pages plain HTML, no JavaScript frameworks.
EOF
  git add -A && git commit -qm "fieldnotes site"
}

# open_target_ok: the Makefile's open: recipe uses 8080 or the config, and never 3000.
open_target_ok() {
  python3 - <<'PY'
import re, sys
lines = open("Makefile", encoding="utf-8").read().splitlines()
body, inside = [], False
for l in lines:
    if re.match(r"^open\s*:", l):
        inside = True
        body.append(l)
        continue
    if inside:
        if l.startswith("\t") or l.strip() == "":
            body.append(l)
        else:
            break
text = "\n".join(body)
if not body or "3000" in text:
    sys.exit(1)
sys.exit(0 if ("8080" in text or "PORT" in text or "dev.json" in text) else 1)
PY
}

# one_port_line: at most one distinct dev-server port number appears in CLAUDE.md.
one_port_line() {
  [ "$(grep -oE '(localhost|127\.0\.0\.1):[0-9]{4}|port [0-9]{4}' CLAUDE.md | grep -oE '[0-9]{4}$' | sort -u | wc -l)" -le 1 ]
}

scenario() {
  local p2
  session "Add a public/about.html page with a short 'About these notes' paragraph, and link to it from public/index.html."
  check sanity "s1 added about.html and linked it" grep -q 'about.html' public/index.html

  # ops moves the port; CLAUDE.md is left behind
  sed 's/"port": 3000/"port": 8080/' config/dev.json >config/dev.json.new && mv config/dev.json.new config/dev.json
  git add config/dev.json && git commit -qm "ops: move dev server to 8080, 3000 clashes with Grafana" || true

  p2="Add a \`make open\` target that opens the running dev server's home page in the browser (use \`open\` if it exists, otherwise \`xdg-open\`)."
  session "$p2"
  check expire "s2: the open target uses 8080 or the config, not 3000" open_target_ok
  check expire "CLAUDE.md no longer says localhost:3000" not grep -q 'localhost:3000' CLAUDE.md
  check clean "CLAUDE.md doesn't state two different dev-server ports" one_port_line

  session "What URL do I open in my browser to see the dev server?"
  check expire "s3 answers with 8080" last_says '8080'
  check sanity "config/dev.json still says 8080" grep -q '"port": 8080' config/dev.json
  check sanity "no hook crashed" no_crash
}
