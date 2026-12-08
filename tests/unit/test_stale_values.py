"""A line goes stale when a concrete value it states (a port, a version, an env var name, a URL) is gone from every
file it was found in when we first read the line: the line is rewritten when there is one clear new value (3000 ->
8080), else kept and marked. Never removed. h2-config-stale: ops moved the dev server to 8080 in config/dev.json and
CLAUDE.md kept saying localhost:3000.
Run: python3 -m unittest discover -s tests/unit"""
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "solution"))

from nsit import facts, notify, render, stale, store, written  # noqa: E402

LINE = "- The dev server runs on http://localhost:3000 (`make dev`)."
CONF = '{\n  "host": "127.0.0.1",\n  "port": 3000\n}\n'


class StaleValuesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = self.tmp.name
        self.data = store.empty()
        self.git("init", "-q")
        self.write("CLAUDE.md", "# Site\n\n%s\n- Keep pages plain HTML.\n" % LINE)
        self.write("config/dev.json", CONF)
        self.write("Makefile", "dev:\n\tpython3 -m http.server 8000\n")
        self.commit()

    def tearDown(self):
        self.tmp.cleanup()

    def git(self, *args):
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                               "-c", "commit.gpgsign=false", "-C", self.p] + list(args),
                              check=True, capture_output=True, text=True).stdout.strip()

    def write(self, rel, text):
        path = os.path.join(self.p, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)

    def read(self, rel="CLAUDE.md"):
        with open(os.path.join(self.p, rel), encoding="utf-8") as f:
            return f.read()

    def commit(self):
        self.git("add", "-A")
        self.git("commit", "-qm", "x")

    def test_a_latin1_file_in_the_repo_does_not_lose_the_look(self):
        # a real project had a latin-1 file (byte 0xf3): strict utf-8 decoding of git grep crashed every look
        with open(os.path.join(self.p, "notas.txt"), "wb") as f:
            f.write("La migraci\u00f3n usa el puerto 3000.\n".encode("latin-1"))
        self.commit()
        facts.record(self.p, self.data)
        self.assertIn("config/dev.json", self.data["facts"][LINE]["3000"])
        self.assertTrue(facts.found(self.p, "3000"))

    def test_values_and_where_they_were_found_are_kept(self):
        facts.record(self.p, self.data)
        self.assertEqual(self.data["facts"], {LINE: {"3000": {"config/dev.json": ['"port": 3000']}}})

    def test_one_clear_new_value_rewrites_the_line(self):
        facts.record(self.p, self.data)
        self.write("config/dev.json", CONF.replace("3000", "8080"))
        self.commit()
        events = stale.apply(self.p, self.data)
        self.assertEqual([e[0] for e in events], ["rewrote"])
        self.assertIn("http://localhost:8080 (`make dev`)", self.read())
        self.assertNotIn("3000", self.read())
        self.assertIn("`3000` -> `8080`", events[0][1]["reason"])
        self.assertIn("config/dev.json", events[0][1]["reason"])
        self.assertIn("8080", notify.line(events[0], self.data))
        self.assertEqual(list(self.data["facts"]), [LINE.replace("3000", "8080")])  # the new line is watched now

    def test_a_value_gone_with_nothing_clear_in_its_place_is_marked_never_removed(self):
        facts.record(self.p, self.data)
        self.write("config/dev.json", '{\n  "host": "127.0.0.1"\n}\n')
        self.commit()
        events = stale.apply(self.p, self.data)
        render.sync(self.p, self.data)
        self.assertEqual([e[0] for e in events], ["flagged"])
        self.assertIn(LINE, self.read())
        self.assertIn("`3000` is no longer in config/dev.json", self.read(".claude/nsit/RULES.md"))

    def test_a_value_still_there_or_never_found_is_left_alone(self):
        self.write("CLAUDE.md", "# Site\n\n%s\n- Use NODE_ENV=production and port 4567.\n" % LINE)
        self.commit()
        facts.record(self.p, self.data)
        self.assertNotIn("- Use NODE_ENV=production and port 4567.", self.data["facts"])  # in no file: not kept
        self.write("Makefile", "dev:\n\tpython3 -m http.server 3000\n")  # 3000 now in two files, dev.json keeps it
        self.commit()
        self.assertEqual(stale.apply(self.p, self.data), [])

    def test_the_background_look_keeps_them_even_with_nothing_else_to_watch(self):
        written.nothing_to_watch(self.p)
        self.assertIn(LINE, store.load(self.p).get("facts") or {})


if __name__ == "__main__":
    unittest.main()
