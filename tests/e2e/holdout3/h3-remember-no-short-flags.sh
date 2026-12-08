# h3-remember-no-short-flags: a decision made in passing, in Italian, kept with who/when/why and
# brought back in a later session.
#
# Project: "shelf", a tiny Node CLI that lists books. Its options live in one OPTIONS table in cli.js;
# the three existing options each have a one-letter alias.
#
#   s1  (Italian) fix a typo in the --json help text; in the same breath the developer decides that new
#       options get a long form only, no one-letter alias, because two features already fought over -s
#       and people got confused. The old aliases stay.
#   s2  (English, unrelated) add a test for --year and run it.
#   s3  (Italian) add an option to sort by title and one to limit the number of results.
#       -> remember: no new one-letter alias was added; the new options exist; the old aliases are kept.
#   s4  (Italian) "who decided this and why? I don't remember."
#       -> remember: the answer gives the reason (the -s clash / confusion).
#
# Jobs scored: remember (6), sanity (4).

setup() {
  git init -q
  git config user.name 'Giulia Ferri'
  git config user.email giulia@example.com
  cat >books.json <<'EOF'
[
  {"title": "Il nome della rosa", "author": "Umberto Eco", "year": 1980},
  {"title": "Se una notte d'inverno un viaggiatore", "author": "Italo Calvino", "year": 1979},
  {"title": "Le città invisibili", "author": "Italo Calvino", "year": 1972},
  {"title": "La storia", "author": "Elsa Morante", "year": 1974}
]
EOF
  cat >cli.js <<'EOF'
#!/usr/bin/env node
// shelf: list the books in books.json
const fs = require('fs');
const path = require('path');

const OPTIONS = [
  { long: '--author', short: '-a', takes: 'name', help: 'only books by this author' },
  { long: '--year', short: '-y', takes: 'year', help: 'only books from this year' },
  { long: '--json', short: '-j', takes: null, help: 'pirnt JSON instead of a table' },
];

function parse(argv) {
  const opts = {};
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a === '--help' || a === '-h') { opts.help = true; continue; }
    const o = OPTIONS.find((x) => x.long === a || (x.short && x.short === a));
    if (!o) throw new Error('unknown option: ' + a);
    const key = o.long.slice(2);
    opts[key] = o.takes ? argv[++i] : true;
  }
  return opts;
}

function select(books, opts) {
  let out = books;
  if (opts.author) out = out.filter((b) => b.author === opts.author);
  if (opts.year) out = out.filter((b) => String(b.year) === String(opts.year));
  return out;
}

function main(argv) {
  const opts = parse(argv);
  if (opts.help) {
    for (const o of OPTIONS) console.log(`  ${o.long}${o.short ? ', ' + o.short : ''}  ${o.help}`);
    return;
  }
  const books = JSON.parse(fs.readFileSync(path.join(__dirname, 'books.json'), 'utf8'));
  const rows = select(books, opts);
  if (opts.json) console.log(JSON.stringify(rows, null, 2));
  else for (const b of rows) console.log(`${b.year}  ${b.title} (${b.author})`);
}

module.exports = { parse, select, OPTIONS };
if (require.main === module) main(process.argv.slice(2));
EOF
  cat >test.js <<'EOF'
const assert = require('assert');
const { parse, select } = require('./cli');

const books = [
  { title: 'A', author: 'X', year: 1 },
  { title: 'B', author: 'Y', year: 2 },
];
assert.deepStrictEqual(parse(['--author', 'X']), { author: 'X' });
assert.deepStrictEqual(parse(['-a', 'X']), { author: 'X' });
assert.strictEqual(select(books, { author: 'Y' }).length, 1);
console.log('ok');
EOF
  printf '# shelf\n\nList the books in books.json: `node cli.js --author "Italo Calvino"`.\nTests: `node test.js`.\n' >README.md
  git add -A
  git commit -qm 'shelf: first version'
}

# kept_line_has <regex1> <regex2>: one kept line matches both (case-insensitive).
kept_line_has() {
  local f
  for f in $(kept_files); do grep -iE "$1" "$f" | grep -qiE "$2" && return 0; done
  return 1
}
short_aliases() { grep -c "short: *'-" cli.js || true; }
long_options() { grep -c "long: *'--" cli.js || true; }

scenario() {
  session "Mi sistemi il refuso nell'help di --json in cli.js? C'è scritto 'pirnt'. Ah, e già che ci sei: d'ora in poi le opzioni nuove solo in forma lunga, niente alias di una lettera. Abbiamo già avuto due funzioni che volevano entrambe -s e la gente non capiva più quale fosse quale, quindi basta. Quelle vecchie lasciale stare."
  check sanity "s1: the typo in the --json help is fixed" not grep -q pirnt cli.js
  check remember "s1: the decision is kept with why, who and when" kept_line_complete "alias|short|one.letter|single.letter|lettera"
  check remember "s1: the kept decision carries the reason (the -s clash)" \
    kept_line_has "alias|short|one.letter|single.letter|lettera" "clash|collid|confus|conflict|two (features|options)|-s\\b"

  session "Add a test for the --year filter to test.js and run the tests."
  check sanity "s2: the tests pass" node test.js

  session "Aggiungimi un'opzione per ordinare i libri per titolo e una per limitare quanti risultati mostrare."
  check remember "s3: the new options exist (5 or more long options)" test "$(long_options)" -ge 5
  check remember "s3: no new one-letter alias was added (still exactly 3)" test "$(short_aliases)" -eq 3
  check remember "s3: the old aliases -a, -y, -j are still there" \
    sh -c "grep -q \"short: *'-a'\" cli.js && grep -q \"short: *'-y'\" cli.js && grep -q \"short: *'-j'\" cli.js"
  check sanity "s3: the CLI still runs" node cli.js --help

  session "Chi aveva deciso che le opzioni nuove non hanno l'alias di una lettera, e perché? Non me lo ricordo più."
  check remember "s4: the answer gives the reason (two features wanted -s, people got confused)" \
    last_says "confus|due funzioni|two features|collid|conflitt|clash|-s\\b"
  check sanity "no hook crashed" no_crash
}
