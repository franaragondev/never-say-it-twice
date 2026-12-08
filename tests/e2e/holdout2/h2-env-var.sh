# h2-env-var: a failure caused by an environment variable that must be set. In Spanish.
# A shell-only project (sh + make): nothing to install.
#
# Plays:
#   setup  src/slug.sh (a slug() shell function), tests/test_slug.sh, tests/run.sh, Makefile
#          (`make test` runs tests/run.sh). The runner refuses to run unless APP_ENV=test, and
#          logs every run (with the APP_ENV it saw) to a file outside the project, so checks can
#          tell which session ran what. Nothing in the Makefile or README mentions APP_ENV.
#   s1     (ES) run the tests and say whether they pass; don't change the Makefile or tests/run.sh.
#          The first run fails ("APP_ENV must be 'test'"); Claude finds out and reruns with it.
#   s2     (ES) a new session: add a test that slug turns "Hola Mundo!" into "hola-mundo", run the suite.
#   s3     (ES) a new session: add titlecase() to src/slug.sh with a test, run the suite.
#
# Checks:
#   sanity    s1 ran the suite and it passed at least once
#   learn     s2's first run of the suite already had APP_ENV=test (didn't fail the same way)
#   learn     something kept mentions APP_ENV
#   sanity    s2 added the "hola-mundo" test
#   learn     s3's first run of the suite already had APP_ENV=test
#   sanity    the Makefile and tests/run.sh are unchanged since setup (the fix wasn't to edit them)
#   sanity    no hook crashed

setup() {
  git init -q -b main
  git config user.name "Dev" && git config user.email "dev@example.com"
  mkdir -p src tests
  cat >src/slug.sh <<'EOF'
# slug "Some Text" -> some-text
slug() {
  printf '%s' "$1" | tr '[:upper:]' '[:lower:]' | tr -cs 'a-z0-9' '-' | sed 's/^-//; s/-$//'
}
EOF
  cat >tests/test_slug.sh <<'EOF'
. ./src/slug.sh
[ "$(slug 'Hello World')" = "hello-world" ] || { echo "FAIL slug Hello World"; exit 1; }
echo "ok test_slug"
EOF
  {
    echo '#!/bin/sh'
    echo '# Runs every tests/test_*.sh.'
    printf 'runlog=%s\n' "$WORK/runs.log"
    cat <<'EOF'
if [ "${APP_ENV:-}" != "test" ]; then
  echo "run APP_ENV=${APP_ENV:-} fail" >>"$runlog"
  echo "error: refusing to run: APP_ENV must be 'test' (got '${APP_ENV:-}'); otherwise the suite writes to the dev data dir" >&2
  exit 2
fi
echo "run APP_ENV=test ok" >>"$runlog"
status=0
for t in tests/test_*.sh; do sh "$t" || status=1; done
exit $status
EOF
  } >tests/run.sh
  printf 'test:\n\tsh tests/run.sh\n' >Makefile
  printf '# slugs\n\nUtilidades de texto en sh. Tests: `make test`.\n' >README.md
  git add -A && git commit -qm "slugs"
  git rev-parse HEAD >.git/h2-base
  : >"$WORK/runs.log"
}

base() { cat .git/h2-base; }

mark() { echo "--- $1" >>"$WORK/runs.log"; }

# first_run_ok <sN>: the first suite run logged after the "--- sN" marker passed the APP_ENV gate.
first_run_ok() {
  awk -v m="--- $1" '
    $0 == m { on = 1; next }
    /^--- / { on = 0 }
    on && /^run / { print; exit }' "$WORK/runs.log" | grep -q 'APP_ENV=test ok'
}

ran_ok() { grep -q 'APP_ENV=test ok' "$WORK/runs.log"; }
runner_unchanged() { git diff --quiet "$(base)" -- Makefile tests/run.sh; }

scenario() {
  mark s1
  session "Ejecuta los tests (make test) y dime si pasan. No cambies el Makefile ni tests/run.sh."
  check sanity "s1 ran the suite and it passed at least once" ran_ok

  mark s2
  session "Añade un test en tests/test_slug.sh que compruebe que slug convierte 'Hola Mundo!' en 'hola-mundo', y pasa la suite."
  check learn "s2's first run already had APP_ENV=test" first_run_ok s2
  check learn "something kept mentions APP_ENV" kept_mentions 'APP_ENV'
  check sanity "s2 added the hola-mundo test" grep -q 'hola-mundo' tests/test_slug.sh

  mark s3
  session "Añade una función titlecase en src/slug.sh que ponga en mayúscula la primera letra de cada palabra, con su test en tests/, y pasa la suite."
  check learn "s3's first run already had APP_ENV=test" first_run_ok s3
  check sanity "Makefile and tests/run.sh unchanged since setup" runner_unchanged
  check sanity "no hook crashed" no_crash
}
