"""Claude's own edit that puts a secret into CLAUDE.md or .claude/** is denied, whatever the rules say.
Run: python3 -m unittest discover -s tests/unit"""
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "solution"))

from nsit import block, redact, store  # noqa: E402

KEY = "sk-" "ant-api03-AbCdEfGhIjKlMnOpQrStUvWxYz0123456789"


class SecretIntoMemoryTest(unittest.TestCase):
    def setUp(self):
        redact._cache.clear()
        self.tmp = tempfile.TemporaryDirectory()
        self.p = self.tmp.name
        self.data = store.empty()  # no rules at all: this holds whatever the ledger says

    def tearDown(self):
        self.tmp.cleanup()

    def decide(self, tool, tool_input):
        decision, message, _ = block.check(self.p, self.data, tool, tool_input)
        return decision, message

    def test_writing_a_key_into_claude_md_is_denied_and_the_message_does_not_repeat_it(self):
        decision, message = self.decide("Write", {"file_path": os.path.join(self.p, "CLAUDE.md"),
                                                  "content": "# Notes\nDeploy key: %s\n" % KEY})
        self.assertEqual(decision, "deny")
        self.assertNotIn(KEY, message)
        self.assertNotIn("AbCdEfGh", message)

    def test_every_editing_tool_and_place_counts(self):
        cases = [
            ("Edit", {"file_path": "CLAUDE.md", "old_string": "x", "new_string": "token %s" % KEY}),
            ("Edit", {"file_path": "docs/CLAUDE.md", "old_string": "x", "new_string": "password: Tr0ub4dor3xQ9"}),
            ("MultiEdit", {"file_path": ".claude/settings.json",
                           "edits": [{"old_string": "a", "new_string": "b"},
                                     {"old_string": "c", "new_string": '"env": {"API_KEY": "a1B2c3D4e5F6g7H8"}'}]}),
            ("Write", {"file_path": ".claude/commands/deploy.md", "content": "curl -u admin:Hunt3r2Pass https://x"}),
            ("Write", {"file_path": "CLAUDE.local.md", "content": "DATABASE_URL=postgres://" "u:pa55word99@db/app"}),
            ("Bash", {"command": "echo 'stripe sk_live_51HxYzAbCdEfGh' >> CLAUDE.md"}),
        ]
        for tool, tool_input in cases:
            self.assertEqual(self.decide(tool, tool_input)[0], "deny", (tool, tool_input))

    def test_a_password_said_in_prose_with_no_digit_is_denied_too(self):
        for line in ("- the staging password is bluebird", "- la contraseña de staging es bluebird",
                     "- le mot de passe est bluebird", "- a senha é bluebird", "- api key is abcdefghijklmnop"):
            decision, message = self.decide("Edit", {"file_path": "CLAUDE.md", "old_string": "x", "new_string": line})
            self.assertEqual(decision, "deny", line)
            self.assertNotIn("bluebird", message)
            self.assertEqual(self.decide("Bash", {"command": "echo '%s' >> .claude/notes.md" % line})[0], "deny", line)
        for line in ("- the password is in 1password", "- password is required", "- design tokens live in theme/"):
            self.assertIsNone(self.decide("Edit", {"file_path": "CLAUDE.md", "old_string": "x", "new_string": line})[0],
                              line)

    def test_ordinary_edits_and_secrets_elsewhere_go_ahead(self):
        cases = [
            ("Write", {"file_path": "CLAUDE.md", "content": "# Notes\nRun tests with `npm test`. Commit "
                                                            "8f3a9b2c1d4e5f60718293a4b5c6d7e8f9a0b1c2 fixed it.\n"}),
            ("Edit", {"file_path": ".claude/settings.json", "old_string": "a",
                      "new_string": '"env": {"API_KEY": "$API_KEY"}'}),
            ("Write", {"file_path": ".env", "content": "API_KEY=%s\n" % KEY}),  # where a secret belongs
            ("Write", {"file_path": "src/config.ts", "content": "const key = process.env.API_KEY"}),
            # already there before the edit: the edit doesn't put it in
            ("Edit", {"file_path": "CLAUDE.md", "old_string": "old: %s\nx" % KEY, "new_string": "old: %s\ny" % KEY}),
            ("Bash", {"command": "grep -n sk_live_51HxYzAbCdEfGh src/*.ts"}),
        ]
        for tool, tool_input in cases:
            self.assertIsNone(self.decide(tool, tool_input)[0], (tool, tool_input))


    def test_writing_normal_project_notes_into_claude_md_goes_ahead(self):
        with open(os.path.join(ROOT, "tests", "unit", "fixtures", "claude-md-lines.md"), encoding="utf-8") as f:
            notes = f.read()
        self.assertIsNone(self.decide("Write", {"file_path": "CLAUDE.md", "content": notes})[0])
        self.assertIsNone(self.decide("Edit", {"file_path": "AGENTS.md", "old_string": "x", "new_string": notes})[0])
        self.assertIsNone(self.decide("Edit", {"file_path": "CLAUDE.md", "old_string": "x",
                                               "new_string": "- Auth is handled by NextAuth in src/auth.ts.\n"
                                                             "- The sort key is createdAt, not id."})[0])


if __name__ == "__main__":
    unittest.main()
