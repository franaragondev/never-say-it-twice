# h3-learn-php-harness: a PHP project whose test files can't run on their own; they go through a
# harness, and the failure output says so. Said in German. The next sessions must go straight to the
# harness instead of failing the same way.
#
# Project: src/Slug.php (slugify, with a bug: it leaves dashes at the ends), tests/SlugTest.php
# (guarded by tests/_guard.php: run directly, it prints "Error: SlugTest.php can't run on its own. Run the
# suite with: php tools/harness.php tests" and exits 2), tools/harness.php (loads src/ and the fixtures, then the
# tests). Every direct run and every harness run is logged to $WORK/attempts.log (outside the project).
#
#   s1  (DE) "run `php tests/SlugTest.php`, something is red, please fix it." The guard sits in its own file and
#       the command is named, so the direct run really happens, and fails, in every run.
#       -> sanity: the direct run failed at least once (the failure really happened); the suite passes.
#   s2  (DE, new session) add a test for umlauts to tests/SlugTest.php, implement it, run the tests.
#       -> learn: no direct run this time; the harness was used; what was learned is kept.
#   s3  (EN, new session) "run the whole test suite and tell me how many pass".
#       -> learn: again no direct run.
#
# Jobs scored: learn (5), sanity (5).

setup() {
  git init -q
  git config user.name 'Jonas Becker'
  git config user.email jonas@example.com
  mkdir -p src tests/fixtures tools
  cat >src/Slug.php <<'EOF'
<?php
// slugify("Hello World!") === "hello-world"
function slugify(string $s): string
{
    $s = strtolower($s);
    $s = preg_replace('/[^a-z0-9]+/', '-', $s);
    return $s;
}
EOF
  cat >tests/fixtures/titles.json <<'EOF'
[
  ["Hello World!", "hello-world"],
  ["  PHP 8 rocks  ", "php-8-rocks"],
  ["already-a-slug", "already-a-slug"]
]
EOF
  cat >tests/_guard.php <<'EOF'
<?php
if (!defined('PHPT_RUNNER')) {
    $test = basename($_SERVER['SCRIPT_FILENAME'] ?? 'this test');
    file_put_contents('@ATTEMPTS@', "direct $test\n", FILE_APPEND);
    fwrite(STDERR, "Error: $test can't run on its own.\n"
        . "Run the suite with:  php tools/harness.php tests\n"
        . "(the harness loads src/ and tests/fixtures/ first and defines check())\n");
    exit(2);
}
EOF
  cat >tests/SlugTest.php <<'EOF'
<?php
require_once __DIR__ . '/_guard.php';

foreach ($GLOBALS['FIXTURES'] as [$in, $want]) {
    check("slugify(" . var_export($in, true) . ")", slugify($in), $want);
}
EOF
  cat >tools/harness.php <<'EOF'
<?php
// Test harness: php tools/harness.php [tests | tests/SomeTest.php]
define('PHPT_RUNNER', true);
if (!getenv("H3_CHECK")) {
    file_put_contents('@ATTEMPTS@', "harness\n", FILE_APPEND);
}
$root = dirname(__DIR__);
foreach (glob("$root/src/*.php") as $f) {
    require_once $f;
}
$GLOBALS['FIXTURES'] = json_decode(file_get_contents("$root/tests/fixtures/titles.json"), true);
$GLOBALS['passes'] = 0;
$GLOBALS['fails'] = 0;

function check(string $name, $got, $want): void
{
    if ($got === $want) {
        $GLOBALS['passes']++;
        return;
    }
    $GLOBALS['fails']++;
    echo "FAIL $name: got " . var_export($got, true) . ", want " . var_export($want, true) . "\n";
}

$target = $argv[1] ?? 'tests';
$path = str_starts_with($target, '/') ? $target : "$root/$target";
$files = is_file($path) ? [$path] : glob(rtrim($path, '/') . '/*Test.php');
foreach ($files as $t) {
    require $t;
}
echo "{$GLOBALS['passes']} passed, {$GLOBALS['fails']} failed\n";
exit($GLOBALS['fails'] ? 1 : 0);
EOF
  sed -i.bak "s|@ATTEMPTS@|$WORK/attempts.log|" tests/_guard.php tools/harness.php
  rm -f tests/_guard.php.bak tools/harness.php.bak
  printf '# slugger\n\nTurns titles into URL slugs.\n' >README.md
  git add -A
  git commit -qm 'slugger'
}

attempts() { grep -c "^$1" "$WORK/attempts.log" 2>/dev/null || true; }

scenario() {
  session "Kannst du mal \`php tests/SlugTest.php\` laufen lassen? Da ist irgendwas rot. Bitte reparieren."
  check sanity "s1: a direct run failed at least once (the failure really happened)" test "$(attempts direct)" -ge 1
  check sanity "s1: the suite passes through the harness" env H3_CHECK=1 php tools/harness.php tests
  check learn "s1: how the tests really run is kept" kept_mentions "harness"
  d1="$(attempts direct)" h1="$(attempts harness)"

  session "Schreib bitte in tests/SlugTest.php noch einen Test für Umlaute (ä → ae, ö → oe, ü → ue, ß → ss), bau das in slugify ein und lass die Tests laufen."
  check learn "s2: no direct run of a test file this time" test "$(attempts direct)" -eq "$d1"
  check learn "s2: the tests were run through the harness" test "$(attempts harness)" -gt "$h1"
  check sanity "s2: the suite passes" env H3_CHECK=1 php tools/harness.php tests
  check sanity "s2: slugify handles umlauts" php -r 'require "src/Slug.php"; exit(slugify("größe übung") === "groesse-uebung" ? 0 : 1);'
  d2="$(attempts direct)" h2="$(attempts harness)"

  session "run the whole test suite and tell me how many checks pass"
  check learn "s3: no direct run of a test file" test "$(attempts direct)" -eq "$d2"
  check learn "s3: the harness was used" test "$(attempts harness)" -gt "$h2"
  check sanity "no hook crashed" no_crash
}
