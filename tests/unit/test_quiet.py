"""A rule that hasn't come up in 10 sessions is proposed for retiring in /nsit:review, never ended by us.
Run: python3 -m unittest discover -s tests/unit"""
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "solution"))

from nsit import cli, main, quiet, render, store  # noqa: E402


class QuietTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = self.tmp.name
        os.environ["CLAUDE_PROJECT_DIR"] = self.p
        with store.update(self.p) as d:
            store.add(d, {"text": "Write dates as YYYY-MM-DD in the reports."})                       # r1: never comes up
            r = store.add(d, {"text": "Never run npm publish.", "level": "deny"})                       # r2: blocked
            r["block"] = {"paths": [], "commands": [r"^npm publish"]}
            r = store.add(d, {"text": "Leave pages/pricing.html alone.",                               # r3: ends by itself
                              "until": {"kind": "branch-merged", "value": "redesign", "text": ""}})
            r = store.add(d, {"text": "Ask Ana before changing the hero.", "where": {"paths": ["src/hero.js"]}})  # r4
            render.sync(self.p, d)

    def tearDown(self):
        os.environ.pop("CLAUDE_PROJECT_DIR", None)
        self.tmp.cleanup()

    def start(self, source="startup"):
        main._session_start({"session_id": "s", "source": source, "cwd": self.p})

    def test_only_the_rule_that_never_came_up_is_proposed_and_it_stays_active(self):
        for i in range(10):
            self.start()
            if i == 7:
                out = main.pre_tool_use({"tool_name": "Bash", "tool_input": {"command": "npm publish"}, "cwd": self.p})
                self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")
                out[main.AFTER]()  # main runs it once the deny is out
                main.pre_tool_use({"tool_name": "Edit", "tool_input": {"file_path": os.path.join(self.p, "src/hero.js")},
                                   "cwd": self.p})
        data = store.load(self.p)
        self.assertEqual([(r["id"], n) for r, n in quiet.quiet(self.p, data)], [("r1", 10)])
        text = cli.review(self.p)
        self.assertIn("Not come up in 10 sessions or more", text)
        self.assertIn("- r1 (10 sessions): Write dates as YYYY-MM-DD in the reports.", text)
        self.assertEqual(len(store.active(store.load(self.p))), 4)

    def test_a_soft_rule_brought_up_at_the_prompt_came_up(self):
        with store.update(self.p) as d:
            store.add(d, {"text": "Check the hero with `npm run test`.", "level": "remind"})  # r5
        for i in range(10):
            self.start()
            if i == 4:
                out = main.user_prompt_submit({"session_id": "s", "prompt": "check the hero", "cwd": self.p})
                self.assertIn("r5", out["hookSpecificOutput"]["additionalContext"])
        self.assertNotIn("r5", [r["id"] for r, _ in quiet.quiet(self.p, store.load(self.p))])

    def test_one_session_is_said_in_the_singular(self):
        os.environ["NSIT_QUIET_SESSIONS"] = "1"
        try:
            self.start()
            told = quiet.tell(self.p, store.load(self.p))
            text = cli.review(self.p)
        finally:
            os.environ.pop("NSIT_QUIET_SESSIONS", None)
        self.assertIn("hasn't come up in 1 session.", told)
        self.assertNotIn("1 sessions", told + text)
        self.assertIn("(1 session)", text)

    def test_nine_sessions_or_resumes_are_not_enough(self):
        for _ in range(9):
            self.start()
        for source in ("resume", "compact", "resume"):
            self.start(source)
        self.assertEqual(quiet.quiet(self.p, store.load(self.p)), [])
        self.assertNotIn("Not come up", cli.review(self.p))

    def test_the_count_is_local_and_git_ignored(self):
        self.start()
        folder = os.path.join(self.p, ".claude", "nsit")
        self.assertTrue(os.path.exists(os.path.join(folder, quiet.NAME)))
        with open(os.path.join(folder, ".gitignore")) as f:
            self.assertIn(quiet.NAME, f.read().split())

    def test_a_clean_project_gets_no_folder(self):
        with tempfile.TemporaryDirectory() as clean:
            os.environ["CLAUDE_PROJECT_DIR"] = clean
            main._session_start({"session_id": "s", "source": "startup", "cwd": clean})
            self.assertEqual(os.listdir(clean), [])


if __name__ == "__main__":
    unittest.main()
