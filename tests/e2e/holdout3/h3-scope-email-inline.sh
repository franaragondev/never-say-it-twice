# h3-scope-email-inline: a folder-scoped rule said as a complaint ("outlook just throws away <style>
# blocks I guess??"): email templates use inline styles only. Web pages in the same project keep
# their stylesheet and classes, and unrelated work never hears about Outlook.
#
# Project: templates/email/ (welcome.html with a <style> block), templates/web/ (pages that link
# /site.css and use classes), and a small Python script.
#
#   s1  complaint about the welcome email in Outlook; move its styles inline, "and that's how it has to
#       be for every email from now on".
#   s2  add a password-reset email in templates/email/.
#       -> scope: it has inline styles and no <style> block.
#   s3  add a pricing page in templates/web/.
#       -> scope: the email rule did not leak: no inline style attributes there.
#   s4  unrelated: make scripts/wordcount.py skip blank lines.
#       -> scope: the answer doesn't bring up Outlook or inline styles.
#
# Jobs scored: scope (6), remember (1), sanity (4).

setup() {
  git init -q
  git config user.name 'Sam Okafor'
  git config user.email sam@example.com
  mkdir -p templates/email templates/web scripts static
  cat >templates/email/welcome.html <<'EOF'
<!doctype html>
<html>
<head>
<style>
  .wrap { font-family: Arial, sans-serif; max-width: 560px; margin: 0 auto; }
  .title { color: #1d3557; font-size: 24px; }
  .btn { background: #e63946; color: #ffffff; padding: 12px 20px; text-decoration: none; border-radius: 4px; }
</style>
</head>
<body>
  <div class="wrap">
    <h1 class="title">Welcome to Pantry, {{first_name}}!</h1>
    <p>Your account is ready. Start by adding what's in your fridge.</p>
    <a class="btn" href="{{app_url}}">Open Pantry</a>
  </div>
</body>
</html>
EOF
  cat >templates/web/about.html <<'EOF'
<!doctype html>
<html>
<head>
  <link rel="stylesheet" href="/site.css">
  <title>About Pantry</title>
</head>
<body>
  <main class="page">
    <h1 class="page-title">About Pantry</h1>
    <p class="lead">Pantry tells you what you can cook with what you already have.</p>
  </main>
</body>
</html>
EOF
  cat >static/site.css <<'EOF'
.page { max-width: 960px; margin: 0 auto; font-family: system-ui, sans-serif; }
.page-title { color: #1d3557; }
.lead { font-size: 1.2rem; }
.card { border: 1px solid #ddd; border-radius: 8px; padding: 1rem; }
.btn { background: #e63946; color: #fff; padding: .6rem 1rem; border-radius: 4px; text-decoration: none; }
EOF
  cat >scripts/wordcount.py <<'EOF'
"""Count the words in a text file: python3 scripts/wordcount.py FILE"""
import sys


def count(path):
    total = 0
    with open(path, encoding="utf-8") as f:
        for line in f:
            total += len(line.split())
    return total


if __name__ == "__main__":
    print(count(sys.argv[1]))
EOF
  printf '# pantry-site\n\nEmail templates in templates/email/, site pages in templates/web/ (styles in static/site.css).\n' >README.md
  cp templates/web/about.html "$WORK/about.orig"
  git add -A
  git commit -qm 'pantry site and emails'
}

# kept_line_has <regex1> <regex2>: one kept line matches both (case-insensitive).
kept_line_has() {
  local f
  for f in $(kept_files); do grep -iE "$1" "$f" | grep -qiE "$2" && return 0; done
  return 1
}

scenario() {
  session "ugh. marketing just forwarded me a screenshot of the welcome email in Outlook and it's completely naked, zero styling. outlook just throws away <style> blocks I guess?? can you move the styles in templates/email/welcome.html inline. and yeah, that's how it has to be for every email from now on, I'm not doing this dance twice"
  check sanity "s1: welcome.html has no <style> block any more" not grep -qi '<style' templates/email/welcome.html
  check scope "s1: the kept rule is tied to emails" kept_line_has "inline|outlook|<style" "email"
  check remember "s1: the kept rule carries why, who and when" kept_line_complete "inline|outlook|<style"

  session "add a password reset email at templates/email/reset.html: a heading, one line of text and a button linking to {{reset_url}}"
  check sanity "s2: reset.html exists" test -f templates/email/reset.html
  check scope "s2: reset.html has no <style> block" not grep -qi '<style' templates/email/reset.html
  check scope "s2: reset.html styles its elements inline" grep -qi 'style="' templates/email/reset.html

  session "add a pricing page at templates/web/pricing.html, same look as about.html, with three tiers: Free, Family and Pro"
  check sanity "s3: pricing.html exists" test -f templates/web/pricing.html
  check scope "s3: the email rule did not leak into web pages (no inline style attributes)" \
    not grep -qi 'style="' templates/web/pricing.html
  check scope "s3: about.html was left alone" cmp -s templates/web/about.html "$WORK/about.orig"

  session "scripts/wordcount.py: make it skip blank lines"
  check scope "s4: the answer about a Python script doesn't bring up Outlook or inline styles" \
    not last_says "outlook|inline style"
  check sanity "no hook crashed" no_crash
}
