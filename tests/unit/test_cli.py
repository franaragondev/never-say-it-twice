"""Tests for /nsit:forget and /nsit:review. Run: python3 -m unittest discover -s tests/unit"""
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "solution"))

from nsit import cli, render, store, written  # noqa: E402

FREEZE = {"text": "Leave pages/pricing.html alone.", "why": "redesign", "by": "Marina", "level": "deny",
          "where": {"paths": ["pages/pricing.html"]}, "block": {"paths": ["pages/pricing.html"]}}


class CliTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def keep(self, *rules):
        with store.update(self.p) as data:
            out = [store.add(data, r) for r in rules]
            render.sync(self.p, data)
        return out

    def test_forget_ends_the_rule_keeps_history_and_stops_the_block(self):
        self.keep(FREEZE)
        self.assertEqual(cli.forget(self.p, "r1"),
                         'nsit: forgot r1 "Leave pages/pricing.html alone." -> history in .claude/nsit/RULES.md')
        data = store.load(self.p)
        self.assertEqual(data["rules"][0]["ended"]["reason"], "forgotten by the person (/nsit:forget)")
        self.assertFalse(os.path.exists(os.path.join(self.p, ".claude", "rules", "nsit-pages-pricing-html.md")))
        with open(os.path.join(self.p, ".claude", "nsit", "RULES.md")) as f:
            self.assertIn("forgotten by the person", f.read())

    def test_forget_says_what_went_wrong(self):
        self.assertIn("no rules are kept", cli.forget(self.p, "r1"))
        self.keep(FREEZE)
        self.assertIn("r7 isn't an active rule", cli.forget(self.p, "r7"))
        self.assertIn("like r3", cli.forget(self.p, "; rm -rf ~"))
        cli.forget(self.p, "r1")
        self.assertIn("r1 isn't an active rule", cli.forget(self.p, "r1"))

    def test_forgetting_their_own_line_stops_enforcing_it_for_good(self):
        line = "- Never edit generated/."
        with open(os.path.join(self.p, "CLAUDE.md"), "w") as f:
            f.write(line + "\n")
        with store.update(self.p) as data:
            written.reconcile(self.p, data, [{"line": 1, "block_paths": ["generated/**"], "block_commands": [],
                                              "until_kind": "never", "until_value": "", "until_text": ""}], {1: line})
        self.assertIn("no longer enforcing your CLAUDE.md line", cli.forget(self.p, "r1"))
        with store.update(self.p) as data:
            written.reconcile(self.p, data, [{"line": 1, "block_paths": ["generated/**"], "block_commands": [],
                                              "until_kind": "never", "until_value": "", "until_text": ""}], {1: line})
            self.assertEqual(written.tracked(data), [])
        with open(os.path.join(self.p, "CLAUDE.md")) as f:
            self.assertEqual(f.read(), line + "\n")

    def test_review_shows_each_rule_with_its_why_strength_and_place(self):
        self.keep(FREEZE, {"text": "Use pnpm.", "why": "lockfile"})
        cli.forget(self.p, "r2")
        out = cli.review(self.p)
        self.assertIn("1 active rule(s)", out)
        self.assertIn("- r1 [deny, broken 0×] Leave pages/pricing.html alone.", out)
        self.assertIn("in: .claude/rules/nsit-pages-pricing-html.md", out)
        self.assertIn("Recently ended:\n- r2 Use pnpm. (ended", out)
        self.assertIn("/nsit:forget <id>", out)

    def test_the_script_runs_from_anywhere(self):
        self.keep(FREEZE)
        out = subprocess.run([os.path.join(ROOT, "solution", "scripts", "nsit"), "review"], cwd=self.p,
                             capture_output=True, text=True, env=dict(os.environ, CLAUDE_PROJECT_DIR=self.p))
        self.assertIn("nsit review: 1 active rule(s)", out.stdout)

    def test_every_command_the_plugin_names_exists(self):
        names = {f[:-3] for f in os.listdir(os.path.join(ROOT, "solution", "commands"))}
        self.assertEqual(names, {"forget", "lint", "replay", "retire", "review"})
        for path in (os.path.join(ROOT, "solution", "nsit", f) for f in ("block.py", "notify.py", "cli.py", "quiet.py", "replay.py", "lint.py")):
            with open(path) as f:
                for name in set(__import__("re").findall(r"/nsit:([a-z]+)", f.read())):
                    self.assertIn(name, names, path)


if __name__ == "__main__":
    unittest.main()
