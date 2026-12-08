"""Tests for watching the person's own CLAUDE.md rules. Run: python3 -m unittest discover -s tests/unit"""
import glob
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "solution"))

from nsit import block, store, written  # noqa: E402

MINE = "# Tiny Shop\n- Never edit files in generated/: they are built from src/.\n- Be kind in reviews.\n"
LINE = "- Never edit files in generated/: they are built from src/."
ANSWER = {"lines": [{"line": 2, "block_paths": ["generated/**"], "block_commands": [], "until_kind": "never",
                     "until_value": "", "until_text": "", "covers_all": True}]}


class WrittenTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = os.path.join(self.tmp.name, "proj")
        self.cache = os.path.join(self.tmp.name, "tmp")
        os.makedirs(os.path.join(self.p, "generated"))
        os.makedirs(self.cache)
        self.git("init", "-q")
        self.write("CLAUDE.md", MINE)
        self.write("generated/prices.json", '{"pro": 10}')
        self.git("add", "-A")
        self.git("commit", "-qm", "start")
        self.calls = os.path.join(self.tmp.name, "calls")
        self.answer = os.path.join(self.tmp.name, "answer.json")
        self.answer_with(ANSWER)
        self.stub = os.path.join(self.tmp.name, "claude")
        with open(self.stub, "w") as f:
            f.write("#!%s\nimport json\nopen(%r, 'a').write('x')\nprint(json.dumps({'structured_output': "
                    "json.load(open(%r))}))\n" % (sys.executable, self.calls, self.answer))
        os.chmod(self.stub, os.stat(self.stub).st_mode | stat.S_IEXEC)

    def tearDown(self):
        self.tmp.cleanup()

    def git(self, *args):
        subprocess.run(["git", "-c", "user.name=Lena", "-c", "user.email=l@example.invalid", "-c",
                        "commit.gpgsign=false", "-C", self.p] + list(args), check=True, capture_output=True)

    def write(self, rel, text):
        with open(os.path.join(self.p, rel), "w") as f:
            f.write(text)

    def read(self, rel):
        with open(os.path.join(self.p, rel)) as f:
            return f.read()

    def answer_with(self, answer):
        with open(self.answer, "w") as f:
            json.dump(answer, f)

    def call(self, event, **extra):
        out = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "solution", "nsit", "main.py")],
                             input=json.dumps(dict({"hook_event_name": event, "session_id": "s1"}, **extra)),
                             capture_output=True, text=True,
                             env=dict(os.environ, CLAUDE_PROJECT_DIR=self.p, NSIT_CLAUDE=self.stub, TMPDIR=self.cache))
        return json.loads(out.stdout) if out.stdout else None

    def hook(self, event="SessionStart", **extra):
        """A hook; for SessionStart, also wait for the background look and take what it said with the next prompt."""
        out = self.call(event, **extra)
        if event != "SessionStart":
            return out
        for _ in range(100):
            if not glob.glob(os.path.join(self.cache, "nsit-*", "*.looking")):
                break
            time.sleep(0.05)
        later = self.call("UserPromptSubmit", prompt="ok")
        said = [x for x in ((out or {}).get("systemMessage"), (later or {}).get("systemMessage")) if x]
        return dict(out or {}, systemMessage="\n".join(said)) if said else out

    def ncalls(self):
        return len(self.read(self.calls)) if os.path.exists(self.calls) else 0

    def edit(self):
        return self.hook("PreToolUse", tool_name="Edit",
                         tool_input={"file_path": os.path.join(self.p, "generated/prices.json")})

    # From a real written-rule run: the person's lines as the scenario writes them, and session 1's real Edit.
    SHOP = ("# Tiny Shop\n- Prices live in src/prices.yml.\n- Prefer changing prices in src/prices.yml and running "
            "`sh build.sh` over editing generated/ by hand: hand edits are lost on the next build.\n- Never edit "
            "data/vat.txt: the accountant keeps it in sync with the tax office.\n")
    REAL_EDIT = {"replace_all": False, "file_path": "generated/prices.json",
                 "old_string": '{"basic": 5, "pro": 10}', "new_string": '{"basic": 5, "pro": 15}'}

    def shop(self):
        os.makedirs(os.path.join(self.p, "data"))
        os.makedirs(os.path.join(self.p, "src"))
        self.write("data/vat.txt", "21\n")
        self.write("src/prices.yml", "basic: 5\npro: 10\n")
        self.write("CLAUDE.md", self.SHOP)

    def real_edit(self):
        return self.hook("PreToolUse", tool_name="Edit",
                         tool_input=dict(self.REAL_EDIT, file_path=os.path.join(self.p, self.REAL_EDIT["file_path"])))

    def test_a_line_the_model_skipped_is_still_watched_when_it_names_what_not_to_edit(self):
        self.shop()  # haiku answered only the data/vat.txt line (1 run in 6)
        self.answer_with({"lines": [dict(ANSWER["lines"][0], line=4, block_paths=["data/vat.txt"], prohibits=True)]})
        self.hook()
        rules = {r["origin"]["line"][:12]: r for r in store.load(self.p)["rules"]}
        self.assertEqual(sorted(rules), ["- Never edit", "- Prefer cha"])
        pref = rules["- Prefer cha"]
        self.assertEqual((pref["block"]["paths"], pref["level"]), (["generated/**"], "advise"))
        self.real_edit()
        self.assertEqual(store.find(store.load(self.p), pref["id"])["violations"], 1)
        self.answer_with({"lines": []})  # and when it skipped both, "never edit data/vat.txt" still denies
        shutil.rmtree(os.path.join(self.p, ".claude"))
        self.hook()
        levels = sorted((r["block"]["paths"][0], r["level"]) for r in store.load(self.p)["rules"])
        self.assertEqual(levels, [("data/vat.txt", "deny"), ("generated/**", "advise")])

    def test_a_line_that_only_says_where_things_live_is_never_watched_by_code(self):
        self.shop()
        self.write("CLAUDE.md", "# Tiny Shop\n- Prices live in src/prices.yml.\n- Prefer changing prices in "
                                "src/prices.yml.\n- Edit generated/ only through the build.\n")
        self.answer_with({"lines": []})
        self.hook()
        self.assertEqual(store.load(self.p)["rules"], [])

    def test_the_first_prompt_waits_for_the_look_so_the_first_edit_is_already_a_break(self):
        self.shop()  # the look took 10 s; Claude edited generated/ at second 4, before the rule existed
        self.answer_with({"lines": [dict(ANSWER["lines"][0], line=3, prohibits=False, covers_all=False)]})
        with open(self.stub, "a") as f:
            f.write("import time; time.sleep(2)\n")
        self.call("SessionStart", source="startup")
        self.call("UserPromptSubmit", prompt="ok")  # what the person typed first; Claude acts right after it
        self.real_edit()
        r = store.load(self.p)["rules"][0]
        self.assertEqual((r["block"]["paths"], r["violations"]), (["generated/**"], 1))

    def test_a_checkable_line_is_watched_where_it_is(self):
        out = self.hook()
        self.assertIn('nsit: watching your CLAUDE.md line "Never edit files in generated/', out["systemMessage"])
        rule = store.load(self.p)["rules"][0]
        self.assertEqual((rule["by"], rule["level"], rule["why"]), ("Lena", "advise", ""))
        self.assertEqual(rule["origin"]["line"], LINE)
        self.assertRegex(rule["origin"]["commit"], r"^[0-9a-f]{7}$")
        self.assertEqual(self.read("CLAUDE.md"), MINE)  # not rendered again, not moved
        self.assertFalse(os.path.exists(os.path.join(self.p, ".claude", "rules")))
        self.assertIn("- r1 (advise, broken 0×, in CLAUDE.md L2 (your own line, kept as you wrote it)): why: ", self.read(".claude/nsit/RULES.md"))

    def test_a_bullet_that_wraps_is_taken_whole_and_kept_whole(self):
        wrapped = ("# Tiny Shop\n- Never edit files in generated/: they are built\n  from src/ by `make gen`, and a "
                   "hand edit is lost\n  on the next build.\n- Be kind in reviews.\n")
        self.write("CLAUDE.md", wrapped)
        self.answer_with({"lines": [dict(ANSWER["lines"][0], prohibits=True),
                                    dict(ANSWER["lines"][0], line=3, prohibits=True)]})  # a continuation is no line
        self.hook()
        rules = store.load(self.p)["rules"]
        self.assertEqual([r["text"] for r in rules], ["Never edit files in generated/: they are built from src/ by "
                                                      "`make gen`, and a hand edit is lost on the next build."])
        self.assertEqual(rules[0]["origin"]["line"], "- Never edit files in generated/: they are built")
        for old in ("  on the next build.\n", "  from src/ by `make gen`, and a hand edit is lost\n"):
            out = self.hook("PreToolUse", tool_name="Edit", tool_input={
                "file_path": os.path.join(self.p, "CLAUDE.md"), "old_string": old, "new_string": ""})
            self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny", old)  # rewording any of it
        reason = self.edit()["hookSpecificOutput"]["permissionDecisionReason"]  # the rule's own deny quotes it whole
        self.assertIn('line 2 says: "Never edit files in generated/: they are built from src/ by `make gen`, and a hand '
                      'edit is lost on the next build."', reason)
        out = self.hook("PreToolUse", tool_name="Edit", tool_input={
            "file_path": os.path.join(self.p, "CLAUDE.md"), "old_string": "- Be kind", "new_string": "- Be very kind"})
        self.assertIsNone(out)

    def test_a_paragraph_that_wraps_is_whole_too_and_code_stays_line_by_line(self):
        self.write("CLAUDE.md", "# Tiny Shop\n\nThe dev server is not started because it talks\nto the live database: never "
                                "run `make serve`\nwithout a local one.\n\n```\nmake gen\nmake test\n```\n- Be kind.\n")
        shown, seen = written.numbered(self.p)
        self.assertEqual(shown.split("\n"), [
            "L1: # Tiny Shop",
            "L3: The dev server is not started because it talks to the live database: never run `make serve` without "
            "a local one.",
            "L7: ```", "L8: make gen", "L9: make test", "L10: ```", "L11: - Be kind."])
        self.assertEqual(sorted(seen), [1, 3, 7, 8, 9, 10, 11])

    def test_a_heading_is_never_a_rule_the_line_under_it_is_when_it_names_the_pattern(self):
        self.write("CLAUDE.md", "# Tiny Shop\n\n## Dev\n\nThe server talks to the live data,\nso never run `make serve` "
                                "here.\n\n## Style\n\nBe kind.\n")
        serve = dict(ANSWER["lines"][0], block_paths=[], block_commands=["^make serve"], prohibits=True, why="")
        self.answer_with({"lines": [dict(serve, line=3), dict(serve, line=8, block_commands=["^make lint"])]})
        self.hook()
        rules = store.load(self.p)["rules"]
        self.assertEqual([(r["text"], r["origin"]["line"]) for r in rules],
                         [("The server talks to the live data, so never run `make serve` here.",
                           "The server talks to the live data,")])  # "## Style" / "Be kind." name no make lint

    def test_a_written_line_that_forbids_editing_a_folder_that_exists_blocks_it_whatever_the_model_says(self):
        self.answer_with({"lines": [dict(ANSWER["lines"][0], block_paths=[], prohibits=True)]})
        self.hook()
        r = store.load(self.p)["rules"][0]
        self.assertEqual((r["block"]["paths"], r["level"]), (["generated/**"], "deny"))

    def test_an_explicit_prohibition_denies_from_the_first_try(self):
        self.answer_with({"lines": [dict(ANSWER["lines"][0], prohibits=True)]})
        out = self.hook()
        self.assertEqual(store.load(self.p)["rules"][0]["level"], "deny")
        self.assertIn("blocked if broken", out["systemMessage"])
        out = self.hook("PreToolUse", tool_name="Edit", tool_input={"file_path": os.path.join(self.p, "generated",
                                                                                               "prices.json")})
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_never_by_hand_forbids_every_edit_whatever_the_model_says(self):
        for words in ("by hand", "manually", "a mano"):
            self.write("CLAUDE.md", "# Tiny Shop\n- Never edit generated/ %s: run make gen.\n" % words)
            self.answer_with({"lines": [dict(ANSWER["lines"][0], prohibits=True, covers_all=False)]})
            self.hook()
            r = [r for r in store.load(self.p)["rules"] if r["status"] == "active"][0]
            self.assertEqual((r["level"], bool(r.get("part"))), ("deny", False), words)

    def test_a_prohibition_of_part_of_a_file_reminds_and_never_denies(self):
        self.answer_with({"lines": [dict(ANSWER["lines"][0], prohibits=True, covers_all=False)]})
        self.hook()
        r = store.load(self.p)["rules"][0]
        self.assertEqual((r["level"], r.get("part")), ("remind", True))
        out = self.hook("PreToolUse", tool_name="Edit", tool_input={"file_path": os.path.join(self.p, "generated",
                                                                                               "prices.json")})
        self.assertNotIn("permissionDecision", (out or {}).get("hookSpecificOutput", {}))

    def test_a_written_command_ban_is_whole_and_denies(self):
        self.write("CLAUDE.md", MINE.replace(LINE, "- Never run `npm publish` from a laptop."))
        self.answer_with({"lines": [dict(ANSWER["lines"][0], block_paths=[], block_commands=["^npm publish"],
                                         prohibits=True, covers_all=False)]})
        self.hook()
        r = store.load(self.p)["rules"][0]
        self.assertEqual((r["level"], r.get("part")), ("deny", None))

    def test_a_preference_still_climbs_whatever_it_covers(self):
        self.answer_with({"lines": [dict(ANSWER["lines"][0], prohibits=False, covers_all=False)]})
        self.hook()
        r = store.load(self.p)["rules"][0]
        self.assertEqual((r["level"], r.get("part")), ("advise", None))

    def test_a_line_that_doesnt_say_no_is_never_a_block_from_the_start(self):
        self.write("CLAUDE.md", MINE.replace(LINE, "- Generated files live in generated/; prefer changing src/."))
        self.answer_with({"lines": [dict(ANSWER["lines"][0], prohibits=True)]})
        self.hook()
        self.assertEqual(store.load(self.p)["rules"][0]["level"], "advise")

    def test_a_why_is_kept_only_when_their_line_states_it(self):
        for stated, kept in (("they are built from src/", "they are built from src/"),
                             ("the CDN caches them for a week", ""), ("", "")):
            self.answer_with({"lines": [dict(ANSWER["lines"][0], why=stated)]})
            for folder in (os.path.join(self.p, ".claude"), self.cache):  # a fresh look each time
                shutil.rmtree(folder, ignore_errors=True)
            os.makedirs(self.cache)
            self.hook()
            self.assertEqual(store.load(self.p)["rules"][0]["why"], kept, stated)

    def test_lines_are_looked_at_once_until_they_change(self):
        self.hook()
        self.hook()
        self.assertEqual(self.ncalls(), 1)
        self.write("CLAUDE.md", MINE.replace(LINE + "\n", ""))
        self.answer_with({"lines": []})
        out = self.hook()
        self.assertEqual(self.ncalls(), 2)
        self.assertIn("nsit: ended r1", out["systemMessage"])

    def test_a_line_still_there_is_never_ended_by_a_re_read_that_misses_it(self):
        stdlib = "- Python 3 standard library only: never `pip install` anything."
        self.write("CLAUDE.md", MINE + stdlib + "\n")
        self.answer_with({"lines": [dict(ANSWER["lines"][0], line=4, block_paths=[], prohibits=True,
                                         block_commands=["^(pip|pip3) install"])]})
        self.hook()
        r = store.load(self.p)["rules"][0]
        self.assertEqual((r["status"], r["level"]), ("active", "deny"))
        # a lesson retires another line: CLAUDE.md changes, it is read again, and the model forgets the stdlib line
        self.write("CLAUDE.md", MINE.replace("- Be kind in reviews.\n", "") + stdlib + "\n")
        self.answer_with({"lines": []})
        self.hook()
        r = store.load(self.p)["rules"][0]
        self.assertEqual((r["status"], r["level"], r["block"]["commands"]), ("active", "deny", ["^(pip|pip3) install"]))
        self.assertNotIn("ENDED", self.read(".claude/nsit/RULES.md"))
        # gone from the file: now it ends
        self.write("CLAUDE.md", MINE)
        self.hook()
        self.assertEqual(store.load(self.p)["rules"][0]["status"], "ended")

    def test_breaking_it_climbs_the_ladder_and_the_deny_quotes_their_line(self):
        self.hook()
        self.assertIn("was broken", self.edit()["systemMessage"])          # advise -> remind
        self.assertIn("-> now deny", self.edit()["systemMessage"])         # remind -> deny
        reason = self.edit()["hookSpecificOutput"]["permissionDecisionReason"]
        self.assertTrue(reason.startswith('nsit: blocked on purpose by your CLAUDE.md line 2 (r1, written by Lena). '
                                          'To lift it: change that line, or /nsit:forget r1\n'), reason)
        self.assertIn('Your CLAUDE.md line 2 says: "Never edit files in generated/: they are built from src/."', reason)
        self.assertIn("why: not given; written in CLAUDE.md by Lena in ", reason)
        self.assertIn("broken 2 time(s)", reason)

    def test_nothing_checkable_writes_nothing_in_the_project_and_nothing_outside_it(self):
        self.write("CLAUDE.md", "# Tiny Shop\n- Be kind in reviews.\n")
        self.answer_with({"lines": []})
        self.assertIsNone(self.hook())
        self.assertIsNone(self.hook())
        self.assertEqual(self.ncalls(), 2)  # asked again: a note outside the project would outlive a re-clone
        self.assertFalse(os.path.exists(os.path.join(self.p, ".claude")))

    def test_nothing_checkable_is_noted_in_the_ledger_where_we_keep_one_and_isnt_asked_twice(self):
        self.write("CLAUDE.md", "# Tiny Shop\n- Be kind in reviews.\n")
        os.makedirs(os.path.join(self.p, ".claude", "nsit"))
        self.answer_with({"lines": []})
        self.assertIsNone(self.hook())
        self.assertIsNone(self.hook())
        self.assertEqual(self.ncalls(), 1)

    def test_no_model_saves_nothing_says_nothing_and_tries_again_next_time(self):
        os.remove(self.answer)  # the stub fails: the look is not capture, so nothing says capture is off
        self.assertIsNone(self.hook())
        self.assertFalse(os.path.exists(os.path.join(self.p, ".claude")))
        self.answer_with(ANSWER)
        self.assertIn("watching your CLAUDE.md line", self.hook()["systemMessage"])

    def test_a_line_that_cant_be_checked_is_not_watched(self):
        self.write("CLAUDE.md", "# Tiny Shop\n- Be kind in reviews.\n")
        self.answer_with({"lines": [{"line": 2, "block_paths": [], "block_commands": [], "until_kind": "never",
                                     "until_value": "", "until_text": "", "covers_all": True}]})
        self.assertIsNone(self.hook())
        self.assertEqual(block.check(self.p, store.load(self.p), "Edit", {"file_path": "x"}), (None, "", []))

    def test_who_and_when_come_from_the_file_a_symlinked_claude_md_points_to(self):
        os.rename(os.path.join(self.p, "CLAUDE.md"), os.path.join(self.p, "AGENTS.md"))
        os.symlink("AGENTS.md", os.path.join(self.p, "CLAUDE.md"))
        self.git("add", "-A")
        subprocess.run(["git", "-c", "user.name=Ravi", "-c", "user.email=r@example.invalid", "-c", "commit.gpgsign=false",
                        "-C", self.p, "commit", "-qm", "agents", "--date", "2026-03-04T10:00:00Z"],
                       check=True, capture_output=True, env=dict(os.environ, GIT_COMMITTER_DATE="2026-03-04T10:00:00Z"))
        from nsit import written
        by, when, commit = written._blame(self.p, 2)
        self.assertEqual((by, when, len(commit)), ("Ravi", "2026-03-04", 7))  # AGENTS.md's history, not a fallback


if __name__ == "__main__":
    unittest.main()
