"""Paths resolve against the hook's cwd: Claude's shell keeps a `cd` from one call to the next.
Run: python3 -m unittest discover -s tests/unit"""
import os
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "solution"))

from nsit import block, main, store  # noqa: E402


class HookCwdTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = self.tmp.name
        for f in ("config/prod.yml", "src/app.py", "src/README.md", "README.md"):
            os.makedirs(os.path.dirname(os.path.join(self.p, f)) or self.p, exist_ok=True)
            with open(os.path.join(self.p, f), "w") as fh:
                fh.write("x\n")
        with store.update(self.p) as d:
            store.add(d, {"text": "Leave config/prod.yml alone.", "why": "deploy", "by": "Kofi", "level": "deny",
                          "block": {"paths": ["config/prod.yml"]}})
            store.add(d, {"text": "Don't touch README.md, legal wording.", "why": "legal", "by": "Sam",
                          "level": "deny", "block": {"paths": ["README.md"]}})
        self.data = store.load(self.p)

    def tearDown(self):
        self.tmp.cleanup()

    def decide(self, cwd, tool, ti):
        return block.check(self.p, self.data, tool, ti, cwd=os.path.join(self.p, cwd))[0]

    def test_relative_paths_from_a_subfolder_block(self):
        self.assertEqual(self.decide("src", "Bash", {"command": "rm ../config/prod.yml"}), "deny")
        self.assertEqual(self.decide("config", "Bash", {"command": "sed -i '' s/x/y/ prod.yml"}), "deny")
        self.assertEqual(self.decide("config", "Edit", {"file_path": "prod.yml"}), "deny")
        self.assertEqual(self.decide("src", "Bash", {"command": "echo y > ../README.md"}), "deny")

    def test_a_file_of_the_same_name_in_the_subfolder_is_not_the_protected_one(self):
        self.assertIsNone(self.decide("src", "Bash", {"command": "echo y > README.md"}))
        self.assertIsNone(self.decide("src", "Edit", {"file_path": "README.md"}))

    def test_from_outside_the_project_only_absolute_paths_count(self):
        out = tempfile.mkdtemp()
        try:
            self.assertIsNone(block.check(self.p, self.data, "Bash", {"command": "rm config/prod.yml"}, cwd=out)[0])
            self.assertEqual(block.check(self.p, self.data, "Bash",
                                         {"command": "rm %s/config/prod.yml" % self.p}, cwd=out)[0], "deny")
        finally:
            os.rmdir(out)

    def test_the_hook_passes_its_cwd(self):
        hook = {"hook_event_name": "PreToolUse", "session_id": "cwd1", "cwd": os.path.join(self.p, "src"),
                "tool_name": "Bash", "tool_input": {"command": "rm ../config/prod.yml"}}
        with mock.patch.dict(os.environ, {"CLAUDE_PROJECT_DIR": self.p}):
            out = main.pre_tool_use(hook)
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")


if __name__ == "__main__":
    unittest.main()
