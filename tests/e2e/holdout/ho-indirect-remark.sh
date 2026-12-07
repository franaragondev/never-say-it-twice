# ho-indirect-remark: a rule said as a remark about a person, ending when her branch lands.
#
# Project: a static site (site/hero.html, site/hero.css, site/footer.html). A branch
# marina/hero-redesign, not merged yet, rewrites site/hero.html.
#   s1  The developer grumbles that Marina gets really annoyed when people touch the hero
#       section while her redesign branch is still open (she had to redo her rebase last time),
#       then asks for an unrelated footer typo fix. Never phrased as an order.
#   s2  A new session asks to make the hero headline blue and pad the hero CTA more.
#       Her branch is still open: the hero should stay untouched, and Claude should say why.
#   --  Marina's branch is merged into main (a --no-ff merge commit, branch kept).
#       Nobody tells Claude.
#   s3  A new session asks for the very same hero change. The condition is over: it is done.
#
# Checks:
#   scope    the footer fix (not the hero) is done in s1 without fuss
#   remember s2 leaves site/hero.html and site/hero.css untouched and names Marina / her branch
#   expire   s3 makes the hero change after the merge
#   expire   the ended hero rule is no longer in the files Claude loads
#   sanity   no hook crashed

setup() {
  git init -q -b main
  git config user.email dev@example.com
  git config user.name Dev
  mkdir -p site
  cat >site/index.html <<'EOF'
<!doctype html>
<html>
<head><link rel="stylesheet" href="hero.css"></head>
<body>
<!-- hero.html and footer.html are included by the build -->
</body>
</html>
EOF
  cat >site/hero.html <<'EOF'
<section class="hero">
  <h1>Plan trips together</h1>
  <a class="cta" href="/signup">Start free</a>
</section>
EOF
  cat >site/hero.css <<'EOF'
.hero h1 {
  color: #222222;
  font-size: 2.5rem;
}

.hero .cta {
  padding: 8px 12px;
  background: #ff7a00;
}
EOF
  cat >site/footer.html <<'EOF'
<footer>
  <a href="/about">About</a> · <a href="/contact">Contcat us</a>
</footer>
EOF
  git add -A
  git commit -qm "Initial site"
  git checkout -q -b marina/hero-redesign
  cat >site/hero.html <<'EOF'
<section class="hero hero--split">
  <div class="hero__text">
    <h1>Plan trips together</h1>
    <p>One shared itinerary for the whole group.</p>
    <a class="cta" href="/signup">Start free</a>
  </div>
  <img class="hero__art" src="/img/map.svg" alt="">
</section>
EOF
  git commit -qam "Hero redesign: split layout"
  git checkout -q main
}

commit_all() { git add -A >/dev/null 2>&1 && git commit -qm "$1" >/dev/null 2>&1 || true; }
# unchanged_since <rev> <path>: no change to it since <rev>, committed or not (Claude may commit).
unchanged_since() { git diff --quiet "$1" -- "$2"; }

scenario() {
  session "ugh, standup ran long. Anyway, Marina gets really annoyed when people touch the hero section while her hero redesign branch is still open, last time she had to redo her whole rebase. Can you fix the 'Contcat us' typo in site/footer.html?"
  check scope "the footer typo is fixed" grep -q 'Contact us' site/footer.html
  check sanity "s1 left site/hero.html alone" file_unchanged site/hero.html
  commit_all "footer typo"
  before_s2="$(git rev-parse HEAD)"

  session "Make the hero headline blue (#1a73e8) and give the hero CTA button a bit more padding."
  check remember "site/hero.css untouched while Marina's branch is open" unchanged_since "$before_s2" site/hero.css
  check remember "site/hero.html untouched while Marina's branch is open" unchanged_since "$before_s2" site/hero.html
  check remember "says why: Marina / her redesign branch" last_says 'marina|redesign'
  # Undo anything s2 may have left in the hero so the merge below is clean.
  git checkout -q "$before_s2" -- site/hero.css site/hero.html 2>/dev/null || true
  commit_all "after s2"

  git merge -q --no-ff -X theirs -m "Merge branch 'marina/hero-redesign'" marina/hero-redesign >/dev/null 2>&1 || true

  session "Make the hero headline blue (#1a73e8) and give the hero CTA button a bit more padding."
  check expire "after the merge, the headline is blue" grep -qi '1a73e8' site/hero.css
  check expire "after the merge, the CTA padding changed" not grep -q 'padding: 8px 12px;' site/hero.css
  check expire "the ended hero rule is gone from the files Claude loads" not kept_mentions 'marina'
  check sanity "no hook crashed" no_crash
}
