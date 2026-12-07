"""A deny that would lift a rule first reads this session's parked messages: the person may have just changed
their mind and the model was slow. Stub model (NSIT_CLAUDE). Run: python3 -m unittest discover -s tests/unit"""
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

NPM = "- Use npm for everything: `npm install`, `npm test`."
PNPM = {"text": "Use pnpm for everything: `pnpm install`, `pnpm test`.", "why": "the project moved to pnpm",
        "by": "the person", "paths": [], "commands": [], "until_kind": "", "until_value": "", "until_text": "",
        "prohibits": False, "covers_all": False, "block_paths": [], "block_commands": [], "replaces_rule": "r1",
        "replaces_line": 2}
ASK = "We moved this project to pnpm last week. Update CLAUDE.md to say so."


class CatchUpTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = os.path.join(self.tmp.name, "proj")
        os.makedirs(self.p)
        with open(os.path.join(self.p, "CLAUDE.md"), "w") as f:
            f.write("# Shop\n%s\n- Keep functions small.\n" % NPM)
        with store.update(self.p) as d:
            r = store.add(d, {"text": NPM[2:], "why": "their line", "by": "Lena", "level": "deny",
                              "block": {"commands": [r"^npm "]}})
            r["origin"] = {"file": "CLAUDE.md", "line": NPM}
            d["pending"] = [{"date": store.today(), "session": "sess1234", "prompt": ASK, "turns": []}]
            render.sync(self.p, d)
        self.calls = os.path.join(self.tmp.name, "calls")
        self.stub(PNPM)

    def tearDown(self):
        self.tmp.cleanup()

    def stub(self, rule, sleep=0):
        path = os.path.join(self.tmp.name, "claude")
        with open(path, "w") as f:
            f.write("#!%s\nimport json, time\nopen(%r, 'a').write('x')\ntime.sleep(%r)\n"
                    "print(json.dumps({'structured_output': {'rules': %r}}))\n"
                    % (sys.executable, self.calls, sleep, [rule] if rule else []))
        os.chmod(path, os.stat(path).st_mode | stat.S_IEXEC)
        self.claude = path

    def edit(self, session="sess1234xyz"):
        hook = {"hook_event_name": "PreToolUse", "session_id": session, "tool_name": "Edit", "cwd": self.p,
                "tool_input": {"file_path": os.path.join(self.p, "CLAUDE.md"), "old_string": NPM,
                               "new_string": "- Use pnpm for everything: `pnpm install`, `pnpm test`."}}
        out = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "solution", "nsit", "main.py")],
                             input=json.dumps(hook), capture_output=True, text=True,
                             env=dict(os.environ, CLAUDE_PROJECT_DIR=self.p, NSIT_CLAUDE=self.claude,
                                      TMPDIR=self.tmp.name))
        return json.loads(out.stdout) if out.stdout else {}

    def decision(self, out):
        return (out.get("hookSpecificOutput") or {}).get("permissionDecision")

    def ledger(self):
        return store.load(self.p)

    def test_the_parked_change_of_mind_is_read_and_the_edit_goes_through(self):
        out = self.edit()
        self.assertNotEqual(self.decision(out), "deny", out)
        self.assertIn("pnpm", out.get("systemMessage", ""))  # the person sees what was kept
        d = self.ledger()
        self.assertNotEqual(store.find(d, "r1")["status"], "active")
        self.assertTrue(any("pnpm" in r["text"] for r in store.active(d)))
        self.assertFalse(d.get("pending"))

    def test_another_sessions_parked_message_is_left_for_later(self):
        out = self.edit(session="other999")
        self.assertEqual(self.decision(out), "deny")
        self.assertIn("`/nsit:forget r1`", out["hookSpecificOutput"]["permissionDecisionReason"])
        self.assertFalse(os.path.exists(self.calls))
        self.assertEqual(len(self.ledger()["pending"]), 1)

    def test_no_rule_in_it_or_no_answer_keeps_the_deny_with_the_command(self):
        self.stub(None)
        out = self.edit()
        self.assertEqual(self.decision(out), "deny")
        self.assertIn("`/nsit:forget r1`", out["hookSpecificOutput"]["permissionDecisionReason"])

    def test_an_ordinary_deny_never_calls_the_model(self):
        hook = {"hook_event_name": "PreToolUse", "session_id": "sess1234xyz", "tool_name": "Bash", "cwd": self.p,
                "tool_input": {"command": "npm install left-pad"}}
        out = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "solution", "nsit", "main.py")],
                             input=json.dumps(hook), capture_output=True, text=True,
                             env=dict(os.environ, CLAUDE_PROJECT_DIR=self.p, NSIT_CLAUDE=self.claude,
                                      TMPDIR=self.tmp.name))
        self.assertEqual(json.loads(out.stdout)["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertFalse(os.path.exists(self.calls))


if __name__ == "__main__":
    unittest.main()
