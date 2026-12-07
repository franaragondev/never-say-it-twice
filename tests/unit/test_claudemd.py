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
        self.assertIn("- REPLACED BY r1 2026-12-05: ~~Run tests with `npm test`.~~ — why: contradicted by r1",
                      self.read(os.path.join(".claude", "nsit", "RULES.md")))

    def test_the_rule_watching_a_line_ends_with_it_when_it_is_replaced_or_removed(self):
        watch = store.add(self.data, {"text": "Run tests with `npm test`.", "block": {"commands": ["^npm test"]}})
        watch["origin"] = {"file": "CLAUDE.md", "line": NPM, "more": []}
        other = store.add(self.data, {"text": "Lint with `npm run lint`."})
        other["origin"] = {"file": "CLAUDE.md", "line": "- Lint with `npm run lint`.", "more": []}
        new = store.add(self.data, {"text": "Run tests with `pnpm test`.", "why": "we moved to pnpm"})
        _, seen = claudemd.numbered(self.p)
        claudemd.replace_line(self.p, self.data, 4, seen[4], "contradicted by r3", new, date="2026-12-07")
        self.assertEqual([(r["id"], r["status"]) for r in self.data["rules"]],
                         [("r1", "replaced"), ("r2", "active"), ("r3", "active")])  # one test rule, not two
        self.assertEqual(store.find(self.data, "r1")["replaced_by"], "r3")
        _, seen = claudemd.numbered(self.p)
        n = next(k for k, v in seen.items() if v == "- Lint with `npm run lint`.")
        claudemd.retire_line(self.p, self.data, n, seen[n], "points at nothing: gone", date="2026-12-07")
        self.assertEqual(store.find(self.data, "r2")["status"], "ended")

    def test_a_replaced_line_is_rewritten_in_place_and_comes_back_when_the_rule_ends(self):
        from nsit import block
        new = self.pnpm()
        _, seen = claudemd.numbered(self.p)
        rec = claudemd.replace_line(self.p, self.data, 4, seen[4], "contradicted by r1", new, date="2026-12-05")
        self.assertEqual(rec["line"], NPM)
        render.sync(self.p, self.data)
        lines = self.read().split("\n")
        self.assertEqual(lines[2:5], ["## Commands",  # its own section, its own place: no block at the bottom
                                      "- Run tests with `pnpm test`. — why: we moved to pnpm · source: said by Ana, %s "
                                      "· where: whole project · id: r1 <!-- nsit:r1 -->" % new["date"], "- Lint with `npm run lint`."])
        self.assertNotIn(render.START, self.read())
        index = self.read(os.path.join(".claude", "nsit", "RULES.md"))
        self.assertIn("- REPLACED BY r1 2026-12-05: ~~Run tests with `npm test`.~~", index)
        self.assertIn("- r1 (advise, broken 0×, in CLAUDE.md L4 (in place of your line)): why: ", index)
        self.assertNotIn("L4: - Run tests with `pnpm", claudemd.numbered(self.p)[0])  # ours: not one of their lines
        self.write(self.read().replace("`pnpm test`.", "`pnpm test -r`."))  # the person edits it: taken in
        render.sync(self.p, self.data)
        self.assertEqual(store.find(self.data, "r1")["text"], "Run tests with `pnpm test -r`.")
        self.assertTrue(self.read().split("\n")[3].endswith("· id: r1 <!-- nsit:r1 -->"))
        self.assertEqual(block.check(self.p, self.data, "Edit", {"file_path": os.path.join(self.p, "CLAUDE.md"),
                                                                 "old_string": "pnpm test -r", "new_string": "yarn"})[0],
                         "deny")  # Claude can't reword it
        store.end(self.data, "r1", "forgotten")
        render.sync(self.p, self.data)
        self.assertEqual(self.read(), MINE)  # their line is back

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

    def test_html_comments_markers_and_the_work_log_block_are_never_their_lines(self):
        with open(os.path.join(ROOT, "CLAUDE.md"), encoding="utf-8") as f:
            kit = f.read()  # the kit's own CLAUDE.md, as is: a <work-log> block that opens with <!-- DO NOT EDIT -->
        self.write(kit + "\n<!--\nan old note,\nleft as a comment\n-->\n- Keep functions small.\n")
        shown, seen = claudemd.numbered(self.p)
        self.assertNotIn("<!--", shown)
        self.assertNotIn("work-log", shown)
        self.assertNotIn("Keep a work log", shown)
        self.assertNotIn("left as a comment", shown)
        self.assertIn("# This repo", seen.values())
        self.assertIn("- Keep functions small.", seen.values())
        self.assertEqual(kit, self.read()[:len(kit)])  # read, never changed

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
