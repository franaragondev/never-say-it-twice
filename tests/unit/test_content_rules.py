"""Content rules: "dont use moment, we use date-fns", "no lodash", "never call console.log in src/" block the code that
uses them, scoped tight. Run: python3 -m unittest discover -s tests/unit"""
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "solution"))

from nsit import block, capture, store  # noqa: E402

BASE = {"why": "", "by": "", "paths": [], "commands": [], "until_kind": "never", "until_value": "", "until_text": "",
        "prohibits": True, "covers_all": True, "block_paths": [], "block_commands": [], "replaces_rule": "",
        "same_subject": False, "replaces_line": 0}
MOMENT = dict(BASE, text="Don't use moment; use date-fns.", why="we use date-fns", block_content=["moment"])
LODASH = dict(BASE, text="Don't use lodash.", block_content=["lodash"])
CONSOLE = dict(BASE, text="Never call console.log in src/.", paths=["src/**"], block_paths=["src/**"],
               block_content=["console.log"])


class ContentRuleTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = self.tmp.name
        for d in ("src", "lib", "docs"):
            os.makedirs(os.path.join(self.p, d))
        self.data = store.empty()

    def tearDown(self):
        self.tmp.cleanup()

    def keep(self, raw, said):
        rules, refused = capture._grounded([raw], self.data, "Ana", {}, said, "", said)
        for r in rules:
            store.add(self.data, r)
        return rules

    def edit(self, path, new, old=""):
        return block.check(self.p, self.data, "Edit", {"file_path": os.path.join(self.p, path), "old_string": old,
                                                        "new_string": new})

    def test_only_new_uses_are_blocked_never_the_ones_already_there(self):
        # ho-python: "never float for money" denied a rewrite of report.py that kept its old float sum, reflowed
        FLOAT = dict(BASE, text="Never use float for money.", paths=["billing/**"], block_content=["float"])
        os.makedirs(os.path.join(self.p, "billing"))
        old = ('def total(path):\n    with open(path) as f:\n'
               '        return sum(float(row["amount"]) for row in csv.DictReader(f))\n')
        with open(os.path.join(self.p, "billing", "report.py"), "w") as f:
            f.write(old)
        self.keep(FLOAT, "never float for money")
        reflowed = ('def total(path, since=None):\n    with open(path) as f:\n        return sum(\n'
                    '            float(row["amount"])\n            for row in csv.DictReader(f)\n'
                    '            if since is None or row["date"] >= since\n        )\n')
        write = lambda text: block.check(self.p, self.data, "Write", {
            "file_path": os.path.join(self.p, "billing", "report.py"), "content": text})
        self.assertIsNone(write(reflowed)[0])  # the same one use, on a line of its own now
        self.assertIsNone(self.edit("billing/report.py", '        return sum(float(row["amount"]) for row in rows)',
                                    '        return sum(float(row["amount"]) for row in csv.DictReader(f))')[0])
        self.assertEqual(write(reflowed + "\ndef fee(x):\n    return float(x) * 0.2\n")[0], "deny")  # one more
        self.assertEqual(self.edit("billing/report.py", "x = float(y)\nz = float(w)", "x = float(y)")[0], "deny")

    def test_dont_migrate_the_existing_code_is_never_a_block_on_the_whole_file(self):
        # ho-python: "Priya will migrate the existing float code, leave it" became a deny on all of billing/money.py,
        # and adding apply_discount there was refused
        for text in ("Do not change the existing money code in billing/money.py.",
                     "Don't migrate or rewrite the existing helpers in billing/money.py.",
                     "No toques el código existente de billing/money.py."):
            data = store.empty()
            r = capture.checked(dict(BASE, text=text, paths=["billing/money.py"], block_paths=["billing/money.py"]),
                                data)
            self.assertEqual((r["level"], r["part"]), ("remind", True), text)
        whole = capture.checked(dict(BASE, text="Never edit billing/money.py.", block_paths=["billing/money.py"]),
                                store.empty())
        self.assertEqual(whole["level"], "deny")  # the whole file, said so: still denied

    def bash(self, command):
        return block.check(self.p, self.data, "Bash", {"command": command})

    def test_dont_use_moment_blocks_its_import_call_and_install_and_names_rule_why_and_line(self):
        r = self.keep(MOMENT, "dont use moment, we use date-fns")[0]
        self.assertEqual((r["block"]["content"], r["level"], r["block"]["paths"]), (["moment"], "deny", []))
        decision, msg, _ = self.edit("src/dates.ts", 'import moment from "moment";\nexport const f = (d) => d;')
        self.assertEqual(decision, "deny")
        self.assertIn("r1", msg)
        self.assertIn("we use date-fns", msg)
        self.assertIn('import moment from "moment";', msg)
        self.assertEqual(self.edit("src/a.js", "const m = require('moment')")[0], "deny")
        self.assertEqual(self.edit("src/a.js", "const when = moment(d).format('DD/MM')")[0], "deny")
        self.assertEqual(self.bash("pnpm add moment")[0], "deny")
        self.assertEqual(self.bash("npm install --save moment@2.30.1")[0], "deny")

    def test_what_only_looks_like_moment_is_left_alone(self):
        self.keep(MOMENT, "dont use moment, we use date-fns")
        for path, new, old in [
                ("src/a.ts", 'import tz from "moment-timezone";', ""),          # another package
                ("src/a.ts", 'const label = "a moment ago";', ""),             # a word in a string
                ("src/a.ts", "// we dropped moment(d) for date-fns", ""),      # a comment
                ("src/a.py", "# moment(x) used to live here", ""),
                ("docs/dates.md", 'Use `import moment from "moment"` no more.', ""),  # a doc file
                ("src/a.ts", "export const f = 1;", 'import moment from "moment";\nexport const f = 1;'),  # removed
                ("src/a.ts", 'import { format } from "date-fns";', "")]:
            self.assertIsNone(self.edit(path, new, old)[0], (path, new))
        self.assertIsNone(self.bash("npm i moment-timezone")[0])
        self.assertIsNone(self.bash("pnpm add date-fns")[0])
        with open(os.path.join(self.p, "src", "old.ts"), "w") as f:
            f.write('import moment from "moment";\n')  # already there: a Write that keeps it adds nothing
        self.assertIsNone(block.check(self.p, self.data, "Write", {"file_path": os.path.join(self.p, "src", "old.ts"),
                                                                   "content": 'import moment from "moment";\n// ok\n'})[0])

    def test_no_lodash_blocks_imports_of_it_and_its_subpaths_only(self):
        self.keep(LODASH, "no lodash")
        self.assertEqual(self.edit("lib/x.js", "import _ from 'lodash';")[0], "deny")
        self.assertEqual(self.edit("lib/x.js", "import fp from 'lodash/fp';")[0], "deny")
        self.assertEqual(self.edit("lib/x.py", "from lodash import chunk")[0], "deny")
        self.assertIsNone(self.edit("lib/x.js", "import x from 'lodash-es-helpers';")[0])
        self.assertEqual(self.bash("yarn add lodash")[0], "deny")

    def test_console_log_in_src_blocks_the_call_there_only_never_the_folder(self):
        r = self.keep(CONSOLE, "never call console.log in src/")[0]
        self.assertEqual((r["block"]["paths"], r["where"]["paths"]), ([], ["src/**"]))  # the folder stays editable
        self.assertEqual(self.edit("src/a.ts", '  console.log("x", y);')[0], "deny")
        self.assertIsNone(self.edit("src/a.ts", "export const y = 2;")[0])
        self.assertIsNone(self.edit("lib/a.ts", '  console.log("x");')[0])  # outside its paths
        self.assertIsNone(self.edit("src/a.ts", "  // console.log(x)")[0])

    def test_a_name_the_person_never_said_is_dropped(self):
        r = self.keep(dict(MOMENT, block_content=["moment", "dayjs"]), "dont use moment, we use date-fns")[0]
        self.assertEqual(r["block"]["content"], ["moment"])


if __name__ == "__main__":
    unittest.main()
