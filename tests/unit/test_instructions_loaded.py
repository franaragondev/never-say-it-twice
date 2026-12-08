"""InstructionsLoaded: a rule file of ours that Claude Code loads because Claude touched a file in its paths is the
rule really coming up, read or written: quiet.py counts it, so a path rule that is read every day is never called
quiet. Loads at session start (CLAUDE.md, files without paths) say nothing about one rule.
Run: python3 -m unittest discover -s tests/unit"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "solution"))

from nsit import main, quiet, render, store  # noqa: E402


class InstructionsLoadedTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = self.tmp.name
        os.environ["CLAUDE_PROJECT_DIR"] = self.p
        os.environ["NSIT_QUIET_SESSIONS"] = "3"
        subprocess.run(["git", "init", "-q", self.p], check=True)
        with store.update(self.p) as d:
            store.add(d, {"text": "Dates in the reports are YYYY-MM-DD.",
                          "where": {"paths": ["reports/**"], "commands": []}})
            store.add(d, {"text": "Keep functions short."})
            render.sync(self.p, d)
            self.file = next(f for f in d["rendered"] if f.startswith(".claude/rules/"))

    def tearDown(self):
        os.environ.pop("CLAUDE_PROJECT_DIR", None)
        os.environ.pop("NSIT_QUIET_SESSIONS", None)
        self.tmp.cleanup()

    def loaded(self, rel, reason):
        main.HANDLERS["InstructionsLoaded"]({"hook_event_name": "InstructionsLoaded", "cwd": self.p,
                                             "file_path": os.path.join(self.p, rel), "memory_type": "Project",
                                             "load_reason": reason})

    def test_a_path_rule_file_loading_counts_as_coming_up(self):
        for _ in range(5):
            main.session_start({"session_id": "s", "source": "startup", "cwd": self.p})
            self.loaded(self.file, "path_glob_match")  # Claude read a report: the rule's file loaded
            self.loaded("CLAUDE.md", "session_start")
        quiet_ids = [r["id"] for r, _ in quiet.quiet(self.p, store.load(self.p))]
        self.assertEqual(quiet_ids, ["r2"])  # r1 came up every session; r2 never did

    def test_the_hook_is_registered(self):
        with open(os.path.join(ROOT, "solution", "hooks", "hooks.json")) as f:
            self.assertIn("InstructionsLoaded", json.load(f)["hooks"])


if __name__ == "__main__":
    unittest.main()
