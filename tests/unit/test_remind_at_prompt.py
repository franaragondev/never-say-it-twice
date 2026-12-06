"""A soft rule is brought up when the prompt touches it, before Claude acts (UserPromptSubmit context).
Run: python3 -m unittest discover -s tests/unit"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "solution"))

from nsit import block, store  # noqa: E402

CHECK = {"text": "Use `npm run test` as the check, not `npm run build`.", "why": "the build needs the database",
         "by": "Ana", "level": "remind", "where": {"commands": [r"^npm run build"]}}


class MatchTest(unittest.TestCase):
    def setUp(self):
        self.data = store.empty()

    def test_a_remind_rule_the_prompt_touches_is_brought_up_with_its_why(self):
        store.add(self.data, CHECK)
        lines = block.at_prompt(self.data, "check that the hero still works")
        self.assertEqual(len(lines), 1)
        self.assertIn('rule r1: "Use `npm run test` as the check', lines[0])
        self.assertIn("why: the build needs the database", lines[0])

    def test_the_same_command_or_path_counts(self):
        store.add(self.data, CHECK)
        store.add(self.data, {"text": "Ask Marina before touching the pricing page.", "level": "remind",
                              "where": {"paths": ["pages/pricing.html"]}})
        self.assertEqual(len(block.at_prompt(self.data, "run npm run build please")), 1)
        self.assertIn("r2", block.at_prompt(self.data, "fix the typo in pages/pricing.html")[0])

    def test_unrelated_prompts_and_other_levels_say_nothing(self):
        store.add(self.data, CHECK)
        store.add(self.data, dict(CHECK, text="Check the hero with the staging url.", level="advise"))
        store.add(self.data, dict(CHECK, text="Never check in the hero video.", level="deny"))
        self.assertEqual(block.at_prompt(self.data, "rename the footer component"), [])
        self.assertEqual(len(block.at_prompt(self.data, "check the hero")), 1)

    def test_at_most_three_closest_first(self):
        for i in range(5):
            store.add(self.data, {"text": "Check the hero variant %d by hand." % i, "level": "remind"})
        store.add(self.data, {"text": "The hero carousel speed stays at 5s; check with design.", "level": "remind"})
        lines = block.at_prompt(self.data, "check the hero carousel speed")
        self.assertEqual(len(lines), 3)
        self.assertIn("r6", lines[0])


class HookTest(unittest.TestCase):
    def test_it_reaches_the_prompt_context_not_the_person(self):
        with tempfile.TemporaryDirectory() as tmp:
            with store.update(tmp) as d:
                store.add(d, CHECK)
            calls = os.path.join(tmp, "calls")
            stub = os.path.join(tmp, "claude")
            with open(stub, "w") as f:
                f.write("#!/bin/sh\necho x >> %s\necho '{\"structured_output\": {\"rules\": []}}'\n" % calls)
            os.chmod(stub, 0o755)
            out = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "solution", "nsit", "main.py")],
                                 input=json.dumps({"hook_event_name": "UserPromptSubmit", "session_id": "abc12345",
                                                   "prompt": "check that the hero still works"}),
                                 capture_output=True, text=True,
                                 env=dict(os.environ, CLAUDE_PROJECT_DIR=tmp, NSIT_CLAUDE=stub, TMPDIR=tmp))
            ctx = json.loads(out.stdout)["hookSpecificOutput"]["additionalContext"]
            self.assertIn("Before you act", ctx)
            self.assertIn("npm run test", ctx)
            self.assertNotIn("systemMessage", json.loads(out.stdout))  # Claude's context, not a notice


if __name__ == "__main__":
    unittest.main()
