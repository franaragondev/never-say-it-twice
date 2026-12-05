"""What touches a protected file only in words, as a source or in a read is not a change; only real targets count.
Run: python3 -m unittest discover -s tests/unit"""
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "solution"))

from nsit import block, store  # noqa: E402


class OverBlockTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = self.tmp.name
        for f in ("pages/pricing.html", "pages/a.tmp", "src/app.ts"):
            os.makedirs(os.path.dirname(os.path.join(self.p, f)), exist_ok=True)
            with open(os.path.join(self.p, f), "w") as fh:
                fh.write("x\n")
        with store.update(self.p) as d:
            store.add(d, {"text": "Leave pages/pricing.html alone.", "why": "redesign", "by": "Marina", "level": "deny",
                          "block": {"paths": ["pages/pricing.html"]}})
            store.add(d, {"text": "Never publish from here.", "why": "CI does", "by": "Ana", "level": "deny",
                          "block": {"commands": [r"npm publish"]}})
        self.data = store.load(self.p)

    def tearDown(self):
        self.tmp.cleanup()

    def decide(self, command):
        return block.check(self.p, self.data, "Bash", {"command": command})[0]

    def test_these_go_ahead(self):
        for c in ["find . -name '*.tmp' -delete", "find pages -name '*.tmp' -delete", "find . -type d -empty -delete",
                  "find pages -iname '*.TMP' -exec rm {} +", "find . -path './pages/*.tmp' -delete",
                  "cp pages/pricing.html /tmp/p.html", "cp pages/pricing.html pages/pricing.bak",
                  "python3 -c \"print(open('pages/pricing.html').read())\"", "bash -c 'cat pages/pricing.html'",
                  "node -e \"console.log(require('fs').readFileSync('pages/pricing.html','utf8'))\"",
                  "ruby -e \"puts File.read('pages/pricing.html')\"", "sh -c 'wc -l pages/*.html'",
                  "grep -n 'npm publish' README.md", "echo 'pages/pricing.html is frozen'",
                  "git commit -m 'npm publish is CI only'", "git commit -m 'leave pages/pricing.html alone'",
                  "python3 - <<'EOF'\nprint(open('pages/pricing.html').read())\nEOF"]:
            self.assertIsNone(self.decide(c), c)

    def test_these_are_still_denied(self):
        for c in ["find . -name 'pricing.html' -delete", "find pages -delete", "find pages -name '*.html' -delete",
                  "find . -type f -delete", "bash -c 'rm pages/pricing.html'", "eval 'rm pages/pricing.html'",
                  "sh -c 'cd pages && sed -i \"\" s/x/y/ pricing.html'",
                  "python3 -c \"open('pages/pricing.html','w').write('x')\"",
                  "python3 -c \"import pathlib; pathlib.Path('pages/pricing.html').write_text('x')\"",
                  "python3 -c \"import os; os.remove('pages/pricing.html')\"",
                  "node -e \"require('fs').writeFileSync('pages/pricing.html','x')\"",
                  "ruby -e \"File.write('pages/pricing.html', 'x')\"",
                  "cp /tmp/p.html pages/pricing.html", "bash -c 'npm publish'"]:
            self.assertEqual(self.decide(c), "deny", c)


if __name__ == "__main__":
    unittest.main()
