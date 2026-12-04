"""Tests for the SessionStart hook end to end: stdin JSON in, hook JSON out.
Run: python3 -m unittest discover -s tests/unit"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class SessionStartHookTest(unittest.TestCase):
    no_model = "/nonexistent/claude"  # the CLAUDE.md look-over never reaches a real model here

    def run_hook(self, project):
        out = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "solution", "nsit", "main.py")],
                             input=json.dumps({"hook_event_name": "SessionStart", "session_id": "abc12345xyz"}),
                             capture_output=True, text=True,
                             env=dict(os.environ, CLAUDE_PROJECT_DIR=project, NSIT_CLAUDE=self.no_model))
        return json.loads(out.stdout) if out.stdout else None

    def test_nothing_stale_writes_nothing(self):
        with tempfile.TemporaryDirectory() as p:
            with open(os.path.join(p, "CLAUDE.md"), "w") as f:
                f.write("- Be nice.\n")
            self.assertIsNone(self.run_hook(p))
            self.assertEqual(sorted(os.listdir(p)), ["CLAUDE.md"])

    def test_a_stale_line_is_removed_and_announced(self):
        with tempfile.TemporaryDirectory() as p:
            with open(os.path.join(p, "CLAUDE.md"), "w") as f:
                f.write("- Lint with `npm run lint`.\n- Be nice.\n")
            with open(os.path.join(p, "package.json"), "w") as f:
                json.dump({"scripts": {"test": "x"}}, f)
            out = self.run_hook(p)
            self.assertIn('nsit: removed your CLAUDE.md line "Lint with `npm run lint`."', out["systemMessage"])
            self.assertIn("(points at nothing: `npm run lint` is no longer a script in package.json)",
                          out["systemMessage"])  # the whole reason, not cut
            self.assertEqual(out["hookSpecificOutput"]["hookEventName"], "SessionStart")
            with open(os.path.join(p, ".claude", "nsit", "rules.json")) as f:
                self.assertEqual(json.load(f)["retired_lines"][0]["line"], "- Lint with `npm run lint`.")


if __name__ == "__main__":
    unittest.main()
