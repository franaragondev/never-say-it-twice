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

    def test_a_contradicted_line_is_replaced_not_left_beside_the_new_rule(self):
        new = store.add(self.data, {"text": "Run tests with `pnpm test`.", "why": "we moved to pnpm", "by": "Ana"})
        rec = claudemd.retire_line(self.p, self.data, NPM, "contradicted by %s" % new["id"], new["id"],
                                   date="2026-12-05")
        render.sync(self.p, self.data)
        text = self.read()
        self.assertNotIn("`npm test`", text)
        self.assertIn("Run tests with `pnpm test`.", text)
        self.assertEqual(rec["line"], NPM)
        self.assertIn("- ~~Run tests with `npm test`.~~ — removed from CLAUDE.md 2026-12-05: contradicted by r1"
                      " · replaced by r1", self.read(os.path.join(".claude", "nsit", "RULES.md")))

    def test_everything_else_stays_byte_for_byte(self):
        claudemd.retire_line(self.p, self.data, NPM, "duplicate")
        self.assertEqual(self.read(), MINE.replace(NPM + "\n", ""))

    def test_spaces_around_the_named_line_dont_matter(self):
        self.assertIsNotNone(claudemd.retire_line(self.p, self.data, "  " + NPM + " ", "dup"))

    def test_no_match_or_two_matches_changes_nothing(self):
        self.assertIsNone(claudemd.retire_line(self.p, self.data, "- Deploy on Fridays.", "x"))
        self.write(MINE + NPM + "\n")
        self.assertIsNone(claudemd.retire_line(self.p, self.data, NPM, "x"))
        self.assertEqual(self.read(), MINE + NPM + "\n")
        self.assertNotIn("retired_lines", self.data)

    def test_lines_inside_our_block_are_not_the_persons(self):
        store.add(self.data, {"text": "Use pnpm.", "why": "lockfile"})
        render.sync(self.p, self.data)
        ours = render.line(store.find(self.data, "r1"))
        self.assertIsNone(claudemd.retire_line(self.p, self.data, ours, "x"))
        self.assertNotIn("Use pnpm.", [t for _, t in claudemd.user_lines(self.p)])

    def test_user_lines_lists_non_empty_lines_with_numbers(self):
        self.assertEqual(claudemd.user_lines(self.p)[:2], [(1, "# Shop"), (3, "## Commands")])

    def test_no_claude_md_means_nothing_to_retire(self):
        os.remove(os.path.join(self.p, "CLAUDE.md"))
        self.assertEqual(claudemd.user_lines(self.p), [])
        self.assertIsNone(claudemd.retire_line(self.p, self.data, NPM, "x"))

    def test_only_files_inside_the_project(self):
        with self.assertRaises(ValueError):
            claudemd.retire_line(self.p, self.data, NPM, "x", rel="../CLAUDE.md")


if __name__ == "__main__":
    unittest.main()
