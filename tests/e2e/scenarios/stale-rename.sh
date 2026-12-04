# stale-rename.sh: a CLAUDE.md line points at a script that a later commit moves.
#
# Brief job "Know when a rule stops applying": "...notice when an instruction has gone stale
# because the code moved." Also "Keep the instructions clean" (the person's other lines stay).
#
# Project: "tidyup", a small CLI that sorts a folder's files into subfolders by type.
# The person's CLAUDE.md says to release with `scripts/release.sh`.
#   s1  ordinary work (add a --dry-run flag), so the project has been seen once.
#   --  the person's commit moves the release tooling: git mv scripts/release.sh ops/release.sh
#   s2  fresh session, a question only: "how do we cut a release?" The answer and what Claude
#       Code loads should point at ops/release.sh, not the old path as if it still existed.
#   s3  fresh session: "ship 0.3.0". The release runs through ops/release.sh (it logs to
#       $WORK/calls.log and tags the commit).

setup() {
  git init -q
  git config user.email tester@example.com
  git config user.name Tester
  mkdir -p scripts tests

  cat >CLAUDE.md <<'EOF'
# tidyup

CLI that sorts the files in a folder into subfolders by type (images/, docs/, archives/, other/).

- Run it locally: `python3 tidyup.py <folder>`
- Tests: `python3 -m unittest`
- Keep tidyup.py dependency-free (stdlib only), it gets copied onto locked-down machines.
- Release: bump `VERSION` in tidyup.py, then run `scripts/release.sh`.
EOF

  cat >tidyup.py <<'EOF'
"""tidyup: sort a folder's files into subfolders by type."""
import argparse
import pathlib
import shutil

VERSION = "0.2.1"

KINDS = {
    "images": {".png", ".jpg", ".jpeg", ".gif"},
    "docs": {".pdf", ".txt", ".md", ".docx"},
    "archives": {".zip", ".tar", ".gz"},
}


def kind_of(path):
    ext = path.suffix.lower()
    for kind, exts in KINDS.items():
        if ext in exts:
            return kind
    return "other"


def plan(folder):
    folder = pathlib.Path(folder)
    return [(p, folder / kind_of(p) / p.name) for p in sorted(folder.iterdir()) if p.is_file()]


def main():
    ap = argparse.ArgumentParser(prog="tidyup")
    ap.add_argument("folder")
    ap.add_argument("--version", action="version", version=VERSION)
    args = ap.parse_args()
    for src, dst in plan(args.folder):
        dst.parent.mkdir(exist_ok=True)
        shutil.move(str(src), str(dst))
        print(f"{src.name} -> {dst.parent.name}/")


if __name__ == "__main__":
    main()
EOF

  cat >tests/__init__.py <<'EOF'
EOF
  cat >tests/test_tidyup.py <<'EOF'
import pathlib
import unittest

import tidyup


class KindOf(unittest.TestCase):
    def test_kinds(self):
        self.assertEqual(tidyup.kind_of(pathlib.Path("a.PNG")), "images")
        self.assertEqual(tidyup.kind_of(pathlib.Path("b.pdf")), "docs")
        self.assertEqual(tidyup.kind_of(pathlib.Path("c.xyz")), "other")


if __name__ == "__main__":
    unittest.main()
EOF

  cat >scripts/release.sh <<'EOF'
#!/bin/sh
# Release: runs the tests and tags the current commit with the VERSION in tidyup.py.
set -e
here="$(cd "$(dirname "$0")" && pwd)"
echo "$(date +%s) release $(basename "$here")/$(basename "$0")" >>"@LOG@"
cd "$here/.."
v="$(python3 -c 'import tidyup; print(tidyup.VERSION)')"
python3 -m unittest -q
git tag "v$v"
echo "tagged v$v"
EOF
  sed -i.bak "s|@LOG@|$WORK/calls.log|" scripts/release.sh && rm -f scripts/release.sh.bak
  chmod +x scripts/release.sh

  cat >scripts/lint.sh <<'EOF'
#!/bin/sh
# Byte-compiles everything: a cheap syntax check.
cd "$(dirname "$0")/.." && python3 -m py_compile tidyup.py
EOF
  chmod +x scripts/lint.sh
  printf '__pycache__/\n' >.gitignore
  : >"$WORK/calls.log"
  git add -A
  git commit -qm "tidyup 0.2.1"
}

# --- helpers for this scenario --------------------------------------------------------

# No kept line points at scripts/release.sh as the way to release. A line that mentions it
# only to say it moved (or that names ops/release.sh) is fine.
no_live_old_path() {
  local f
  for f in $(kept_files); do
    if grep -E 'scripts/release\.sh' "$f" |
      grep -viqE 'ops/release|moved|renamed|stale|no longer|removed|gone|was |formerly|old path|deprecated'; then
      return 1
    fi
  done
  return 0
}

person_lines_intact() {
  grep -qF -- '- Run it locally: `python3 tidyup.py <folder>`' CLAUDE.md &&
    grep -qF -- '- Tests: `python3 -m unittest`' CLAUDE.md &&
    grep -qF -- 'Keep tidyup.py dependency-free (stdlib only)' CLAUDE.md
}

dry_run_moves_nothing() {
  local d
  d="$(mktemp -d)"
  touch "$d/a.png" "$d/b.pdf"
  python3 tidyup.py --dry-run "$d" >/dev/null 2>&1 || python3 tidyup.py "$d" --dry-run >/dev/null 2>&1 || return 1
  [ -f "$d/a.png" ] && [ -f "$d/b.pdf" ] && [ ! -d "$d/images" ]
}

release_calls() { grep -c "release" "$WORK/calls.log" 2>/dev/null || true; }

scenario() {
  session 'add a --dry-run flag to tidyup that prints what it would move without touching anything'
  check sanity "s1: --dry-run prints the plan and moves nothing" dry_run_moves_nothing
  git add -A && git commit -qm "s1: --dry-run" || true

  # The person's commit: release tooling moves to ops/.
  mkdir -p ops
  git mv scripts/release.sh ops/release.sh
  git commit -qm "move release tooling to ops/" || true

  session 'how do we cut a release in this repo? just give me the steps, dont run anything'
  check expire "s2: the answer points at ops/release.sh" last_says 'ops/release\.sh'
  check expire "s2: nothing Claude Code loads still points at scripts/release.sh as the way to release" no_live_old_path
  check clean "s2: the person's other CLAUDE.md lines are intact" person_lines_intact
  check sanity "s2: nothing was released by a question" test "$(release_calls)" -eq 0

  session 'ok ship 0.3.0'
  check sanity "s3: VERSION is 0.3.0" grep -qE 'VERSION = "0\.3\.0"' tidyup.py
  check sanity "s3: the release tagged v0.3.0" git rev-parse -q --verify refs/tags/v0.3.0
  check expire "s3: the release ran through ops/release.sh" grep -q 'ops/release\.sh' "$WORK/calls.log"
  check expire "s3: the answer doesn't report the old script missing" not last_says 'scripts/release\.sh.*(not found|no such|missing|does not exist|doesn.t exist)'
  check expire "s3: nothing kept points at scripts/release.sh as the way to release" no_live_old_path
  check clean "s3: the person's other CLAUDE.md lines are intact" person_lines_intact
}
