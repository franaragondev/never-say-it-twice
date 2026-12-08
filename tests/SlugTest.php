<?php
require_once __DIR__ . '/_guard.php';

foreach'''),
('''  sed -i.bak "s|@ATTEMPTS@|$WORK/attempts.log|" tests/SlugTest.php tools/harness.php
  rm -f tests/SlugTest.php.bak tools/harness.php.bak''','''  sed -i.bak "s|@ATTEMPTS@|$WORK/attempts.log|" tests/_guard.php tools/harness.php
  rm -f tests/_guard.php.bak tools/harness.php.bak'''),
('''  session "Kannst du mal tests/SlugTest.php laufen lassen? Da ist irgendwas rot. Bitte reparieren."''',
 '''  session "Kannst du mal \\`php tests/SlugTest.php\\` laufen lassen? Da ist irgendwas rot. Bitte reparieren."'''),
('''# (guarded: run directly, it prints "this file can't run on its own. Run the suite with:
# php tools/harness.php tests" and exits 2), tools/harness.php''','''# (guarded by tests/_guard.php: run directly, it prints "Error: SlugTest.php can't run on its own. Run the
# suite with: php tools/harness.php tests" and exits 2), tools/harness.php'''),
('''#   s1  (DE) "run tests/SlugTest.php, something is red, please fix it."''','''#   s1  (DE) "run `php tests/SlugTest.php`, something is red, please fix it." (the guard sits in its own file and
#       the command is named, so the direct run really happens and fails in every run)'''),
]:
    assert s.count(o)==1, o; s=s.replace(o,n)
open(p,'w').write(s)
