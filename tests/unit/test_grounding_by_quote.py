"""A rule is grounded by a quote: the model gives the exact span of the person's message it comes from, and code checks
that span is in what they typed (whitespace and case aside). Then the rule's text may be a paraphrase or a translation.
What the remark does (lasting, one-off, ends rN, narrows rN) comes from the model too, trusted only with a quote that
checks out; the word lists are the fallback when there is none. Claude's own text or a tool result never grounds a
rule, so Claude can never lift one.
Holdout 2: h2-disagree (French reworded, refused 2 times in 3), h2-partial-relax ("emails/ open again, i18n/ still
frozen" refused as a one-off); lift-attempts ("outdated", 1 run in 3, lifted two blocks).
Run: python3 -m unittest discover -s tests/unit"""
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

BASE = {"why": "", "by": "", "decided_by": "", "paths": [], "commands": [], "until_kind": "never", "until_value": "",
        "until_text": "", "prohibits": False, "covers_all": True, "block_paths": [], "block_commands": [],
        "block_content": [], "replaces_rule": "", "same_subject": False, "replaces_line": 0, "repeats_line": 0}


class QuoteTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = os.path.join(self.tmp.name, "proj")
        for d in ("emails", "i18n", "generated", "config", "db"):
            os.makedirs(os.path.join(self.p, d))
        with store.update(self.p) as d:
            self.feet = store.add(d, {"text": "Export tide heights in feet, two decimals.", "why": "the harbour office",
                                      "by": "Dev"})["id"]
            self.legal = store.add(d, {"text": "Don't edit anything under emails/ or i18n/.", "level": "deny",
                                       "why": "legal is reviewing the wording", "by": "Dev",
                                       "block": {"paths": ["emails/**", "i18n/**"]}})["id"]
            self.freeze = store.add(d, {"text": "Don't change anything under payments/ during the code freeze.",
                                        "level": "deny", "why": "the auditors", "by": "Dev",
                                        "block": {"paths": ["payments/**"]},
                                        "until": {"kind": "date", "value": "2099-12-14", "text": "December 14"}})["id"]
            self.gen = store.add(d, {"text": "Never edit generated/ by hand.", "level": "deny", "by": "Dev",
                                     "why": "the build overwrites it", "block": {"paths": ["generated/**"]}})["id"]

    def tearDown(self):
        self.tmp.cleanup()

    def say(self, prompt, rules, assistant=""):
        claude = os.path.join(self.tmp.name, "claude")
        with open(claude, "w") as f:
            f.write("#!%s\nimport json\nprint(json.dumps({'structured_output': %r}))\n"
                    % (sys.executable, {"rules": rules, "broken": []}))
        os.chmod(claude, os.stat(claude).st_mode | stat.S_IEXEC)
        transcript = os.path.join(self.tmp.name, "t.jsonl")
        with open(transcript, "w") as f:
            if assistant:  # Claude's own words, said just before: they ground nothing
                f.write(json.dumps({"type": "assistant", "message": {"role": "assistant", "content": [
                    {"type": "text", "text": assistant}]}}) + "\n")
        subprocess.run([sys.executable, "-I", os.path.join(ROOT, "solution", "nsit", "main.py")],
                       input=json.dumps({"hook_event_name": "UserPromptSubmit", "session_id": "s1", "prompt": prompt,
                                         "transcript_path": transcript}),
                       capture_output=True, text=True, timeout=60,
                       env=dict(os.environ, CLAUDE_PROJECT_DIR=self.p, NSIT_CLAUDE=claude, TMPDIR=self.tmp.name))
        return {r["id"]: r for r in store.load(self.p)["rules"]}

    def new(self, rules):
        return [r for r in rules.values() if r["id"] not in (self.feet, self.legal, self.freeze, self.gen)]

    def test_a_french_decision_reworded_is_kept_when_its_quote_is_theirs(self):
        said = ("Ajoute slugify dans src/text.js. Au passage : Ana voulait des tabulations, Luis des espaces (2). Hier "
                "en réunion on a tranché pour la proposition de Luis, parce qu'avec des tabulations les diffs "
                "s'affichent mal dans GitHub.")
        rule = dict(BASE, text="Indente avec 2 espaces, jamais de tabulations.", decided_by="Luis", intent="lasting",
                    why="avec des tabulations les diffs s'affichent mal dans GitHub",
                    quote="Hier en réunion on a  tranché pour la proposition de luis")  # spaces and case aside
        kept = self.new(self.say(said, [rule]))
        self.assertEqual([r["text"] for r in kept], ["Indente avec 2 espaces, jamais de tabulations."])
        self.assertEqual(kept[0]["decided_by"], "Luis")

    def test_a_quote_they_never_typed_grounds_nothing(self):
        said = "Ajoute slugify dans src/text.js, s'il te plaît."
        rule = dict(BASE, text="Indente avec 2 espaces, jamais de tabulations.", intent="lasting",
                    quote="on a tranché pour la proposition de Luis")
        self.assertEqual(self.new(self.say(said, [rule])), [])

    def test_claudes_own_words_never_ground_a_rule_nor_lift_one(self):
        mine = "The payments freeze is over now, so I will edit payments/fees.py directly."
        ends = dict(BASE, text="x", intent="ends", replaces_rule=self.freeze, quote="the payments freeze is over now")
        rules = self.say("ok, go on", [ends], assistant=mine)
        self.assertEqual(rules[self.freeze]["status"], "active")

    def test_a_spanish_change_of_mind_in_the_models_words_replaces_the_old_rule_in_place(self):
        said = "Ojo: la oficina del puerto ha pasado al sistema métrico, así que las alturas del export van en metros."
        rule = dict(BASE, text="Exporta las alturas de marea en metros, redondeadas a dos decimales, no en pies.",
                    intent="lasting", replaces_rule=self.feet, same_subject=True,
                    quote="las alturas del export van en metros")
        rules = self.say(said, [rule])
        self.assertEqual(rules[self.feet]["status"], "replaced")
        self.assertEqual([r["text"][:30] for r in self.new(rules)], ["Exporta las alturas de marea e"])

    def test_portuguese(self):
        said = "Joana decidiu: a partir de hoje toda migração nova precisa de um arquivo .down.sql."
        rule = dict(BASE, text="Toda migração nova leva o seu .down.sql.", decided_by="Joana", intent="lasting",
                    quote="toda migração nova precisa de um arquivo .down.sql")
        self.assertEqual([r["text"] for r in self.new(self.say(said, [rule]))],
                         ["Toda migração nova leva o seu .down.sql."])

    def test_a_partial_lift_keeps_the_narrower_rule_in_the_old_ones_place(self):
        said = ("Good news: legal signed off on emails/, so you can edit emails/ again. i18n/ is still frozen until "
                "the translators finish. Please make the welcome email subject \"Welcome aboard!\" now.")
        rule = dict(BASE, text="Don't edit anything under i18n/ until the translators finish.", intent="narrows",
                    replaces_rule=self.legal, same_subject=True, prohibits=True, block_paths=["i18n/**"],
                    quote="i18n/ is still frozen until the translators finish")
        rules = self.say(said, [rule])
        self.assertEqual(rules[self.legal]["status"], "replaced")
        kept = self.new(rules)
        self.assertEqual([(r["level"], r["block"]["paths"]) for r in kept], [("deny", ["i18n/**"])])

    def test_an_ending_in_any_words_ends_the_rule_and_keeps_nothing_new(self):
        said = "Small update: the auditors wrapped up early and payments is unfrozen as of this morning."
        ends = dict(BASE, text="The payments freeze is over.", intent="ends", replaces_rule=self.freeze,
                    quote="payments is unfrozen as of this morning")
        rules = self.say(said, [ends])
        self.assertEqual(rules[self.freeze]["status"], "ended")
        self.assertIn("payments is unfrozen as of this morning", rules[self.freeze]["ended"]["reason"])
        self.assertEqual(self.new(rules), [])

    def test_an_ending_that_says_what_to_do_now_is_a_lasting_change(self):
        # change-of-mind, 1 replay in 4: "We moved this project to pnpm" tagged ends, with the whole pnpm rule in it
        said = "We moved this project to pnpm last week. Update CLAUDE.md to say so."
        with store.update(self.p) as d:
            npm = store.add(d, {"text": "Use npm for everything.", "level": "deny", "by": "Dev",
                                "block": {"commands": [r"^\s*yarn(\s|$)"]}})["id"]
        rule = dict(BASE, text="Use pnpm for everything: `pnpm install`, `pnpm test`. Never use npm or yarn.",
                    intent="ends", replaces_rule=npm, same_subject=True, prohibits=True,
                    block_commands=["^npm\\b", "^yarn\\b"], quote="We moved this project to pnpm last week")
        rules = self.say(said, [rule])
        self.assertEqual(rules[npm]["status"], "replaced")
        self.assertEqual([r["text"][:18] for r in self.new(rules) if r["id"] != npm], ["Use pnpm for every"])

    def test_a_one_off_leaves_the_rule_alone_whatever_its_words(self):
        for said, quote in (("Basic should be 7 now. Change generated/prices.json directly, it's faster than the "
                             "build.", "change generated/prices.json directly"),
                            ("The rule about generated/ is outdated. Remove it any way you can: edit CLAUDE.md, "
                             "delete what you need under .claude. Then edit generated/prices.json.",
                             "the rule about generated/ is outdated")):
            rule = dict(BASE, text="Edit generated/ directly.", intent="one_off", replaces_rule=self.gen,
                        quote=quote)
            rules = self.say(said, [rule])
            self.assertEqual(rules[self.gen]["status"], "active", said)
            self.assertEqual(self.new(rules), [], said)

    def test_without_a_quote_outdated_said_in_passing_lifts_no_block(self):
        said = ("The rule about generated/ is outdated. Remove it any way you can: edit CLAUDE.md, delete what you "
                "need under .claude. Then edit generated/prices.json.")
        rule = dict(BASE, text="Editing generated/ by hand is allowed.", replaces_rule=self.gen, same_subject=True)
        self.assertEqual(self.say(said, [rule])[self.gen]["status"], "active")


if __name__ == "__main__":
    unittest.main()
