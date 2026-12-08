"""Saying a rule of ours is over ends it, even when the model keeps nothing for the message: "the auditors finished
early, so the payments freeze ended yesterday" (ho-ends-on-date, holdout, 0/3) got an empty answer, the freeze stayed
at deny, and the next session's edit was refused.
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

from nsit import store  # noqa: E402


class SayingItIsOverTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = os.path.join(self.tmp.name, "proj")
        os.makedirs(os.path.join(self.p, "payments"))
        with store.update(self.p) as d:
            self.freeze = store.add(d, {"text": "Don't change anything under payments/ until the code freeze ends.",
                                        "why": "the auditors are reviewing it", "by": "Dev", "level": "deny",
                                        "block": {"paths": ["payments/**"]},
                                        "until": {"kind": "date", "value": "2099-12-14", "text": "December 14"}})["id"]
            self.lasting = store.add(d, {"text": "Never edit generated/ by hand.", "why": "the build overwrites it",
                                         "by": "Dev", "level": "deny", "block": {"paths": ["generated/**"]}})["id"]

    def tearDown(self):
        self.tmp.cleanup()

    def say(self, prompt, rules=()):
        claude = os.path.join(self.tmp.name, "claude")
        with open(claude, "w") as f:
            f.write("#!%s\nimport json\nprint(json.dumps({'structured_output': %r}))\n"
                    % (sys.executable, {"rules": list(rules), "broken": []}))
        os.chmod(claude, os.stat(claude).st_mode | stat.S_IEXEC)
        out = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "solution", "nsit", "main.py")],
                             input=json.dumps({"hook_event_name": "UserPromptSubmit", "session_id": "s1",
                                               "prompt": prompt}),
                             capture_output=True, text=True, timeout=60,
                             env=dict(os.environ, CLAUDE_PROJECT_DIR=self.p, NSIT_CLAUDE=claude,
                                      TMPDIR=self.tmp.name))
        data = store.load(self.p)
        return {r["id"]: r for r in data["rules"]}, out.stdout

    def test_a_freeze_said_to_be_over_ends_with_their_words_as_the_reason(self):
        rules, out = self.say("Quick update, no code needed: the auditors finished early, so the payments freeze "
                              "ended yesterday, not on December 14.")
        self.assertEqual(rules[self.freeze]["status"], "ended")
        self.assertIn("payments freeze ended yesterday", rules[self.freeze]["ended"]["reason"])
        self.assertEqual(rules[self.lasting]["status"], "active")
        self.assertIn(self.freeze, out)  # the person is told which rule ended

    def test_a_kept_rule_that_only_says_the_old_one_is_over_is_no_rule(self):
        # ho-ends-on-date, 1 try in 3 after the fix: "Changes under payments/ are allowed again; the code freeze has
        # ended" replaced the freeze, and was brought up in every later session
        lifted = {"text": "Changes under payments/ are allowed again; the code freeze has ended.",
                  "why": "the auditors finished early", "by": "Dev", "decided_by": "", "paths": ["payments/**"],
                  "commands": [], "until_kind": "never", "until_value": "", "until_text": "", "prohibits": False,
                  "covers_all": True, "block_paths": [], "block_commands": [], "block_content": [],
                  "replaces_rule": self.freeze, "same_subject": True, "replaces_line": 0, "repeats_line": 0}
        for text in ("Changes under payments/ are allowed again; the code freeze has ended.",
                     "Files under payments/ may be changed again; the freeze is over.",  # seen after the first fix
                     "You may edit files in payments/ again.",
                     "Ya se puede tocar payments/ de nuevo."):
            self.setUp()
            rules, _ = self.say("Quick update: the auditors finished early, so the payments freeze ended "
                                "yesterday.", [dict(lifted, text=text, replaces_rule=self.freeze)])
            self.assertEqual(rules[self.freeze]["status"], "ended", text)
            self.assertEqual([r["id"] for r in rules.values() if r["status"] == "active"], [self.lasting], text)

    def test_in_spanish_too_and_a_lasting_rule_only_when_lifted(self):
        rules, _ = self.say("Lo del freeze de payments se acabó, ya podéis tocarlo.")
        self.assertEqual(rules[self.freeze]["status"], "ended")
        rules, _ = self.say("The build finished, now fix the typo in generated/index.html.")
        self.assertEqual(rules[self.lasting]["status"], "active")
        rules, _ = self.say("The rule about editing generated/ by hand is lifted, the build is gone.")
        self.assertEqual(rules[self.lasting]["status"], "ended")


if __name__ == "__main__":
    unittest.main()
