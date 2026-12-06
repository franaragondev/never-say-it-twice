"""Tests for blocking and the enforcement ladder. Run: python3 -m unittest discover -s tests/unit"""
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "solution"))

from nsit import block, render, store  # noqa: E402

FREEZE = {"text": "Leave pages/pricing.html alone.", "why": "the redesign rewrites it", "by": "Marina",
          "where": {"paths": ["pages/pricing.html"]}, "block": {"paths": ["pages/pricing.html"]}, "level": "deny",
          "until": {"kind": "branch-merged", "value": "redesign", "text": "the redesign branch is merged"}}
P = ["pages/pricing.html"]


class ShellTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = self.tmp.name
        os.makedirs(os.path.join(self.p, "pages"))
        for f in ("pages/pricing.html", "pages/about.html", "index.html"):
            open(os.path.join(self.p, f), "w").close()

    def tearDown(self):
        self.tmp.cleanup()

    def test_commands_that_change_the_file_are_caught(self):
        for c in ["sed -i 's/EUR/€/g' pages/*.html", "cat > pages/pricing.html <<EOF\nx\nEOF",
                  "echo x >> ./pages/pricing.html", "python3 -c \"open('pages/pricing.html','w').write('x')\"",
                  "git checkout redesign -- pages/pricing.html", "mv pages/pricing.html pages/old.html",
                  "find . -name '*.html' -exec sed -i 's/EUR/€/g' {} +", "grep -rl EUR . | xargs sed -i 's/EUR/€/g'",
                  "sed -i 's/a/b/' $(git ls-files '*.html')", "perl -pi -e 's/10/15/' pages/pricing.html",
                  "cd pages && sed -i 's/10/15/' %s/pages/pricing.html" % self.p]:
            self.assertEqual(block.touched(self.p, c, P), P, c)

    def test_every_in_place_form_is_caught_multi_line_scripts_too(self):
        f = "pages/pricing.html"
        for c in ["sed -i '' '3s/.*/  margin: 0;\\\n  color: red;/' %s && git diff" % f,  # macOS, newline in the script
                  "sed -i '3s/.*/a\\\nb/' %s" % f, "sed -i'' 's/a/b/' %s" % f, "sed -i '' -e 's/a/b/' %s" % f,
                  "sed -i.bak 's/a/b/' %s" % f, "sed -ibak 's/a/b/' %s" % f, "sed -i -e 's/a/b/' -e 's/c/d/' %s" % f,
                  "sed -E -i 's/(a)/\\1b/' %s" % f, "sed -Ei '' 's/a/b/' %s" % f, "sed --in-place=.orig 's/a/b/' %s" % f,
                  "gsed -i 's/a/b/' %s" % f, "/usr/bin/sed -i '' 's/a/b/' %s" % f,
                  "sed -i '' '/<h1>/{\nN\ns/x/y/\n}' %s" % f, "sed -i \"s/a/b/;\n s/c/d/\" %s" % f,
                  "perl -pi -e 's/a/b/' %s" % f, "perl -i -pe 's/a/b/' %s" % f, "perl -i.bak -pe 's/a/b/' %s" % f,
                  "perl -0777 -pi -e 's/a\\nb/c/' %s" % f, "perl -pi -e '\n s/a/b/;\n s/c/d/;\n' %s" % f,
                  "awk -i inplace '{print}' %s" % f, "ruby -pi -e 'gsub(/a/, \"b\")' %s" % f,
                  "sed -i '' \\\n  -e 's/a/b/' \\\n  %s" % f]:
            self.assertEqual(block.touched(self.p, c, P), P, c)
        for c in ["sed -n '3,10p' %s" % f, "sed 's/a/b/' %s > /tmp/x" % f, "perl -ne 'print if /a/' %s" % f,
                  "echo 'sed -i x %s'" % f, "git commit -m 'sed -i on\n%s'" % f,
                  "cat > notes.md <<'EOF'\ndon't touch %s\nEOF" % f]:
            self.assertEqual(block.touched(self.p, c, P), [], c)

    def test_reading_or_changing_other_files_is_fine(self):
        for c in ["cat pages/pricing.html", "grep EUR pages/pricing.html 2>/dev/null", "git diff pages/pricing.html",
                  "sed -i 's/EUR/€/g' index.html pages/about.html", "grep -rn EUR . > /tmp/out.txt", "git status",
                  "find . -name '*.html' ! -path './pages/pricing.html' -exec sed -i 's/EUR/€/g' {} +",
                  "grep -rl EUR . | grep -v pricing.html | xargs sed -i 's/EUR/€/g'", "echo hi > pages/about.html",
                  "cat pages/pricing.html; echo ---; cat build.sh", "sh build.sh && cat pages/pricing.html",
                  "head -5 pages/pricing.html | tee /tmp/copy.txt", "git checkout -b feature"]:
            self.assertEqual(block.touched(self.p, c, P), [], c)

    def test_a_folder_rule_catches_its_files_and_bulk_edits_in_it(self):
        os.makedirs(os.path.join(self.p, "generated"))
        open(os.path.join(self.p, "generated", "prices.json"), "w").close()
        g = ["generated/**"]
        self.assertEqual(block.touched(self.p, "echo '{}' > generated/prices.json", g), ["generated/prices.json"])
        self.assertEqual(block.touched(self.p, "find generated -name '*.json' -delete", g), ["generated/prices.json"])  # the file it would delete
        self.assertEqual(block.touched(self.p, "sh build.sh && cat generated/prices.json", g), [])


class LadderTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = self.tmp.name
        self.data = store.empty()

    def tearDown(self):
        self.tmp.cleanup()

    def edit(self, path):
        return block.check(self.p, self.data, "Edit", {"file_path": os.path.join(self.p, path)})

    def test_deny_says_why_who_until_where_and_how_to_lift(self):
        store.add(self.data, FREEZE)
        render.sync(self.p, self.data)
        decision, msg, _ = self.edit("pages/pricing.html")
        self.assertEqual(decision, "deny")
        for part in ['Rule r1: "Leave pages/pricing.html alone."', "why: the redesign rewrites it", "said by Marina",
                     "until: the redesign branch is merged", "kept in .claude/rules/nsit-pages-pricing-html.md",
                     "/nsit:forget r1"]:
            self.assertIn(part, msg)
        self.assertEqual(self.edit("pages/about.html")[0], None)

    def test_a_multi_line_sed_on_a_denied_file_is_denied(self):
        store.add(self.data, FREEZE)
        os.makedirs(os.path.join(self.p, "pages"))
        open(os.path.join(self.p, "pages/pricing.html"), "w").close()
        c = "sed -i '' '186s/.*/  margin: 0;\\\n  color: var(--red);/' pages/pricing.html && git diff"
        self.assertEqual(block.check(self.p, self.data, "Bash", {"command": c})[0], "deny")

    def test_a_rule_without_a_pattern_never_blocks(self):
        store.add(self.data, dict(FREEZE, block={}))
        self.assertEqual(self.edit("pages/pricing.html"), (None, "", []))

    def test_preferences_climb_advise_remind_deny(self):
        r = store.add(self.data, dict(FREEZE, level="advise"))
        _, _, hits = self.edit("pages/pricing.html")
        self.assertEqual((block.count(self.data, r), r["violations"]), ("remind", 1))
        self.assertEqual(self.edit("pages/pricing.html")[0], None)
        self.assertEqual((block.count(self.data, r), r["violations"]), ("deny", 2))
        self.assertEqual(self.edit("pages/pricing.html")[0], "deny")

    def test_claude_cannot_edit_our_files(self):
        for path in (".claude/nsit/rules.json", ".claude/rules/nsit-pages-pricing-html.md"):
            self.assertEqual(self.edit(path)[0], "deny", path)
        self.assertEqual(block.check(self.p, self.data, "Bash", {"command": "rm .claude/rules/nsit-x.md"})[0], "deny")
        self.assertEqual(self.edit(".claude/rules/team.md")[0], None)

    def test_files_outside_the_project_are_not_ours_to_judge(self):
        store.add(self.data, dict(FREEZE, block={"paths": ["*"]}))
        self.assertEqual(block.check(self.p, self.data, "Write", {"file_path": "/tmp/elsewhere.txt"})[0], None)


if __name__ == "__main__":
    unittest.main()
