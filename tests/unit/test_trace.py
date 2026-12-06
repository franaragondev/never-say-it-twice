"""One line per hook call in .claude/nsit/trace.log: event, outcome, ms, and why we failed open. Never prompt
text, outside paths or values. Run: python3 -m unittest discover -s tests/unit"""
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

from nsit import store, trace  # noqa: E402

HOOK = os.path.join(ROOT, "solution", "scripts", "nsit-hook")
LINE = re.compile(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ [0-9a-z]{0,8} ?\w+ [\w-]+ \d+ms( [\w:. -]+)?$")


class TraceTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = os.path.join(self.tmp.name, "proj")
        os.makedirs(self.p)
        self.log = os.path.join(self.p, ".claude", "nsit", "trace.log")

    def tearDown(self):
        self.tmp.cleanup()

    def stub(self, body):
        path = os.path.join(self.tmp.name, "claude")
        with open(path, "w") as f:
            f.write("#!%s\nimport json, sys, time\n%s\n" % (sys.executable, body))
        os.chmod(path, os.stat(path).st_mode | stat.S_IEXEC)
        return path

    def hook(self, event, claude=None, path=None, **extra):
        env = dict(os.environ, CLAUDE_PROJECT_DIR=self.p, TMPDIR=self.tmp.name, NSIT_CLAUDE=claude or "/nonexistent")
        if path:
            env["PATH"] = path
        data = dict({"hook_event_name": event, "session_id": "abcd1234zz", "cwd": self.p}, **extra)
        return subprocess.run([HOOK], input=json.dumps(data), capture_output=True, text=True, env=env, timeout=60)

    def lines(self):
        with open(self.log) as f:
            return f.read().splitlines()

    def keep_something(self):
        with store.update(self.p) as d:
            store.add(d, {"text": "Never edit data/vat.txt.", "why": "w", "by": "Ana", "level": "deny",
                          "block": {"paths": ["data/vat.txt"]}})

    def test_one_line_per_call_with_outcome_and_time(self):
        self.keep_something()
        self.hook("PreToolUse", tool_name="Edit", tool_input={"file_path": os.path.join(self.p, "data/vat.txt")})
        self.hook("PreToolUse", tool_name="Edit", tool_input={"file_path": os.path.join(self.p, "README.md")})
        got = self.lines()
        self.assertEqual(len(got), 2, got)
        for line in got:
            self.assertRegex(line, LINE)
        self.assertIn(" abcd1234 PreToolUse deny ", got[0])
        self.assertIn(" abcd1234 PreToolUse silent ", got[1])

    def test_a_model_timeout_says_so_and_never_the_prompt(self):
        self.keep_something()
        claude = self.stub("time.sleep(60)")
        subprocess.run([HOOK], input=json.dumps({"hook_event_name": "UserPromptSubmit", "session_id": "s1",
                                                 "cwd": self.p, "prompt": "secret plan: never touch billing/ ever again"}),
                       capture_output=True, text=True, timeout=60,
                       env=dict(os.environ, CLAUDE_PROJECT_DIR=self.p, TMPDIR=self.tmp.name,
                                NSIT_CLAUDE=claude, NSIT_TIMEOUT="1"))
        line = self.lines()[-1]
        self.assertRegex(line, LINE)
        self.assertIn("UserPromptSubmit parked", line)
        self.assertIn("model timeout", line)
        self.assertNotIn("billing", open(self.log).read())

    def test_an_exception_fails_open_and_names_only_its_class(self):
        self.keep_something()
        with open(store.ledger_path(self.p), "w") as f:  # a ledger that parses but has the wrong shape
            f.write('{"rules": [], "pending": 5}')
        out = self.hook("UserPromptSubmit", prompt="please keep the parser change small")
        self.assertEqual((out.returncode, out.stdout), (0, ""))
        line = self.lines()[-1]
        self.assertRegex(line, LINE)
        self.assertRegex(line, r"UserPromptSubmit failed-open \d+ms exception: \w+$")
        self.assertNotIn("parser", open(self.log).read())

    def test_no_python_is_traced_from_bash(self):
        self.keep_something()
        broken = os.path.join(self.tmp.name, "broken")
        os.makedirs(broken)
        with open(os.path.join(broken, "python3"), "w") as f:
            f.write("#!/bin/sh\nexit 1\n")
        os.chmod(os.path.join(broken, "python3"), 0o755)
        self.hook("PreToolUse", path=broken + ":" + os.environ["PATH"])
        self.assertRegex(self.lines()[-1], r" PreToolUse failed-open \d+ms no python$")

    def test_a_clean_project_stays_clean_even_when_a_hook_fails_open(self):
        self.hook("PreToolUse", tool_name="Edit", tool_input={"file_path": os.path.join(self.p, "a.txt")})
        broken = os.path.join(self.tmp.name, "broken")
        os.makedirs(broken)
        with open(os.path.join(broken, "python3"), "w") as f:
            f.write("#!/bin/sh\nexit 1\n")
        os.chmod(os.path.join(broken, "python3"), 0o755)
        self.hook("SessionStart", path=broken + ":" + os.environ["PATH"])  # no python: said in the session only
        trace.write(self.p, "s1", "UserPromptSubmit", "failed-open", 5)  # python failing open writes nothing either
        self.assertFalse(os.path.exists(os.path.join(self.p, ".claude")))

    def test_capped_and_ignored_by_git(self):
        self.keep_something()
        with open(self.log, "w") as f:
            f.write(("x" * 99 + "\n") * 2000)
        self.hook("PreToolUse", tool_name="Edit", tool_input={"file_path": os.path.join(self.p, "a.txt")})
        self.assertLessEqual(os.path.getsize(self.log), trace.CAP)
        self.assertIn("PreToolUse silent", self.lines()[-1])
        with open(os.path.join(self.p, ".claude", "nsit", ".gitignore")) as f:
            self.assertIn("trace.log", f.read().split())


if __name__ == "__main__":
    unittest.main()
