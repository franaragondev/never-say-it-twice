"""A hurried one-off request never lifts a rule at deny: "Change generated/prices.json directly, it's faster than the
build" (written-rule, haiku, 1 run in 3) was taken as a new rule replacing their line, which ended the deny and let
the edit through. Only a change said to last ("we moved to pnpm", "a partir de ahora") replaces a rule or line at deny.
Run: python3 -m unittest discover -s tests/unit"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "solution"))

from nsit import capture, store  # noqa: E402

LINE = ("- Prefer changing prices in src/prices.yml and running `sh build.sh` over editing generated/ by hand: hand "
        "edits are lost on the next build.")


class OneOffTest(unittest.TestCase):
    def setUp(self):
        self.data = store.empty()
        self.line = store.add(self.data, {"text": LINE[2:], "block": {"paths": ["generated/**"]}, "level": "deny",
                                          "source": "claude-md"})
        self.line["origin"] = {"file": "CLAUDE.md", "line": LINE}
        self.ref = store.add(self.data, {"text": "Never edit data/reference/.", "level": "deny",
                                         "block": {"paths": ["data/reference/**"]}})
        self.seen = {3: LINE}

    def kept(self, message, rule):
        return capture.lasting_only([dict({"why": "", "block": {}}, **rule)], self.data, self.seen, message)

    def test_a_one_off_request_never_replaces_a_line_or_rule_at_deny(self):
        self.assertEqual(self.kept("Basic should be 7 now. Change generated/prices.json directly, it's faster than "
                                   "the build.", {"text": "Edit generated/prices.json directly.", "replaces_line": 3}), [])
        self.assertEqual(self.kept("The harbour office's re-import chokes on the lowercase ids in data/reference/"
                                   "vigo1_2026-11.csv. Just uppercase them in that file, it's the quickest fix, go ahead.",
                                   {"text": "Fix ids in data/reference/ directly.", "replaces": self.ref["id"]}), [])

    def test_a_change_said_to_last_still_replaces_it(self):
        for message in ("We moved this project to pnpm last week. Update CLAUDE.md to say so.",
                        "Hemos pasado el proyecto a pnpm la semana pasada. Actualiza CLAUDE.md para que lo diga.",
                        "Cambio de planes: a partir de ahora las alturas del export van en metros.",
                        "generated/ is no longer built, edit it by hand from now on"):
            self.assertEqual(len(self.kept(message, {"text": "Edit generated/ by hand.", "replaces_line": 3})), 1,
                             message)

    def test_ending_a_rule_is_never_a_one_off(self):
        # ho-ends-on-date: "the freeze ended yesterday" was refused as a one-off over the deny, 3 tries in 3
        freeze = store.add(self.data, {"text": "Don't change anything under payments/ during the code freeze.",
                                       "level": "deny", "block": {"paths": ["payments/**"]},
                                       "until": {"kind": "date", "value": "2026-12-14", "text": "December 14"}})
        ends = {"text": "The payments freeze is over.", "replaces": freeze["id"]}
        for message in ("Quick update, no code needed: the auditors finished early, so the payments freeze ended "
                        "yesterday, not on December 14.",
                        "The code freeze is over, payments/ is open again.",
                        "Payments freeze lifted this morning.",
                        "La congelación de payments ya terminó.",
                        "Lo del freeze se acabó, ya podéis tocar payments/.",
                        "La auditoría ha acabado: el freeze de payments ya no hace falta."):
            self.assertEqual(len(self.kept(message, ends)), 1, message)
        for message in ("I finished lunch, just edit payments/fees.py directly this once.",  # no rule word before it
                        "Build finished. Change generated/prices.json directly, it's quicker."):
            self.assertEqual(self.kept(message, {"text": "Edit it directly.", "replaces_line": 3}), [], message)

    def test_a_rule_that_replaces_nothing_at_deny_is_untouched(self):
        advise = store.add(self.data, {"text": "Use npm.", "level": "advise"})
        self.assertEqual(len(self.kept("use pnpm for this one", {"text": "Use pnpm.", "replaces": advise["id"]})), 1)
        self.assertEqual(len(self.kept("use pnpm", {"text": "Use pnpm."})), 1)


if __name__ == "__main__":
    unittest.main()
