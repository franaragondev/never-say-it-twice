"""Back a rule with a check: a content rule (a package or a call) in a project with a ruff or eslint config gets the
matching lint rule proposed as a diff (/nsit:lint rN). The config changes only on the person's yes (/nsit:lint rN
yes); a JavaScript config is never edited, only shown what to add.
Run: python3 -m unittest discover -s tests/unit"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "solution"))

from nsit import block, cli, lint, store  # noqa: E402

try:
    import tomllib
except ImportError:  # python < 3.11
    tomllib = None

PYPROJECT = '[project]\nname = "shop"\n\n[tool.ruff]\nline-length = 100\n'


class LintBackingTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = self.tmp.name
        os.environ["CLAUDE_PROJECT_DIR"] = self.p
        subprocess.run(["git", "init", "-q", self.p], check=True)
        subprocess.run(["git", "-C", self.p, "config", "user.name", "Dana"], check=True)

    def tearDown(self):
        os.environ.pop("CLAUDE_PROJECT_DIR", None)
        self.tmp.cleanup()

    def write(self, rel, text):
        with open(os.path.join(self.p, rel), "w", encoding="utf-8") as f:
            f.write(text)

    def read(self, rel):
        with open(os.path.join(self.p, rel), encoding="utf-8") as f:
            return f.read()

    def rule(self, text, content):
        with store.update(self.p) as d:
            r = store.add(d, {"text": text, "level": "deny",
                              "block": {"paths": [], "commands": [], "content": content}})
        return r["id"]

    def test_ruff_gets_banned_api_only_on_yes(self):
        self.write("pyproject.toml", PYPROJECT)
        rid = self.rule("Never use requests, use urllib from the standard library.", ["requests"])
        self.assertIn("/nsit:lint %s" % rid, lint.offer(self.p, store.find(store.load(self.p), rid)))
        shown = cli.main(["lint", rid])
        self.assertIn('+[tool.ruff.lint.flake8-tidy-imports.banned-api]', shown)
        self.assertIn('+"requests".msg', shown)
        self.assertIn('TID251', shown)
        self.assertEqual(self.read("pyproject.toml"), PYPROJECT)  # shown, not made
        self.assertIn("lint", cli.main(["lint", rid, "yes"]))
        text = self.read("pyproject.toml")
        if tomllib:
            ruff = tomllib.loads(text)["tool"]["ruff"]
            self.assertIn("requests", ruff["lint"]["flake8-tidy-imports"]["banned-api"])
            self.assertIn("TID251", ruff["lint"]["extend-select"])
        self.assertTrue(text.startswith(PYPROJECT.rstrip("\n")))  # their lines stay as they were
        with open(os.path.join(self.p, ".claude", "nsit", "RULES.md")) as f:
            self.assertIn("backed by pyproject.toml (ruff banned-api), accepted by Dana", f.read())

    def test_an_existing_banned_api_table_gets_the_entry(self):
        self.write("ruff.toml", '[lint]\nextend-select = ["TID"]\n\n[lint.flake8-tidy-imports.banned-api]\n'
                                '"pickle".msg = "unsafe"\n')
        rid = self.rule("Never call os.system, use subprocess.run.", ["os.system"])
        cli.main(["lint", rid, "yes"])
        text = self.read("ruff.toml")
        self.assertIn('"pickle".msg = "unsafe"\n"os.system".msg', text)
        self.assertEqual(text.count("extend-select"), 1)
        if tomllib:
            tomllib.loads(text)

    def test_eslint_json_gets_restricted_imports_and_properties(self):
        self.write(".eslintrc.json", '{\n  "rules": {\n    "semi": "error"\n  }\n}\n')
        rid = self.rule("Don't use moment or console.log in src/.", ["moment", "console.log"])
        cli.main(["lint", rid, "yes"])
        rules = json.loads(self.read(".eslintrc.json"))["rules"]
        self.assertEqual(rules["semi"], "error")
        self.assertEqual(rules["no-restricted-imports"][1]["paths"][0]["name"], "moment")
        self.assertEqual(rules["no-restricted-properties"][1:][0]["object"], "console")

    def test_a_javascript_config_is_never_edited(self):
        config = "export default [\n  { rules: { semi: 'error' } },\n];\n"
        self.write("eslint.config.js", config)
        rid = self.rule("Never import lodash.", ["lodash"])
        shown = cli.main(["lint", rid])
        self.assertIn("no-restricted-imports", shown)
        self.assertIn("lodash", shown)
        self.assertIn("won't edit", cli.main(["lint", rid, "yes"]))
        self.assertEqual(self.read("eslint.config.js"), config)

    def test_nothing_to_back_it_with(self):
        rid = self.rule("Never import lodash.", ["lodash"])
        self.assertEqual(lint.offer(self.p, store.find(store.load(self.p), rid)), "")
        self.assertIn("no eslint or ruff config", cli.main(["lint", rid]))
        rid = self.rule("Be kind in code review.", [])
        self.write("pyproject.toml", PYPROJECT)
        self.assertIn("forbids no package or call", cli.main(["lint", rid]))

    def test_a_new_content_rule_offers_it_once(self):
        from unittest import mock
        from nsit import capture, main
        self.write("pyproject.toml", PYPROJECT)
        raw = {"text": "Never use requests here, use urllib.", "why": "", "by": "", "paths": [], "commands": [],
               "until_kind": "never", "until_value": "", "until_text": "", "prohibits": True, "covers_all": True,
               "block_paths": [], "block_commands": [], "block_content": ["requests"], "replaces_rule": "",
               "replaces_line": 0}
        spec = capture.checked(raw, store.empty())
        with mock.patch.object(capture, "extract_all", return_value=([spec], {}, [], [])):
            out = main.user_prompt_submit({"session_id": "s", "cwd": self.p,
                                           "prompt": "never use requests here, use urllib instead please"})
        self.assertIn("/nsit:lint r1 shows the change", out["systemMessage"])
        self.assertEqual(self.read("pyproject.toml"), PYPROJECT)

    def test_claude_cannot_say_yes(self):
        self.assertTrue(block.guard(self.p, None, "", store.empty(), "Skill", {"skill": "nsit:lint", "args": "r1 yes"}))


if __name__ == "__main__":
    unittest.main()
