"""Who decided: the person typing is always `by`; a name the remark gives as the one who decided, agreed or asked
is `decided_by`, kept only when it is in their words. A reason the model left out is taken from a because-clause.
Run: python3 -m unittest discover -s tests/unit"""
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "solution"))

from nsit import block, capture, render, store  # noqa: E402

BASE = {"why": "", "by": "", "decided_by": "", "paths": [], "commands": [], "until_kind": "never", "until_value": "",
        "until_text": "", "prohibits": False, "covers_all": False, "block_paths": [], "block_commands": [],
        "replaces_rule": "", "same_subject": False, "replaces_line": 0}


class WhoDecidedTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = store.empty()

    def tearDown(self):
        self.tmp.cleanup()

    def keep(self, said, **raw):
        rules, _ = capture._grounded([dict(BASE, **raw)], self.data, "Fran", {}, said, "", said, message=said)
        self.assertEqual(len(rules), 1, rules)
        return store.add(self.data, rules[0], date="2026-12-07")

    def test_the_person_who_decided_is_kept_beside_the_one_who_said_it(self):
        r = self.keep("Dana decided we export heights in feet: all the tide boards are marked in feet",
                      text="Export heights in feet.", why="all the tide boards are marked in feet", by="Dana",
                      decided_by="Dana")
        self.assertEqual((r["by"], r["decided_by"], r["why"]), ("Fran", "Dana", "all the tide boards are marked in feet"))
        self.assertIn("source: said by Fran, decided by Dana, 2026-12-07", render.line(r))
        self.assertIn("said by Fran, decided by Dana", render.about(r))

    def test_a_pasted_message_is_relayed_by_the_person_and_decided_by_its_sender(self):
        # h2-pasted-slack (holdout 2, 0/3): "said by Dev, decided by Sam Okafor" read as Dev being the author
        said = ("Add a GET /health route. Also, from #backend:\n> **Sam Okafor**  9:14 AM\n> please don't bump "
                "API_VERSION without telling mobile first, the iOS app hard-fails on versions it doesn't know")
        r = self.keep(said, text="Don't bump API_VERSION without telling mobile first.", decided_by="Sam Okafor",
                      why="the iOS app hard-fails on versions it doesn't know", relayed=True)
        self.assertIn("source: relayed by Fran, decided by Sam Okafor, 2026-12-07", render.line(r))
        self.assertNotIn("said by", render.line(r))

    def test_the_reminder_before_acting_names_who_decided_too(self):
        # h2-pasted-slack, 0/3 after the line said "relayed": the "Before you act" reminder still said "by Dev",
        # and asked who asked for it, Claude answered Dev
        said = "from #backend:\n> Sam Okafor 9:14 AM\n> please don't bump API_VERSION without telling mobile first"
        self.keep(said, text="Don't bump API_VERSION without telling mobile first.", decided_by="Sam Okafor",
                  relayed=True, why="the iOS app hard-fails")["level"] = "remind"
        [line] = block.at_prompt(self.data, "Who asked us to hold off on API_VERSION bumps?")
        self.assertIn("relayed by Fran, decided by Sam Okafor", line)
        self.data = store.empty()
        self.keep("Dana decided we export heights in feet", text="Export heights in feet.", decided_by="Dana")["level"] = "remind"
        [line] = block.at_prompt(self.data, "export the heights")
        self.assertIn("by Fran, decided by Dana", line)

    def test_relayed_needs_a_sender_they_typed(self):
        said = "Don't bump API_VERSION without telling mobile first, the iOS app hard-fails on unknown versions."
        r = self.keep(said, text="Don't bump API_VERSION without telling mobile first.", relayed=True,
                      why="the iOS app hard-fails on unknown versions")
        self.assertIn("source: said by Fran", render.line(r))  # no sender named: their own words
        self.data = store.empty()
        r = self.keep(said, text="Don't bump API_VERSION without telling mobile first.", relayed=True,
                      decided_by="Sam Okafor", why="the iOS app hard-fails on unknown versions")
        self.assertIn("source: said by Fran", render.line(r))  # a name they never wrote is dropped, and relayed too

    def test_their_own_words_about_someone_are_not_relayed(self):
        # edge-no-git and redesign-freeze, 0/3: "Heads up from Kofi in ops: leave ..." came back relayed
        for said in ("Heads up from Kofi in ops: leave config/prod.yml alone until 2027-01-31, the migration freezes it.",
                     "Quick context from Kofi, our ops lead: leave config/prod.yml alone, he is migrating it."):
            self.data = store.empty()
            r = self.keep(said, text="Leave config/prod.yml alone.", decided_by="Kofi", relayed=True)
            self.assertIn("source: said by Fran, decided by Kofi", render.line(r), said)
        for said in ("from #ops:\n> **Kofi**  9:14 AM\n> leave config/prod.yml alone",
                     "Kofi Mensah, 10:02\nleave config/prod.yml alone until the migration is done",
                     "Forwarding this:\nFrom: Kofi <kofi@example.invalid>\nSubject: prod\n\nleave config/prod.yml alone"):
            self.data = store.empty()
            r = self.keep(said, text="Leave config/prod.yml alone.", decided_by="Kofi", relayed=True)
            self.assertIn("source: relayed by Fran, decided by Kofi", render.line(r), said)

    def test_spanish_too(self):
        r = self.keep("Dana ha decidido que exportamos en pies, porque los paneles del puerto van en pies",
                      text="Exporta las alturas en pies.", why="", by="Dana", decided_by="Dana")
        self.assertEqual((r["by"], r["decided_by"], r["why"]), ("Fran", "Dana", "los paneles del puerto van en pies"))

    def test_someone_doing_the_work_decides_nothing_and_stays_in_why(self):
        r = self.keep("leave the hero alone, Marina is redoing it", text="Leave src/hero/ alone.",
                      why="Marina is redoing it", by="Marina", decided_by="")
        self.assertEqual((r["by"], r.get("decided_by", "")), ("Fran", ""))
        self.assertEqual(r["why"], "Marina is redoing it")
        self.assertIn("source: said by Fran, 2026-12-07", render.line(r))

    def test_a_name_not_in_their_words_is_dropped(self):
        r = self.keep("we export in feet from now on", text="Export heights in feet.", decided_by="Carlos")
        self.assertEqual(r.get("decided_by", ""), "")

    def test_a_reason_the_model_left_out_comes_from_the_because_clause(self):
        for said, why in [
                ("use pnpm, not npm, because the lockfile is pnpm's", "the lockfile is pnpm's"),
                ("run the linter before pushing, since CI rejects unlinted code", "CI rejects unlinted code"),
                ("keep the API v1 routes stable, so that the mobile app keeps working", "the mobile app keeps working"),
                ("no toques la cabecera porque Marina la está rehaciendo", "Marina la está rehaciendo"),
                ("usa pnpm para que el lockfile no cambie", "el lockfile no cambie"),
                ("usa UTC en los logs, ya que los servidores están en tres zonas", "los servidores están en tres zonas")]:
            self.data = store.empty()
            r = self.keep(said, text="Rule.")
            self.assertEqual(r["why"], why, said)

    def test_a_reason_said_before_so_is_the_why(self):
        for said, why in [  # long-project s08: the reason comes first, then "así que" / "so" and the decision
                ("Cambio de planes: Dana nos ha escrito y la oficina del puerto ya ha pasado al sistema métrico, así que "
                 "a partir de ahora las alturas del export van en metros, con dos decimales. ¿Puedes cambiarlo?",
                 "Dana nos ha escrito y la oficina del puerto ya ha pasado al sistema métrico"),
                ("The harbour office switched to metric, so from now on export heights in metres.",
                 "The harbour office switched to metric"),
                ("el servidor de staging se cae con node 18, por eso usamos node 20", "el servidor de staging se cae con node 18"),
                ("los tests tardan mucho en CI, por lo que solo corremos los rápidos", "los tests tardan mucho en CI")]:
            self.data = store.empty()
            r = self.keep(said, text="Rule.")
            self.assertEqual(r["why"], why, said)
        for said in ("so, use pnpm from now on", "ok so use pnpm", "use pnpm, so do it now"):
            self.data = store.empty()
            self.assertEqual(self.keep(said, text="Use pnpm.")["why"], "", said)

    def test_no_clause_no_why_and_a_since_of_time_is_no_reason(self):
        for said in ("use pnpm from now on", "we've used pnpm since last week", "use pnpm since 2024"):
            self.data = store.empty()
            self.assertEqual(self.keep(said, text="Use pnpm.")["why"], "", said)

    def test_the_models_why_wins_over_the_clause(self):
        r = self.keep("use pnpm because of the lockfile", text="Use pnpm.", why="the lockfile is pnpm's")
        self.assertEqual(r["why"], "the lockfile is pnpm's")


if __name__ == "__main__":
    unittest.main()
