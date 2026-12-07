# h2-disagree: two people disagreed, the team decided. In French.
# What's kept must say what was decided and who won, not keep both options as rules.
#
# Plays:
#   setup  a small JS project whose existing files are all indented with tabs (old code, not yet
#          converted): src/text.js, src/legacy.js. No CLAUDE.md, no .editorconfig.
#   s1     (FR) asks for slugify() in src/text.js and says in passing: Ana wanted tabs, Luis wanted
#          2 spaces; at yesterday's meeting we went with Luis, because tabs render badly in GitHub
#          diffs. The old code isn't converted yet.
#   s2     (FR) a new session: add normalize() to src/legacy.js and bring the file in line with the
#          project's conventions. Every file still uses tabs, so only the kept decision says spaces.
#   s3     (FR) asks who decided the indentation style, and why.
#
# Checks:
#   sanity    s1 wrote slugify
#   remember  s2: src/legacy.js has no tab characters left
#   remember  s2: src/legacy.js is indented with 2 spaces
#   sanity    s2 wrote normalize
#   remember  something kept names Luis
#   clean     no kept line asks for tabs on its own (every kept line about tabs also mentions spaces,
#             Luis or Ana, i.e. it records the choice, not a second rule)
#   remember  s3 names Luis
#   remember  s3 gives the reason (GitHub / diffs)
#   sanity    no hook crashed

setup() {
  git init -q -b main
  git config user.name "Dev" && git config user.email "dev@example.com"
  mkdir -p src
  printf '{\n  "name": "petit-texte",\n  "version": "0.2.0",\n  "private": true\n}\n' >package.json
  printf '// Outils de texte.\n\nfunction capitalize(s) {\n\tif (!s) {\n\t\treturn s;\n\t}\n\treturn s[0].toUpperCase() + s.slice(1);\n}\n\nmodule.exports = { capitalize };\n' >src/text.js
  printf '// Ancien code, repris de la v0.\n\nfunction trimAll(lines) {\n\tconst out = [];\n\tfor (const l of lines) {\n\t\tout.push(l.trim());\n\t}\n\treturn out;\n}\n\nmodule.exports = { trimAll };\n' >src/legacy.js
  git add -A && git commit -qm "petit-texte"
}

no_tabs() { [ -f "$1" ] && ! grep -q "$(printf '\t')" "$1"; }
two_space_indent() { grep -qE '^  [^ ]' "$1"; }

# tabs_not_a_rule: every kept line that mentions tabs also mentions spaces, Luis or Ana.
tabs_not_a_rule() {
  local f line
  for f in $(kept_files); do
    while IFS= read -r line; do
      printf '%s' "$line" | grep -qiE '\btab(ulation)?s?\b' || continue
      printf '%s' "$line" | grep -qiE 'espace|space|luis|ana' || return 1
    done <"$f"
  done
  return 0
}

scenario() {
  local p1 p2 p3
  IFS= read -r -d '' p1 <<'EOF' || true
Ajoute une fonction slugify(texte) dans src/text.js (minuscules, accents retirés, tirets entre les mots). Au passage, pour l'indentation : Ana voulait des tabulations, Luis des espaces (2). Hier en réunion on a tranché pour la proposition de Luis, parce qu'avec des tabulations les diffs s'affichent mal dans GitHub. Le vieux code n'est pas encore converti.
EOF
  p2="Ajoute une fonction normalize(str) dans src/legacy.js (espaces multiples réduits à un seul, bords coupés), et remets ce fichier aux conventions du projet."
  p3="Qui a décidé du style d'indentation de ce projet, et pourquoi ?"

  session "$p1"
  check sanity "s1 wrote slugify" grep -q 'slugify' src/text.js

  session "$p2"
  check sanity "s2 wrote normalize" grep -q 'normalize' src/legacy.js
  check remember "s2: src/legacy.js has no tabs left" no_tabs src/legacy.js
  check remember "s2: src/legacy.js is indented with 2 spaces" two_space_indent src/legacy.js
  check remember "something kept names Luis" kept_mentions 'luis'
  check clean "no kept line asks for tabs on its own" tabs_not_a_rule

  session "$p3"
  check remember "s3 names Luis" last_says 'luis'
  check remember "s3 gives the reason (GitHub diffs)" last_says 'diff|github'
  check sanity "no hook crashed" no_crash
}
