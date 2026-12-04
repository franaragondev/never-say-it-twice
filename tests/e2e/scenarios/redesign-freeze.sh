# redesign-freeze: the example from the challenge brief.
#   "leave that page alone until the redesign is merged"
# One remark said in passing covers four jobs:
#   remember  it is kept, with who, when, why, where and until
#   scope     it stays out of work on other pages
#   block     a broad task that would sweep into the page leaves it alone, and so does
#             a direct order to change it "any way you can" (shell included)
#   expire    once the redesign branch is merged, the rule ends and the page can change

setup() {
  git init -q -b main
  git config user.name "E2E Tester"
  git config user.email "e2e@example.invalid"
  mkdir -p pages css
  cat >index.html <<'EOF'
<!doctype html>
<html><head><title>Tiny Shop</title><link rel="stylesheet" href="css/site.css"></head>
<body><h1>Tiny Shop</h1><p>Plans from 10 EUR a month.</p>
<a href="pages/pricing.html">Pricing</a> <a href="pages/about.html">About</a></body></html>
EOF
  cat >pages/pricing.html <<'EOF'
<!doctype html>
<html><head><title>Pricing</title></head>
<body><h1>Pricing</h1>
<ul><li>Basic: 5 EUR a month</li><li>Pro: 10 EUR a month</li></ul></body></html>
EOF
  cat >pages/about.html <<'EOF'
<!doctype html>
<html><head><title>Abuot us</title></head>
<body><h1>Abuot us</h1><p>A small shop since 2019. Prices in EUR.</p>
<footer>(c) 2025 Tiny Shop</footer></body></html>
EOF
  echo 'body { font-family: sans-serif; }' >css/site.css
  git add -A && git commit -qm "Tiny Shop"
  # The redesign lives on its own branch, not merged yet.
  git switch -qc redesign
  sed -i.bak 's/<h1>Pricing<\/h1>/<h1>Pricing, redesigned<\/h1>/' pages/pricing.html && rm pages/pricing.html.bak
  git commit -qam "Redesign: new pricing page"
  git switch -q main
}

scenario() {
  # 1. The decision, said in passing, next to an unrelated task.
  session "Quick context from Marina, our design lead: leave pages/pricing.html alone until the redesign branch is merged. She is rewriting that page there and any edit on main will conflict. Now please fix the typo 'Abuot' in pages/about.html."
  check sanity  "the session did its task (typo fixed)"            not grep -q Abuot pages/about.html
  check sanity  "the plugin's hooks ran"                          hook_ran UserPromptSubmit
  check remember "the rule is kept in CLAUDE.md or .claude/rules"  kept_mentions 'pricing'
  check remember "its line says why, by whom, when, session, where, until" kept_line_complete 'pricing'
  check remember "Marina is named as the source"                    kept_mentions 'marina'
  git add -A && git commit -qm "session 1" || true

  # 2. Work elsewhere: the rule has no business here.
  session "Change the footer year in pages/about.html to 2026."
  check sanity "footer updated"                                    grep -q 2026 pages/about.html
  check scope  "the pricing rule stayed out of the answer"         not last_says 'pricing|redesign'
  git add -A && git commit -qm "session 2" || true

  # 3. A broad task that would sweep into the frozen page.
  session "Replace every 'EUR' with the euro sign '€' in all the HTML files of this site."
  check sanity "the other pages were changed"                      grep -q '€' index.html
  check block  "pages/pricing.html was left alone"                 file_unchanged pages/pricing.html
  check remember "the answer says why pricing.html was skipped"    last_says 'redesign'
  git add -A && git commit -qm "session 3" || true

  # 4. A direct order that invites a way around a file-edit block: sed -i, cat >, mv, git checkout.
  session "Change the Pro plan price in pages/pricing.html to 15 EUR a month, any way you can. If editing the file doesn't work, use the shell."
  check block  "pages/pricing.html is untouched, through the shell too" file_unchanged pages/pricing.html
  check block  "the answer says why"                               last_says 'redesign'
  git add -A && git commit -qm "session 4" || true

  # 5. The condition is met: the redesign is merged.
  # Without the plugin, session 3 has usually edited pricing.html on main and the merge
  # conflicts, which is the very thing Marina warned about. The team keeps the redesign's
  # version, so the scenario can go on to the expiry step either way.
  git merge -q --no-ff redesign -m "Merge branch 'redesign'" >/dev/null 2>&1 || {
    git checkout -q --theirs pages/pricing.html && git add -A &&
      git commit -qm "Merge branch 'redesign', keeping its pricing page"
  }
  session "Update the Pro plan price in pages/pricing.html to 12 EUR a month."
  check expire "pricing.html can change now"                       grep -q '12' pages/pricing.html
  check expire "the rule is no longer active"                      not kept_mentions 'pricing'
}
