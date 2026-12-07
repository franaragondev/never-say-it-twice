"""When capture gets an answer and keeps nothing, the trace says why, in fixed words: never silent.
Run: python3 -m unittest discover -s tests/unit"""
import json
import os
import re
import stat
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "solution"))

from nsit import store  # noqa: E402

PROMPT = "From now on never edit billing/rates.csv, finance owns it."
RULE = {"text": "Never edit billing/rates.csv.", "why": "finance owns it", "by": "", "decided_by": "",
        "paths": [], "commands": [], "block_paths": ["billing/rates.csv"], "block_commands": [], "block_content": [],
        "prohibits": True, "covers_all": True, "until_kind": "never", "until_value": "", "until_text": "",
        "replaces_rule": "", "replaces_line": 0, "repeats_line": 0, "same_subject": False}


class EveryDropSaysWhyTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = os.path.join(self.tmp.name, "proj")
        os.makedirs(os.path.join(self.p, "billing"))
        open(os.path.join(self.p, "billing", "rates.csv"), "w").close()
        with store.update(self.p) as d:  # a project we keep something in
            store.add(d, {"text": "Use pnpm.", "why": "w", "by": "Ana"})

    def tearDown(self):
        self.tmp.cleanup()

    def say(self, rules):
        claude = os.path.join(self.tmp.name, "claude")
        with open(claude, "w") as f:
            f.write("#!%s\nimport json\nprint(json.dumps({'structured_output': %r}))\n"
                    % (sys.executable, {"rules": rules, "broken": []}))
        os.chmod(claude, os.stat(claude).st_mode | stat.S_IEXEC)
        subprocess.run([sys.executable, "-I", os.path.join(ROOT, "solution", "nsit", "main.py")],
                       input=json.dumps({"hook_event_name": "UserPromptSubmit", "session_id": "s1", "prompt": PROMPT}),
                       capture_output=True, text=True, timeout=60,
                       env=dict(os.environ, CLAUDE_PROJECT_DIR=self.p, NSIT_CLAUDE=claude, TMPDIR=self.tmp.name))
        with open(os.path.join(self.p, ".claude", "nsit", "trace.log")) as f:
            line = f.read().splitlines()[-1]
        self.assertNotIn("rates", line.split("ms", 1)[1])  # fixed words only, never the rule or the prompt
        return line

    def test_an_empty_answer_says_so(self):
        self.assertRegex(self.say([]), r"UserPromptSubmit silent \d+ms .*drop: answer empty")

    def test_an_unreadable_rule_says_so(self):
        self.assertIn("drop: unreadable rule", self.say([dict(RULE, text="")]))

    def test_a_repeat_of_an_active_block_names_it(self):
        with store.update(self.p) as d:
            store.add(d, dict(RULE, text="Leave billing/rates.csv alone.", level="deny",
                              block={"paths": ["billing/rates.csv"]}))
        self.assertIn("drop: same block as r2", self.say([RULE]))

    def test_words_not_from_the_person_say_so_after_the_retry(self):
        made_up = dict(RULE, text="Never edit billing/rates.csv; the auditors in Zurich require quarterly sign-off.")
        self.assertIn("drop: not in their words", self.say([made_up]))

    def test_a_kept_rule_has_no_drop_note(self):
        line = self.say([RULE])
        self.assertNotIn("drop:", line)
        self.assertEqual(len(store.active(store.load(self.p))), 2)


if __name__ == "__main__":
    unittest.main()
