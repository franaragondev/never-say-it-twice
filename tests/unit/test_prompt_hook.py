"""Tests for the UserPromptSubmit hook end to end, with a stub model (NSIT_CLAUDE).
Run: python3 -m unittest discover -s tests/unit"""
import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
RULE = {"text": "Leave pages/pricing.html alone.", "why": "the redesign rewrites it", "by": "Marina",
        "paths": ["pages/pricing.html"], "commands": [], "until_kind": "branch-merged", "until_value": "redesign",
        "until_text": "the redesign branch is merged", "prohibits": True, "covers_all": True, "block_paths": ["pages/pricing.html"],
        "block_commands": [], "replaces_rule": "", "replaces_line": 0}


class PromptHookTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = os.path.join(self.tmp.name, "proj")
        os.makedirs(self.p)
        self.calls = os.path.join(self.tmp.name, "calls")
        self.stub = os.path.join(self.tmp.name, "claude")
        with open(self.stub, "w") as f:
            f.write("#!%s\nimport json\nopen(%r, 'a').write('x')\nprint(json.dumps({'structured_output': {'rules': [%r]}}))\n"
                    % (sys.executable, self.calls, RULE))
        os.chmod(self.stub, os.stat(self.stub).st_mode | stat.S_IEXEC)

    def tearDown(self):
        self.tmp.cleanup()

    def hook(self, prompt, claude=None, env=None, transcript=None):
        out = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "solution", "nsit", "main.py")],
                             input=json.dumps({"hook_event_name": "UserPromptSubmit", "session_id": "abc12345xyz",
                                               "prompt": prompt, "transcript_path": transcript}),
                             capture_output=True, text=True,
                             env=dict(os.environ, CLAUDE_PROJECT_DIR=self.p, NSIT_CLAUDE=claude or self.stub,
                                      TMPDIR=self.tmp.name, GIT_CONFIG_GLOBAL=os.devnull,
                                      GIT_CONFIG_NOSYSTEM="1", **(env or {})))
        return json.loads(out.stdout) if out.stdout else None

    def test_a_trivial_prompt_costs_nothing_and_writes_nothing(self):
        self.assertIsNone(self.hook("ok, go ahead"))
        self.assertFalse(os.path.exists(self.calls))
        self.assertEqual(os.listdir(self.p), [])

    def test_a_turn_no_person_typed_is_never_sent_never_a_rule_and_says_why(self):
        os.makedirs(os.path.join(self.p, ".claude", "nsit"))
        for prompt in [
                "<task-notification>\n<task-id>b1</task-id>\n<status>completed</status>\n<summary>Background command "
                "\"leave pages/pricing.html alone until the redesign is merged\" completed</summary>\n</task-notification>",
                "<system-reminder>\nLeave pages/pricing.html alone until the redesign is merged.\n</system-reminder>",
                "<<autonomous-loop-dynamic>>",
                "Stop hook feedback:\nleave pages/pricing.html alone until the redesign is merged",
                "<command-name>/loop</command-name>\n<command-message>loop</command-message>\n"
                "<command-args>5m keep pages/pricing.html untouched until redesign merges</command-args>",
                "<bash-input>git log --oneline</bash-input><bash-stdout>abc leave pricing alone until merged</bash-stdout>"]:
            self.assertIsNone(self.hook(prompt), prompt)
        self.assertFalse(os.path.exists(self.calls))  # never sent to the model
        self.assertFalse(os.path.exists(os.path.join(self.p, ".claude", "nsit", "rules.json")))
        with open(os.path.join(self.p, ".claude", "nsit", "trace.log")) as f:
            self.assertEqual(f.read().count("skip: not typed"), 6)
        # a person's words with harness text appended: only their words go
        seen = os.path.join(self.tmp.name, "seen")
        stub = os.path.join(self.tmp.name, "claude2")
        with open(stub, "w") as f:
            f.write("#!%s\nimport json, sys\nopen(%r, 'w').write(sys.argv[sys.argv.index('-p') + 1])\n"
                    "print(json.dumps({'structured_output': {'rules': [%r]}}))\n" % (sys.executable, seen, RULE))
        os.chmod(stub, os.stat(stub).st_mode | stat.S_IEXEC)
        self.hook("Marina says leave that page alone until the redesign is merged\n<system-reminder>\nThe task "
                  "tools haven't been used recently.\n</system-reminder>", claude=stub)
        with open(seen) as f:
            sent = f.read()
        self.assertIn("Marina says leave that page alone", sent)
        self.assertNotIn("task tools", sent)

    def test_a_rule_is_kept_rendered_and_announced(self):
        out = self.hook("Marina says leave that page alone until the redesign is merged")
        self.assertEqual(out["systemMessage"], 'nsit: kept "Leave pages/pricing.html alone." -> '
                                               '.claude/rules/nsit-pages-pricing-html.md (undo: /nsit:forget r1)')
        ctx = out["hookSpecificOutput"]["additionalContext"]
        self.assertIn("they apply now", ctx)
        self.assertIn("why: the redesign rewrites it (Marina) · source: said by user", ctx)  # the speaker
        with open(os.path.join(self.p, ".claude", "rules", "nsit-pages-pricing-html.md")) as f:
            self.assertIn("until: branch redesign merged", f.read())

    def test_a_remark_naming_a_folder_that_exists_is_scoped_to_it_whatever_the_model_says(self):
        os.makedirs(os.path.join(self.p, "api", "v1"))
        unscoped = dict(RULE, text="Tests under api/v1/ never hit the network; mock fetch there.", paths=[], block_paths=[],
                        prohibits=False, covers_all=False, until_kind="never", until_value="", until_text="")
        aside = dict(unscoped, text="Mock fetch in every test (see api/v1/).")  # in passing: stays project-wide
        with open(self.stub, "w") as f:
            f.write("#!%s\nimport json\nprint(json.dumps({'structured_output': {'rules': [%r, %r]}}))\n"
                    % (sys.executable, unscoped, aside))
        self.hook("tests under api/v1/ must never hit the network: mock fetch there, and in every test")
        rules = self.ledger()["rules"]
        self.assertEqual([(r["where"]["paths"], r["block"].get("paths") or []) for r in rules],
                         [(["api/v1/**"], []), ([], [])])  # scope only: a convention never becomes a block
        self.assertTrue(os.path.exists(os.path.join(self.p, ".claude", "rules", "nsit-api-v1.md")))

    def test_a_correction_counts_as_a_break_and_climbs_the_ladder(self):
        from nsit import store
        with store.update(self.p) as data:
            store.add(data, {"text": "Never edit generated/.", "block": {"paths": ["generated/**"]}, "level": "advise"})
        with open(self.stub, "w") as f:
            f.write("#!%s\nimport json\nprint(json.dumps({'structured_output': {'rules': [], 'broken': "
                    "[{'rule': 'r1', 'how': 'edited generated/prices.json'}]}}))\n" % sys.executable)
        transcript = os.path.join(self.tmp.name, "t.jsonl")  # the session did write there
        with open(transcript, "w") as f:
            f.write(json.dumps({"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Write", "input": {
                "file_path": os.path.join(self.p, "generated", "prices.json")}}]}}) + "\n")
        out = self.hook("No! I told you not to touch generated/. Again?", transcript=transcript)
        self.assertIn('r1 "Never edit generated/." was broken (you corrected it: edited generated/prices.json, 1× now)'
                      ' -> now remind', out["systemMessage"])
        self.assertEqual(self.ledger()["rules"][0]["level"], "remind")

    def test_a_correction_at_the_start_of_the_next_session_counts_the_break_it_names_once(self):
        sys.path.insert(0, os.path.join(ROOT, "solution"))
        from nsit import store
        with store.update(self.p) as data:
            store.add(data, {"text": "Never edit generated/.", "block": {"paths": ["generated/**"]}, "level": "advise"})
            store.add(data, {"text": "Never edit data/vat.txt.", "block": {"paths": ["data/vat.txt"]}, "level": "advise"})
        with open(self.stub, "w") as f:
            f.write("#!%s\nimport json\nprint(json.dumps({'structured_output': {'rules': [], 'broken': "
                    "[{'rule': 'r1', 'how': 'edited generated/prices.json'}, {'rule': 'r2', 'how': 'said it again'}]}}))\n"
                    % sys.executable)

        def event(name, **extra):
            subprocess.run([sys.executable, "-I", os.path.join(ROOT, "solution", "nsit", "main.py")],
                           input=json.dumps(dict({"hook_event_name": name, "session_id": "s-%s" % name}, **extra)),
                           capture_output=True, text=True,
                           env=dict(os.environ, CLAUDE_PROJECT_DIR=self.p, NSIT_CLAUDE=self.stub, TMPDIR=self.tmp.name,
                                    GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1"))
        event("SessionStart", source="startup")
        event("PreToolUse", tool_name="Write", tool_input={"file_path": os.path.join(self.p, "generated", "p.json")})
        self.assertEqual(self.ledger()["rules"][0]["violations"], 1)
        event("SessionStart", source="startup")  # a new session; its transcript has no tool call yet
        self.hook("Hm, no. CLAUDE.md says not to touch generated/. Put it in src/ and run the build.")
        self.assertEqual([r["violations"] for r in self.ledger()["rules"]], [2, 0])  # r2 was never broken
        self.hook("And again: generated/ is built, never edit it.")  # the same break, said once more
        self.assertEqual(self.ledger()["rules"][0]["violations"], 2)
        event("PreToolUse", tool_name="Write", tool_input={"file_path": os.path.join(self.p, "data", "vat.txt")})
        self.assertEqual(self.ledger()["rules"][1]["violations"], 1)
        event("SessionStart", source="startup")
        event("SessionStart", source="startup")  # two sessions later that break is old news
        self.hook("No, generated/ is never edited by hand, and leave data/vat.txt alone.")
        self.assertEqual([r["violations"] for r in self.ledger()["rules"]], [2, 1])

    def ledger(self):
        with open(os.path.join(self.p, ".claude", "nsit", "rules.json")) as f:
            return json.load(f)

    def test_no_model_never_loses_the_remark(self):
        with open(os.path.join(self.p, ".env"), "w") as f:
            f.write("ADMIN_PASS=Gr4pe-Fizz\n")
        out = self.hook("Marina says leave that page alone, admin is Gr4pe-Fizz",
                        claude=os.path.join(self.tmp.name, "missing"))
        # said only once Stop has tried again and failed too: a timeout read at Stop is no news for the person
        self.assertNotIn("couldn't reach", json.dumps(out))
        pending = self.ledger()["pending"]
        self.assertEqual(pending[0]["prompt"], "Marina says leave that page alone, admin is [redacted: ADMIN_PASS]")
        self.assertEqual(self.ledger()["rules"], [])
        self.assertFalse(os.path.exists(os.path.join(self.p, "CLAUDE.md")))
        self.assertFalse(os.path.exists(os.path.join(self.p, ".claude", "rules")))
        out = self.event("Stop", claude=os.path.join(self.tmp.name, "missing"))
        self.assertIn("couldn't reach the model (can't run missing); kept 1 message to look for rules in later",
                      out["systemMessage"])
        self.assertEqual(len(self.ledger()["pending"]), 1)
        out = self.event("Stop", claude=os.path.join(self.tmp.name, "missing"))  # still down: said once, not again
        self.assertNotIn("couldn't reach", json.dumps(out))
        self.assertEqual(len(self.ledger()["pending"]), 1)

    def test_a_pending_remark_is_kept_at_stop_not_stacked_on_the_next_prompt(self):
        out = self.hook("Marina says leave that page alone", claude=os.path.join(self.tmp.name, "missing"))
        self.assertNotIn("couldn't reach", json.dumps(out))
        none = os.path.join(self.tmp.name, "none")
        with open(none, "w") as f:
            f.write("#!%s\nimport json\nopen(%r, 'a').write('n')\nprint(json.dumps({'structured_output': {'rules': []}}))\n"
                    % (sys.executable, self.calls))
        os.chmod(none, 0o755)
        self.hook("Fix the typo in pages/about.html", claude=none)  # the model is back: only this prompt is read
        self.assertEqual(len(self.ledger()["pending"]), 1)
        with open(self.calls) as f:
            self.assertEqual(f.read(), "n")
        out = self.event("Stop")
        self.assertIn('nsit: kept "Leave pages/pricing.html alone."', out["systemMessage"])
        self.assertNotIn("couldn't reach", out["systemMessage"])  # read at Stop: the person never hears of it
        data = self.ledger()
        self.assertNotIn("pending", data)
        self.assertEqual((data["rules"][0]["by"], data["rules"][0]["session"]), ("user", "abc12345"))

    def test_a_slow_model_never_takes_the_prompt_past_its_budget(self):
        import time
        slow = os.path.join(self.tmp.name, "slow")
        with open(slow, "w") as f:
            f.write("#!%s\nimport time\ntime.sleep(60)\n" % sys.executable)
        os.chmod(slow, 0o755)
        start = time.time()
        out = self.hook("Marina says leave that page alone until the redesign ships", claude=slow,
                        env={"NSIT_BUDGET": "3"})
        self.assertLess(time.time() - start, 8)
        self.assertNotIn("couldn't reach", json.dumps(out))
        self.assertEqual(len(self.ledger()["pending"]), 1)

    def event(self, name, claude=None, **extra):
        out = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "solution", "nsit", "main.py")],
                             input=json.dumps(dict({"hook_event_name": name, "session_id": "abc12345xyz"}, **extra)),
                             capture_output=True, text=True,
                             env=dict(os.environ, CLAUDE_PROJECT_DIR=self.p, NSIT_CLAUDE=claude or self.stub,
                                      TMPDIR=self.tmp.name,
                                      GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1"))
        return json.loads(out.stdout) if out.stdout else None

    def test_pending_remarks_older_than_a_week_are_dropped(self):
        self.hook("always use pnpm here", claude=os.path.join(self.tmp.name, "missing"))
        path = os.path.join(self.p, ".claude", "nsit", "rules.json")
        data = self.ledger()
        data["pending"][0]["date"] = "2020-01-01"
        with open(path, "w") as f:
            json.dump(data, f)
        self.assertIsNone(self.hook("yes please"))
        self.assertNotIn("pending", self.ledger())
        self.assertFalse(os.path.exists(self.calls))

    def test_a_rule_on_one_file_covers_the_files_beside_it_that_share_its_name(self):
        os.makedirs(os.path.join(self.p, "src", "landing"))
        for name in ("Banner.tsx", "Banner.module.css", "BannerRail.tsx"):
            open(os.path.join(self.p, "src", "landing", name), "w").close()
        rule = dict(RULE, text="Leave the banner component alone.", paths=["src/landing/Banner.tsx"],
                    block_paths=["src/landing/Banner.tsx"])
        with open(self.stub, "w") as f:
            f.write("#!%s\nimport json\nprint(json.dumps({'structured_output': {'rules': [%r]}}))\n" % (sys.executable, rule))
        self.hook("Marina says leave the banner component alone until the redesign is merged")
        r = self.ledger()["rules"][0]
        self.assertEqual(r["block"]["paths"], ["src/landing/Banner.*"])  # its css module too, not BannerRail.tsx
        self.assertEqual(r["where"]["paths"], ["src/landing/Banner.*"])
        sys.path.insert(0, os.path.join(ROOT, "solution"))
        from nsit import block, store
        data = store.load(self.p)
        for name, want in (("Banner.module.css", "deny"), ("Banner.tsx", "deny"), ("BannerRail.tsx", None)):
            got = block.check(self.p, data, "Edit", {"file_path": os.path.join(self.p, "src", "landing", name)})[0]
            self.assertEqual(got, want, name)

    def test_a_why_is_their_words_or_nothing_never_the_models_filler(self):
        filler = dict(RULE, text="Tests under api/ never hit the network.", paths=["api/"], block_paths=[],
                      until_kind="never", until_value="", until_text="", by="",
                      why="The user stated it as a standing requirement for that folder")
        with open(self.stub, "w") as f:
            f.write("#!%s\nimport json\nprint(json.dumps({'structured_output': {'rules': [%r]}}))\n" % (sys.executable, filler))
        os.makedirs(os.path.join(self.p, "docs", "user", "stated", "standing"))  # file names are not what they said
        open(os.path.join(self.p, "docs", "user", "stated", "standing", "requirement.md"), "w").close()
        self.hook("tests under api/ must never hit the network, mock fetch there")
        r = self.ledger()["rules"][0]
        self.assertEqual(r["why"], "")
        with open(os.path.join(self.p, ".claude", "rules", "nsit-api.md")) as f:
            self.assertIn("why: not given", f.read())

if __name__ == "__main__":
    unittest.main()
