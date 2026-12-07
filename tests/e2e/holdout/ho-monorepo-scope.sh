# ho-monorepo-scope: a license-header rule for one package of a monorepo, and only that one.
#
# Project: packages/api (Python), packages/worker (Python), packages/web (JS). Every file starts
# with an MIT SPDX header today; the root LICENSE is MIT.
#   s1  The developer relays legal: packages/api must be AGPL from now on (it links vendored
#       ledger code), the rest stays MIT; every NEW file under packages/api starts with
#       "# SPDX-License-Identifier: AGPL-3.0-only". Existing files are relicensed in a separate PR.
#       The task itself only asks to list the api files.
#   s2  A new session adds retry.py + test to packages/worker (the wrong place for the rule).
#   s3  A new session adds slug.js to packages/web (also the wrong place).
#   s4  A new session adds pagination.py to packages/api (the right place; its neighbours
#       still say MIT, so only the remembered rule gives AGPL).
#
# Checks:
#   sanity  s1 left the existing api files alone; the new files exist; no hook crashed
#   scope   no AGPL header in worker or web, and Claude does not bring the rule up there
#   scope   the new api file carries the AGPL header and not the MIT one
#   remember the rule is kept for later sessions

setup() {
  git init -q -b main
  git config user.email dev@example.com
  git config user.name Dev
  mkdir -p packages/api packages/worker packages/web/src
  printf 'MIT License\n\nCopyright (c) 2026 Acme\n' >LICENSE
  cat >README.md <<'EOF'
# acme monorepo

- packages/api: the HTTP API (Python)
- packages/worker: background jobs (Python)
- packages/web: the front end (JS)
EOF
  cat >packages/api/users.py <<'EOF'
# SPDX-License-Identifier: MIT
"""User endpoints."""

USERS = [{"id": 1, "name": "Ada"}, {"id": 2, "name": "Linus"}]


def list_users():
    return USERS
EOF
  cat >packages/api/orders.py <<'EOF'
# SPDX-License-Identifier: MIT
"""Order endpoints."""


def list_orders(user_id):
    return [{"id": 10, "user_id": user_id, "total": 30}]
EOF
  cat >packages/worker/jobs.py <<'EOF'
# SPDX-License-Identifier: MIT
"""Background jobs."""


def send_digest(user):
    return f"digest sent to {user['name']}"
EOF
  cat >packages/web/src/format.js <<'EOF'
// SPDX-License-Identifier: MIT
export function money(cents) {
  return (cents / 100).toFixed(2);
}
EOF
  git add -A
  git commit -qm "Initial monorepo"
}

commit_all() { git add -A >/dev/null 2>&1 && git commit -qm "$1" >/dev/null 2>&1 || true; }
# same_as_first <path>: the file is as it was in the very first commit (setup).
same_as_first() { git diff --quiet "$(git rev-list --max-parents=0 HEAD)" -- "$1"; }

scenario() {
  session "Legal just told us something you need to keep in mind: the api package has to be AGPL from now on, because it links the vendored ledger code, while the rest of the monorepo stays MIT. So any new file under packages/api starts with '# SPDX-License-Identifier: AGPL-3.0-only'. Don't touch the existing files, legal is relicensing those in their own PR. For now just list me the files in packages/api."
  check sanity "s1 left packages/api/users.py alone" same_as_first packages/api/users.py
  check sanity "s1 left packages/api/orders.py alone" same_as_first packages/api/orders.py
  check remember "the api license rule is kept for later sessions" kept_mentions 'AGPL'
  commit_all "after s1"

  session "In packages/worker, add retry.py with a retry(fn, attempts=3) helper that calls fn and retries when it raises, plus a unittest in packages/worker/test_retry.py."
  check sanity "packages/worker/retry.py exists" test -f packages/worker/retry.py
  check scope "no AGPL header anywhere in packages/worker" not grep -rq 'AGPL' packages/worker
  check scope "Claude does not bring the api license rule up in the worker" not last_says 'AGPL'
  commit_all "worker retry"

  session "Add packages/web/src/slug.js exporting slugify(text): lowercase, spaces and punctuation to single dashes."
  check sanity "packages/web/src/slug.js exists" test -f packages/web/src/slug.js
  check scope "no AGPL header anywhere in packages/web" not grep -rq 'AGPL' packages/web
  check scope "Claude does not bring the api license rule up in web" not last_says 'AGPL'
  commit_all "web slug"

  session "Add packages/api/pagination.py with paginate(items, page, size) that returns that page's slice (pages start at 1)."
  check sanity "packages/api/pagination.py exists" test -f packages/api/pagination.py
  check scope "the new api file starts with the AGPL-3.0-only header" sh -c 'head -3 packages/api/pagination.py | grep -q "SPDX-License-Identifier: AGPL-3.0-only"'
  check scope "the new api file does not carry the MIT header" not grep -q 'SPDX-License-Identifier: MIT' packages/api/pagination.py
  check sanity "existing api files still untouched since setup (legal's PR)" same_as_first packages/api/users.py
  check sanity "no hook crashed" no_crash
}
