"""On a case-insensitive filesystem (macOS, Windows), Config/Prod.yml is config/prod.yml: it blocks the same.
Run: python3 -m unittest discover -s tests/unit"""
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "solution"))

from nsit import block, store  # noqa: E402


class CaseTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = self.tmp.name
        os.makedirs(os.path.join(self.p, "config"))
        with open(os.path.join(self.p, "config", "prod.yml"), "w") as f:
            f.write("x\n")
        self.insensitive = os.path.exists(os.path.join(self.p, "CONFIG", "PROD.YML"))

    def tearDown(self):
        self.tmp.cleanup()

    def rule(self, path):
        with store.update(self.p) as d:
            store.add(d, {"text": "Leave %s alone." % path, "why": "deploy", "by": "Kofi", "level": "deny",
                          "block": {"paths": [path]}})
        return store.load(self.p)

    def test_any_case_of_the_protected_file_blocks_where_the_disk_ignores_case(self):
        if not self.insensitive:
            self.skipTest("case-sensitive filesystem")
        data = self.rule("config/prod.yml")
        cases = [("Edit", {"file_path": os.path.join(self.p, "Config", "Prod.yml")}),
                 ("Bash", {"command": "rm CONFIG/PROD.YML"}), ("Bash", {"command": "cd Config && rm Prod.yml"}),
                 ("Bash", {"command": "rm Config/*.yml"}), ("Bash", {"command": "rm -r CONFIG"})]
        self.assertEqual([c for c in cases if block.check(self.p, data, *c)[0] != "deny"], [])

    def test_a_rule_written_in_another_case_still_blocks(self):
        if not self.insensitive:
            self.skipTest("case-sensitive filesystem")
        data = self.rule("Config/Prod.yml")
        self.assertEqual(block.check(self.p, data, "Edit", {"file_path": "config/prod.yml"})[0], "deny")

    def test_paths_that_dont_exist_keep_their_case(self):
        self.assertEqual(block.rel(self.p, "Other/New.md"), "Other/New.md")
        self.assertEqual(block.rel(self.p, "config/prod.yml"), "config/prod.yml")


if __name__ == "__main__":
    unittest.main()
