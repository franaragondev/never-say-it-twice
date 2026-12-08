"""A rule that names part of a file (a field, a section) or what the file holds ("free of npm dependencies") forbids
part of it: editing the file is the moment to remind, never a deny of every edit, even when the model says it covers
all of it or the line says "by hand". Holdout 3: "never change the `version` field in package.json by hand" blocked
every package.json edit, and "keep merge.js free of npm dependencies" blocked adding a flag to merge.js.
Run: python3 -m unittest discover -s tests/unit"""
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "solution"))

from nsit import block, capture, store, written  # noqa: E402

SAID = {"text": "", "why": "", "by": "", "paths": [], "commands": [], "until_kind": "never", "until_value": "",
        "until_text": "", "prohibits": True, "covers_all": True, "block_paths": [], "block_commands": [],
        "replaces_rule": "", "replaces_line": 0}


class PartNamedTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = self.tmp.name
        subprocess.run(["git", "init", "-q", self.p], check=True)

    def tearDown(self):
        self.tmp.cleanup()

    def line(self, text, block_paths):
        with open(os.path.join(self.p, "CLAUDE.md"), "w") as f:
            f.write("# x\n\n- %s\n" % text)
        for name in block_paths:
            open(os.path.join(self.p, name), "w").close()
        data = store.empty()
        _, seen = written.numbered(self.p)
        n = next(k for k, t in seen.items() if text in t)
        written.reconcile(self.p, data, [{"line": n, "prohibits": True, "covers_all": True, "block_paths": block_paths,
                                          "block_commands": [], "until_kind": "never", "until_value": "",
                                          "until_text": ""}], seen)
        return written.tracked(data), data

    def test_a_line_about_a_field_never_denies_the_whole_file(self):
        # a named field blocks only where it changes (test_field_block.py); other edits of the file go through
        rules, data = self.line("Never change the `version` field in package.json by hand: the release bot bumps it.",
                                ["package.json"])
        self.assertEqual([r["block"].get("fields") for r in rules], [["version"]])
        decision, _, _ = block.check(self.p, data, "Edit", {"file_path": os.path.join(self.p, "package.json"),
                                                            "old_string": "{", "new_string": "{ "})
        self.assertIsNone(decision)

    def test_a_line_about_what_a_file_holds_reminds(self):
        rules, data = self.line("Keep merge.js free of npm dependencies.", ["merge.js"])
        self.assertEqual([r.get("part") for r in rules], [True])
        for _ in range(3):  # adding a flag to merge.js is no break that climbs it to deny
            block.count(data, rules[0])
        self.assertNotEqual(rules[0]["level"], "deny")

    def test_a_whole_file_line_still_denies(self):
        rules, _ = self.line("Never edit schema.ts by hand, it is generated.", ["schema.ts"])
        self.assertEqual([r["level"] for r in rules], ["deny"])

    def test_said_rules_too(self):
        r = capture.checked(dict(SAID, text="Don't touch the `scripts` section of package.json.",
                                 paths=["package.json"], block_paths=["package.json"]), store.empty())
        self.assertEqual((r["level"], r["part"]), ("remind", True))
        r = capture.checked(dict(SAID, text="Leave package.json alone.", paths=["package.json"],
                                 block_paths=["package.json"]), store.empty())
        self.assertEqual(r["level"], "deny")


if __name__ == "__main__":
    unittest.main()
