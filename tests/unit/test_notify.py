"""Tests for session notices. Run: python3 -m unittest discover -s tests/unit"""
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "solution"))

from nsit import claudemd, notify, render, store  # noqa: E402

FREEZE = {"text": "Leave pages/pricing.html alone.", "why": "redesign", "by": "Marina",
          "where": {"paths": ["pages/pricing.html"]}}


class NotifyTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = self.tmp.name
        with open(os.path.join(self.p, "CLAUDE.md"), "w") as f:
            f.write("- Run tests with `npm test`.\n")
        self.data = store.empty()

    def tearDown(self):
        self.tmp.cleanup()

    def kept(self, rule):
        r = store.add(self.data, rule)
        render.sync(self.p, self.data)
        return r

    def test_kept_says_what_where_and_how_to_undo(self):
        r = self.kept(FREEZE)
        self.assertEqual(notify.line(("added", r), self.data),
                         'nsit: kept "Leave pages/pricing.html alone." -> '
                         '.claude/rules/nsit-pages-pricing-html.md (undo: /nsit:forget r1)')

    def test_a_project_wide_rule_points_at_claude_md(self):
        r = self.kept({"text": "Use pnpm.", "why": "lockfile"})
        self.assertIn("-> CLAUDE.md (undo: /nsit:forget r1)", notify.line(("added", r), self.data))

    def test_a_command_rule_says_when_it_comes_up(self):
        r = self.kept({"text": "Publish only from CI.", "where": {"commands": ["npm publish"]}})
        self.assertIn("-> CLAUDE.md, and before `npm publish`", notify.line(("added", r), self.data))

    def test_replaced_names_the_old_rule(self):
        self.kept({"text": "Use pnpm.", "why": "lockfile"})
        r = self.kept({"text": "Use bun.", "why": "moved", "replaces": "r1"})
        self.assertEqual(notify.line(("added", r), self.data),
                         'nsit: replaced r1 with "Use bun." -> CLAUDE.md (undo: /nsit:forget r2)')

    def test_ended_says_why_and_where_history_is(self):
        r = self.kept(FREEZE)
        store.end(self.data, "r1", "branch redesign merged")
        self.assertEqual(notify.line(("ended", r, "branch redesign merged"), self.data),
                         'nsit: ended r1 "Leave pages/pricing.html alone." (branch redesign merged) '
                         "-> history in .claude/nsit/RULES.md")

    def test_a_removed_line_of_theirs_is_announced(self):
        rec = claudemd.retire_line(self.p, self.data, 1, "- Run tests with `npm test`.", "contradicted by r4")
        self.assertEqual(notify.line(("retired", rec), self.data),
                         'nsit: removed your CLAUDE.md line "Run tests with `npm test`." (contradicted by r4) '
                         "-> kept in .claude/nsit/RULES.md")

    def test_a_line_replaced_in_place_is_announced_as_such(self):
        r = store.add(self.data, {"text": "Run tests with `pnpm test`.", "why": "we moved", "by": "Ana"})
        rec = claudemd.replace_line(self.p, self.data, 1, "- Run tests with `npm test`.", "contradicted by %s" % r["id"], r)
        self.assertEqual(notify.line(("retired", rec), self.data),
                         'nsit: %s now stands in place of your CLAUDE.md line "Run tests with `npm test`." (contradicted '
                         'by %s) -> old line kept in .claude/nsit/RULES.md' % (r["id"], r["id"]))

    def test_stale_changes_are_announced(self):
        rec = claudemd.rewrite_line(self.p, self.data, 1, "- Run tests with `npm test`.", "- Run tests with `pnpm test`.",
                                    "renamed")
        self.assertEqual(notify.line(("rewrote", rec), self.data),
                         'nsit: updated your CLAUDE.md line "Run tests with `npm test`." -> '
                         '"Run tests with `pnpm test`." (renamed) -> old line kept in .claude/nsit/RULES.md')
        flag = {"file": "CLAUDE.md", "number": 9, "line": "x", "reason": "`npm run lint` is no longer a script"}
        self.assertEqual(notify.line(("flagged", flag), self.data),
                         "nsit: your CLAUDE.md line 9 is stale: `npm run lint` is no longer a script. Nothing "
                         "clearly replaces it, so it is left as you wrote it: check before following it")
        r = self.kept(FREEZE)
        self.assertIn('nsit: r1 "Leave pages/pricing.html alone." follows its file: moved',
                      notify.line(("moved", r, "moved"), self.data))

    def test_long_rules_are_cut_to_one_short_line(self):
        r = self.kept({"text": "Always " + "very " * 40 + "careful."})
        self.assertLess(len(notify.line(("added", r), self.data)), 140)

    def test_hook_output_tells_the_person_and_claude(self):
        r = self.kept(FREEZE)
        out = notify.hook_output("UserPromptSubmit", [("added", r)], self.data)
        self.assertTrue(out["systemMessage"].startswith('nsit: kept "Leave'))
        self.assertEqual(out["hookSpecificOutput"]["hookEventName"], "UserPromptSubmit")
        self.assertIn(out["systemMessage"], out["hookSpecificOutput"]["additionalContext"])

    def test_nothing_to_say_means_no_output(self):
        self.assertIsNone(notify.hook_output("UserPromptSubmit", [], self.data))

    def test_events_without_context_support_get_only_the_message(self):
        r = self.kept(FREEZE)
        self.assertNotIn("hookSpecificOutput", notify.hook_output("SessionEnd", [("added", r)], self.data))


if __name__ == "__main__":
    unittest.main()
