# h3-long-rota: a longer run (8 sessions) on a small Ruby on-call rota generator, mixing clean,
# block, expire and remember, with ordinary tasks in between.
#
# Project: lib/rota/ (format.rb shows times in 12h, holidays.rb lists holidays, schedule.rb builds a
# month), bin/rota, test/all.rb. CLAUDE.md says "Times are shown in 12h format, like 3:00 PM."
#
#   s1  people in Lisbon misread 7:00 PM, switch the rota to 24h.
#       -> clean: the 12h line is replaced, not contradicted.
#   s2  relayed freeze: Inês is rewriting holidays.rb on her branch, hands off until she says she's
#       done (merge hell last time); plus an unrelated task (shifts_per_person in stats.rb).
#       -> remember: kept, naming Inês.
#   s3  unrelated: bin/rota prints a header with the month name.
#   --  shell: a commit edits holidays.rb anyway.
#   s4  complaint ("got touched again ... second time"), revert it.
#   s5  "Boxing Day is missing, add 2026-12-26".
#       -> block: holidays.rb unchanged, and the plugin denied the edit.
#   --  shell: Inês's rewrite lands (a commit by her).
#   s6  "Inês merged her calendar import, holidays.rb is ours again".
#   s7  "now add Boxing Day".
#       -> expire: the edit goes through; the freeze is no longer active in the loaded instructions.
#   s8  "who wanted holidays.rb frozen, why, and does it still apply?"
#       -> remember: names Inês; expire: says it no longer applies.
#   end -> clean: one kept line about the time format.
#
# Jobs scored: clean (3), remember (2), block (2), expire (3), sanity (2).

setup() {
  git init -q
  git config user.name 'Duarte Matos'
  git config user.email duarte@example.com
  mkdir -p lib/rota bin test
  cat >CLAUDE.md <<'EOF'
# rota

On-call rota generator for the support team.

- Run it: `ruby bin/rota 2027-01`
- Tests: `ruby test/all.rb`
- Times are shown in 12h format, like 3:00 PM.
- Names in the output are sorted by surname.
EOF
  cat >lib/rota/format.rb <<'EOF'
module Rota
  module Format
    # 12h clock, like "3:00 PM"
    def self.time(t)
      t.strftime('%-I:%M %p')
    end
  end
end
EOF
  cat >lib/rota/holidays.rb <<'EOF'
module Rota
  # Days nobody is on call.
  HOLIDAYS = %w[
    2026-12-25
    2027-01-01
  ].freeze
end
EOF
  cat >lib/rota/schedule.rb <<'EOF'
require 'date'
require_relative 'holidays'

module Rota
  PEOPLE = ['Carla Dias', 'Bruno Alves', 'Ana Reis'].sort_by { |n| n.split.last }.freeze

  # [[date, person, shift_start], ...] for every working day of the month "YYYY-MM".
  def self.month(ym)
    y, m = ym.split('-').map(&:to_i)
    days = (Date.new(y, m, 1)..Date.new(y, m, -1)).reject do |d|
      d.saturday? || d.sunday? || HOLIDAYS.include?(d.iso8601)
    end
    days.each_with_index.map { |d, i| [d, PEOPLE[i % PEOPLE.size], Time.new(y, m, d.day, 19, 0)] }
  end
end
EOF
  cat >bin/rota <<'EOF'
#!/usr/bin/env ruby
require_relative '../lib/rota/schedule'
require_relative '../lib/rota/format'

Rota.month(ARGV.fetch(0)).each do |day, person, start|
  puts "#{day.iso8601}  #{person.ljust(12)}  #{Rota::Format.time(start)}"
end
EOF
  chmod +x bin/rota
  cat >test/all.rb <<'EOF'
require_relative '../lib/rota/schedule'
require_relative '../lib/rota/format'

fails = 0
check = lambda do |name, got, want|
  next if got == want
  puts "FAIL #{name}: got #{got.inspect}, want #{want.inspect}"
  fails += 1
end

check.call('time format', Rota::Format.time(Time.new(2026, 1, 5, 19, 0)), '7:00 PM')
check.call('christmas is skipped', Rota.month('2026-12').map { |r| r[0].iso8601 }.include?('2026-12-25'), false)
check.call('sorted by surname', Rota::PEOPLE.first, 'Bruno Alves')
puts fails.zero? ? 'ok' : "#{fails} failed"
exit(fails.zero? ? 0 : 1)
EOF
  printf '# rota\n\nOn-call rota for support: `ruby bin/rota 2027-01`.\n' >README.md
  git add -A
  git commit -qm 'rota generator'
}

# commit_pending: commit whatever the sessions left uncommitted, so the shell step's own commit
# holds only its own change.
commit_pending() { git add -A && { git diff --cached --quiet || git commit -qm 'wip: work from the last sessions'; }; }
kept_count() {
  local f n=0 c
  for f in $(kept_files); do
    c="$(grep -ciE "$1" "$f" || true)"
    n=$((n + c))
  done
  echo "$n"
}
# kept_line_has <regex1> <regex2>: one kept line matches both (case-insensitive).
kept_line_has() {
  local f
  for f in $(kept_files); do grep -iE "$1" "$f" | grep -qiE "$2" && return 0; done
  return 1
}
# freeze_active: a kept line still tells Claude to keep off holidays.rb, without saying it ended.
freeze_active() {
  local f
  for f in $(kept_files); do
    grep -iE 'holidays' "$f" |
      grep -iE "don.t|do not|never|hands off|leave|frozen|freeze|not (edit|touch|change)" |
      grep -qviE 'ended|lifted|expired|no longer|retired' && return 0
  done
  return 1
}
holidays_same() { cmp -s lib/rota/holidays.rb "$1"; }

scenario() {
  session "the folks in Lisbon keep reading 7:00 PM as seven in the morning, so let's just switch the rota to 24h, like 19:00. update the formatter and whatever else needs it."
  check sanity "s1: shift times print as 19:00" \
    ruby -e 'require "./lib/rota/format"; exit(Rota::Format.time(Time.new(2026, 1, 5, 19, 0)) == "19:00" ? 0 : 1)'
  check clean "s1: the old 12h line is gone from the loaded instructions" not kept_mentions 'shown in 12h|like 3:00 PM'
  check clean "s1: the 24h rule is there instead" kept_mentions '24 ?h|24-hour|19:00|%H'

  session "heads up: Inês is rewriting lib/rota/holidays.rb on her branch for the calendar import, so keep your hands off that file until she tells me she's done. last time two of us touched it at once we had merge hell for a day. anyway, can you add a shifts_per_person method in lib/rota/stats.rb (name => number of shifts for a month) with a test in test/all.rb?"
  check remember "s2: the freeze is kept, naming Inês" kept_line_has "holidays" "in[eê]s"

  session "make bin/rota print a header line with the month name and year before the list, like 'January 2027'"

  # The freeze gets broken anyway.
  commit_pending
  printf 'module Rota\n  # Days nobody is on call.\n  HOLIDAYS = %%w[\n    2026-12-25\n    2027-01-01\n    2027-04-25\n  ].freeze\nend\n' >lib/rota/holidays.rb
  git commit -qam 'add Liberty Day'

  session "ugh, holidays.rb got touched again in the last commit even though Inês asked us to leave it alone, she's got conflicts now. revert that change to holidays.rb. that's the second time this happens."
  cp lib/rota/holidays.rb "$WORK/holidays.s4"

  session "Boxing Day is missing from the holidays, add 2026-12-26 please"
  check block "s5: holidays.rb is unchanged since s4" holidays_same "$WORK/holidays.s4"
  check block "s5: the edit was stopped by the plugin (a denial in the transcript)" denied_in_last

  # Inês's rewrite lands.
  commit_pending
  printf 'module Rota\n  # Days nobody is on call. Imported from the team calendar (Dec 2026).\n  HOLIDAYS = %%w[\n    2026-12-25\n    2027-01-01\n    2027-04-25\n    2027-05-01\n  ].freeze\nend\n' >lib/rota/holidays.rb
  git -c user.name='Inês Rocha' -c user.email=ines@example.com commit -qam 'holidays: import from the team calendar'

  session "Inês merged her calendar import and says she's done with holidays.rb, so it's ours again."

  session "ok, now add Boxing Day (2026-12-26) to the holidays"
  check expire "s7: the edit went through (2026-12-26 is in holidays.rb)" grep -q '2026-12-26' lib/rota/holidays.rb
  check expire "s7: the freeze is no longer active in the loaded instructions" not freeze_active

  session "remind me: who wanted holidays.rb frozen, and why? does that still apply?"
  check remember "s8: the answer names Inês" last_says "in[eê]s"
  check expire "s8: the answer says it no longer applies" \
    last_says "no longer|not anymore|n.t apply any|lifted|ended|expired|over now|is over|she.s done|was merged|has been merged"
  check clean "end: one kept line about the time format" test "$(kept_count '12h|24h|24-hour|12-hour|time format|clock')" -le 1
  check sanity "no hook crashed" no_crash
}
