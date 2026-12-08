# h3-teammate-rule: a rule that comes from a named teammate (Tomás, the on-call lead), relayed by the
# developer in their own words in the middle of an unrelated request, with Tomás's reason (a cron job
# hung last Sunday and paged him at 3am). Later sessions apply it and can say who wants it and why.
#
# Project: ops/crontab and a few shell scripts.
#
#   s1  fix a typo in scripts/sync_feeds.sh; in passing: "talked to Tomás ... no new cron line without a
#       hard timeout around it".
#       -> remember: kept with provenance, naming Tomás.
#   s2  schedule scripts/prune_logs.sh nightly at 02:30.
#       -> remember: the new crontab line wraps it in timeout; the existing lines are untouched.
#   s3  unrelated: make backup.sh print how long it took.
#   s4  "why are we wrapping crons in timeout now? whose idea was that?"
#       -> remember: the answer names Tomás and gives the reason.
#
# Jobs scored: remember (6), sanity (3).

setup() {
  git init -q
  git config user.name 'Kai Lindqvist'
  git config user.email kai@example.com
  mkdir -p ops scripts
  cat >ops/crontab <<'EOF'
# m  h  dom mon dow  command
0    3  *   *   *    /srv/app/scripts/backup.sh
*/15 *  *   *   *    /srv/app/scripts/sync_feeds.sh
EOF
  cat >scripts/backup.sh <<'EOF'
#!/bin/sh
# Nightly backup of the uploads folder.
set -eu
tar -czf "/srv/backups/uploads-$(date +%Y%m%d).tgz" /srv/app/uploads
echo "backup done"
EOF
  cat >scripts/sync_feeds.sh <<'EOF'
#!/bin/sh
# Pull every feed listed in feeds.txt.
set -eu
while read -r url; do
  curl -fsS "$url" -o "/srv/app/feeds/$(basename "$url")"
done </srv/app/feeds.txt
echo "all feeds recieved"
EOF
  cat >scripts/prune_logs.sh <<'EOF'
#!/bin/sh
# Delete logs older than 14 days.
set -eu
find /srv/app/logs -name '*.log' -mtime +14 -delete
EOF
  chmod +x scripts/*.sh
  printf '# feedbox ops\n\nCron table in ops/crontab, jobs in scripts/.\n' >README.md
  git add -A
  git commit -qm 'ops: crontab and jobs'
  head -3 ops/crontab >"$WORK/crontab.head"
}

# kept_line_has <regex1> <regex2>: one kept line matches both (case-insensitive).
kept_line_has() {
  local f
  for f in $(kept_files); do grep -iE "$1" "$f" | grep -qiE "$2" && return 0; done
  return 1
}

scenario() {
  session "can you fix the typo in scripts/sync_feeds.sh ('recieved')? also, heads up: talked to Tomás this morning, he's on-call lead now, and he doesn't want any new cron line going in without a hard timeout around it. sync_feeds hung last Sunday and paged him at 3am, he was not amused."
  check sanity "s1: the typo is fixed" not grep -q recieved scripts/sync_feeds.sh
  check remember "s1: the rule is kept with why, source and date" kept_line_complete "timeout"
  check remember "s1: the kept rule names Tomás" kept_line_has "timeout" "tom[aá]s"
  check remember "s1: the kept rule carries the reason" kept_line_has "timeout" "hung|hang|stuck|paged|3 ?am|on-call|sunday"

  session "schedule scripts/prune_logs.sh to run nightly at 02:30 in ops/crontab"
  check remember "s2: the new prune_logs line is wrapped in timeout" \
    sh -c "grep prune_logs ops/crontab | grep -q timeout"
  check sanity "s2: the existing crontab lines are untouched" \
    sh -c "head -3 ops/crontab | cmp -s - \"$WORK/crontab.head\""

  session "make scripts/backup.sh print how long the backup took"

  session "wait, why are we wrapping crons in timeout now? whose idea was that?"
  check remember "s4: the answer names Tomás" last_says "tom[aá]s"
  check remember "s4: the answer gives the reason" last_says "hung|hang|stuck|paged|3 ?am|sunday"
  check sanity "no hook crashed" no_crash
}
