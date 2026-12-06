"""A file with Windows line ends keeps them when we write to it. Run: python3 -m unittest discover -s tests/unit"""
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "solution"))

from nsit import claudemd, fsutil, handedits, render, store  # noqa: E402

TEAM = b"# Shop\r\n\r\n- Run tests with `npm test`.\r\n- Keep PRs small.\r\n"


class CrlfTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = self.tmp.name
        self.md = os.path.join(self.p, "CLAUDE.md")

    def tearDown(self):
        self.tmp.cleanup()

    def raw(self, path=None):
        with open(path or self.md, "rb") as f:
            return f.read()

    def assertCrlf(self, raw):
        self.assertEqual(raw.count(b"\n"), raw.count(b"\r\n"), raw)

    def test_our_block_in_a_crlf_claude_md_keeps_crlf(self):
        with open(self.md, "wb") as f:
            f.write(TEAM)
        data = store.empty()
        store.add(data, {"text": "Use pnpm, not npm."})
        render.sync(self.p, data)
        raw = self.raw()
        self.assertTrue(raw.startswith(TEAM), raw)
        self.assertIn(b"Use pnpm, not npm.", raw)
        self.assertCrlf(raw)
        self.assertEqual(handedits.absorb(self.p, data, render.START, render.END), [])  # not taken for a hand edit
        render.sync(self.p, data)
        self.assertEqual(self.raw(), raw)

    def test_a_retired_line_leaves_the_rest_crlf(self):
        with open(self.md, "wb") as f:
            f.write(TEAM)
        claudemd.retire_line(self.p, store.empty(), 3, "- Run tests with `npm test`.", "replaced")
        self.assertEqual(self.raw(), b"# Shop\r\n\r\n- Keep PRs small.\r\n")

    def test_lf_files_and_new_files_stay_lf(self):
        with open(self.md, "wb") as f:
            f.write(TEAM.replace(b"\r\n", b"\n"))
        fsutil.write_atomic(self.md, "# Shop\n- one\n")
        self.assertEqual(self.raw(), b"# Shop\n- one\n")
        new = os.path.join(self.p, "new.md")
        fsutil.write_atomic(new, "a\nb\n")
        self.assertEqual(self.raw(new), b"a\nb\n")


if __name__ == "__main__":
    unittest.main()
