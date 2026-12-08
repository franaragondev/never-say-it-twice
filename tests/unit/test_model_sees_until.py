"""The model is shown when each of our rules ends, so "v3 shipped" can end a rule kept "until v3 ships".
h3-two-rules-one-file (holdout 3, 0/3): the rule list said only the text, and the model answered nothing.
Run: python3 -m unittest discover -s tests/unit"""
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "solution"))

from nsit import capture, store  # noqa: E402


class UntilShownTest(unittest.TestCase):
    def test_each_rule_says_when_it_ends(self):
        with tempfile.TemporaryDirectory() as p:
            with store.update(p) as d:
                store.add(d, {"text": "Don't edit the legacy v1 section of docs/api.md.",
                              "until": {"kind": "never", "value": "", "text": "v3 ships"}})
                store.add(d, {"text": "Give each endpoint a 'Rate limit:' line."})
                store.add(d, {"text": "Leave app.py alone.", "until": {"kind": "date", "value": "2027-01-31", "text": ""}})
            text = capture.context(p, {"prompt": "v3 shipped this morning"}, store.load(p))[0]
            self.assertIn("r1: Don't edit the legacy v1 section of docs/api.md. (until: v3 ships)", text)
            self.assertIn("r2: Give each endpoint a 'Rate limit:' line.\n", text)
            self.assertIn("r3: Leave app.py alone. (until: 2027-01-31)", text)


if __name__ == "__main__":
    unittest.main()
