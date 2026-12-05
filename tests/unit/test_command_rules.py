"""Command rules match each simple command from its program, after env assignments, wrappers and cd; never words
inside the arguments of echo, grep or a commit message. Run: python3 -m unittest discover -s tests/unit"""
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "solution"))

from nsit import block, store  # noqa: E402


class CommandRuleTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def data(self, pattern):
        with store.update(self.p) as d:
            d["rules"] = []
            store.add(d, {"text": "Never publish from a laptop.", "why": "CI publishes", "by": "Ana", "level": "deny",
                          "block": {"commands": [pattern]}})
        return store.load(self.p)

    def decide(self, data, command):
        return block.check(self.p, data, "Bash", {"command": command})[0]

    def test_every_way_of_running_it_hits_with_or_without_an_anchor(self):
        for pattern in (r"^npm publish", r"npm\s+publish", r"\bnpm publish\b"):
            data = self.data(pattern)
            for c in ["npm publish", "cd pkg && npm publish", "NODE_ENV=production npm publish", "echo ok; npm publish",
                      "env X=1 npm publish --tag next", "sudo npm publish", "time npm publish", "(cd pkg; npm publish)",
                      "bash -c 'npm publish'", "sh -c \"cd pkg && npm publish\"", "npm test && npm publish",
                      "if true; then npm publish; fi"]:
                self.assertEqual(self.decide(data, c), "deny", (pattern, c))

    def test_words_inside_arguments_never_hit(self):
        data = self.data(r"^npm publish")
        for c in ["echo 'never npm publish from here'", "grep -rn \"npm publish\" docs", "git commit -m 'npm publish is CI only'",
                  "printf '%s\\n' \"npm publish\"", "npm publish-docs", "npm run publish:check", "cat npm-publish.md"]:
            self.assertIsNone(self.decide(data, c), c)

    def test_scripts_behind_an_interpreter_or_runner_hit(self):
        data = self.data(r"\./run-tests\.sh")
        for c in ["./run-tests.sh", "sh ./run-tests.sh", "bash ./run-tests.sh -v", "cd . && ./run-tests.sh"]:
            self.assertEqual(self.decide(data, c), "deny", c)
        data = self.data(r"prettier --write")
        for c in ["npx prettier --write src", "pnpm exec prettier --write src", "yarn dlx prettier --write src"]:
            self.assertEqual(self.decide(data, c), "deny", c)

    def test_reminders_before_a_command_follow_the_same_rule(self):
        with store.update(self.p) as d:
            r = store.add(d, {"text": "Run the migration check first.", "why": "w", "by": "Ana", "level": "advise"})
            r["where"]["commands"] = [r"^prisma migrate"]
        data = store.load(self.p)
        self.assertTrue(block.moments(data, "Bash", {"command": "cd web && npx prisma migrate dev"}))
        self.assertFalse(block.moments(data, "Bash", {"command": "echo 'prisma migrate later'"}))


if __name__ == "__main__":
    unittest.main()
