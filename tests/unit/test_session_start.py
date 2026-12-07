"""Tests for the SessionStart hook end to end: stdin JSON in, hook JSON out.
Run: python3 -m unittest discover -s tests/unit"""
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class SessionStartHookTest(unittest.TestCase):
    no_model = "/nonexistent/claude"  # the CLAUDE.md look-over never reaches a real model here

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()  # the per-user temp folder, where the last model failure is kept
        self.addCleanup(self.tmp.cleanup)

    def run_hook(self, project, exe=None):
        out = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "solution", "nsit", "main.py")],
                             input=json.dumps({"hook_event_name": "SessionStart", "session_id": "abc12345xyz"}),
                             capture_output=True, text=True,
                             env=dict(os.environ, CLAUDE_PROJECT_DIR=project, NSIT_CLAUDE=exe or self.no_model,
                                      TMPDIR=self.tmp.name))
        return json.loads(out.stdout) if out.stdout else None

    def failed_before(self, hours_ago, exe=None):
        folder = os.path.join(self.tmp.name, "nsit-%d" % os.getuid())
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, "model-status.json"), "w") as f:
            json.dump({"exe": exe or self.no_model, "reason": "Not logged in",
                       "at": time.time() - hours_ago * 3600}, f)

    def test_nothing_stale_writes_nothing_and_a_failed_look_at_their_lines_says_nothing(self):
        with tempfile.TemporaryDirectory() as p:
            with open(os.path.join(p, "CLAUDE.md"), "w") as f:
                f.write("- Be nice.\n")  # changed, so the look-over asks the model (in the background), which isn't there
            self.assertIsNone(self.run_hook(p))
            time.sleep(0.5)
            self.assertEqual(sorted(os.listdir(p)), ["CLAUDE.md"])

    def test_a_recent_failure_is_said_at_the_next_session_without_a_model_call(self):
        self.failed_before(hours_ago=2)
        with tempfile.TemporaryDirectory() as p:
            self.assertEqual(self.run_hook(p), {"systemMessage": "nsit: capture is off (Not logged in): "
                                                                 "rules already kept are still enforced"})
            self.assertEqual(os.listdir(p), [])

    def test_an_old_failure_or_one_of_another_claude_is_not_said(self):
        self.failed_before(hours_ago=30)
        with tempfile.TemporaryDirectory() as p:
            self.assertIsNone(self.run_hook(p))
            self.failed_before(hours_ago=2, exe="/other/claude")
            self.assertIsNone(self.run_hook(p))

    def test_a_stale_command_line_is_kept_marked_and_brought_up_every_session(self):
        with tempfile.TemporaryDirectory() as p:
            with open(os.path.join(p, "CLAUDE.md"), "w") as f:
                f.write("- Lint with `npm run lint`.\n- Be nice.\n")
            with open(os.path.join(p, "package.json"), "w") as f:
                json.dump({"scripts": {"test": "x"}}, f)
            for _ in range(2):  # the reminder, each session
                out = self.run_hook(p)
                self.assertIn("nsit: your CLAUDE.md line 1 is stale: `npm run lint` is no longer a script in "
                              "package.json. Nothing clearly replaces it", out["systemMessage"])
                self.assertIn("check before following it", out["hookSpecificOutput"]["additionalContext"])
            with open(os.path.join(p, "CLAUDE.md")) as f:
                self.assertEqual(f.read(), "- Lint with `npm run lint`.\n- Be nice.\n")
            with open(os.path.join(p, ".claude", "nsit", "RULES.md")) as f:
                self.assertIn("- STALE in CLAUDE.md line 1: Lint with `npm run lint`.", f.read())


if __name__ == "__main__":
    unittest.main()
