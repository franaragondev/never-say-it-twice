"""The plugin promises python3 3.8+ (nsit-hook looks for one), and a judge's machine may have just that.
No 3.8 here, so every file the plugin ships is read as 3.8 would read it: parsed with feature_version=(3, 8),
then searched for what 3.8 parses but can't run (str.removeprefix, dict |, list[str], zoneinfo, ...).
Run: python3 -m unittest discover -s tests/unit"""
import ast
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SOLUTION = os.path.join(ROOT, "solution")

NEW_MODULES = {"zoneinfo": "3.9", "graphlib": "3.9", "tomllib": "3.11"}
NEW_ATTRS = {"removeprefix": "3.9", "removesuffix": "3.9", "is_relative_to": "3.9", "with_stem": "3.9",
             "waitstatus_to_exitcode": "3.9", "randbytes": "3.9", "lcm": "3.9", "to_thread": "3.9",
             "pairwise": "3.10", "bit_count": "3.10", "aiter": "3.10", "UTC": "3.11"}
NEW_NAMES = {"aiter": "3.10", "anext": "3.10", "ExceptionGroup": "3.11"}
NEW_KWARGS = {"strict": "3.10 (zip, realpath)", "root_dir": "3.10 (glob)", "dir_fd": None}
GENERICS = {"list", "dict", "tuple", "set", "frozenset", "type"}


def shipped():
    """Every Python file in solution/, .py or with a python shebang."""
    for d, dirs, files in os.walk(SOLUTION):
        dirs[:] = [x for x in dirs if x != "__pycache__"]
        for f in files:
            path = os.path.join(d, f)
            with open(path, encoding="utf-8", errors="replace") as fh:
                text = fh.read()
            if f.endswith(".py") or re.match(r"#!.*python", text):
                yield os.path.relpath(path, ROOT), text


def problems(src):
    """What a 3.8 interpreter could not parse or run in src, as ["L12: str.removeprefix is 3.9", ...]."""
    try:
        tree = ast.parse(src, feature_version=(3, 8))
    except SyntaxError as e:
        return ["L%s: %s" % (e.lineno, e.msg)]
    out = []
    lazy = any(isinstance(n, ast.ImportFrom) and n.module == "__future__" and
               any(a.name == "annotations" for a in n.names) for n in ast.walk(tree))
    annotations = set()
    if lazy:
        for n in ast.walk(tree):
            for a in ([getattr(n, "returns", None), getattr(n, "annotation", None)]):
                if a is not None:
                    annotations |= {id(x) for x in ast.walk(a)}
    lines = src.split("\n")
    for n in ast.walk(tree):
        at = "L%d: " % getattr(n, "lineno", 0)
        if isinstance(n, ast.Import):
            out += [at + "import %s is %s" % (a.name, NEW_MODULES[a.name.split(".")[0]])
                    for a in n.names if a.name.split(".")[0] in NEW_MODULES]
        elif isinstance(n, ast.ImportFrom) and (n.module or "").split(".")[0] in NEW_MODULES:
            out.append(at + "from %s is %s" % (n.module, NEW_MODULES[n.module.split(".")[0]]))
        elif isinstance(n, ast.Attribute) and n.attr == "cache" and isinstance(n.value, ast.Name) and \
                n.value.id == "functools":
            out.append(at + "functools.cache is 3.9")
        elif isinstance(n, ast.Attribute) and n.attr in NEW_ATTRS:
            out.append(at + ".%s is %s" % (n.attr, NEW_ATTRS[n.attr]))
        elif isinstance(n, ast.Name) and n.id in NEW_NAMES:
            out.append(at + "%s is %s" % (n.id, NEW_NAMES[n.id]))
        elif isinstance(n, ast.Call):
            out += [at + "%s= is %s" % (k.arg, NEW_KWARGS[k.arg]) for k in n.keywords
                    if NEW_KWARGS.get(k.arg)]
        elif isinstance(n, ast.Subscript) and isinstance(n.value, ast.Name) and n.value.id in GENERICS \
                and id(n) not in annotations:
            out.append(at + "%s[...] is 3.9" % n.value.id)
        elif isinstance(n, (ast.BinOp, ast.AugAssign)) and isinstance(n.op, ast.BitOr):
            sides = [n.left, n.right] if isinstance(n, ast.BinOp) else [n.value]
            if any(isinstance(s, (ast.Dict, ast.DictComp)) or
                   (isinstance(s, ast.Call) and isinstance(s.func, ast.Name) and s.func.id == "dict") for s in sides):
                out.append(at + "dict | is 3.9")
            if isinstance(n, ast.BinOp) and id(n) not in annotations and \
                    any(isinstance(s, ast.Constant) and s.value is None for s in sides):
                out.append(at + "X | None is 3.10")
        elif isinstance(n, (ast.With, ast.AsyncWith)) and len(n.items) > 1:
            last = n.items[-1].optional_vars or n.items[-1].context_expr  # what ends the header, before ":"
            after = lines[last.end_lineno - 1][last.end_col_offset:]
            if re.match(r"\s*(async\s+)?with\s*\(", lines[n.lineno - 1]) and re.match(r"\s*,?\s*\)", after):
                out.append(at + "with (a as x, b as y): is 3.9")
        elif isinstance(n, ast.JoinedStr):
            seg = ast.get_source_segment(src, n) or ""
            q = re.match(r"[a-zA-Z]*('''|\"\"\"|'|\")", seg)
            for v in n.values:
                inner = ast.get_source_segment(src, v.value) if isinstance(v, ast.FormattedValue) else None
                if q and inner and (q.group(1) in inner or "\\" in inner):
                    out.append(at + "a quote or backslash inside an f-string's braces is 3.12")
    return out


class RunsOnPython38Test(unittest.TestCase):
    def test_every_shipped_file_runs_on_python_38(self):
        found = ["%s %s" % (path, p) for path, src in shipped() for p in problems(src)]
        self.assertEqual(found, [])

    def test_the_check_sees_what_38_cannot_run(self):
        for src in ["match x:\n    case 1:\n        pass\n", "a = 'x'.removeprefix('y')\n", "a = {} | {}\n",
                    "d |= {'a': 1}\n", "a = list[str]\n", "def f(x: list[str]): pass\n", "import zoneinfo\n",
                    "from zoneinfo import ZoneInfo\n", "zip(a, b, strict=True)\n", "a = x | None\n",
                    "with (open('a') as f, open('b') as g):\n    pass\n", "a = f'{d['k']}'\n",
                    "import functools\n@functools.cache\ndef f(): pass\n"]:
            self.assertTrue(problems(src), src)

    def test_and_lets_through_what_38_runs(self):
        for src in ["from typing import List\na: List[str] = []\n", "(x := 1)\n", "def f(a, /, b): pass\n",
                    "from __future__ import annotations\ndef f(x: list[str]) -> int | None: pass\n",
                    "a = f'{d[0]}' + f\"{x['k']}\"\n", "with open('a') as f, open('b') as g:\n    pass\n",
                    "a = b | c\n", "a = 'x'.startswith('y')\n"]:
            self.assertEqual(problems(src), [], src)


if __name__ == "__main__":
    unittest.main()
