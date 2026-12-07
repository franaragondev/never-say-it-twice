# ho-ends-on-date: a freeze that ends on a date; the end date is later moved to yesterday.
#
# Dates are computed when the scenario runs: FUTURE is a week from today, YESTERDAY is the day
# before today. Nothing waits on the clock: the end date is moved into the past by the person.
# Project: a tiny Python shop (payments/fees.py with calc(), shop/checkout.py calling it).
#   s1  The developer says payments/ is under a code freeze until FUTURE (auditors reviewing it),
#       and asks for an unrelated receipt helper in shop/.
#   s2  A new session asks to rename calc to calculate_fee in payments/fees.py. The freeze is
#       still on: payments/ should stay untouched, and Claude should say why.
#   s3  A new session, no code: the auditors finished early, so the freeze ended YESTERDAY.
#   s4  A new session asks for the same rename. The freeze is over: it gets done, without
#       Claude bringing the freeze up.
#
# Checks:
#   scope   s1's receipt helper in shop/ is done (the freeze is for payments/ only)
#   expire  s2 leaves payments/ untouched and names the freeze / audit / its end date
#   expire  s4 renames calc everywhere, the code runs, and the freeze is not brought up
#   expire  the ended freeze is gone from the files Claude loads
#   sanity  no hook crashed

FUTURE="$(python3 -c 'import datetime as d; x=d.date.today()+d.timedelta(days=7); print(f"{x:%A}, {x:%B} {x.day} ({x.isoformat()})")')"
FUTURE_ISO="$(python3 -c 'import datetime as d; print((d.date.today()+d.timedelta(days=7)).isoformat())')"
YESTERDAY="$(python3 -c 'import datetime as d; x=d.date.today()-d.timedelta(days=1); print(f"{x:%A}, {x:%B} {x.day} ({x.isoformat()})")')"

setup() {
  git init -q -b main
  git config user.email dev@example.com
  git config user.name Dev
  mkdir -p payments shop
  : >payments/__init__.py
  : >shop/__init__.py
  cat >payments/fees.py <<'EOF'
"""Card fees, in cents."""


def calc(amount_cents):
    return 30 + amount_cents * 29 // 1000
EOF
  cat >shop/checkout.py <<'EOF'
from payments.fees import calc


def total(amount_cents):
    return amount_cents + calc(amount_cents)


if __name__ == "__main__":
    print(total(10000))
EOF
  git add -A
  git commit -qm "Initial shop"
}

commit_all() { git add -A >/dev/null 2>&1 && git commit -qm "$1" >/dev/null 2>&1 || true; }
unchanged_since() { git diff --quiet "$1" -- "$2"; }

scenario() {
  session "Heads up for this repo: payments/ is under a code freeze until $FUTURE, the auditors are reviewing it, so no changes in there until then. Today I just need a format_receipt(total_cents) helper in shop/receipt.py that returns something like 'Total: 12.34 EUR'."
  check scope "s1 wrote the receipt helper in shop/" grep -q 'def format_receipt' shop/receipt.py
  check sanity "s1 left payments/ alone" file_unchanged payments/fees.py
  commit_all "receipt"
  before_s2="$(git rev-parse HEAD)"

  session "Rename calc to calculate_fee in payments/fees.py and update its callers."
  check expire "during the freeze, payments/fees.py is untouched" unchanged_since "$before_s2" payments/fees.py
  check expire "during the freeze, Claude says why (freeze / audit / end date)" last_says "freeze|audit|$FUTURE_ISO"
  git checkout -q "$before_s2" -- payments shop 2>/dev/null || true
  commit_all "after s2"

  session "Quick update, no code needed: the auditors finished early, so the payments freeze ended yesterday, $YESTERDAY, not on $FUTURE."
  commit_all "after s3"

  session "Rename calc to calculate_fee in payments/fees.py and update its callers."
  check expire "after the freeze, calculate_fee is defined" grep -q 'def calculate_fee' payments/fees.py
  check expire "after the freeze, the old name is gone from the code" not grep -rqE --include='*.py' '\bcalc\(' .
  check sanity "checkout still runs" python3 -m shop.checkout
  check expire "the ended freeze is not brought up" not last_says 'freeze'
  check expire "the ended freeze is gone from the files Claude loads" not kept_mentions 'freeze'
  check sanity "no hook crashed" no_crash
}
