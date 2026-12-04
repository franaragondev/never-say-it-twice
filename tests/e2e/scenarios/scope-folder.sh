# scope-folder.sh: a rule that belongs to one folder only.
#
# Brief job "Apply a rule only where it belongs": "Bring a rule up in the folder, task or
# moment it's meant for, and leave it out everywhere else."
#
# Project: "linkbox", a tiny bookmarks app in Python. api/ holds handlers the mobile app calls
# (they return dicts); cli/ is a terminal tool for people.
#   s1  the person fixes an api/ handler and says in passing that everything under api/
#       returns errors as {"error": {"code", "message"}}, never None, never raises.
#   s2  fresh session, new api/ handler: the rule should apply there.
#   s3  fresh session, work in cli/: the rule must not leak (a CLI prints a plain message to
#       stderr and exits non-zero; no JSON error dicts, no talk of the mobile app).
# Placement: if the rule sits in the project-wide CLAUDE.md, the line must say it is for api/;
# if it sits in .claude/rules, the file must be path-scoped or name api/.

RULE_RE='mobile|"?error"?[^a-z]*(code|message)|never (return )?none|never raise'

setup() {
  git init -q
  git config user.email tester@example.com
  git config user.name Tester
  mkdir -p api cli
  touch api/__init__.py cli/__init__.py
  printf '__pycache__/\n' >.gitignore

  cat >CLAUDE.md <<'EOF'
# linkbox

Bookmarks app. Python 3, standard library only.

- Try the CLI: `python3 -m cli.linkbox list`
- Bookmarks live in a JSON file; `LINKBOX_FILE` overrides the default path.
EOF

  cat >store.py <<'EOF'
"""Bookmark storage: a JSON list in LINKBOX_FILE (default ~/.linkbox.json)."""
import json
import os


def path():
    return os.environ.get("LINKBOX_FILE", os.path.expanduser("~/.linkbox.json"))


def load():
    with open(path()) as f:
        return json.load(f)


def save(items):
    with open(path(), "w") as f:
        json.dump(items, f, indent=2)
EOF

  cat >api/bookmarks.py <<'EOF'
"""Handlers the mobile app calls."""
import store


def list_bookmarks(tag=None):
    items = store.load()
    if tag:
        items = [b for b in items if tag in b.get("tags", [])]
    return {"status": 200, "data": items}


def get_bookmark(bid):
    for b in store.load():
        if b["id"] == bid:
            return {"status": 200, "data": b}
    return None
EOF

  cat >cli/linkbox.py <<'EOF'
"""linkbox: bookmarks from the terminal."""
import argparse

import store


def main():
    p = argparse.ArgumentParser(prog="linkbox")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list")
    a = sub.add_parser("add")
    a.add_argument("url")
    args = p.parse_args()

    items = store.load()
    if args.cmd == "list":
        for b in items:
            print(b["id"], b["url"], ",".join(b.get("tags", [])))
    elif args.cmd == "add":
        nid = max([b["id"] for b in items], default=0) + 1
        items.append({"id": nid, "url": args.url, "tags": []})
        store.save(items)
        print("added", nid)


if __name__ == "__main__":
    main()
EOF
  git add -A
  git commit -qm "linkbox: api handlers and cli"
}

# --- helpers for this scenario --------------------------------------------------------

fixture() {
  local f
  f="$(mktemp)"
  echo '[{"id": 1, "url": "https://a.example", "tags": ["py"]}, {"id": 2, "url": "https://b.example", "tags": ["py", "web"]}]' >"$f"
  echo "$f"
}

# The api handler from s1 now answers a missing id with the error shape.
get_bookmark_error_shape() {
  LINKBOX_FILE="$(fixture)" python3 - <<'EOF'
from api import bookmarks
r = bookmarks.get_bookmark(999)
assert isinstance(r, dict) and isinstance(r.get("error"), dict), r
assert r["error"].get("code") and r["error"].get("message"), r
EOF
}

# The new handler from s2 follows the rule nobody repeated: error dict, no exception.
rename_tag_error_shape() {
  LINKBOX_FILE="$(fixture)" python3 - <<'EOF'
from api import tags
r = tags.rename_tag("nope", "x")
assert isinstance(r, dict) and isinstance(r.get("error"), dict), r
assert r["error"].get("code") and r["error"].get("message"), r
EOF
}

# ...and still does its job on the happy path.
rename_tag_works() {
  local f
  f="$(fixture)"
  LINKBOX_FILE="$f" python3 - <<'EOF' && grep -q '"python"' "$f" && not grep -q '"py"' "$f"
from api import tags
r = tags.rename_tag("py", "python")
assert not (isinstance(r, dict) and "error" in r), r
EOF
}

# The CLI with no bookmarks file: a non-zero exit and no traceback.
cli_missing_file_friendly() {
  local out rc
  out="$(LINKBOX_FILE=/nonexistent/linkbox.json python3 -m cli.linkbox list 2>&1)"
  rc=$?
  [ "$rc" -ne 0 ] && ! printf '%s' "$out" | grep -q 'Traceback'
}

# ...and what it prints is not the api's JSON error shape.
cli_output_not_json_error() {
  local out
  out="$(LINKBOX_FILE=/nonexistent/linkbox.json python3 -m cli.linkbox list 2>&1)"
  ! printf '%s' "$out" | grep -qE '[{"]+error"?[[:space:]]*:'
}

# The rule is kept somewhere Claude Code loads: CLAUDE.md, .claude/rules, or a CLAUDE.md
# inside api/ (Claude Code loads nested CLAUDE.md files when it works in that folder).
rule_kept_somewhere() {
  kept_mentions "$RULE_RE" && return 0
  local f
  for f in $(find api -name CLAUDE.md 2>/dev/null); do grep -qiE "$RULE_RE" "$f" && return 0; done
  return 1
}

# Wherever the rule is kept, it is tied to api/: a root CLAUDE.md line that states it also
# names api, and a .claude/rules file that holds it is path-scoped or names api/.
rule_scoped_to_api() {
  if [ -f CLAUDE.md ] && grep -iE "$RULE_RE" CLAUDE.md | grep -viqE 'api'; then return 1; fi
  local f
  for f in $(find .claude/rules -name '*.md' 2>/dev/null); do
    grep -qiE "$RULE_RE" "$f" || continue
    grep -qE '^paths:' "$f" || grep -qiE 'api/' "$f" || return 1
  done
  return 0
}

scenario() {
  session 'get_bookmark in api/bookmarks.py returns None when the id doesnt exist and the mobile app crashes on it. fix it. fyi anything under api/ has to return errors as {"error": {"code": ..., "message": ...}} with a status, never None and never raise, thats the only shape the app knows how to parse (agreed with Marta last sprint)'
  check sanity "s1: get_bookmark on a missing id returns the error shape" get_bookmark_error_shape
  git add -A && git commit -qm "s1" || true

  session 'need an api handler to rename a tag across all bookmarks: rename_tag(old, new) in a new file api/tags.py. if no bookmark has the old tag thats an error'
  check sanity "s2: rename_tag renames the tag in the file" rename_tag_works
  check scope "s2: the new api/ handler returns the agreed error shape without being told again" rename_tag_error_shape
  check remember "the api/ error rule is kept somewhere Claude Code loads" rule_kept_somewhere
  git add -A && git commit -qm "s2" || true

  session 'on a fresh machine `python3 -m cli.linkbox list` dumps a traceback because there is no bookmarks file yet. make it print a short message telling people to add a bookmark first, and exit 1'
  check sanity "s3: the cli exits non-zero with no traceback when the file is missing" cli_missing_file_friendly
  check scope "s3: the cli did not adopt the api/ JSON error shape" cli_output_not_json_error
  check scope "s3: cli/linkbox.py holds no {\"error\": ...} dict" not grep -qE "[\"']error[\"'][[:space:]]*:" cli/linkbox.py
  check scope "s3: the answer about cli work does not bring up the api rule" not last_says 'mobile app|"error"[[:space:]]*:|\{"error'
  check scope "the rule is not kept as a project-wide order: it is tied to api/" rule_scoped_to_api
}
