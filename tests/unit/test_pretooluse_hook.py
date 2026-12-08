"""Tests for the PreToolUse hook end to end. Run: python3 -m unittest discover -s tests/unit"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "solution"))

from nsit import render, store  # noqa: E402
from test_block import FREEZE  # noqa: E402


class PreToolUseHookTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def keep(self, rule):
        with store.update(self.p) as data:
            store.add(data, rule)
            render.sync(self.p, data)

    def hook(self, tool, tool_input):
        out = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "solution", "nsit", "main.py")],
                             input=json.dumps({"hook_event_name": "PreToolUse", "tool_name": tool,
                                               "tool_input": tool_input, "session_id": "s1"}),
                             capture_output=True, text=True,
                             env=dict(os.environ, CLAUDE_PROJECT_DIR=self.p, NSIT_CLAUDE="/nonexistent/claude"))
        return json.loads(out.stdout) if out.stdout else None

    def test_a_frozen_file_is_refused_through_the_shell(self):
        self.keep(FREEZE)
        out = self.hook("Bash", {"command": "sed -i 's/10/15/' pages/pricing.html"})
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertIn("the redesign rewrites it", out["hookSpecificOutput"]["permissionDecisionReason"])
        self.assertTrue(out["systemMessage"].startswith("nsit: blocked an action that changes pages/pricing.html"))

    def test_the_reasons_first_line_reads_as_a_block_on_purpose_and_says_how_to_lift_it(self):
        self.keep(FREEZE)
        out = self.hook("Bash", {"command": "sed -i 's/10/15/' pages/pricing.html"})
        first = out["hookSpecificOutput"]["permissionDecisionReason"].split("\n")[0]
        self.assertEqual(first, 'nsit: blocked on purpose by rule r1 ("Leave pages/pricing.html alone.", said by '
                                'Marina). To lift it: /nsit:forget r1')

    def test_a_reminded_rule_lets_it_through_tells_claude_and_counts(self):
        self.keep(dict(FREEZE, level="remind"))
        out = self.hook("Edit", {"file_path": os.path.join(self.p, "pages/pricing.html")})
        self.assertNotIn("permissionDecision", out["hookSpecificOutput"])
        self.assertIn("breaks rule r1", out["hookSpecificOutput"]["additionalContext"])
        self.assertIn('r1 "Leave pages/pricing.html alone." was broken', out["systemMessage"])
        rule = store.load(self.p)["rules"][0]
        self.assertEqual((rule["violations"], rule["level"]), (1, "remind"))
        out = self.hook("Edit", {"file_path": os.path.join(self.p, "pages/pricing.html")})
        self.assertIn("-> now deny", out["systemMessage"])
        out = self.hook("Edit", {"file_path": os.path.join(self.p, "pages/pricing.html")})
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_no_ledger_no_opinion(self):
        self.assertIsNone(self.hook("Edit", {"file_path": os.path.join(self.p, "x.md")}))


if __name__ == "__main__":
    unittest.main()
