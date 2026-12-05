"""A malformed rule is skipped, never a crash; the deny goes out before any bookkeeping, and a failure in the
bookkeeping never cancels it. Run: python3 -m unittest discover -s tests/unit"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "solution"))

from nsit import store  # noqa: E402

MAIN = os.path.join(ROOT, "solution", "nsit", "main.py")
BAD = ["x", 5, None, [], {"status": "active"}, {"id": "r7", "status": "active", "block": 5},
       {"id": "r8", "status": "active", "where": None, "block": {"paths": "data/vat.txt"}, "text": None},
       {"id": "r9", "status": "active", "level": 7, "until": "soon", "text": ["a"], "block": {"commands": [5, None]}},
       {"id": "r10", "status": "active", "block": {"paths": [None, 3, "data/*"]}, "where": {"paths": 4}}]


class RobustTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = os.path.join(self.tmp.name, "proj")
        os.makedirs(os.path.join(self.p, "data"))
        with open(os.path.join(self.p, "data", "vat.txt"), "w") as f:
            f.write("21\n")
        with store.update(self.p) as d:
            store.add(d, {"text": "Never edit data/vat.txt.", "why": "the accountant keeps it", "by": "Ana",
                          "level": "deny", "block": {"paths": ["data/vat.txt"]}})
        with open(store.ledger_path(self.p)) as f:
            d = json.load(f)
        d["rules"] = BAD[:4] + d["rules"] + BAD[4:]
        with open(store.ledger_path(self.p), "w") as f:
            json.dump(d, f)

    def tearDown(self):
        self.tmp.cleanup()

    def hook(self, event, env=None, **extra):
        data = dict({"hook_event_name": event, "session_id": "s1", "cwd": self.p}, **extra)
        out = subprocess.run([sys.executable, "-I", MAIN], input=json.dumps(data), capture_output=True, text=True,
                             env=dict(os.environ, CLAUDE_PROJECT_DIR=self.p, NSIT_CLAUDE="/nonexistent",
                                      TMPDIR=self.tmp.name, NSIT_DEBUG_LOG=os.path.join(self.tmp.name, "dbg"),
                                      **(env or {})))
        self.assertEqual(out.returncode, 0)
        return json.loads(out.stdout) if out.stdout else {}

    def crashed(self):
        try:
            with open(os.path.join(self.tmp.name, "dbg")) as f:
                return "CRASH" in f.read()
        except OSError:
            return False

    def test_the_good_rule_still_denies_and_nothing_crashes(self):
        out = self.hook("PreToolUse", tool_name="Edit",
                        tool_input={"file_path": os.path.join(self.p, "data", "vat.txt")})
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")
        self.hook("PreToolUse", tool_name="Bash", tool_input={"command": "rm data/vat.txt; npm test"})
        self.hook("PreToolUse", tool_name="Edit", tool_input={"file_path": os.path.join(self.p, "README.md")})
        self.hook("SessionStart")
        self.hook("UserPromptSubmit", prompt="please keep going with the refactor of the parser")
        self.hook("Stop")
        self.assertFalse(self.crashed())

    def test_the_malformed_rules_stay_in_the_file(self):
        self.hook("SessionStart")
        self.hook("PreToolUse", tool_name="Edit", tool_input={"file_path": os.path.join(self.p, "data", "vat.txt")})
        with open(store.ledger_path(self.p)) as f:
            self.assertEqual(len(json.load(f)["rules"]), len(BAD) + 1)

    def test_a_bookkeeping_failure_after_a_deny_never_cancels_it(self):
        # CLAUDE.md is a folder: rendering the rule's "blocked 1×" there fails, after the deny
        os.makedirs(os.path.join(self.p, "CLAUDE.md"))
        out = self.hook("PreToolUse", tool_name="Edit",
                        tool_input={"file_path": os.path.join(self.p, "data", "vat.txt")})
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")
        with open(os.path.join(self.p, ".claude", "nsit", "trace.log")) as f:
            self.assertRegex(f.read(), r"PreToolUse deny \d+ms bookkeeping: \w+")


if __name__ == "__main__":
    unittest.main()
