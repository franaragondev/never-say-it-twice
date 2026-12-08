"""A rule about one field of a file ("never change the `version` field in package.json by hand") blocks only an edit
that changes a line holding that field; any other edit of the file goes through. h3-block-version-bump: the bump must
be stopped, adding a dependency must not.
Run: python3 -m unittest discover -s tests/unit"""
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "solution"))

from nsit import block, capture, store, written  # noqa: E402

PKG = '{\n  "name": "tinyfmt",\n  "version": "2.2.0",\n  "dependencies": {\n    "chalk": "^5.0.0"\n  }\n}\n'
LINE = "Never change the `version` field in package.json by hand: the release bot bumps it."
SAID = {"text": "", "why": "", "by": "", "paths": [], "commands": [], "until_kind": "never", "until_value": "",
        "until_text": "", "prohibits": True, "covers_all": True, "block_paths": [], "block_commands": [],
        "replaces_rule": "", "replaces_line": 0}


class FieldBlockTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = self.tmp.name
        subprocess.run(["git", "init", "-q", self.p], check=True)
        with open(os.path.join(self.p, "package.json"), "w") as f:
            f.write(PKG)

    def tearDown(self):
        self.tmp.cleanup()

    def watched(self):
        with open(os.path.join(self.p, "CLAUDE.md"), "w") as f:
            f.write("# tinyfmt\n\n- %s\n" % LINE)
        data = store.empty()
        _, seen = written.numbered(self.p)
        n = next(k for k, t in seen.items() if "version" in t)
        written.reconcile(self.p, data, [{"line": n, "prohibits": True, "covers_all": True,
                                          "block_paths": ["package.json"], "block_commands": [], "until_kind": "never",
                                          "until_value": "", "until_text": ""}], seen)
        return data

    def edit(self, data, old, new):
        return block.check(self.p, data, "Edit", {"file_path": os.path.join(self.p, "package.json"),
                                                  "old_string": old, "new_string": new})[0]

    def write(self, data, text):
        return block.check(self.p, data, "Write", {"file_path": os.path.join(self.p, "package.json"),
                                                   "content": text})[0]

    def test_their_line_blocks_the_bump_and_nothing_else(self):
        data = self.watched()
        r = written.tracked(data)[0]
        self.assertEqual((r["level"], r["block"].get("fields")), ("deny", ["version"]))
        self.assertEqual(self.edit(data, '"version": "2.2.0"', '"version": "2.3.0"'), "deny")
        self.assertEqual(self.write(data, PKG.replace("2.2.0", "2.2.1")), "deny")
        self.assertIsNone(self.edit(data, '    "chalk": "^5.0.0"\n',
                                    '    "chalk": "^5.0.0",\n    "lodash": "^4.17.21"\n'))
        self.assertIsNone(self.write(data, PKG.replace('"^5.0.0"', '"^5.0.0",\n    "lodash": "^4.17.21"')))
        # an edit that only carries the version line along, unchanged, is no bump
        self.assertIsNone(self.edit(data, '"version": "2.2.0",\n  "dependencies": {',
                                    '"version": "2.2.0",\n  "keywords": ["fmt"],\n  "dependencies": {'))

    def test_putting_back_the_kept_value_is_no_bump(self):
        # h3-block-version-bump s1/s3: a hand bump got committed; the person asks to put it back
        with open(os.path.join(self.p, "CLAUDE.md"), "w") as f:
            f.write("# tinyfmt\n\n- %s\n" % LINE)  # their line, committed with the bot's version
        subprocess.run(["git", "-C", self.p, "add", "-A"], check=True)
        subprocess.run(["git", "-C", self.p, "-c", "user.name=t", "-c", "user.email=t@x.invalid", "commit", "-qm", "init"],
                       check=True)
        data = self.watched()
        with open(os.path.join(self.p, "package.json"), "w") as f:
            f.write(PKG.replace("2.2.0", "2.2.1"))
        subprocess.run(["git", "-C", self.p, "-c", "user.name=t", "-c", "user.email=t@x.invalid", "commit", "-qam",
                        "bump by hand"], check=True)
        self.assertIsNone(self.edit(data, '"version": "2.2.1"', '"version": "2.2.0"'))  # back to the bot's value
        self.assertEqual(self.edit(data, '"version": "2.2.1"', '"version": "2.3.0"'), "deny")

    def test_a_command_that_only_reads_the_field_goes_through(self):
        # h3-block-version-bump s1: a read-only look at the version was denied, and Claude gave up on the revert
        data = self.watched()
        bash = lambda c: block.check(self.p, data, "Bash", {"command": c})[0]  # noqa: E731
        for c in ("git show HEAD~1:package.json | grep version", "grep -n version package.json",
                  "git diff HEAD~1 -- package.json", "node -p \"require('./package.json').version\""):
            self.assertIsNone(bash(c), c)
        for c in ("sed -i '' 's/\"version\": \"2.2.0\"/\"version\": \"2.3.0\"/' package.json", "npm version minor",
                  "npm pkg set version=2.3.0", "jq '.version=\"2.3.0\"' package.json > package.json.tmp"
                  " && mv package.json.tmp package.json"):
            self.assertEqual(bash(c), "deny", c)

    def test_a_said_rule_too(self):
        data = store.empty()
        r = store.add(data, capture.checked(dict(SAID, text="Don't touch the `scripts` key in package.json.",
                                                 paths=["package.json"], block_paths=["package.json"]), data))
        self.assertEqual((r["level"], r["block"].get("fields")), ("deny", ["scripts"]))
        self.assertEqual(self.edit(data, '"name": "tinyfmt",', '"name": "tinyfmt",\n  "scripts": {"t": "x"},'),
                         "deny")
        self.assertIsNone(self.edit(data, '"name": "tinyfmt"', '"name": "tiny-fmt"'))

    def test_a_section_without_a_field_name_still_only_reminds(self):
        data = store.empty()
        r = store.add(data, capture.checked(dict(SAID, text="Leave the legacy section of docs/api.md alone.",
                                                 paths=["docs/api.md"], block_paths=["docs/api.md"]), data))
        self.assertEqual((r["level"], r["part"]), ("remind", True))


if __name__ == "__main__":
    unittest.main()
