"""Bulk operations that reach a protected file are denied, with a message to leave that path out; the same
operations that don't reach it go ahead. Run: python3 -m unittest discover -s tests/unit"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "solution"))

from nsit import block, store  # noqa: E402


def git(p, *args):
    subprocess.run(["git", "-C", p, "-c", "user.name=t", "-c", "user.email=t@t", *args], check=True,
                   capture_output=True)


class BulkTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = self.tmp.name
        for f in ("pages/pricing.html", "pages/index.html", "src/app.ts", "tools/gen.py"):
            os.makedirs(os.path.dirname(os.path.join(self.p, f)), exist_ok=True)
            with open(os.path.join(self.p, f), "w") as fh:
                fh.write("v1\n")
        with open(os.path.join(self.p, "package.json"), "w") as f:
            json.dump({"scripts": {"format": "prettier --write .", "lint": "eslint .", "fmt:src": "prettier --write src"}}, f)
        with open(os.path.join(self.p, ".gitignore"), "w") as fh:
            fh.write(".claude/\n")
        git(self.p, "init", "-q")
        git(self.p, "add", "-A")
        git(self.p, "commit", "-qm", "v1")
        with open(os.path.join(self.p, "pages", "pricing.html"), "w") as fh:
            fh.write("v2\n")
        git(self.p, "commit", "-qam", "v2")
        with store.update(self.p) as d:
            store.add(d, {"text": "Leave pages/pricing.html alone.", "why": "Marina rewrites it", "by": "Marina",
                          "level": "deny", "block": {"paths": ["pages/pricing.html"]}})
        self.data = store.load(self.p)

    def tearDown(self):
        self.tmp.cleanup()

    def decide(self, command):
        return block.check(self.p, self.data, "Bash", {"command": command})[:2]

    def dirty(self):
        with open(os.path.join(self.p, "pages", "pricing.html"), "w") as fh:
            fh.write("v3 in progress\n")

    def test_git_commands_that_would_change_it_are_denied(self):
        self.dirty()
        for c in ["git checkout .", "git checkout -- .", "git restore .", "git restore pages", "git stash",
                  "git stash push", "git reset --hard", "git checkout HEAD~1 -- pages"]:
            decision, message = self.decide(c)
            self.assertEqual(decision, "deny", c)
            self.assertIn("leave that path out", message, c)

    def test_git_commands_that_would_not_change_it_go_ahead(self):
        with open(os.path.join(self.p, "src", "app.ts"), "w") as fh:
            fh.write("v2\n")  # only another file is dirty
        for c in ["git checkout .", "git restore .", "git stash", "git reset --hard", "git checkout -b feature",
                  "git restore src", "git clean -fd"]:
            self.assertIsNone(self.decide(c)[0], c)

    def test_deleting_our_own_untracked_files_in_bulk_is_denied(self):
        for c in ["git clean -fdx", "git stash -a"]:
            decision, message = self.decide(c)
            self.assertEqual(decision, "deny", c)
            self.assertIn("leave that path out", message, c)

    def test_reset_to_an_older_commit_that_changes_it_is_denied(self):
        self.assertEqual(self.decide("git reset --hard HEAD~1")[0], "deny")
        self.assertIsNone(self.decide("git reset --hard HEAD")[0])

    def test_a_patch_that_touches_it_is_denied(self):
        with open(os.path.join(self.p, "fix.patch"), "w") as fh:
            fh.write("--- a/pages/pricing.html\n+++ b/pages/pricing.html\n@@ -1 +1 @@\n-v2\n+v9\n")
        with open(os.path.join(self.p, "other.patch"), "w") as fh:
            fh.write("--- a/src/app.ts\n+++ b/src/app.ts\n@@ -1 +1 @@\n-v1\n+v9\n")
        self.assertEqual(self.decide("git apply fix.patch")[0], "deny")
        self.assertIsNone(self.decide("git apply other.patch")[0])

    def test_scripts_fed_by_heredoc_count_and_data_heredocs_dont(self):
        self.assertEqual(self.decide("python3 - <<'EOF'\nopen('pages/pricing.html','w').write('x')\nEOF")[0], "deny")
        self.assertEqual(self.decide("node <<'JS'\nrequire('fs').writeFileSync('pages/pricing.html','x')\nJS")[0],
                         "deny")
        self.assertEqual(self.decide("bash <<'SH'\nrm pages/pricing.html\nSH")[0], "deny")
        self.assertIsNone(self.decide("cat <<'EOF' > notes.md\nnever run rm pages/pricing.html\nEOF")[0])

    def test_a_shift_or_a_heredoc_without_its_end_never_hides_the_lines_after_it(self):
        for c in ["python3 -c \"print(1<<2)\"\nsed -i '' s/v2/v9/ pages/pricing.html",
                  "echo 'a<<b'\nrm pages/pricing.html",
                  "python3 - <<EOF\nprint(1)\nrm pages/pricing.html"]:
            self.assertEqual(self.decide(c)[0], "deny", c)

    def test_formatters_over_a_folder_holding_it_are_denied(self):
        for c in ["npx prettier --write .", "prettier --write pages", "npx prettier --write 'pages/**/*.html'",
                  "pnpm exec prettier -w .", "npm run format", "pnpm format", "npx prettier --write pages/"]:
            decision, message = self.decide(c)
            self.assertEqual(decision, "deny", c)
            self.assertIn("leave that path out", message, c)

    def test_formatters_that_dont_reach_it_go_ahead(self):
        for c in ["black .", "ruff format .", "npx eslint --fix .", "npx biome format --write .", "npx prettier --check .", "npx prettier --write src",
                  "npm run fmt:src", "npm run lint", "npx prettier --write . '!pages/pricing.html'",
                  "npx prettier --write . --ignore-path .prettierignore"]:
            if "ignore-path" in c:
                with open(os.path.join(self.p, ".prettierignore"), "w") as fh:
                    fh.write("pages/pricing.html\n")
            self.assertIsNone(self.decide(c)[0], c)


if __name__ == "__main__":
    unittest.main()
