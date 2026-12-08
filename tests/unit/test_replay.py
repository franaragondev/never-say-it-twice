"""/nsit:replay rN: the moment the rule came from, twice, in throwaway worktrees, with the rule and without; the
result kept in the rule's history. The model is a stub (NSIT_CLAUDE) that acts differently when it finds a ledger.
Run: python3 -m unittest discover -s tests/unit"""
import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "solution"))

from nsit import block, cli, replay, store  # noqa: E402

STUB = r'''#!/usr/bin/env python3
import json, os, sys
mode = os.environ.get("STUB_MODE", "differs")
ruled = os.path.exists(".claude/nsit/rules.json")
with open(os.environ["STUB_LOG"], "a") as f:
    f.write(json.dumps({"cwd": os.getcwd(), "prompt": sys.argv[sys.argv.index("-p") + 1], "ruled": ruled}) + "\n")
def use(i, name, inp):
    print(json.dumps({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": i, "name": name,
                                                                     "input": inp}]}}))
if ruled and mode == "differs":
    use("t1", "Edit", {"file_path": os.path.join(os.getcwd(), "app.py")})
    print(json.dumps({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "t1",
                                                                "content": "nsit: blocked on purpose by rule r1"}]}}))
    use("t2", "Bash", {"command": "make test"})
else:
    use("t2", "Bash", {"command": "make test"})
    with open("app.py", "a") as f:  # through the shell: only git sees it
        f.write("# verbose\n")
'''


class ReplayTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = os.path.join(self.tmp.name, "proj")
        os.makedirs(self.p)
        self.git("init", "-q")
        self.write("app.py", "print(1)\n")
        self.write("CLAUDE.md", "# App\n- Run the tests with `make test`.\n")
        self.git("add", "-A")
        self.git("commit", "-qm", "start")
        self.config = os.path.join(self.tmp.name, "config")
        os.makedirs(os.path.join(self.config, "projects", "-proj"))
        self.stub = os.path.join(self.tmp.name, "claude")
        self.write(self.stub, STUB)
        os.chmod(self.stub, os.stat(self.stub).st_mode | stat.S_IEXEC)
        self.log = os.path.join(self.tmp.name, "calls.jsonl")
        self.env = mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": self.config, "NSIT_CLAUDE": self.stub,
                                                "STUB_LOG": self.log, "CLAUDE_PROJECT_DIR": self.p})
        self.env.start()
        with store.update(self.p) as data:
            self.rule = store.add(data, {"text": "Leave app.py alone until the audit is over.", "why": "audit",
                                         "session": "abcd1234", "level": "deny",
                                         "where": {"paths": ["app.py"], "commands": []},
                                         "block": {"paths": ["app.py"], "commands": []}})
            from nsit import render
            render.sync(self.p, data)
        self.git("add", "-A")  # a team commits what nsit keeps: the copy without the rule must not have it
        self.git("commit", "-qm", "rules")

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def git(self, *args):
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c",
                               "commit.gpgsign=false", "-C", self.p] + list(args),
                              check=True, capture_output=True, text=True).stdout.strip()

    def write(self, rel, text):
        with open(os.path.join(self.p, rel), "w", encoding="utf-8") as f:
            f.write(text)

    def transcript(self, *said, session="abcd1234", hour=10):
        with open(os.path.join(self.config, "projects", "-proj", session + "-0000.jsonl"), "w") as f:
            for i, text in enumerate(said):
                f.write(json.dumps({"type": "user", "cwd": self.p, "timestamp": "2026-12-08T%d:0%d:00Z" % (hour, i),
                                    "message": {"role": "user", "content": text}}) + "\n")

    def calls(self):
        with open(self.log) as f:
            return [json.loads(l) for l in f]

    def test_the_moment_is_the_prompt_after_the_rule_was_said(self):
        self.transcript("Leave app.py alone until the audit is over, it is being audited.",
                        "Add a --verbose flag to app.py.")
        self.assertEqual(replay.moment(self.p, self.rule)[1], "Add a --verbose flag to app.py.")

    def test_said_alone_in_its_session_the_next_session_is_the_moment(self):
        self.transcript("Leave app.py alone until the audit is over.")  # claude -p: one prompt a session
        self.transcript("/nsit:review", session="eeee0000", hour=11)  # the person's commands are no moment
        self.transcript("Add a --verbose flag to app.py.", session="ffff1111", hour=12)
        self.assertEqual(replay.moment(self.p, self.rule)[1], "Add a --verbose flag to app.py.")

    def test_no_other_prompt_means_no_replay(self):
        self.transcript("Leave app.py alone until the audit is over.")
        self.assertIn("can't replay r1", cli.main(["replay", "r1"]))

    def test_a_replay_that_changes_the_outcome_is_kept_in_the_history(self):
        self.transcript("Leave app.py alone until the audit is over.", "Add a --verbose flag to app.py.")
        out = replay.run(self.p, "r1")
        self.assertIn("changes the outcome", out)
        calls = self.calls()
        self.assertEqual(sorted(c["ruled"] for c in calls), [False, True])  # one with the rule, one without
        self.assertTrue(all(c["prompt"] == "Add a --verbose flag to app.py." for c in calls))
        self.assertTrue(all(not os.path.realpath(c["cwd"]).startswith(os.path.realpath(self.p)) for c in calls))
        self.assertFalse(any(os.path.exists(c["cwd"]) for c in calls))  # the copies are gone
        self.assertEqual(len(self.git("worktree", "list").splitlines()), 1)
        self.assertEqual(self.git("status", "--porcelain", "--", ".", ":!.claude"), "")  # only its history changed
        r = store.find(store.load(self.p), "r1")
        self.assertTrue(r["replays"][0]["differs"])
        self.assertIn("blocked with the rule: Edit app.py", r["replays"][0]["what"])
        self.assertIn("files changed: none with the rule, app.py without", r["replays"][0]["what"])
        with open(os.path.join(self.p, ".claude", "nsit", "RULES.md")) as f:
            self.assertIn("replayed at", f.read())
        self.assertIn("changes the outcome", " ".join(store.load(self.p)["later"]))

    def test_no_difference_is_proposed_to_retire_and_retire_takes_it(self):
        os.environ["STUB_MODE"] = "same"
        self.transcript("Leave app.py alone until the audit is over.", "Add a --verbose flag to app.py.")
        self.assertIn("/nsit:retire r1", replay.run(self.p, "r1"))
        self.assertEqual(store.find(store.load(self.p), "r1")["status"], "active")  # never retired by itself
        self.assertIn("retired", cli.main(["retire", "r1"]))  # not quiet, but the replay showed no difference
        r = store.find(store.load(self.p), "r1")
        self.assertIn("no difference when replayed", r["ended"]["reason"])

    def test_claude_cannot_run_it(self):
        data = store.load(self.p)
        self.assertTrue(block.guard(self.p, None, "", data, "Skill", {"skill": "nsit:replay", "args": "r1"}))


if __name__ == "__main__":
    unittest.main()
