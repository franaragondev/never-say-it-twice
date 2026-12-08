""""Never push to main" and "never force push" always become blocks, whatever patterns the model gave: the push
itself is denied, a bare `git push` while on main too, and pushes elsewhere stay allowed.
Run: python3 -m unittest discover -s tests/unit"""
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "solution"))

from nsit import block, capture, store  # noqa: E402

RAW = {"text": "", "why": "", "by": "", "paths": [], "commands": [], "until_kind": "never", "until_value": "",
       "until_text": "", "prohibits": False, "covers_all": False, "block_paths": [], "block_commands": [],
       "replaces_rule": "", "replaces_line": 0}


class PushBlocksTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = self.tmp.name
        subprocess.run(["git", "init", "-q", "-b", "main", self.p], check=True)

    def tearDown(self):
        self.tmp.cleanup()

    def keep(self, text, **raw):
        data = store.empty()
        rule = store.add(data, capture.checked(dict(RAW, text=text, **raw), data))
        return data, rule

    def denied(self, data, command):
        return block.check(self.p, data, "Bash", {"command": command})[0] == "deny"

    def branch(self, name):
        subprocess.run(["git", "-C", self.p, "checkout", "-q", "-b", name], check=True)

    def test_never_push_to_main_blocks_the_push(self):
        for text in ("Never push to main, open a PR.", "Don't push directly to master.",
                     "Nunca hagas push a main."):
            data, rule = self.keep(text)  # the model gave no pattern, and not even prohibits
            self.assertEqual(rule["level"], "deny", text)
            self.assertTrue(self.denied(data, "git push origin main"), text)
            self.assertTrue(self.denied(data, "git push origin HEAD:master"), text)
            self.assertFalse(self.denied(data, "git push origin feature/x"), text)
            self.assertFalse(self.denied(data, "git log main"), text)

    def test_a_bare_push_on_main_is_a_push_to_main(self):
        data, _ = self.keep("Never push to main.")
        self.assertTrue(self.denied(data, "git push"))
        self.assertTrue(self.denied(data, "git push -u origin"))
        self.branch("feature")
        self.assertFalse(self.denied(data, "git push"))

    def test_never_force_push_blocks_every_force(self):
        data, rule = self.keep("Never force push, rebase is fine locally.", prohibits=True,
                               block_commands=["git push --force"])
        self.assertEqual(rule["level"], "deny")
        for c in ("git push --force", "git push -f origin x", "git push --force-with-lease origin x",
                  "git push origin +x"):
            self.assertTrue(self.denied(data, c), c)
        self.assertFalse(self.denied(data, "git push origin x"))

    def test_other_rules_are_untouched(self):
        _, rule = self.keep("Push to main only after the tests pass.")
        self.assertNotEqual(rule["level"], "deny")


if __name__ == "__main__":
    unittest.main()
