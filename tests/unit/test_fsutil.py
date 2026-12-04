"""Tests for atomic writes. Run: python3 -m unittest discover -s tests/unit"""
import os
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "solution"))

from nsit import fsutil, render, store  # noqa: E402


class WriteAtomicTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, "CLAUDE.md")
        with open(self.path, "w") as f:
            f.write("# Mine\n")

    def tearDown(self):
        self.tmp.cleanup()

    def read(self, path=None):
        with open(path or self.path) as f:
            return f.read()

    def test_crash_before_the_swap_leaves_the_old_file_whole(self):
        with mock.patch("os.replace", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                fsutil.write_atomic(self.path, "# Mine\n\nhalf")
        self.assertEqual(self.read(), "# Mine\n")
        self.assertEqual(os.listdir(self.tmp.name), ["CLAUDE.md"])  # no temp file left behind

    def test_crash_while_rendering_claude_md_leaves_it_whole(self):
        data = store.empty()
        store.add(data, {"text": "Use pnpm.", "why": "lockfile"})
        with mock.patch("os.replace", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                render.render(self.tmp.name, data)
        self.assertEqual(self.read(), "# Mine\n")

    def test_permissions_are_kept(self):
        os.chmod(self.path, 0o640)
        fsutil.write_atomic(self.path, "new\n")
        self.assertEqual(os.stat(self.path).st_mode & 0o777, 0o640)

    def test_a_symlinked_claude_md_stays_a_symlink(self):
        real = os.path.join(self.tmp.name, "AGENTS.md")
        os.rename(self.path, real)
        os.symlink("AGENTS.md", self.path)
        fsutil.write_atomic(self.path, "new\n")
        self.assertTrue(os.path.islink(self.path))
        self.assertEqual(self.read(real), "new\n")

    def test_a_new_file_and_folder_are_created(self):
        path = os.path.join(self.tmp.name, ".claude", "rules", "nsit-x.md")
        fsutil.write_atomic(path, "x\n")
        self.assertEqual(self.read(path), "x\n")


if __name__ == "__main__":
    unittest.main()
