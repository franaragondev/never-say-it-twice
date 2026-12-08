"""Every subprocess call that reads text decodes it as utf-8 with errors replaced: a project file in another
encoding (latin-1, byte 0xf3) must never raise UnicodeDecodeError, which fails open and loses the whole step.
Run: python3 -m unittest discover -s tests/unit"""
import ast
import glob
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "solution"))

from nsit import block  # noqa: E402


class SubprocessDecodingTest(unittest.TestCase):
    def test_every_text_subprocess_call_replaces_bad_bytes(self):
        strict = []
        for path in sorted(glob.glob(os.path.join(ROOT, "solution", "nsit", "*.py"))):
            with open(path, encoding="utf-8") as f:
                tree = ast.parse(f.read())
            for node in ast.walk(tree):
                f = node.func if isinstance(node, ast.Call) else None
                if not (isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) and f.value.id == "subprocess"):
                    continue
                kw = {k.arg: k.value for k in node.keywords}
                if "text" not in kw and "universal_newlines" not in kw and "encoding" not in kw:
                    continue
                enc, err = kw.get("encoding"), kw.get("errors")
                if not (isinstance(enc, ast.Constant) and enc.value == "utf-8"
                        and isinstance(err, ast.Constant) and err.value == "replace"):
                    if "text" in kw or "universal_newlines" in kw:
                        strict.append("%s:%d" % (os.path.relpath(path, ROOT), node.lineno))
        self.assertEqual(strict, [])

    def test_a_latin1_file_holding_a_kept_line_is_still_read_by_the_write_guard(self):
        with tempfile.TemporaryDirectory() as p:
            with open(os.path.join(p, "NOTAS.md"), "wb") as f:
                f.write("Migraci\u00f3n: no tocar.\n- Never edit generated/ by hand.\n".encode("latin-1"))
            self.assertTrue(block._holds(p, "NOTAS.md", [("r1", "- Never edit generated/ by hand.")], block=False))


if __name__ == "__main__":
    unittest.main()
