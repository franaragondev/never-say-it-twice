"""A rules.json we can't read: one line says so, the bad file is kept aside, nothing rendered from an empty ledger
overwrites what's there, and no id is used twice. Run: python3 -m unittest discover -s tests/unit"""
import glob
import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "solution"))

from nsit import render, store  # noqa: E402

MAIN = os.path.join(ROOT, "solution", "nsit", "main.py")
NEW = {"text": "Keep functions small.", "why": "the person said so", "by": "Ana", "paths": [], "commands": [],
       "until_kind": "", "until_value": "", "until_text": "", "prohibits": False, "covers_all": False,
       "block_paths": [], "block_commands": [], "replaces_rule": "", "replaces_line": 0}


class CorruptTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = os.path.join(self.tmp.name, "proj")
        os.makedirs(self.p)
        with open(os.path.join(self.p, "CLAUDE.md"), "w") as f:
            f.write("# Project\n")
        with store.update(self.p) as d:
            store.add(d, {"text": "Never edit data/vat.txt.", "why": "w", "by": "Ana", "level": "deny",
                          "block": {"paths": ["data/vat.txt"]}})
            r = store.add(d, {"text": "Every change in api/ needs a test.", "why": "w", "by": "Ana"})
            r["where"]["paths"] = ["api/"]
            render.sync(self.p, d)
        self.files = self.snapshot()
        with open(store.ledger_path(self.p), "w") as f:
            f.write('{"rules": [{"id": "r1", "text": "Never edit data/vat.txt."}, {"id": "r2", oops')
        stub = os.path.join(self.tmp.name, "claude")
        with open(stub, "w") as f:
            f.write("#!%s\nimport json\nprint(json.dumps({'structured_output': {'rules': [%r]}}))\n"
                    % (sys.executable, NEW))
        os.chmod(stub, os.stat(stub).st_mode | stat.S_IEXEC)
        self.stub = stub

    def tearDown(self):
        self.tmp.cleanup()

    def snapshot(self):
        out = {}
        for path in ["CLAUDE.md", ".claude/nsit/RULES.md"] + [
                os.path.relpath(x, self.p) for x in glob.glob(os.path.join(self.p, ".claude/rules/*.md"))]:
            with open(os.path.join(self.p, path)) as f:
                out[path] = f.read()
        return out

    def hook(self, event, **extra):
        data = dict({"hook_event_name": event, "session_id": "s1", "cwd": self.p}, **extra)
        out = subprocess.run([sys.executable, "-I", MAIN], input=json.dumps(data), capture_output=True, text=True,
                             env=dict(os.environ, CLAUDE_PROJECT_DIR=self.p, NSIT_CLAUDE=self.stub,
                                      TMPDIR=self.tmp.name))
        return json.loads(out.stdout) if out.stdout else {}

    def test_one_line_notice_and_the_bad_file_kept_aside(self):
        out = self.hook("SessionStart")
        notice = [l for l in out["systemMessage"].splitlines() if "rules.json" in l]
        self.assertEqual(len(notice), 1, out)
        aside = glob.glob(store.ledger_path(self.p) + ".broken-*")
        self.assertEqual(len(aside), 1)
        self.assertIn(os.path.basename(aside[0]), notice[0])
        with open(aside[0]) as f:
            self.assertIn("oops", f.read())

    def test_nothing_rendered_from_the_empty_ledger_overwrites_what_is_there(self):
        self.hook("SessionStart")
        self.hook("UserPromptSubmit", prompt="from now on keep every function small please")
        self.hook("Stop")
        self.hook("SessionStart")
        self.assertEqual(self.snapshot(), self.files)
        self.assertTrue(any(r["text"] == "Keep functions small." for r in store.active(store.load(self.p))))

    def test_no_id_is_used_twice(self):
        self.hook("SessionStart")
        self.hook("UserPromptSubmit", prompt="from now on keep every function small please")
        ids = [r["id"] for r in store.load(self.p)["rules"]]
        self.assertEqual(ids, ["r3"])

    def test_deleting_the_bad_file_starts_over(self):
        self.hook("SessionStart")
        self.hook("UserPromptSubmit", prompt="from now on keep every function small please")
        for x in glob.glob(store.ledger_path(self.p) + ".broken-*"):
            os.remove(x)
        out = self.hook("SessionStart")
        self.assertNotIn("rules.json", out.get("systemMessage", ""))
        self.hook("UserPromptSubmit", prompt="and always name the ticket in the branch name")
        with open(os.path.join(self.p, "CLAUDE.md")) as f:
            self.assertIn("Keep functions small.", f.read())


if __name__ == "__main__":
    unittest.main()
