"""A project path with spaces, a quote and a non-ASCII letter: absolute paths still block, in every shell
quoting and in either Unicode form macOS may hand us. Run: python3 -m unittest discover -s tests/unit"""
import os
import shlex
import sys
import tempfile
import unicodedata
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "solution"))

from nsit import block, store  # noqa: E402


class OddPathTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = os.path.join(self.tmp.name, "proj with sp'ace ñ")
        os.makedirs(os.path.join(self.p, "config"))
        with open(os.path.join(self.p, "config", "prod.yml"), "w") as f:
            f.write("debug: false\n")
        with store.update(self.p) as d:
            store.add(d, {"text": "Leave config/prod.yml alone.", "why": "the deploy writes it", "by": "Kofi",
                          "level": "deny", "block": {"paths": ["config/prod.yml"]}})
        self.data = store.load(self.p)
        self.file = os.path.join(self.p, "config", "prod.yml")

    def tearDown(self):
        self.tmp.cleanup()

    def decide(self, tool, ti):
        return block.check(self.p, self.data, tool, ti)[0]

    def test_absolute_paths_block_in_every_quoting_and_unicode_form(self):
        nfd, nfc = unicodedata.normalize("NFD", self.file), unicodedata.normalize("NFC", self.file)
        q = shlex.quote
        cases = [("Edit", {"file_path": self.file}), ("Edit", {"file_path": nfd}), ("Write", {"file_path": nfc}),
                 ("Bash", {"command": "sed -i '' s/false/true/ %s" % q(self.file)}),
                 ("Bash", {"command": 'sed -i "" s/false/true/ "%s"' % self.file}),
                 ("Bash", {"command": "sed -i '' s/a/b/ " + self.file.replace(" ", "\\ ").replace("'", "\\'")}),
                 ("Bash", {"command": "echo 'debug: true' > %s" % q(nfd)}),
                 ("Bash", {"command": "cd %s && rm config/prod.yml" % q(self.p)}),
                 ("Bash", {"command": "rm %s/config/*.yml" % q(self.p)}),
                 ("Bash", {"command": "rm -r %s" % q(os.path.join(self.p, "config"))}),
                 ("Bash", {"command": "rm -r %s" % q(unicodedata.normalize("NFD", os.path.join(self.p, "config")))})]
        self.assertEqual([c for c in cases if self.decide(*c) != "deny"], [])

    def test_other_files_there_are_fine(self):
        other = os.path.join(self.p, "config", "dev.yml")
        cases = [("Edit", {"file_path": other}), ("Bash", {"command": "echo x > %s" % shlex.quote(other)}),
                 ("Bash", {"command": "python3 -c 'print(1)' > %s" % shlex.quote(other)})]
        self.assertEqual([c for c in cases if self.decide(*c) is not None], [])


if __name__ == "__main__":
    unittest.main()
