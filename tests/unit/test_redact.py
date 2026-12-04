"""Tests for secret redaction. Run: python3 -m unittest discover -s tests/unit

The fake keys below are built from pieces so this file itself never looks like a secret."""
import json
import os
import re
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "solution"))

from nsit import claudemd, redact, render, store  # noqa: E402

# The kit's ./check patterns (secrets, then email and personal path), as Python regexes.
CHECK = re.compile(
    r"sk-(ant-)?[A-Za-z0-9_-]{20,}|(ghp|gho|ghs|ghu|ghr)_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}"
    r"|npm_[A-Za-z0-9]{30,}|AKIA[0-9A-Z]{16}|xox[abprs]-[A-Za-z0-9-]{10,}|-----BEGIN [A-Z ]*PRIVATE KEY-----"
    r"|[a-z][a-z0-9+.-]*://[^/\s:@]+:[^/\s@]+@|[Bb]earer [A-Za-z0-9._~+/-]{20,}"
    r"|[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"
    r"|(^|[\s\"'`(=])(/Users/|/home/|/mnt/[a-z]/Users/|[A-Za-z]:\\Users\\)[^/\\\s]+")

A = "abcdefghijklmnopqrstuvwxyz0123456789"
FAKES = {
    "anthropic": "sk-" + "ant-api03-" + A,
    "github": "gh" + "p_" + A,
    "github_pat": "github" + "_pat_" + A,
    "npm": "np" + "m_" + A,
    "aws": "AK" + "IA" + "ABCDEFGHIJKLMNOP",
    "slack": "xo" + "xb-" + "1234-5678-abcdefgh",
    "stripe": "sk" + "_live_" + A,
    "google": "AI" + "za" + "B" * 35,
    "jwt": "ey" + "JhbGciOiJIUzI1NiJ9.ey" + "JzdWIiOiIxMjM0NTY3ODkwIn0.abcdefghijkl",
    "pem": "-----BEGIN RSA " + "PRIVATE KEY-----\nMIIabc\n-----END RSA PRIVATE KEY-----",
    "bearer": "Bea" + "rer " + A,
    "url": "postgres://app:" + "s3cretPw" + "@db:5432/shop",
}


class ScrubTest(unittest.TestCase):
    def setUp(self):
        redact._cache.clear()
        self.tmp = tempfile.TemporaryDirectory()
        self.p = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()
        redact._cache.clear()

    def test_every_known_key_shape_is_taken_out(self):
        for name, secret in FAKES.items():
            out = redact.scrub("Use %s for staging." % secret)
            self.assertIsNone(CHECK.search(out), name)
            self.assertIn("[redacted]", out, name)
            self.assertTrue(out.startswith("Use ") and out.endswith("for staging."), name)

    def test_assigned_values_are_taken_out_but_the_name_stays(self):
        self.assertEqual(redact.scrub("password=hunter22, api_key: 'q8Zr2pLm'"),
                         "password=[redacted], api_key: '[redacted]'")
        self.assertEqual(redact.scrub("the staging password is Tr0ub4dor&3"), "the staging password is [redacted]")

    def test_env_file_values_are_taken_out_with_their_name(self):
        with open(os.path.join(self.p, ".env"), "w") as f:
            f.write("STRIPE_KEY='rk9-Zq2.mW'\nDB_PASSWORD=pony\nNODE_ENV=development\nPORT=3000\n# x\n")
        out = redact.scrub("Use rk9-Zq2.mW, log in with pony, NODE_ENV development on 3000", self.p)
        self.assertEqual(out, "Use [redacted: STRIPE_KEY], log in with [redacted: DB_PASSWORD], "
                              "NODE_ENV development on 3000")

    def test_example_env_files_are_not_secrets(self):
        with open(os.path.join(self.p, ".env.example"), "w") as f:
            f.write("STRIPE_KEY=your-key-here-123\n")
        self.assertEqual(redact.scrub("your-key-here-123", self.p), "your-key-here-123")

    def test_secret_environment_variables_are_taken_out(self):
        with mock.patch.dict(os.environ, {"DEPLOY_TOKEN": "Zx81-kkQ-9a"}):
            redact._cache.clear()
            self.assertEqual(redact.scrub("token Zx81-kkQ-9a"), "token [redacted: DEPLOY_TOKEN]")

    def test_emails_and_home_paths_go(self):
        self.assertEqual(redact.scrub("ask ana@example.com, see /Users/ana/shop/x and /home/bo/y"),
                         "ask [email], see ~/shop/x and ~/y")

    def test_ordinary_rules_are_left_alone(self):
        for text in ["Leave pages/pricing.html alone until the redesign branch is merged (commit 4b19383).",
                     "Run tests with `pnpm test`; author=Marina.", "Use ${GITHUB_TOKEN} in CI, never a literal.",
                     "The token is in the vault.", "Keep API keys in .env, never in code.",
                     "Publish with `npm publish --access public` from CI only."]:
            self.assertEqual(redact.scrub(text), text)

    def test_scrub_tree_reaches_nested_strings(self):
        tree = {"a": [{"b": "key " + FAKES["aws"]}], "n": 3}
        self.assertEqual(redact.scrub_tree(tree), {"a": [{"b": "key [redacted]"}], "n": 3})


class NothingKeptTest(unittest.TestCase):
    """Whatever comes in, no file we write holds a secret."""

    def setUp(self):
        redact._cache.clear()
        self.tmp = tempfile.TemporaryDirectory()
        self.p = self.tmp.name
        with open(os.path.join(self.p, ".env"), "w") as f:
            f.write("ADMIN_PASS=Gr4pe-Fizz\n")

    def tearDown(self):
        self.tmp.cleanup()
        redact._cache.clear()

    def written(self):
        out = []
        for folder, _, files in os.walk(self.p):
            for name in files:
                if name != ".env":
                    with open(os.path.join(folder, name), encoding="utf-8") as f:
                        out.append(f.read())
        return "\n".join(out)

    def test_a_rule_with_secrets_is_kept_without_them(self):
        data = store.empty()
        r = store.add(data, {"text": "Deploy with %s and Gr4pe-Fizz" % FAKES["github"],
                             "why": "ana@example.com said so", "by": "Ana",
                             "until": {"kind": "never", "text": "token " + FAKES["stripe"]}}, project=self.p)
        self.assertEqual(r["text"], "Deploy with [redacted] and [redacted: ADMIN_PASS]")
        render.sync(self.p, data)
        store.save(self.p, data)
        text = self.written()
        self.assertIsNone(CHECK.search(text))
        self.assertNotIn("Gr4pe-Fizz", text)
        self.assertIn("[redacted: ADMIN_PASS]", text)

    def test_save_is_the_net_for_anything_that_skipped_add(self):
        data = store.empty()
        data["retired_lines"] = [{"line": "- use " + FAKES["npm"], "reason": "x"}]
        store.save(self.p, data)
        self.assertIsNone(CHECK.search(self.written()))

    def test_a_secret_in_a_retired_line_stays_out_of_history(self):
        with open(os.path.join(self.p, "CLAUDE.md"), "w") as f:
            f.write("- Log in as admin / Gr4pe-Fizz.\n")
        data = store.empty()
        rec = claudemd.retire_line(self.p, data, 1, "- Log in as admin / Gr4pe-Fizz.", "stale")
        self.assertEqual(rec["line"], "- Log in as admin / [redacted: ADMIN_PASS].")
        render.sync(self.p, data)
        with open(os.path.join(self.p, ".claude", "nsit", "RULES.md")) as f:
            self.assertNotIn("Gr4pe-Fizz", f.read())

    def test_a_secret_typed_into_our_block_by_hand_is_not_kept(self):
        data = store.empty()
        store.add(data, {"text": "Use pnpm."}, project=self.p)
        render.sync(self.p, data)
        path = os.path.join(self.p, "CLAUDE.md")
        with open(path) as f:
            text = f.read()
        with open(path, "w") as f:
            f.write(text.replace("<!-- nsit:end -->", "- Staging login is Gr4pe-Fizz\n<!-- nsit:end -->"))
        render.sync(self.p, data)
        store.save(self.p, data)
        self.assertNotIn("Gr4pe-Fizz", json.dumps(data))
        with open(os.path.join(self.p, ".claude", "nsit", "RULES.md")) as f:
            self.assertNotIn("Gr4pe-Fizz", f.read())


if __name__ == "__main__":
    unittest.main()
