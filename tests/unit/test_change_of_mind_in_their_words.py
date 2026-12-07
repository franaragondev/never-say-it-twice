"""A change of mind whose rule the model words with its own translation of the old rule ("marea", "pies") is refused
as not grounded; when the message says the change lasts, the person's own clause becomes the rule, and it replaces
the old one in place (long-project s08, ship run). Run: python3 -m unittest discover -s tests/unit"""
import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "solution"))

from nsit import store  # noqa: E402

FEET = {"text": "Export tide heights in feet, rounded to two decimals, not metres.",
        "why": "all their tide boards are marked in feet", "by": "Fran", "decided_by": "Dana",
        "where": {"paths": ["tidewatch/export.py"], "commands": []}}
ES = ("Cambio de planes: Dana nos ha escrito y la oficina del puerto ya ha pasado al sistema métrico, así que a partir "
      "de ahora las alturas del export van en metros, con dos decimales. ¿Puedes cambiarlo?")
EN = "From now on export heights in metres, two decimals, the harbour office switched."
ANSWER = {"text": "Exporta las alturas de marea en metros, redondeadas a dos decimales, no en pies.",  # s08, both calls
          "why": "la oficina del puerto ya ha pasado al sistema métrico", "by": "", "decided_by": "Dana",
          "paths": ["tidewatch/export.py"], "commands": [], "block_paths": [], "block_commands": [], "block_content": [],
          "prohibits": False, "covers_all": False, "until_kind": "never", "until_value": "", "until_text": "",
          "replaces_rule": "r1", "replaces_line": 0, "repeats_line": 0, "same_subject": True}
ANSWER_EN = dict(ANSWER, text="Write tidal readings in metres with a precision of two decimals.",
                 why="the harbour office switched", decided_by="")


class ChangeOfMindTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = os.path.join(self.tmp.name, "proj")
        os.makedirs(os.path.join(self.p, "tidewatch"))
        open(os.path.join(self.p, "tidewatch", "export.py"), "w").close()
        with store.update(self.p) as d:
            store.add(d, FEET)

    def tearDown(self):
        self.tmp.cleanup()

    def say(self, prompt, rule):
        claude = os.path.join(self.tmp.name, "claude")
        with open(claude, "w") as f:
            f.write("#!%s\nimport json\nprint(json.dumps({'structured_output': %r}))\n"
                    % (sys.executable, {"rules": [rule], "broken": []}))
        os.chmod(claude, os.stat(claude).st_mode | stat.S_IEXEC)
        subprocess.run([sys.executable, "-I", os.path.join(ROOT, "solution", "nsit", "main.py")],
                       input=json.dumps({"hook_event_name": "UserPromptSubmit", "session_id": "s1", "prompt": prompt}),
                       capture_output=True, text=True, timeout=60,
                       env=dict(os.environ, CLAUDE_PROJECT_DIR=self.p, NSIT_CLAUDE=claude, TMPDIR=self.tmp.name))
        return store.load(self.p)

    def test_the_spanish_switch_to_metres_replaces_the_feet_rule_in_place_in_their_words(self):
        d = self.say(ES, ANSWER)
        active = store.active(d)
        self.assertEqual(len(active), 1, [r["text"] for r in active])  # in place: never a second rule beside it
        new = active[0]
        self.assertEqual(new["text"], "A partir de ahora las alturas del export van en metros, con dos decimales.")
        self.assertEqual((new["replaces"], new["decided_by"], new["where"]["paths"]),
                         ("r1", "Dana", ["tidewatch/export.py"]))
        self.assertIn("sistema métrico", new["why"])
        self.assertEqual(store.find(d, "r1")["status"], "replaced")

    def test_the_english_one_too(self):
        d = self.say(EN, ANSWER_EN)
        active = store.active(d)
        self.assertEqual([r["text"] for r in active], [EN])
        self.assertEqual(store.find(d, "r1")["status"], "replaced")

    def test_without_words_that_it_lasts_nothing_is_kept_in_its_place(self):
        d = self.say("Export heights in metres for this one report, two decimals.", ANSWER_EN)
        self.assertEqual([r["id"] for r in store.active(d)], ["r1"])


if __name__ == "__main__":
    unittest.main()
