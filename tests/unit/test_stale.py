"""Tests for the stale-reference check. Run: python3 -m unittest discover -s tests/unit"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "solution"))

from nsit import render, stale, store  # noqa: E402

PKG = {"scripts": {"test": "node t.js", "lint": "eslint ."}}


class StaleTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = self.tmp.name
        self.data = store.empty()

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, rel, text):
        path = os.path.join(self.p, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text if isinstance(text, str) else json.dumps(text))

    def read(self, rel="CLAUDE.md"):
        with open(os.path.join(self.p, rel), encoding="utf-8") as f:
            return f.read()

    def git(self, *args):
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                               "-c", "commit.gpgsign=false", "-C", self.p] + list(args),
                              check=True, capture_output=True, text=True).stdout.strip()

    def repo(self, claude, files):
        self.git("init", "-q")
        self.write("CLAUDE.md", claude)
        for rel, text in files.items():
            self.write(rel, text)
        self.git("add", "-A")
        self.git("commit", "-qm", "start")

    def commit(self, msg):
        self.git("add", "-A")
        self.git("commit", "-qm", msg)
        return self.git("rev-parse", "--short", "HEAD")

    def test_a_removed_script_removes_the_line_with_why(self):
        self.repo("# Shop\n- Lint with `npm run lint`.\n- Be nice.\n", {"package.json": PKG})
        self.write("package.json", {"scripts": {"test": "node t.js"}})
        sha = self.commit("drop eslint")
        events = stale.apply(self.p, self.data)
        render.sync(self.p, self.data)
        self.assertEqual(self.read(), "# Shop\n- Be nice.\n")
        self.assertEqual(events[0][0], "retired")
        self.assertIn("`npm run lint` is no longer a script in package.json (removed in %s" % sha,
                      self.read(".claude/nsit/RULES.md"))

    def test_a_deleted_path_removes_the_line_and_names_the_commit(self):
        self.repo("- Deploy with `scripts/deploy.sh`.\n- Be nice.\n", {"scripts/deploy.sh": "echo"})
        self.git("rm", "-q", "scripts/deploy.sh")
        sha = self.commit("drop deploy script")
        events = stale.apply(self.p, self.data)
        self.assertEqual(self.read(), "- Be nice.\n")
        self.assertIn("`scripts/deploy.sh` was deleted in %s" % sha, events[0][1]["reason"])

    def test_a_renamed_path_rewrites_the_line(self):
        self.repo("- Deploy with `scripts/deploy.sh`.\n", {"scripts/deploy.sh": "echo deploy"})
        os.makedirs(os.path.join(self.p, "tools"))
        self.git("mv", "scripts/deploy.sh", "tools/deploy.sh")
        self.commit("move")
        events = stale.apply(self.p, self.data)
        self.assertEqual(self.read(), "- Deploy with `tools/deploy.sh`.\n")
        self.assertEqual(events[0][0], "rewrote")
        render.sync(self.p, self.data)
        self.assertIn("now: Deploy with `tools/deploy.sh`.", self.read(".claude/nsit/RULES.md"))

    def test_a_renamed_path_is_rewritten_even_when_the_line_names_live_ones(self):
        self.repo("- Release: bump `VERSION` in tidyup.py, then run `scripts/release.sh`.\n",
                  {"tidyup.py": "VERSION = 1", "scripts/release.sh": "echo release", "scripts/lint.sh": "echo"})
        os.makedirs(os.path.join(self.p, "ops"))
        self.git("mv", "scripts/release.sh", "ops/release.sh")
        self.commit("move")
        events = stale.apply(self.p, self.data)
        self.assertEqual(self.read(), "- Release: bump `VERSION` in tidyup.py, then run `ops/release.sh`.\n")
        self.assertEqual(events[0][0], "rewrote")

    def test_a_moved_folder_rewrites_the_line(self):
        self.repo("- Docs live in docs/guides/.\n", {"docs/guides/a.md": "a", "docs/guides/b.md": "b"})
        self.git("mv", "docs/guides", "handbook")
        self.commit("move docs")
        stale.apply(self.p, self.data)
        self.assertEqual(self.read(), "- Docs live in handbook/.\n")

    def test_a_line_that_is_only_partly_stale_is_flagged_not_touched(self):
        claude = "- Run `npm test`, then `scripts/deploy.sh`.\n"
        self.repo(claude, {"scripts/deploy.sh": "echo", "package.json": PKG})
        self.git("rm", "-q", "scripts/deploy.sh")
        self.commit("drop")
        events = stale.apply(self.p, self.data)
        self.assertEqual(self.read(), claude)
        self.assertEqual(events[0][0], "flagged")

    def test_a_code_block_line_is_only_flagged(self):
        claude = "```\nnpm run lint\n```\n"
        self.repo(claude, {"package.json": {"scripts": {"test": "x"}}})
        self.assertEqual([e[0] for e in stale.apply(self.p, self.data)], ["flagged"])
        self.assertEqual(self.read(), claude)

    def test_a_path_git_never_had_is_not_stale(self):
        claude = "- Build output goes to dist/app.js, and/or build/.\n"
        self.repo(claude, {})
        self.assertEqual(stale.apply(self.p, self.data), [])
        self.assertEqual(self.read(), claude)

    def test_without_git_paths_are_left_alone_but_scripts_are_checked(self):
        self.write("CLAUDE.md", "- Deploy with `scripts/deploy.sh`.\n- Lint with `npm run lint`.\n")
        self.write("package.json", {"scripts": {"test": "x"}})
        stale.apply(self.p, self.data)
        self.assertEqual(self.read(), "- Deploy with `scripts/deploy.sh`.\n")

    def test_our_rule_follows_a_renamed_file_and_ends_with_a_deleted_one(self):
        self.repo("", {"src/legacy.js": "1", "src/gone.js": "2"})
        moved = store.add(self.data, {"text": "Don't edit src/legacy.js by hand.", "where": {"paths": ["src/legacy.js"]}})
        dead = store.add(self.data, {"text": "Leave src/gone.js alone.", "where": {"paths": ["src/gone.js"]},
                                     "block": {"paths": ["src/gone.js"]}})
        self.git("mv", "src/legacy.js", "src/old.js")
        self.git("rm", "-q", "src/gone.js")
        self.commit("cleanup")
        events = stale.apply(self.p, self.data)
        self.assertEqual(moved["where"]["paths"], ["src/old.js"])
        self.assertEqual(moved["text"], "Don't edit src/old.js by hand.")
        self.assertEqual(dead["status"], "ended")
        self.assertIn("was deleted in", dead["ended"]["reason"])
        self.assertEqual(sorted(e[0] for e in events), ["ended", "moved"])

    def test_paths_in_skips_what_isnt_a_project_path(self):
        self.assertEqual(stale.paths_in("See https://x.io/a/b, /etc/hosts, ~/x/y, src/*.js, @scope/pkg, "
                                        "<dir>/x, ../up/x, v1.2 and `node ./scripts/b.mjs` or README.md."),
                         ["scripts/b.mjs", "README.md"])


if __name__ == "__main__":
    unittest.main()
