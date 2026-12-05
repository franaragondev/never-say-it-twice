"""Tests for retiring a person's CLAUDE.md line. Run: python3 -m unittest discover -s tests/unit"""
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "solution"))

from nsit import claudemd, render, store  # noqa: E402

MINE = "# Shop\n\n## Commands\n- Run tests with `npm test`.\n- Lint with `npm run lint`.\n\nBe nice.\n"
NPM = "- Run tests with `npm test`."


class RetireLineTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = self.tmp.name
        self.write(MINE)
        self.data = store.empty()

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, text, rel="CLAUDE.md"):
        with open(os.path.join(self.p, rel), "w", encoding="utf-8") as f:
            f.write(text)

    def read(self, rel="CLAUDE.md"):
        with open(os.path.join(self.p, rel), encoding="utf-8") as f:
            return f.read()

    def pnpm(self):
        return store.add(self.data, {"text": "Run tests with `pnpm test`.", "why": "we moved to pnpm", "by": "Ana"})

    def test_the_extractor_sees_numbered_lines_and_we_keep_what_it_saw(self):
        shown, seen = claudemd.numbered(self.p)
        self.assertIn("L4: " + NPM, shown.split("\n"))
        self.assertEqual(seen[4], NPM)

    def test_a_contradicted_line_is_replaced_not_left_beside_the_new_rule(self):
        new = self.pnpm()
        _, seen = claudemd.numbered(self.p)
        rec = claudemd.retire_line(self.p, self.data, 4, seen[4], "contradicted by r1", new, date="2026-12-05")
        render.sync(self.p, self.data)
        text = self.read()
        self.assertNotIn("`npm test`", text)
        self.assertIn("Run tests with `pnpm test`.", text)
        self.assertEqual(rec["line"], NPM)
        self.assertIn("- ~~Run tests with `npm test`.~~ — removed from CLAUDE.md 2026-12-05: contradicted by r1"
                      " · replaced by r1", self.read(os.path.join(".claude", "nsit", "RULES.md")))

    def test_everything_else_stays_byte_for_byte(self):
        claudemd.retire_line(self.p, self.data, 4, NPM, "duplicate", self.pnpm())
        self.assertEqual(self.read(), MINE.replace(NPM + "\n", ""))

    def test_a_number_we_never_showed_or_a_changed_line_changes_nothing(self):
        _, seen = claudemd.numbered(self.p)
        self.assertIsNone(claudemd.retire_line(self.p, self.data, 99, seen.get(99, ""), "x", self.pnpm()))
        self.assertIsNone(claudemd.retire_line(self.p, self.data, 4, "- Deploy on Fridays.", "x"))
        self.assertEqual(self.read(), MINE)

    def test_if_lines_moved_the_one_line_with_that_text_is_used(self):
        self.write("# Intro\n\n" + MINE)
        self.assertIsNotNone(claudemd.retire_line(self.p, self.data, 4, NPM, "x", self.pnpm()))
        self.assertNotIn(NPM, self.read())

    def test_moved_and_twice_there_changes_nothing(self):
        self.write("# Intro\n" + MINE + NPM + "\n")
        self.assertIsNone(claudemd.retire_line(self.p, self.data, 4, NPM, "x", self.pnpm()))
        self.assertNotIn("retired_lines", self.data)

    def test_a_rule_about_something_else_cant_remove_the_line(self):
        other = store.add(self.data, {"text": "Deploy only from CI.", "why": "audit"})
        self.assertIsNone(claudemd.retire_line(self.p, self.data, 5, "- Lint with `npm run lint`.", "x", other))
        self.assertIsNone(claudemd.retire_line(self.p, self.data, 5, "- Lint with `npm run lint`.", "x",
                                               self.pnpm()))
        self.assertEqual(self.read(), MINE)

    def test_covers_needs_a_real_share_of_the_lines_words(self):
        rule = store.add(self.data, {"text": "Leave pages/pricing.html alone.", "where": {"paths": ["pages/pricing.html"]}})
        self.assertTrue(claudemd.covers(rule, "- pricing.html can be edited freely"))
        self.assertFalse(claudemd.covers(rule, "- The guide in docs/ explains pricing, deploys, caching and tests."))
        self.assertFalse(claudemd.covers(rule, "Be nice."))

    def test_an_identical_path_is_enough_a_similar_one_is_not(self):
        metres = {"text": "Exportar las alturas de marea en metros, en tidewatch/export.py", "where": {"paths": [], "commands": []}}
        self.assertTrue(claudemd.covers(metres, "Export tide heights in feet, rounded to two decimals, in tidewatch/export.py"))
        freeze = {"text": "Do not edit anything under paginas/ until the redesign is merged.",
                  "where": {"paths": ["paginas/**"], "commands": []}}
        self.assertFalse(claudemd.covers(freeze, "Guardar las imágenes en paginas/img/ con texto alternativo."))
        self.assertEqual(claudemd.anchors("Run tests with `npm test`, e.g. in src/app_main.py"), {"npm test", "src/app_main.py"})

    def test_lines_inside_our_block_are_not_the_persons(self):
        store.add(self.data, {"text": "Use pnpm.", "why": "lockfile"})
        render.sync(self.p, self.data)
        ours = render.line(store.find(self.data, "r1"))
        n = self.read().split("\n").index(ours) + 1
        self.assertIsNone(claudemd.retire_line(self.p, self.data, n, ours, "x"))
        self.assertNotIn("Use pnpm.", [t for _, t in claudemd.user_lines(self.p)])

    def test_user_lines_lists_non_empty_lines_with_numbers(self):
        self.assertEqual(claudemd.user_lines(self.p)[:2], [(1, "# Shop"), (3, "## Commands")])

    def test_no_claude_md_means_nothing_to_retire(self):
        os.remove(os.path.join(self.p, "CLAUDE.md"))
        self.assertEqual(claudemd.numbered(self.p), ("", {}))
        self.assertIsNone(claudemd.retire_line(self.p, self.data, 4, NPM, "x"))

    def test_only_files_inside_the_project(self):
        with self.assertRaises(ValueError):
            claudemd.retire_line(self.p, self.data, 4, NPM, "x", rel="../CLAUDE.md")


if __name__ == "__main__":
    unittest.main()
