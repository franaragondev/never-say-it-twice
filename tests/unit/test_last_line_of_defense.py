"""Last line of defense: whatever got into the ledger, nothing that looks like a secret is written.
A fuzz corpus of 50+ secret shapes is planted straight into rules, pending remarks and history, past the
scrub on the way in, and every file we keep is read back. Run: python3 -m unittest discover -s tests/unit"""
import base64
import os
import random
import string
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "solution"))

from nsit import redact, render, store  # noqa: E402
from test_redact_shapes import SECRETS  # noqa: E402


def corpus(seed=7):
    """(text carrying a secret, the secret): the red-team shapes plus generated ones."""
    rnd = random.Random(seed)
    alnum = string.ascii_letters + string.digits

    def r(n, chars=alnum):
        return "".join(rnd.choice(chars) for _ in range(n))
    out = list(SECRETS)
    for prefix, n in [("sk-ant-api03-", 40), ("sk-proj-", 32), ("ghp_", 36), ("gho_", 36), ("github_pat_", 40),
                      ("glpat-", 20), ("xoxb-", 30), ("xapp-1-", 30), ("sk_live_", 24), ("rk_live_", 24),
                      ("whsec_", 32), ("hf_", 34), ("npm_", 36), ("AKIA", 16), ("AIza", 35), ("SG.", 22)]:
        body = r(n, string.ascii_uppercase + string.digits) if prefix == "AKIA" else r(n)
        out.append(("use %s%s for it" % (prefix, body), body))
    for n in (24, 32, 40, 64):
        b = base64.b64encode(bytes(rnd.getrandbits(8) for _ in range(n))).decode()
        out.append(("blob %s here" % b, b))
        t = r(n, alnum + "+/=_-")
        out.append(("token: %s" % t, t))
    for _ in range(6):
        pw = r(4) + str(rnd.randint(10, 99)) + r(4) + "!" + str(rnd.randint(1, 9))
        out.append(("postgres://" "app:%s@db.internal:5432/x" % pw, pw))
        out.append(("Authorization: Basic %s" % base64.b64encode(("u:" + pw).encode()).decode(), pw))
    return out


class DefenseTest(unittest.TestCase):
    def setUp(self):
        redact._cache.clear()
        self.tmp = tempfile.TemporaryDirectory()
        self.p = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def kept(self):
        out = []
        for root, _, files in os.walk(self.p):
            for name in files:
                with open(os.path.join(root, name), encoding="utf-8", errors="replace") as f:
                    out.append(f.read())
        return "\n".join(out)

    def plant_and_write(self, cases):
        data = store.empty()
        for i, (text, _) in enumerate(cases):
            r = store.add(data, {"text": "Rule %d about deploys." % i, "why": "said", "by": "Ana"})
            # straight in, past the scrub on the way in (a hand edit, an old ledger, a path we forgot)
            r["why"], r["learned"] = text, text
            if i % 3 == 0:
                r["text"] = "Deploy with %s." % text
            if i % 5 == 0:
                r["where"]["paths"] = ["src/x%d/" % i]
        data["pending"] = [{"date": store.today(), "session": "s", "prompt": t, "turns": []} for t, _ in cases[:10]]
        data["retired_lines"] = [{"line": "- " + t, "reason": "x", "file": "CLAUDE.md", "date": store.today()}
                                 for t, _ in cases[:10]]
        render.sync(self.p, data)
        store.save(self.p, data)
        return data

    def test_the_corpus_has_50_shapes_and_none_is_written(self):
        cases = corpus()
        self.assertGreaterEqual(len(cases), 50)
        self.plant_and_write(cases)
        text = self.kept()
        self.assertEqual([s for _, s in cases if s in text], [])

    def test_with_the_scrub_on_save_gone_the_last_check_still_holds(self):
        cases = corpus(seed=11)
        with mock.patch.object(redact, "scrub_tree", side_effect=lambda obj, project=None: obj):
            self.plant_and_write(cases)
        text = self.kept()
        self.assertEqual([s for _, s in cases if s in text], [])
        self.assertIn(redact.DROPPED, text)

    def test_ordinary_rules_are_written_untouched(self):
        data = store.empty()
        for t in ["Leave pages/pricing.html alone.", "Run tests with `python3 -m unittest discover -s tests -v`.",
                  "Never edit src/components/ProductCard/ProductCardImageGallery.tsx by hand.",
                  "Commit 8f3a9b2c1d4e5f60718293a4b5c6d7e8f9a0b1c2 changed the export."]:
            store.add(data, {"text": t, "why": "the team agreed", "by": "Ana"})
        render.sync(self.p, data)
        store.save(self.p, data)
        self.assertNotIn(redact.DROPPED, self.kept())
        self.assertTrue(all(r["status"] == "active" for r in store.load(self.p)["rules"]))



class RealLinesTest(unittest.TestCase):
    """Normal CLAUDE.md / AGENTS.md lines never look like a secret: an over-block here stops the person's own
    edits (#77) and ends good rules (store._defend)."""

    def lines(self):
        files = [os.path.join(ROOT, "tests", "unit", "fixtures", "claude-md-lines.md")]
        for top in ("CLAUDE.md", "DECISIONS.md", "README.md"):
            files.append(os.path.join(ROOT, top))
        for root, _, names in os.walk(os.path.join(ROOT, "solution")):
            files += [os.path.join(root, n) for n in names if n.endswith(".md")]
        out = []
        for f in files:
            if os.path.isfile(f):
                with open(f, encoding="utf-8") as fh:
                    out += [l for l in fh.read().splitlines() if l.strip()]
        return out

    def test_machine_made_folder_names_in_paths_are_not_secrets(self):
        for text in ['echo "- Use tabs." >> /private/var/folders/3_/rv7c6d591lb9m974y71_gxxc0000gn/T/proj/CLAUDE.md',
                     "cd /private/var/folders/3_/rv7c6d591lb9m974y71_gxxc0000gn/T/tmpuimhi523 && ./tools/check",
                     "cat ~/Library/Developer/Xcode/DerivedData/App-bxqzkfgyhvtdqcdmfjqlrlqrpwcu/info.plist",
                     "ls /tmp/claude-501/s/513577998097/scratchpad/k3j2h4g5f6d7s8a9q0w1e2r3t4y5u6",
                     "Run `./node_modules/.cache/esbuild/v0_19_12_darwin_arm64_ab12cd34ef/esbuild`."]:
            self.assertFalse(redact.looks_secret(text), text)
        for text in ["key kXy7Lm9Pq2RsT4uV/wX8yZ0aB1cD3eF5gH6iJ7kL here", "/api/v1?token=Zx81kLmQ2rT9vWp4Ys7QkLmQ", "curl https://x.io/hook/Zm9vYmFyQmF6cXV4Wm9vYmFyQmF6cXV4"]:
            self.assertTrue(redact.looks_secret(text), text)

    def test_no_real_line_looks_secret(self):
        redact._cache.clear()
        with mock.patch.dict(os.environ, {}, clear=True):  # whoever runs it, their env values play no part
            lines = self.lines()
            self.assertGreater(len(lines), 200)
            self.assertEqual([l for l in lines if redact.looks_secret(l)], [])


if __name__ == "__main__":
    unittest.main()
