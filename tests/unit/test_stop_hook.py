"""Tests for the Stop hook (learning from failures) and moment reminders, end to end.
Run: python3 -m unittest discover -s tests/unit"""
import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "solution"))

from test_learn import LESSON, transcript  # noqa: E402


class StopHookTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = os.path.join(self.tmp.name, "proj")
        os.makedirs(self.p)
        self.t = os.path.join(self.tmp.name, "t.jsonl")
        stub = os.path.join(self.tmp.name, "claude")
        with open(stub, "w") as f:
            f.write("#!%s\nimport json\nprint(json.dumps({'structured_output': {'lessons': [%r]}}))\n"
                    % (sys.executable, LESSON))
        os.chmod(stub, os.stat(stub).st_mode | stat.S_IEXEC)
        self.env = dict(os.environ, CLAUDE_PROJECT_DIR=self.p, NSIT_CLAUDE=stub, TMPDIR=self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def hook(self, event, **extra):
        out = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "solution", "nsit", "main.py")],
                             input=json.dumps(dict({"hook_event_name": event, "session_id": "sess1",
                                                    "transcript_path": self.t}, **extra)),
                             capture_output=True, text=True, env=self.env)
        return json.loads(out.stdout) if out.stdout else None

    def test_the_next_session_sees_what_worked(self):
        transcript(self.t, [("npm test", False, "Exit code 1\nnpm error Missing script: test\nsecret stderr detail"),
                            ("pnpm test", True, "3 passed")])
        out = self.hook("Stop")
        self.assertIn('nsit: learned "Run tests with `pnpm test`, not `npm test`." from a failed command -> CLAUDE.md',
                      out["systemMessage"])
        with open(os.path.join(self.p, "CLAUDE.md")) as f:
            text = f.read()
        self.assertIn("Run tests with `pnpm test`, not `npm test`. — why: the project uses pnpm", text)
        self.assertIn("source: from a failure", text)
        self.assertNotIn("secret stderr detail", text)
        self.assertIsNone(self.hook("Stop"))  # nothing new in the transcript

    def test_running_the_failing_form_again_climbs_the_ladder(self):
        transcript(self.t, [("npm test", False, "Exit code 1\nerr"), ("pnpm test", True, "ok")])
        self.hook("Stop")
        out = self.hook("PreToolUse", tool_name="Bash", tool_input={"command": "npm test"})
        self.assertIn("was broken", out["systemMessage"])

    def test_a_turn_without_failures_costs_nothing(self):
        transcript(self.t, [("ls", True, "a")])
        self.assertIsNone(self.hook("Stop"))
        self.assertEqual(os.listdir(self.p), [])

    def test_a_block_shows_on_the_rules_line(self):
        from nsit import render, store
        with store.update(self.p) as data:
            store.add(data, {"text": "Never publish by hand.", "why": "CI signs releases", "level": "deny",
                             "block": {"commands": ["^npm publish"]}})
            render.sync(self.p, data)
        out = self.hook("PreToolUse", tool_name="Bash", tool_input={"command": "npm publish"})
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")
        self.hook("PreToolUse", tool_name="Bash", tool_input={"command": "npm publish --tag next"})
        with open(os.path.join(self.p, "CLAUDE.md")) as f:
            self.assertIn("· blocked 2×, last %s · id: r1" % store.today(), f.read())

    def test_a_command_rule_is_brought_up_before_the_command(self):
        sys.path.insert(0, os.path.join(ROOT, "solution"))
        from nsit import store
        with store.update(self.p) as data:
            store.add(data, {"text": "Publish only from CI.", "why": "audit", "where": {"commands": ["^npm publish"]}})
        out = self.hook("PreToolUse", tool_name="Bash", tool_input={"command": "npm publish --tag next"})
        self.assertIn('Before this command: rule r1 says "Publish only from CI."',
                      out["hookSpecificOutput"]["additionalContext"])


if __name__ == "__main__":
    unittest.main()
