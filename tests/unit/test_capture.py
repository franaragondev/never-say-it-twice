"""Tests for capture. The model is a stub (NSIT_CLAUDE): these test what code does with its answer.
Run: python3 -m unittest discover -s tests/unit"""
import json
import os
import stat
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "solution"))

from nsit import block, capture, notify, redact, render, store  # noqa: E402

FREEZE = {"text": "Leave pages/pricing.html alone.", "why": "the redesign rewrites it", "by": "Marina",
          "paths": ["pages/pricing.html"], "commands": [], "until_kind": "branch-merged", "until_value": "redesign",
          "until_text": "the redesign branch is merged", "prohibits": True, "covers_all": True, "block_paths": ["pages/pricing.html"],
          "block_commands": [], "replaces_rule": "", "replaces_line": 0}


class PrefilterTest(unittest.TestCase):
    def test_every_real_prompt_goes_to_the_model_in_any_language(self):
        for p in ["Marina says leave that page alone until the redesign is merged", "Fix the typo in pages/about.html",
                  "Ojo: `make test` ya no existe, ahora los tests se pasan con `./tareas test`.",
                  "Die API gibt Fehler immer als JSON zurück"]:
            self.assertTrue(capture.worth_asking(p), p)

    def test_trivial_prompts_stop_here(self):
        for p in ["hi", "yes go ahead", "  ok,   thanks  ", "/nsit:forget r1", "/review the whole project please"]:
            self.assertFalse(capture.worth_asking(p), p)

    def test_trivial_prompts_say_why_they_were_skipped(self):
        self.assertEqual([capture.skip(p) for p in ("ok go", "/review the whole project please", "Leave pages/ alone please")],
                         ["short", "slash", ""])

    def test_an_exact_repeat_is_skipped_only_in_the_same_session_and_only_when_it_left_a_rule(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, ".claude", "nsit"))
            data = store.empty()
            p = "Leave pages/pricing.html alone until the redesign merges"
            self.assertEqual(capture.skip(p, d, "s1", data), "")
            capture.asked(d, "s1", p, [])  # it kept nothing: the same words are asked again
            self.assertEqual(capture.skip(p, d, "s1", data), "")
            r = store.add(data, {"text": "Leave pages/pricing.html alone."})
            capture.asked(d, "s1", p, [r["id"]])
            self.assertEqual(capture.skip("Leave  pages/pricing.html alone until the redesign merges", d, "s1", data),
                             "repeat")
            self.assertEqual(capture.skip(p, d, "s2", data), "")  # another session asks again
            store.end(data, r["id"], "by hand")
            capture.asked(d, "s1", p, [r["id"]])
            self.assertEqual(capture.skip(p, d, "s1", data), "")  # its rule is gone from the ledger
            self.assertIn("prompts.json", open(os.path.join(d, ".claude", "nsit", ".gitignore")).read())
            self.assertNotIn(p, open(os.path.join(d, ".claude", "nsit", "prompts.json")).read())  # digests only

    def test_a_project_we_keep_nothing_in_never_skips_a_repeat_and_nothing_is_written(self):
        with tempfile.TemporaryDirectory() as d:
            capture.asked(d, "s1", "Leave pages/pricing.html alone please", ["r1"])
            self.assertEqual(os.listdir(d), [])
            self.assertEqual(capture.skip("Leave pages/pricing.html alone please", d, "s1", store.empty()), "")


class CheckedTest(unittest.TestCase):
    def setUp(self):
        self.data = store.empty()

    def test_a_freeze_is_kept_whole_and_enforced_from_the_start(self):
        r = capture.checked(FREEZE, self.data)
        self.assertEqual(r["where"], {"paths": ["pages/pricing.html"], "commands": []})
        self.assertEqual(r["until"], {"kind": "branch-merged", "value": "redesign",
                                      "text": "the redesign branch is merged"})
        self.assertEqual(r["block"], {"paths": ["pages/pricing.html"], "commands": []})
        self.assertEqual((r["level"], r["by"], r["why"]), ("deny", "user", "the redesign rewrites it (Marina)"))

    def test_part_of_a_file_is_a_reminder_when_it_is_edited_never_a_deny(self):
        cols = dict(FREEZE, text="Leave the column order of the summary export alone until v1.2.0.",
                    why="the harbour office's importer reads columns by position", by="",
                    paths=["tidewatch/export.py"], block_paths=["tidewatch/export.py"], until_kind="tag",
                    until_value="v1.2.0", until_text="v1.2.0 is tagged", covers_all=False)
        r = store.add(self.data, capture.checked(cols, self.data))
        self.assertEqual((r["level"], r["part"]), ("remind", True))
        self.assertEqual(capture.checked(dict(cols, covers_all=None), self.data)["level"], "remind")  # unsure = part
        only_where = capture.checked(dict(cols, block_paths=[]), self.data)  # the file given only as where
        self.assertEqual((only_where["level"], only_where["block"]["paths"]), ("remind", ["tidewatch/export.py"]))
        self.assertEqual(capture.checked(dict(cols, block_paths=[], paths=[]), self.data)["level"], "advise")
        for _ in range(3):  # editing the file never climbs it to deny
            block.count(self.data, r)
        self.assertEqual(r["level"], "remind")
        r["level"] = "deny"  # even a hand-set deny doesn't block a partial rule
        with tempfile.TemporaryDirectory() as p:
            decision, _, hits = block.check(p, self.data, "Edit", {"file_path": os.path.join(p, "tidewatch/export.py")})
        self.assertEqual((decision, [h[0]["id"] for h in hits]), (None, [r["id"]]))

    def test_a_prohibited_command_is_always_whole(self):
        pip = dict(FREEZE, text="Standard library only: never pip install anything.", paths=[], block_paths=[],
                   block_commands=["^(pip|pip3|python3? -m pip) install"], until_kind="never", until_value="",
                   until_text="")
        for covers in (False, None, True):
            r = capture.checked(dict(pip, covers_all=covers), self.data)
            self.assertEqual((r["level"], r["part"]), ("deny", False), covers)

    def test_nothing_checkable_means_advice_only(self):
        r = capture.checked(dict(FREEZE, block_paths=[], text="Be careful with pricing."), self.data)
        self.assertEqual((r["level"], r["block"]), ("advise", {}))
        r = capture.checked(dict(FREEZE, prohibits=False), self.data)
        self.assertEqual(r["level"], "advise")

    def test_paths_outside_the_project_and_bad_regexes_are_dropped(self):
        r = capture.checked(dict(FREEZE, paths=["../x", "/etc/passwd", "~/y", "./ok.md"],
                                 block_paths=["../z"], block_commands=["git push(", "rm -rf"]), self.data)
        self.assertEqual(r["where"]["paths"], ["ok.md"])
        self.assertEqual(r["block"], {"paths": [], "commands": ["rm -rf"]})

    def test_a_bad_until_becomes_never(self):
        r = capture.checked(dict(FREEZE, until_kind="date", until_value="next week"), self.data)
        self.assertEqual(r["until"]["kind"], "never")
        r = capture.checked(dict(FREEZE, until_kind="whenever"), self.data)
        self.assertEqual(r["until"]["kind"], "never")

    def test_until_text_is_the_end_in_short_never_the_models_comment(self):
        def until(kind, text, value="redesign"):
            return capture.checked(dict(FREEZE, until_kind=kind, until_value=value, until_text=text), self.data)["until"]
        for comment in ["No end condition was given.", "Not specified by the user", "indefinitely", "(none stated)",
                        "permanent", "n/a", "never", "sin fecha de fin"]:
            self.assertEqual(until("never", comment, "")["text"], "", comment)
        self.assertEqual(until("never", "until the client signs off", "")["text"], "the client signs off")
        self.assertEqual(until("never", "hasta que el cliente firme", "")["text"], "el cliente firme")
        self.assertEqual(until("branch-merged", "the redesign branch is merged (inferred from the remark)")["text"],
                         "the redesign branch is merged")
        long = "the redesign branch is merged into main after Marina and the client have reviewed every page " * 2
        u = until("branch-merged", long)
        self.assertLessEqual(len(u["text"]), 80)
        self.assertTrue(u["text"].endswith("…") and long.startswith(u["text"][:-1]), u["text"])
        self.assertEqual(render.until_text({"until": dict(u, text="")}), "branch redesign merged")

    def test_by_is_always_the_person_speaking_a_name_in_the_remark_goes_into_why(self):
        r = capture.checked(dict(FREEZE, by="Marina", why="Marina is redoing it"), self.data, "Dana")
        self.assertEqual((r["by"], r["why"]), ("Dana", "Marina is redoing it"))
        r = capture.checked(dict(FREEZE, by="Marina", why="the redesign rewrites it"), self.data, "Dana")
        self.assertEqual((r["by"], r["why"]), ("Dana", "the redesign rewrites it (Marina)"))
        r = capture.checked(dict(FREEZE, by="Marina", why=""), self.data)
        self.assertEqual((r["by"], r["why"]), ("user", ""))  # a name is no reason: "why: not given"

    def test_the_git_user_set_as_by_is_never_checked_as_the_models_words(self):
        said = "Ana from docs says: leave docs/api.md alone until we tag v2, she is rewriting it."
        rule = dict(FREEZE, text="Do not edit docs/api.md until the v2 tag is created.", why="Ana from docs is rewriting it",
                    by="Ana", paths=["docs/api.md"], block_paths=["docs/api.md"], until_kind="tag", until_value="v2",
                    until_text="until we tag v2")
        rules, refused = capture._grounded([rule], store.empty(), "E2E Tester", {}, said,
                                           "- Ask a tester before a release.", said)  # "tester": project text only
        self.assertEqual(([r["text"] for r in rules], refused), (["Do not edit docs/api.md until the v2 tag is created."], []))
        self.assertEqual(rules[0]["by"], "E2E Tester")

    def test_a_path_given_twice_is_kept_once(self):
        r = capture.checked(dict(FREEZE, paths=["./pages/pricing.html", "pages/pricing.html"],
                                 block_paths=["pages/pricing.html", "./pages/pricing.html"]), store.empty())
        self.assertEqual((r["where"]["paths"], r["block"]["paths"]), (["pages/pricing.html"], ["pages/pricing.html"]))

    def test_a_why_that_is_only_a_name_they_said_is_not_given(self):
        said = "Dana wrote: export heights in metres from now on, two decimals"
        for why in ("Dana", "Dana Ruiz", "Dana."):
            rules, _ = capture._grounded([dict(FREEZE, text="Export heights in metres, two decimals.", why=why, by="Dana",
                                               paths=[], block_paths=[], until_kind="never", until_value="",
                                               until_text="", prohibits=False)],
                                         store.empty(), "Ana", {}, said + " (Dana Ruiz)", "", said + " (Dana Ruiz)")
            self.assertEqual(rules[0]["why"], "", why)
        rules, _ = capture._grounded([dict(FREEZE, text="Export heights in metres, two decimals.", by="Dana",
                                           why="the harbour office went metric", paths=[], block_paths=[],
                                           until_kind="never", until_value="", until_text="", prohibits=False)],
                                     store.empty(), "Ana", {}, said + ": the harbour office went metric", "",
                                     said + ": the harbour office went metric")
        self.assertEqual(rules[0]["why"], "the harbour office went metric (Dana)")
        for why, said in (("GDPR", "GDPR says so"), ("accessibility", "Accessibility first"), ("Dana's boards", "Dana")):
            self.assertFalse(capture.only_a_name(why, said), why)

    def test_who_defaults_to_the_git_user_then_user(self):
        self.assertEqual(capture.checked(dict(FREEZE, by=""), self.data, "Ana")["by"], "Ana")
        self.assertEqual(capture.checked(dict(FREEZE, by=""), self.data)["by"], "user")

    def test_a_rule_about_something_else_doesnt_replace_one(self):
        data = store.empty()
        store.add(data, {"text": "Guardar las imágenes en paginas/img/ con texto alternativo.", "why": "accesibilidad"})
        r = capture.checked(dict(FREEZE, text="Do not edit anything under paginas/ until the redesign is merged.",
                                 replaces_rule="r1"), data)
        self.assertEqual(r["replaces"], "")
        r = capture.checked(dict(FREEZE, text="Imágenes en paginas/img/ siempre con texto alternativo y en WebP.",
                                 replaces_rule="r1"), data)
        self.assertEqual(r["replaces"], "r1")

    def test_a_replacement_in_another_language_naming_the_same_file_replaces(self):
        data = store.empty()
        store.add(data, {"text": "Export tide heights in feet, rounded to two decimal places, in tidewatch/export.py",
                         "why": "the tide boards are in feet", "where": {"paths": ["tidewatch/export.py"]}})
        r = capture.checked(dict(FREEZE, text="Exportar las alturas de marea en metros, redondeadas a dos decimales, "
                                              "en tidewatch/export.py", paths=["tidewatch/export.py"],
                                 replaces_rule="r1"), data)
        self.assertEqual(r["replaces"], "r1")

    def test_a_replacement_in_another_language_sharing_no_word_replaces_when_the_model_says_same_subject(self):
        data = store.empty()
        store.add(data, {"text": "Export heights in feet, with two decimals, not metres.", "why": "the tide boards",
                         "where": {"paths": ["tidewatch/export.py"]}})
        metres = dict(FREEZE, text="Exporta las alturas en metros, con dos decimales, no en pies.", paths=[],
                      block_paths=[], prohibits=False, until_kind="never", replaces_rule="r1")
        r = capture.checked(dict(metres, same_subject=True), data)
        self.assertEqual((r["replaces"], r["where"]["paths"]), ("r1", ["tidewatch/export.py"]))  # it takes its place
        for no in (dict(metres, same_subject=False), dict(metres), dict(metres, same_subject="yes"),
                   dict(metres, same_subject=True, replaces_rule="r7")):
            self.assertEqual(capture.checked(no, data)["replaces"], "", no)
        capture_ = capture.checked(dict(metres, same_subject=True), data)  # an ended rule is never replaced
        store.end(data, "r1", "by hand")
        self.assertEqual(capture.checked(dict(metres, same_subject=True), data)["replaces"], "")
        self.assertEqual(capture_["replaces"], "r1")

    def test_an_unrelated_rule_in_another_language_is_never_dropped(self):
        data = store.empty()
        store.add(data, {"text": "Use the logging module, not print(), inside the tidewatch/ package.",
                         "where": {"paths": ["tidewatch/**"]}})
        store.add(data, {"text": "Never edit `data/reference/vigo1.csv` by hand.", "where": {"paths": ["data/reference/**"]}})
        alt = dict(FREEZE, text="Guarda las imágenes en paginas/img/ en formato WebP.", paths=["paginas/img/**"],
                   block_paths=[], prohibits=False, until_kind="never")
        for rid in ("r1", "r2"):  # the model says same subject, wrongly: their paths don't meet
            self.assertEqual(capture.checked(dict(alt, replaces_rule=rid, same_subject=True), data)["replaces"], "", rid)
        quote = dict(alt, text="Ejecuta `make export` antes de cada release.", paths=[])
        self.assertEqual(capture.checked(dict(quote, replaces_rule="r2", same_subject=True), data)["replaces"], "")
        self.assertEqual(capture.checked(dict(alt, replaces_rule="r1"), data)["replaces"], "")  # no flag, no word
        self.assertEqual([r["status"] for r in data["rules"]], ["active", "active"])

    def test_their_reason_in_a_few_other_words_stays_the_models_filler_goes(self):
        said = ("Cambio de planes: Dana nos ha escrito y la oficina del puerto ya ha pasado al sistema métrico, así que "
                "a partir de ahora las alturas del export van en metros, con dos decimales.")
        self.assertFalse(capture.foreign_why("La oficina del puerto ya pasó al sistema métrico; Dana lo comunicó.", said))
        for filler in ("The user stated it as a standing requirement for the export",
                       "El usuario lo pidió como requisito permanente"):
            self.assertTrue(capture.foreign_why(filler, said), filler)

    def test_only_existing_active_rules_can_be_replaced(self):
        store.add(self.data, {"text": "Use npm."})
        self.assertEqual(capture.checked(dict(FREEZE, text="Use pnpm, not npm.", replaces_rule="r1"), self.data)["replaces"],
                         "r1")
        self.assertEqual(capture.checked(dict(FREEZE, text="Use pnpm, not npm.", replaces_rule="r9"), self.data)["replaces"],
                         "")

    def test_empty_or_odd_answers_are_ignored(self):
        self.assertIsNone(capture.checked(dict(FREEZE, text="  "), self.data))
        self.assertIsNone(capture.checked("Leave it", self.data))


class CorrectionTest(unittest.TestCase):
    def test_only_active_rules_can_be_named_as_broken(self):
        data = store.empty()
        store.add(data, {"text": "Never edit generated/."})
        store.add(data, {"text": "Old one."})
        store.end(data, "r2", "x")
        got = capture.broken_rules([{"rule": "r1", "how": "edited generated/prices.json"}, {"rule": "r2", "how": "x"},
                                    {"rule": "r9", "how": "x"}, {"rule": "r1", "how": "twice"}, "junk"], data)
        self.assertEqual([(r["id"], how) for r, how in got], [("r1", "edited generated/prices.json")])

    def test_a_repeat_of_a_rule_that_already_blocks_is_not_kept_again(self):
        data = store.empty()
        store.add(data, {"text": "Never edit generated/.", "block": {"paths": ["generated/**"]}})
        again = capture.checked(dict(FREEZE, block_paths=["generated/**"]), data)
        self.assertTrue(capture._same_block(again, data))
        self.assertFalse(capture._same_block(capture.checked(FREEZE, data), data))


class ExtractTest(unittest.TestCase):
    """Through the stub model, end to end: context in, rules kept, the person's line dropped."""

    def setUp(self):
        redact._cache.clear()
        self.tmp = tempfile.TemporaryDirectory()
        self.p = os.path.join(self.tmp.name, "proj")
        os.makedirs(os.path.join(self.p, "pages"))
        with open(os.path.join(self.p, "pages", "pricing.html"), "w") as f:
            f.write("<h1>Pricing</h1>")
        with open(os.path.join(self.p, "CLAUDE.md"), "w") as f:
            f.write("# Shop\n- Run tests with `npm test`.\n")
        self.seen_by_model = os.path.join(self.tmp.name, "prompt.txt")
        self.answer = os.path.join(self.tmp.name, "answer.json")
        stub = os.path.join(self.tmp.name, "claude")
        with open(stub, "w") as f:
            f.write("#!%s\nimport json, sys\nargs = sys.argv[1:]\nopen(%r, 'w').write(args[args.index('-p') + 1])\n"
                    "print(json.dumps({'structured_output': json.load(open(%r))}))\n"
                    % (sys.executable, self.seen_by_model, self.answer))
        os.chmod(stub, os.stat(stub).st_mode | stat.S_IEXEC)
        self.env = mock.patch.dict(os.environ, {"NSIT_CLAUDE": stub})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()
        redact._cache.clear()

    def model_says(self, rules):
        with open(self.answer, "w") as f:
            json.dump({"rules": rules}, f)

    def transcript(self, *calls):
        path = os.path.join(self.tmp.name, "t.jsonl")
        with open(path, "w") as f:
            f.write(json.dumps({"type": "user", "message": {"role": "user", "content": "hi"}}) + "\n")
            for tool, inp in calls:
                f.write(json.dumps({"type": "assistant", "message": {"role": "assistant", "content": [
                    {"type": "tool_use", "name": tool, "input": inp}]}}) + "\n")
        return path

    def test_restating_a_rule_is_not_a_break_only_doing_it_is(self):
        data = store.empty()
        r = store.add(data, {"text": "Use `npm run test` as the check, not `npm run build`."})
        r["block"] = {"paths": [], "commands": [r"^npm run build"]}
        store.add(data, {"text": "Leave pages/pricing.html alone.", "block": {"paths": ["pages/pricing.html"]}})
        store.add(data, {"text": "Write dates as YYYY-MM-DD."})  # nothing code can check: never counted from a remark
        with open(self.answer, "w") as f:
            json.dump({"rules": [], "broken": [{"rule": i, "how": "did it"} for i in ("r1", "r2", "r3")]}, f)
        prompt = {"prompt": "dont use npm run build to check things, use npm run test"}
        for calls, want in [((), []), ((("Bash", {"command": "npm run test"}),), []),
                            ((("Bash", {"command": "npm run build 2>&1 | tail"}),), ["r1"]),
                            ((("Edit", {"file_path": os.path.join(self.p, "pages/pricing.html")}),
                              ("Bash", {"command": "npm run build"})), ["r1", "r2"])]:
            got = capture.extract_all(self.p, dict(prompt, transcript_path=self.transcript(*calls)), data)[2]
            self.assertEqual([r["id"] for r, _ in got], want, calls)
        self.assertEqual(capture.extract_all(self.p, prompt, data)[2], [])  # no transcript, no proof

    def test_the_model_sees_files_lines_and_the_message_but_no_secrets(self):
        with open(os.path.join(self.p, ".env"), "w") as f:
            f.write("API_TOKEN=Zq81-Mw2-kk\n")
        self.model_says([])
        capture.extract(self.p, {"prompt": "Always use token Zq81-Mw2-kk for staging"}, store.empty())
        with open(self.seen_by_model) as f:
            sent = f.read()
        self.assertIn("pages/pricing.html", sent)
        self.assertIn("L2: - Run tests with `npm test`.", sent)
        self.assertIn("Always use token [redacted: API_TOKEN] for staging", sent)
        self.assertNotIn("Zq81-Mw2-kk", sent)

    def test_a_translated_replacement_may_reuse_the_words_of_the_rule_it_replaces(self):
        data = store.empty()
        feet = store.add(data, {"text": "Export tide heights in feet, rounded to two decimals, for the harbour office.",
                                "where": {"paths": ["pages/pricing.html"]}})
        self.model_says([dict(FREEZE, text="Export tide heights in metres for the harbour office.", why="", by="Dana",
                              paths=["pages/pricing.html"], prohibits=False, block_paths=[], until_kind="never",
                              until_value="", until_text="", replaces_rule=feet["id"])])
        rules = capture.extract(self.p, {"prompt": "Cambio de planes: la oficina del puerto ya ha pasado al sistema "
                                                   "métrico, las alturas van en metros."}, data)[0]
        self.assertEqual([(r["text"], r["replaces"]) for r in rules],
                         [("Export tide heights in metres for the harbour office.", feet["id"])])

    def test_recent_turns_are_read_from_the_transcript(self):
        t = os.path.join(self.tmp.name, "t.jsonl")
        with open(t, "w") as f:
            f.write(json.dumps({"type": "user", "message": {"content": "Look at pages/pricing.html"}}) + "\n")
            f.write(json.dumps({"type": "assistant", "message": {"content": [{"type": "text", "text": "Done."}]}}) + "\n")
            f.write("not json\n")
        self.model_says([])
        capture.extract(self.p, {"prompt": "leave that page alone", "transcript_path": t}, store.empty())
        with open(self.seen_by_model) as f:
            self.assertIn("user: Look at pages/pricing.html\nassistant: Done.", f.read())

    def test_a_rule_that_contradicts_their_line_replaces_it(self):
        self.model_says([dict(FREEZE, text="Run tests with `pnpm test`.", why="we moved to pnpm", paths=[],
                              block_paths=[], prohibits=False, until_kind="never", until_value="",
                              replaces_line=2)])
        data = store.empty()
        rules, seen = capture.extract(self.p, {"prompt": "we use pnpm now, not npm"}, data)
        events = capture.keep(self.p, data, rules, seen, "abcd1234", "2026-12-05")
        self.assertEqual([e[0] for e in events], ["added", "retired"])
        with open(os.path.join(self.p, "CLAUDE.md")) as f:
            self.assertEqual(f.read(), "# Shop\n- Run tests with `pnpm test`. <!-- nsit:r1 -->\n")  # in its place
        self.assertEqual(data["rules"][0]["session"], "abcd1234")

    BUILD_LINE = ("- Do **not** use `npm run build` as a routine check: it OOMs and connects to the **production** DB "
                  "— see `docs/dev/quality-gates.md`.")
    SAID = "dont use npm run build to check things here, its slow and hits the db. use npm run test"

    def say_build(self, claude_md, repeats=False):
        with open(os.path.join(self.p, "CLAUDE.md"), "w") as f:
            f.write(claude_md)
        self.model_says([dict(FREEZE, text="Don't use `npm run build` to check things; use `npm run test`.",
                              why="its slow and hits the db", paths=[], block_paths=[], block_commands=["npm run build"],
                              until_kind="never", until_value="", until_text="",
                              **({"repeats_line": 2, "replaces_line": 0} if repeats else {"replaces_line": 2}))])
        data = store.empty()
        rules, seen = capture.extract(self.p, {"prompt": self.SAID}, data)
        events = capture.keep(self.p, data, rules, seen, "abcd1234", "2026-12-07")
        render.sync(self.p, data)
        with open(os.path.join(self.p, "CLAUDE.md")) as f:
            return events, data, f.read()

    def test_a_remark_that_repeats_their_line_leaves_it_as_they_wrote_it(self):
        mine = "# Shop\n" + self.BUILD_LINE + "\n"
        events, data, now = self.say_build(mine)  # the model called it "contradicted or repeated": it repeats
        self.assertEqual(now, mine)  # their line, the production DB and the doc link with it, byte for byte
        self.assertEqual([e[0] for e in events], ["confirmed"])
        r = data["rules"][0]
        self.assertEqual((r["origin"]["line"], r["status"]), (self.BUILD_LINE, "active"))
        self.assertEqual(block.check(self.p, data, "Bash", {"command": "npm run build"})[0], "deny")
        with open(os.path.join(self.p, ".claude", "nsit", "RULES.md")) as f:
            index = f.read()
        self.assertIn("its slow and hits the db", index)  # the reason they didn't write: details, never their line
        self.assertNotIn("REPLACED", index)
        self.assertIn("already says this", notify.line(events[0], data))

    def test_a_remark_that_contradicts_their_line_still_replaces_it(self):
        events, data, now = self.say_build("# Shop\n- Run the checks with `npm run build`.\n")
        self.assertEqual([e[0] for e in events], ["added", "retired"])
        self.assertNotIn("Run the checks with `npm run build`.", now)
        self.assertIn("Don't use `npm run build` to check things; use `npm run test`.", now)
        # the model's "repeats" for a line that only names the thing: their line is not touched, the rule is its own
        events, data, now = self.say_build("# Shop\n- Builds go to `npm run build` output in dist/.\n", repeats=True)
        self.assertEqual(([e[0] for e in events], now.split("\n")[1]), (["added"], "- Builds go to `npm run build` output in dist/."))

    def replace_npm(self, **extra):
        answer = dict(FREEZE, text="Run tests with `pnpm test`, not `npm test`.", why="we moved to pnpm", paths=[],
                      commands=["^pnpm test"], block_paths=[], prohibits=False, until_kind="never", until_value="",
                      replaces_line=2, block_commands=["^npm test"])
        answer.update(extra)
        self.model_says([answer])
        data = store.empty()
        rules, seen = capture.extract(self.p, {"prompt": "we use pnpm now, npm test is gone"}, data)
        capture.keep(self.p, data, rules, seen)
        return data, data["rules"][0]

    def test_a_replacement_stays_where_claude_reads_it_and_watches_the_old_command(self):
        data, r = self.replace_npm()
        self.assertEqual(r["where"], {"paths": [], "commands": []})
        self.assertEqual((r["block"], r["level"]), ({"paths": [], "commands": ["^npm test"]}, "remind"))
        render.sync(self.p, data)
        with open(os.path.join(self.p, "CLAUDE.md")) as f:
            self.assertIn("- Run tests with `pnpm test`, not `npm test`.", f.read())
        self.assertEqual([r["id"] for r, _ in block.check(self.p, data, "Bash", {"command": "npm test -- --watch"})[2]],
                         ["r1"])
        self.assertEqual(block.check(self.p, data, "Bash", {"command": "pnpm test"})[2], [])

    def test_a_replacement_is_never_narrower_than_their_line(self):
        self.assertEqual(self.replace_npm(paths=["web/**"])[1]["where"]["paths"], [])

    def test_a_new_rule_keeps_the_reach_the_model_gave_it(self):
        self.model_says([dict(FREEZE, prohibits=False, block_paths=[], replaces_line=0)])
        data = store.empty()
        rules, seen = capture.extract(self.p, {"prompt": "leave pricing alone"}, data)
        capture.keep(self.p, data, rules, seen)
        self.assertEqual(data["rules"][0]["where"]["paths"], ["pages/pricing.html"])

    def test_an_old_command_pattern_that_catches_the_new_one_too_is_dropped(self):
        r = capture.checked(dict(FREEZE, text="Run tests with `pnpm test`.", prohibits=False, block_commands=["test"]),
                            store.empty())
        self.assertEqual((r["block"], r["level"]), ({}, "advise"))

    def test_a_line_about_something_else_is_not_dropped(self):
        self.model_says([dict(FREEZE, replaces_line=2)])
        data = store.empty()
        rules, seen = capture.extract(self.p, {"prompt": "leave pricing alone"}, data)
        self.assertEqual([e[0] for e in capture.keep(self.p, data, rules, seen)], ["added"])

    def test_no_model_means_nothing_kept(self):
        os.environ["NSIT_CLAUDE"] = os.path.join(self.tmp.name, "missing")
        self.assertEqual(capture.extract(self.p, {"prompt": "always use pnpm"}, store.empty())[0], None)


class NestedCallTest(unittest.TestCase):
    """How the nested claude is run, and the failure it leaves for the next SessionStart."""
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.args = os.path.join(self.tmp.name, "args.json")
        self.reply = os.path.join(self.tmp.name, "reply.txt")
        self.stub = os.path.join(self.tmp.name, "claude")
        with open(self.stub, "w") as f:
            f.write("#!%s\nimport json, os, sys\njson.dump([sys.argv[1:], os.environ.get('NSIT_INNER')], open(%r, 'w'))"
                    "\nsys.stdout.write(open(%r).read())\n" % (sys.executable, self.args, self.reply))
        os.chmod(self.stub, os.stat(self.stub).st_mode | stat.S_IEXEC)
        self.env = mock.patch.dict(os.environ, {"NSIT_CLAUDE": self.stub, "TMPDIR": self.tmp.name})
        self.env.start()
        tempfile.tempdir = None  # gettempdir reads TMPDIR again

    def tearDown(self):
        self.env.stop()
        tempfile.tempdir = None
        self.tmp.cleanup()

    def replies(self, obj):
        with open(self.reply, "w") as f:
            f.write(json.dumps(obj))

    def test_the_persons_settings_load_but_no_hooks(self):
        self.replies({"structured_output": {"rules": []}})
        self.assertEqual(capture.ask_model("hi", self.tmp.name), [])
        with open(self.args) as f:
            args, inner = json.load(f)
        self.assertNotIn("--setting-sources", args)  # "" dropped user settings: apiKeyHelper, its env
        self.assertEqual(json.loads(args[args.index("--settings") + 1]), {"disableAllHooks": True})
        for flag in ("--strict-mcp-config", "--no-session-persistence", "--disable-slash-commands"):
            self.assertIn(flag, args)
        self.assertEqual((args[args.index("--tools") + 1], args[args.index("--model") + 1], inner), ("", "haiku", "1"))

    def test_an_auth_error_is_kept_until_a_call_works(self):
        self.replies({"is_error": True, "result": "Invalid API key · Fix external API key"})
        self.assertIsNone(capture.ask_model("hi", self.tmp.name))
        self.assertEqual(capture.last_failure(), "Invalid API key · Fix external API key")
        self.replies({"structured_output": {"rules": []}})
        capture.ask_model("hi", self.tmp.name)
        self.assertIsNone(capture.last_failure())

    def test_no_claude_or_no_json_says_why(self):
        self.replies({})
        os.remove(self.reply)  # the stub dies with a traceback: its last line is the reason
        self.assertIsNone(capture.ask_model("hi", self.tmp.name))
        self.assertTrue(capture.last_failure().startswith("FileNotFoundError"), capture.last_failure())
        os.environ["NSIT_CLAUDE"] = os.path.join(self.tmp.name, "missing")
        self.assertIsNone(capture.ask_model("hi", self.tmp.name))
        self.assertEqual(capture.last_failure(), "can't run missing")


class FilesShownTest(unittest.TestCase):
    def test_in_a_big_repo_the_files_the_remark_names_are_shown_and_ground_it(self):
        import subprocess
        with tempfile.TemporaryDirectory() as p:
            for k in range(400):
                os.makedirs(os.path.join(p, "app", "f%03d" % k))
                open(os.path.join(p, "app", "f%03d" % k, "x.ts"), "w").close()
            os.makedirs(os.path.join(p, "src", "components", "landing"))
            open(os.path.join(p, "src", "components", "landing", "Banner.tsx"), "w").close()
            subprocess.run(["git", "init", "-q"], cwd=p, check=True)
            subprocess.run(["git", "add", "-A"], cwd=p, check=True)
            shown = capture._files(p, prompt="leave the banner component alone, marina is redoing it")
            self.assertLessEqual(len(shown), 300)
            self.assertEqual(shown[0], "src/components/landing/Banner.tsx")  # named by the remark: first
            self.assertEqual(shown[1:3], ["app/f000/x.ts", "app/f001/x.ts"])  # then the rest, as before

if __name__ == "__main__":
    unittest.main()
