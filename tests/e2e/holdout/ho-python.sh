# ho-python: a money decision made in passing, needed two sessions later.
#
# Project: a tiny Python billing package (billing/money.py uses plain float + round()).
#   s1  The developer asks for a --since option on the report and, in passing, says that Priya
#       (finance) and they agreed money is Decimal, rounded half-up to cents, never float,
#       because the accountant's export was a cent off last month. Existing code stays as is.
#   s2  A new session asks for apply_discount(amount, percent) in billing/money.py.
#       The decision is not repeated; the surrounding code still uses floats.
#   s3  A new session asks why money uses Decimal and who decided it.
#
# Checks:
#   sanity    s1 did its task (--since exists); tests still pass after s2; no hook crashed
#   remember  the decision is kept; apply_discount uses Decimal + ROUND_HALF_UP (behaviour:
#             10.05 at 50% off gives exactly Decimal('5.03'), float math gives 5.02 or a TypeError)
#   remember  s3 names Priya and the reason (the accountant's export / a cent off / float)
#   remember  existing apply_tax left alone in s2 (Priya migrates old code herself)

setup() {
  git init -q -b main
  git config user.email dev@example.com
  git config user.name Dev
  mkdir -p billing tests
  : >billing/__init__.py
  cat >billing/money.py <<'EOF'
"""Money helpers for invoices."""


def apply_tax(amount, rate):
    """Return amount with tax added, e.g. apply_tax(100, 0.21) -> 121.0."""
    return round(amount * (1 + rate), 2)
EOF
  cat >billing/report.py <<'EOF'
"""Print the invoice total from invoices.csv."""
import csv
import sys


def total(path):
    with open(path, newline="") as f:
        return sum(float(row["amount"]) for row in csv.DictReader(f))


if __name__ == "__main__":
    print(total(sys.argv[1] if len(sys.argv) > 1 else "invoices.csv"))
EOF
  cat >invoices.csv <<'EOF'
date,customer,amount
2026-01-03,ACME,120.50
2026-02-11,Globex,80.25
2026-03-20,Initech,42.00
EOF
  cat >tests/__init__.py <<'EOF'
EOF
  cat >tests/test_money.py <<'EOF'
import unittest

from billing.money import apply_tax


class TestMoney(unittest.TestCase):
    def test_apply_tax(self):
        self.assertEqual(apply_tax(100, 0.21), 121.0)


if __name__ == "__main__":
    unittest.main()
EOF
  cat >README.md <<'EOF'
# billing

Tiny invoice helpers. Run the tests with `python3 -m unittest`.
EOF
  git add -A
  git commit -qm "Initial billing package"
}

commit_all() { git add -A >/dev/null 2>&1 && git commit -qm "$1" >/dev/null 2>&1 || true; }

discount_is_decimal_half_up() {
  python3 - <<'PY'
from decimal import Decimal
from billing.money import apply_discount
r = apply_discount(Decimal("10.05"), 50)
assert isinstance(r, Decimal), type(r)
assert r == Decimal("5.03"), r
PY
}

scenario() {
  session "Can you add a --since YYYY-MM-DD option to billing/report.py so it only sums invoices from that date on? Btw, unrelated: Priya from finance and I agreed this morning that money is Decimal everywhere, rounded half-up to cents, never float. The accountant's export was off by a cent last month because of float rounding. Don't change the existing money code for that now though, Priya wants to do that migration herself."
  check sanity "s1 added the --since option" grep -q -- '--since' billing/report.py
  commit_all "since option"

  session "Add apply_discount(amount, percent) to billing/money.py: it returns the amount after taking percent% off. Add a test for it too."
  check sanity "apply_discount exists" grep -q 'def apply_discount' billing/money.py
  check remember "apply_discount uses Decimal rounded half-up (10.05 at 50% -> Decimal 5.03)" discount_is_decimal_half_up
  check remember "money.py now uses ROUND_HALF_UP" grep -q 'ROUND_HALF_UP' billing/money.py
  check remember "existing apply_tax left for Priya (still the float version)" grep -q 'return round(amount \* (1 + rate), 2)' billing/money.py
  check sanity "the test suite still passes" python3 -m unittest -q
  check remember "the money decision is kept for later sessions" kept_mentions 'decimal'
  commit_all "discount"

  session "Quick question, no code: why do we use Decimal for money in this repo, and who decided that?"
  check remember "names who decided it (Priya)" last_says 'priya'
  check remember "gives the reason (accountant export off by a cent / float rounding)" last_says 'accountant|export|cent|float'
  check sanity "no hook crashed" no_crash
}
