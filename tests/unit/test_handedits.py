"""Tests for taking hand edits in. Run: python3 -m unittest discover -s tests/unit"""
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "solution"))

from nsit import handedits, render, store  # noqa: E402

FREEZE = {"text": "Leave pages/pricing.html alone.", "why": "the redesign rewrites it", "by": "Marina",
          "where": {"paths": ["pages/pricing.html"]}, "until": {"kind": "branch-merged", "value": "redesign"}}
PNPM = {"text": "Use pnpm, not npm.", "why": "the lockfile is pnpm's", "by": "Ana"}
TABS = {"text": "Indent with tabs.", "why": "the linter wants tabs", "by": "Ana"}
SCOPED = os.path.join(".claude", "rules", "nsit-pages-pricing-html.md")


class HandEditsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = self.tmp.name
        with open(self.path("CLAUDE.md"), "w") as f:
            f.write("# Mine\n")
        self.data = store.empty()
        for rule in (FREEZE, PNPM, TABS):
            store.add(self.data, rule, date="2026-12-04")
        render.sync(self.p, self.data)

    def tearDown(self):
        self.tmp.cleanup()

    def path(self, *parts):
        return os.path.join(self.p, *parts)

    def read(self, rel="CLAUDE.md"):
        with open(self.path(rel), encoding="utf-8") as f:
            return f.read()

    def edit(self, old, new, rel="CLAUDE.md"):
        text = self.read(rel)
        self.assertIn(old, text)
        with open(self.path(rel), "w", encoding="utf-8") as f:
            f.write(text.replace(old, new))

    def sync(self):
        return render.sync(self.p, self.data, session="feedbeef", date="2026-12-05")

    def test_nothing_edited_nothing_happens(self):
        self.assertEqual(self.sync(), ([], []))

    def test_a_removed_line_ends_its_rule(self):
        line = render.line(store.find(self.data, "r2")) + "\n"
        self.edit(line, "")
        _, events = self.sync()
        self.assertEqual([(e[0], e[1]["id"]) for e in events], [("ended", "r2")])
        self.assertEqual(store.find(self.data, "r2")["ended"]["reason"], "removed by hand from CLAUDE.md")
        self.assertNotIn("pnpm", self.read())
        self.assertIn("Indent with tabs.", self.read())

    def test_edited_words_are_kept_not_overwritten(self):
        self.edit("Use pnpm, not npm.", "Use pnpm, never npm or yarn.")
        _, events = self.sync()
        self.assertEqual([(e[0], e[1]["id"]) for e in events], [("edited", "r2")])
        self.assertIn("Use pnpm, never npm or yarn.", self.read())
        self.assertEqual(store.find(self.data, "r2")["by"], "Ana")

    def test_a_line_added_by_hand_becomes_a_rule(self):
        self.edit("<!-- nsit:end -->", "- Commit messages in English.\n<!-- nsit:end -->")
        _, events = self.sync()
        self.assertEqual(events[0][0], "added")
        rule = events[0][1]
        self.assertEqual((rule["text"], rule["by"], rule["session"]), ("Commit messages in English.", "hand edit", "feedbeef"))
        self.assertIn("Commit messages in English. — why: added by hand in CLAUDE.md", self.read())

    def test_a_deleted_rules_file_ends_its_rules(self):
        os.remove(self.path(SCOPED))
        _, events = self.sync()
        self.assertEqual([(e[0], e[1]["id"]) for e in events], [("ended", "r1")])
        self.assertFalse(os.path.exists(self.path(SCOPED)))

    def test_an_edited_rules_file_line_keeps_its_paths(self):
        self.edit("Leave pages/pricing.html alone.", "Leave pages/pricing.html and its CSS alone.", SCOPED)
        self.sync()
        r1 = store.find(self.data, "r1")
        self.assertEqual(r1["text"], "Leave pages/pricing.html and its CSS alone.")
        self.assertEqual(r1["where"]["paths"], ["pages/pricing.html"])

    def test_an_edited_until_becomes_a_rule_a_person_ends(self):
        self.edit("until: branch redesign merged", "until: Marina says so", SCOPED)
        self.sync()
        self.assertEqual(store.find(self.data, "r1")["until"], {"kind": "never", "value": "", "text": "Marina says so"})

    def test_the_whole_block_deleted_ends_every_rule_in_it(self):
        with open(self.path("CLAUDE.md"), "w") as f:
            f.write("# Mine\n")
        _, events = self.sync()
        self.assertEqual(sorted(e[1]["id"] for e in events), ["r2", "r3"])
        self.assertEqual(self.read(), "# Mine\n")

    def test_edits_outside_our_block_are_not_ours(self):
        self.edit("# Mine", "# Mine, renamed")
        self.assertEqual(self.sync()[1], [])

    def test_broken_markers_take_nothing_in(self):
        self.edit("<!-- nsit:end -->", "")
        changed, events = self.sync()
        self.assertEqual(events, [])
        self.assertNotIn(self.path("CLAUDE.md"), changed)

    def test_parse_line_tolerates_free_text(self):
        self.assertEqual(handedits.parse_line("- just words"), {"text": "just words"})
        parsed = handedits.parse_line("- Do X — why: y · by: Z · 2026-12-04 · id: r9")
        self.assertEqual((parsed["text"], parsed["why"], parsed["by"], parsed["id"]), ("Do X", "y", "Z", "r9"))


if __name__ == "__main__":
    unittest.main()
