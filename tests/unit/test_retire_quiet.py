"""Retire instructions that never matter: SessionStart says once that a rule went quiet for N sessions (10, or
NSIT_QUIET_SESSIONS), the person retires it in one step (/nsit:retire), and nsit never retires one by itself.
Watched CLAUDE.md lines are proposed too, never edited.
Run: python3 -m unittest discover -s tests/unit"""
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "solution"))

from nsit import block, cli, main, quiet, render, store  # noqa: E402

LINE = "- Write every commit message in English."


class RetireTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = self.tmp.name
        os.environ["CLAUDE_PROJECT_DIR"] = self.p
        os.environ.pop("NSIT_QUIET_SESSIONS", None)
        subprocess.run(["git", "init", "-q", self.p], check=True)
        subprocess.run(["git", "-C", self.p, "config", "user.name", "Dana"], check=True)
        with open(os.path.join(self.p, "CLAUDE.md"), "w") as f:
            f.write("# Shop\n%s\n" % LINE)
        with store.update(self.p) as d:
            store.add(d, {"text": "Write dates as YYYY-MM-DD in the reports."})                          # r1: quiet
            r = store.add(d, {"text": "Never run npm publish.", "level": "deny"})                          # r2
            r["block"] = {"paths": [], "commands": [r"^npm publish"]}
            r = store.add(d, {"text": "Write every commit message in English.", "source": "claude-md"})   # r3: theirs
            r["origin"] = {"file": "CLAUDE.md", "line": LINE, "more": []}
            render.sync(self.p, d)

    def tearDown(self):
        os.environ.pop("CLAUDE_PROJECT_DIR", None)
        os.environ.pop("NSIT_QUIET_SESSIONS", None)
        self.tmp.cleanup()

    def start(self, source="startup"):
        out = main.session_start({"session_id": "s", "source": source, "cwd": self.p}) or {}
        return out.get("systemMessage") or ""

    def publish(self):
        out = main.pre_tool_use({"tool_name": "Bash", "tool_input": {"command": "npm publish"}, "cwd": self.p})
        out[main.AFTER]()

    def test_session_start_says_it_once_and_nothing_is_retired(self):
        said = []
        for i in range(12):
            said.append(self.start())
            self.publish()  # r2 comes up every session
        told = [i for i, s in enumerate(said) if "r1" in s]
        self.assertEqual(told, [9])  # the 10th session without it (counting this one) says it, and only once
        self.assertIn("/nsit:retire r1", said[9])
        self.assertIn("never retires", said[9])
        self.assertNotIn("rule r2", said[9])
        self.assertEqual(len(store.active(store.load(self.p))), 3)

    def test_their_claude_md_line_is_proposed_never_edited(self):
        said = "".join(self.start() for _ in range(10))
        self.assertIn("rule r1", said)
        self.assertIn("your CLAUDE.md line r3", said)
        out = cli.main(["retire", "r3"])
        self.assertIn("The line itself stays", out)
        with open(os.path.join(self.p, "CLAUDE.md")) as f:
            self.assertIn(LINE, f.read())
        r = store.find(store.load(self.p), "r3")
        self.assertEqual(r["status"], "retired")

    def test_the_env_lowers_it_for_a_demo(self):
        os.environ["NSIT_QUIET_SESSIONS"] = "3"
        said = [self.start() for _ in range(4)]
        self.assertIn("r1", said[2])
        self.assertIn("3 sessions", said[2])
        self.assertNotIn("r1", "".join(said[:2] + said[3:]))

    def test_one_step_retires_it_with_who_confirmed_in_the_history(self):
        for _ in range(10):
            self.start()
        out = cli.main(["retire", "r1"])
        self.assertIn("retired r1", out)
        r = store.find(store.load(self.p), "r1")
        self.assertEqual((r["status"], r["ended"]["reason"]),
                         ("retired", "retired: never came up in 10 sessions (confirmed by Dana)"))
        with open(os.path.join(self.p, ".claude", "nsit", "RULES.md")) as f:
            self.assertIn("retired: never came up in 10 sessions (confirmed by Dana)", f.read())

    def test_a_rule_that_came_up_is_not_retired(self):
        for _ in range(11):
            self.start()
            self.publish()
        out = cli.main(["retire", "r2"])
        self.assertIn("isn't quiet", out)
        self.assertEqual(store.find(store.load(self.p), "r2")["status"], "active")

    def test_claude_cannot_run_retire(self):
        why = block.guard(self.p, None, "", store.load(self.p), tool="Skill",
                          tool_input={"skill": "nsit:retire", "args": "r1"})
        self.assertTrue(why)


if __name__ == "__main__":
    unittest.main()
