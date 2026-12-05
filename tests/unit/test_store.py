"""Tests for the ledger. Run: python3 -m unittest discover -s tests/unit"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "solution"))

from nsit import store  # noqa: E402

FREEZE = {
    "text": "Leave pages/pricing.html alone.",
    "why": "the redesign branch rewrites it; edits on main conflict",
    "by": "Marina",
    "session": "1a2b3c4d5e6f",
    "where": {"paths": ["pages/pricing.html"]},
    "until": {"kind": "branch-merged", "value": "redesign", "text": "branch redesign merged"},
    "block": {"paths": ["pages/pricing.html"]},
}


class StoreTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.project = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def test_missing_ledger_is_empty(self):
        self.assertEqual(store.load(self.project), store.empty())

    def test_add_fills_every_field(self):
        data = store.empty()
        r = store.add(data, FREEZE, date="2026-12-04")
        self.assertEqual(r["id"], "r1")
        self.assertEqual(r["session"], "1a2b3c4d")
        self.assertEqual(r["date"], "2026-12-04")
        self.assertEqual(r["status"], "active")
        self.assertEqual(r["level"], "advise")
        self.assertEqual(r["where"]["commands"], [])
        self.assertEqual(store.add(data, {"text": "Use pnpm."})["id"], "r2")

    def test_same_words_update_instead_of_duplicating(self):
        data = store.empty()
        store.add(data, FREEZE)
        again = store.add(data, {"text": "leave pages/pricing.html ALONE", "why": "Marina said so again"})
        self.assertEqual(again["id"], "r1")
        self.assertEqual(len(data["rules"]), 1)
        self.assertEqual(again["why"], "Marina said so again")
        self.assertEqual(again["until"]["kind"], "branch-merged")  # defaults don't wipe old values
        self.assertEqual(again["by"], "Marina")

    def test_replaces_retires_the_old_rule(self):
        data = store.empty()
        store.add(data, {"text": "Run tests with npm test."})
        new = store.add(data, {"text": "Run tests with pnpm test.", "replaces": "r1"}, date="2026-12-05")
        old = store.find(data, "r1")
        self.assertEqual(old["status"], "replaced")
        self.assertEqual(old["replaced_by"], new["id"])
        self.assertEqual(old["ended"], {"date": "2026-12-05", "reason": "replaced by r2"})
        self.assertEqual([r["id"] for r in store.active(data)], ["r2"])

    def test_end_keeps_history(self):
        data = store.empty()
        store.add(data, FREEZE)
        store.end(data, "r1", "branch redesign merged", date="2026-12-06")
        self.assertEqual(store.active(data), [])
        self.assertEqual(store.find(data, "r1")["ended"]["reason"], "branch redesign merged")
        self.assertIsNone(store.end(data, "r1", "again"))

    def test_empty_text_is_refused(self):
        with self.assertRaises(ValueError):
            store.add(store.empty(), {"text": "  "})

    def test_update_saves_and_ignores_its_own_files(self):
        with store.update(self.project) as data:
            store.add(data, FREEZE)
        with open(store.ledger_path(self.project), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["rules"][0]["by"], "Marina")
        folder = os.path.dirname(store.ledger_path(self.project))
        with open(os.path.join(folder, ".gitignore"), encoding="utf-8") as f:
            self.assertIn(".lock", f.read())
        self.assertEqual([n for n in os.listdir(folder) if n.endswith(".tmp")], [])

    def test_broken_ledger_is_kept_aside(self):
        path = store.ledger_path(self.project)
        os.makedirs(os.path.dirname(path))
        with open(path, "w") as f:
            f.write("{not json")
        data = store.load(self.project)
        self.assertEqual(data["rules"], [])
        kept = [n for n in os.listdir(os.path.dirname(path)) if ".broken-" in n]
        self.assertEqual(len(kept), 1)
        self.assertEqual(data["recovered"]["from"], kept[0])  # and nothing renders over its files meanwhile

    def test_two_sessions_writing_at_once_lose_nothing(self):
        code = (
            "import sys; sys.path.insert(0, sys.argv[1]); from nsit import store\n"
            "for i in range(15):\n"
            "    with store.update(sys.argv[2]) as d: store.add(d, {'text': sys.argv[3] + str(i)})\n"
        )
        procs = [subprocess.Popen([sys.executable, "-c", code, os.path.join(ROOT, "solution"),
                                   self.project, name]) for name in ("a", "b")]
        for p in procs:
            self.assertEqual(p.wait(), 0)
        data = store.load(self.project)
        self.assertEqual(len(data["rules"]), 30)
        self.assertEqual(len({r["id"] for r in data["rules"]}), 30)


if __name__ == "__main__":
    unittest.main()
