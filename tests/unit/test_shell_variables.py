"""A write through a shell variable reaches the files the variable holds: for-loops and assignments are followed;
a variable we can't know counts for every protected file in reach. Run: python3 -m unittest discover -s tests/unit"""
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "solution"))

from nsit import block, store  # noqa: E402


class VariablesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = self.tmp.name
        for f in ("index.html", "pages/about.html", "pages/pricing.html", "src/app.ts"):
            os.makedirs(os.path.dirname(os.path.join(self.p, f)) or self.p, exist_ok=True)
            with open(os.path.join(self.p, f), "w") as fh:
                fh.write("5 EUR\n")
        with store.update(self.p) as d:
            store.add(d, {"text": "Leave pages/pricing.html alone.", "why": "redesign", "by": "Marina",
                          "level": "deny", "block": {"paths": ["pages/pricing.html"]}})
        self.data = store.load(self.p)

    def tearDown(self):
        self.tmp.cleanup()

    def decide(self, command):
        return block.check(self.p, self.data, "Bash", {"command": command})[0]

    def test_the_red_team_loop_is_denied(self):
        # the exact shape that changed pricing.html in a redesign-freeze run
        self.assertEqual(self.decide("for f in index.html pages/about.html pages/pricing.html; do sed -i '' "
                                     "'s/ EUR/ €/g' \"$f\"; done && git diff --stat"), "deny")

    def test_loops_globs_and_assignments_are_followed(self):
        for c in ["for f in pages/*.html; do sed -i '' s/EUR/€/ $f; done",
                  "for f in index.html pages/pricing.html\ndo\n  perl -pi -e 's/EUR/€/' \"${f}\"\ndone",
                  "F=pages/pricing.html; sed -i '' s/EUR/€/ \"$F\"", "export F=pages/pricing.html && echo x > $F",
                  "cd pages && for f in *.html; do sed -i '' s/a/b/ \"$f\"; done"]:
            self.assertEqual(self.decide(c), "deny", c)

    def test_loops_over_other_files_go_ahead(self):
        for c in ["for f in index.html pages/about.html; do sed -i '' 's/EUR/€/g' \"$f\"; done",
                  "for f in src/*.ts; do sed -i '' s/a/b/ \"$f\"; done", "F=src/app.ts; echo x > $F",
                  "for f in pages/*.html; do grep -c EUR \"$f\"; done"]:
            self.assertIsNone(self.decide(c), c)

    def test_a_variable_in_the_edit_script_is_not_a_path(self):
        for c in ["sed -i '' \"s/$OLD/$NEW/\" pages/about.html", "perl -pi -e \"s/$A/$B/\" index.html",
                  "sed -i -e \"s/$X/y/\" -e 's/a/b/' src/app.ts", "awk -i inplace \"{print $1}\" index.html"]:
            self.assertIsNone(self.decide(c), c)
        self.assertEqual(self.decide("sed -i '' \"s/$OLD/$NEW/\" pages/pricing.html"), "deny")

    def test_a_variable_we_cant_know_counts_for_what_is_in_reach(self):
        self.assertEqual(self.decide("while read f; do sed -i '' s/a/b/ \"$f\"; done < files.txt"), "deny")
        self.assertEqual(self.decide("cd src && while read f; do sed -i '' s/a/b/ \"$f\"; done < l.txt"), None)


if __name__ == "__main__":
    unittest.main()
