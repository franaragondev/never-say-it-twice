"""Tests for expiry. Run: python3 -m unittest discover -s tests/unit"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "solution"))

from nsit import expire, render, store  # noqa: E402

FREEZE = {"text": "Leave pages/pricing.html alone.", "why": "redesign", "by": "Marina", "level": "deny",
          "where": {"paths": ["pages/pricing.html"]}, "block": {"paths": ["pages/pricing.html"]},
          "until": {"kind": "branch-merged", "value": "redesign", "text": "the redesign branch is merged"}}


class Repo(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = self.tmp.name
        self.git("init", "-q", "-b", "main")
        self.write("pages/pricing.html", "10 EUR")
        self.commit("start")
        self.data = store.empty()

    def tearDown(self):
        self.tmp.cleanup()

    def git(self, *args):
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c",
                               "commit.gpgsign=false", "-C", self.p] + list(args),
                              check=True, capture_output=True, text=True).stdout.strip()

    def write(self, rel, text):
        os.makedirs(os.path.dirname(os.path.join(self.p, rel)) or self.p, exist_ok=True)
        with open(os.path.join(self.p, rel), "w") as f:
            f.write(text)

    def commit(self, msg):
        self.git("add", "-A")
        self.git("commit", "-qm", msg)

    def redesign(self):
        self.git("checkout", "-qb", "redesign")
        self.write("pages/pricing.html", "new design")
        self.commit("redesign")
        self.git("checkout", "-q", "main")
        self.write("README.md", "x")
        self.commit("other work")

    def freeze(self, **until):
        return store.add(self.data, dict(FREEZE, until=dict(FREEZE["until"], **until)))


class BranchTest(Repo):
    def test_a_merged_branch_ends_the_rule_with_why(self):
        self.redesign()
        r = self.freeze()
        self.assertEqual(expire.apply(self.p, self.data), [])
        self.assertTrue(r["until"]["seen_unmerged"])
        self.git("merge", "-q", "--no-edit", "redesign")
        events = expire.apply(self.p, self.data)
        self.assertEqual(r["status"], "ended")
        self.assertRegex(r["ended"]["reason"], r"^branch redesign was merged into main \([0-9a-f]{7}\)$")
        self.assertEqual(events[0][0], "ended")

    def test_a_branch_deleted_after_its_merge_still_counts(self):
        self.redesign()
        r = self.freeze()
        expire.apply(self.p, self.data)
        self.git("merge", "-q", "--no-edit", "redesign")
        self.git("branch", "-qd", "redesign")
        expire.apply(self.p, self.data)
        self.assertEqual(r["status"], "ended")

    def test_a_fast_forward_after_being_seen_apart_counts(self):
        self.git("checkout", "-qb", "redesign")
        self.write("pages/pricing.html", "new")
        self.commit("redesign")
        self.git("checkout", "-q", "main")
        r = self.freeze()
        expire.apply(self.p, self.data)
        self.git("merge", "-q", "--ff-only", "redesign")
        expire.apply(self.p, self.data)
        self.assertEqual(r["status"], "ended")

    def two_commits(self):
        self.git("checkout", "-qb", "redesign")
        self.write("pages/pricing.html", "new design")
        self.commit("redesign 1")
        self.write("pages/style.css", "body {}")
        self.commit("redesign 2")
        self.git("checkout", "-q", "main")
        self.write("README.md", "x")
        self.commit("other work")

    def test_a_squash_merge_counts(self):
        self.two_commits()
        r = self.freeze()
        expire.apply(self.p, self.data)
        self.git("merge", "-q", "--squash", "redesign")
        self.git("commit", "-qm", "Redesign (#12)")
        expire.apply(self.p, self.data)
        self.assertEqual(r["status"], "ended")
        self.assertRegex(r["ended"]["reason"], r"^branch redesign was merged into main \(squashed, [0-9a-f]{7}\)$")

    def test_a_squash_merge_then_the_branch_deleted_counts(self):
        self.two_commits()
        r = self.freeze()
        expire.apply(self.p, self.data)
        self.git("merge", "-q", "--squash", "redesign")
        self.git("commit", "-qm", "Redesign (#12)")
        self.git("branch", "-qD", "redesign")
        expire.apply(self.p, self.data)
        self.assertEqual(r["status"], "ended")

    def test_a_rebase_merge_counts(self):
        self.two_commits()
        r = self.freeze()
        expire.apply(self.p, self.data)
        self.git("cherry-pick", "main..redesign")
        expire.apply(self.p, self.data)
        self.assertEqual(r["status"], "ended")

    def test_a_squash_of_only_part_of_it_does_not(self):
        self.two_commits()
        r = self.freeze()
        expire.apply(self.p, self.data)
        self.git("checkout", "-q", "redesign", "--", "pages/pricing.html")
        self.commit("only the page")
        expire.apply(self.p, self.data)
        self.assertEqual(r["status"], "active")

    def test_a_deleted_branch_that_never_came_in_waits(self):
        self.two_commits()
        r = self.freeze()
        expire.apply(self.p, self.data)
        self.git("branch", "-qD", "redesign")
        expire.apply(self.p, self.data)
        self.assertEqual(r["status"], "active")

    def test_a_merge_commit_then_the_branch_deleted_and_main_moved_on(self):
        self.two_commits()
        r = self.freeze()
        expire.apply(self.p, self.data)
        self.git("merge", "-q", "--no-ff", "--no-edit", "redesign")
        self.git("branch", "-qd", "redesign")
        self.write("pages/pricing.html", "edited after")
        self.commit("after")
        expire.apply(self.p, self.data)
        self.assertEqual(r["status"], "ended")

    def test_a_new_branch_with_nothing_of_its_own_is_not_merged(self):
        self.git("branch", "redesign")
        r = self.freeze()
        expire.apply(self.p, self.data)
        self.assertEqual(r["status"], "active")

    def test_not_while_on_that_branch(self):
        self.redesign()
        self.git("checkout", "-q", "redesign")
        r = self.freeze(tip="", seen_unmerged=True)
        expire.apply(self.p, self.data)
        self.assertEqual(r["status"], "active")

    def test_a_branch_that_doesnt_exist_waits(self):
        r = self.freeze(value="nope")
        expire.apply(self.p, self.data)
        self.assertEqual(r["status"], "active")


class OtherKindsTest(Repo):
    def end(self, kind, value, today=None):
        r = store.add(self.data, {"text": "Rule %s" % kind, "until": {"kind": kind, "value": value}})
        expire.apply(self.p, self.data, today)
        return r

    def test_tag(self):
        self.assertEqual(self.end("tag", "v2.0")["status"], "active")
        self.git("tag", "v2.0")
        r = store.find(self.data, "r1")
        expire.apply(self.p, self.data)
        self.assertEqual((r["status"], r["ended"]["reason"]), ("ended", "tag v2.0 exists"))

    def test_files_and_dates(self):
        self.assertEqual(self.end("file-exists", "pages/pricing.html")["ended"]["reason"], "pages/pricing.html now exists")
        self.assertEqual(self.end("file-absent", "old.js")["status"], "ended")
        self.assertEqual(self.end("date", "2026-12-10", today="2026-12-09")["status"], "active")
        self.assertEqual(self.end("date", "2026-12-10", today="2026-12-10")["status"], "ended")

    def test_without_git_branch_rules_wait(self):
        with tempfile.TemporaryDirectory() as plain:
            data = store.empty()
            r = store.add(data, FREEZE)
            expire.apply(plain, data)
            self.assertEqual(r["status"], "active")


class MidSessionTest(Repo):
    def hook(self, event, **extra):
        out = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "solution", "nsit", "main.py")],
                             input=json.dumps(dict({"hook_event_name": event, "session_id": "s1"}, **extra)),
                             capture_output=True, text=True,
                             env=dict(os.environ, CLAUDE_PROJECT_DIR=self.p, NSIT_CLAUDE="/nonexistent/claude"))
        return json.loads(out.stdout) if out.stdout else None

    def test_the_block_lifts_as_soon_as_the_branch_is_merged(self):
        self.redesign()
        with store.update(self.p) as data:
            store.add(data, FREEZE)
            expire.apply(self.p, data)
            render.sync(self.p, data)
        edit = {"tool_name": "Edit", "tool_input": {"file_path": os.path.join(self.p, "pages/pricing.html")}}
        self.assertEqual(self.hook("PreToolUse", **edit)["hookSpecificOutput"]["permissionDecision"], "deny")
        self.git("merge", "-q", "--no-edit", "redesign")
        out = self.hook("PreToolUse", **edit)
        self.assertNotIn("permissionDecision", out.get("hookSpecificOutput", {}))
        self.assertIn("nsit: ended r1", out["systemMessage"])
        self.assertIn("branch redesign was merged into main", out["systemMessage"])
        self.assertFalse(os.path.exists(os.path.join(self.p, ".claude", "rules", "nsit-pages-pricing-html.md")))

    def test_session_start_ends_it_too(self):
        self.redesign()
        with store.update(self.p) as data:
            store.add(data, FREEZE)
            expire.apply(self.p, data)
            render.sync(self.p, data)
        self.git("merge", "-q", "--no-edit", "redesign")
        self.assertIn("nsit: ended r1", self.hook("SessionStart")["systemMessage"])


if __name__ == "__main__":
    unittest.main()
