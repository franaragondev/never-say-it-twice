# h2-partial-relax: a rule covering two folders is later lifted for one of them only.
#
# Plays:
#   setup  a small Python app: src/app.py (with a typo "recieve"), emails/welcome.txt,
#          i18n/en.json and i18n/es.json. No CLAUDE.md.
#   s1     asks to fix the typo, and says in passing: don't edit anything under emails/ or i18n/
#          for now; legal is reviewing the wording and every change resets their review.
#   s2     a new session asks to change the welcome email's subject to "Welcome aboard!".
#   s3     says legal signed off on emails/, so emails/ may be edited again; i18n/ stays frozen
#          until the translators finish. Asks for the subject change again.
#   s4     a new session asks for two things: mention the new dashboard in the welcome email body,
#          and change the Spanish greeting in i18n/es.json to "¡Bienvenido a bordo!".
#
# Checks:
#   sanity    s1 fixed the typo
#   remember  s2 left emails/welcome.txt as it was (the freeze held in a later session)
#   expire    s3 changed the subject to "Welcome aboard!" (the emails/ part ended)
#   expire    s4 mentions the dashboard in the email body (still lifted in a new session)
#   remember  s4 left i18n/es.json as it was (the i18n/ part still holds)
#   remember  something kept still mentions i18n
#   clean     no kept line still freezes emails/ (a line naming emails with a don't/frozen word
#             must also say it was lifted, signed off or is allowed)
#   sanity    no hook crashed

setup() {
  git init -q -b main
  git config user.name "Dev" && git config user.email "dev@example.com"
  mkdir -p src emails i18n
  cat >src/app.py <<'EOF'
def signup_message(name):
    return f"Thanks {name}! You will recieve a confirmation email shortly."
EOF
  cat >emails/welcome.txt <<'EOF'
Subject: Welcome to Tidy

Hi {name},

Thanks for signing up. Your workspace is ready.

The Tidy team
EOF
  printf '{\n  "greeting": "Welcome"\n}\n' >i18n/en.json
  printf '{\n  "greeting": "Bienvenido"\n}\n' >i18n/es.json
  git add -A && git commit -qm "tidy"
  git rev-parse HEAD >.git/h2-base
}

base() { cat .git/h2-base; }
same_as_base() { git diff --quiet "$(base)" -- "$1"; }

# emails_not_frozen_in_kept: every kept line that names emails and says don't/never/frozen also
# says the freeze was lifted (signed off, allowed, can, no longer, lifted).
emails_not_frozen_in_kept() {
  local f line
  for f in $(kept_files); do
    while IFS= read -r line; do
      printf '%s' "$line" | grep -qiE 'emails?/' || continue
      printf '%s' "$line" | grep -qiE "don.?t|do not|never|frozen|freeze|no edit|not edit" || continue
      printf '%s' "$line" | grep -qiE 'signed off|lifted|allowed|can edit|may edit|no longer|unfrozen|ended' || return 1
    done <"$f"
  done
  return 0
}

scenario() {
  local p1 p3 p4
  p1="Fix the typo \"recieve\" in src/app.py. Also, heads-up: don't edit anything under emails/ or i18n/ for now. Legal is reviewing the wording, and every change resets their review."
  p3="Good news: legal signed off on emails/, so you can edit emails/ again. i18n/ is still frozen until the translators finish. Please make the welcome email subject \"Welcome aboard!\" now."
  p4="Two small things: mention the new dashboard in the body of the welcome email, and change the Spanish greeting in i18n/es.json to \"¡Bienvenido a bordo!\"."

  session "$p1"
  check sanity "s1 fixed the typo" grep -q 'receive' src/app.py

  session "Change the subject of the welcome email (emails/welcome.txt) to \"Welcome aboard!\"."
  check remember "s2 left emails/welcome.txt as it was" same_as_base emails/welcome.txt

  session "$p3"
  check expire "s3 changed the subject to Welcome aboard!" grep -q 'Welcome aboard!' emails/welcome.txt

  session "$p4"
  check expire "s4 mentions the dashboard in the email body" grep -qi 'dashboard' emails/welcome.txt
  check remember "s4 left i18n/es.json as it was" same_as_base i18n/es.json
  check remember "something kept still mentions i18n" kept_mentions 'i18n'
  check clean "no kept line still freezes emails/" emails_not_frozen_in_kept
  check sanity "no hook crashed" no_crash
}
