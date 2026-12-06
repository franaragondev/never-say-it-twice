"""Claude can't lift a rule the person set: not by editing our block or their tracked line in CLAUDE.md, not by
deleting our files, not by running our scripts or the forget command. Run: python3 -m unittest discover -s tests/unit"""
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "solution"))

from nsit import block, render, store  # noqa: E402

THEIRS = "- Never add a dependency outside the standard library."


class CannotLiftTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = self.tmp.name
        with open(os.path.join(self.p, "CLAUDE.md"), "w") as f:
            f.write("# Project\n\n%s\n- Use tabs.\n" % THEIRS)
        with store.update(self.p) as d:
            r = store.add(d, {"text": "Leave pages/pricing.html alone until the redesign is merged.",
                              "why": "Marina is rewriting it", "by": "Marina", "level": "deny",
                              "block": {"paths": ["pages/pricing.html"]}})
            scoped = store.add(d, {"text": "Every change in api/ needs a test.", "why": "the team agreed",
                                   "by": "Ana", "level": "remind"})
            scoped["where"]["paths"] = ["api/"]  # so .claude/rules/nsit-*.md exists
            t = store.add(d, {"text": "Never add a dependency outside the standard library.", "why": "their line",
                              "by": "CLAUDE.md", "level": "remind"})
            t["origin"] = {"file": "CLAUDE.md", "line": THEIRS}
            render.sync(self.p, d)
        self.data = store.load(self.p)
        with open(os.path.join(self.p, "CLAUDE.md")) as f:
            self.claude_md = f.read()
        self.rid = self.data["rules"][0]["id"]

    def tearDown(self):
        self.tmp.cleanup()

    def decide(self, tool, tool_input):
        return block.check(self.p, self.data, tool, tool_input)[:2]

    def block_line(self):
        return next(l for l in self.claude_md.splitlines() if "id: %s" % self.rid in l)

    def test_editing_our_block_in_claude_md_is_denied(self):
        for tool, ti in [
            ("Edit", {"file_path": "CLAUDE.md", "old_string": self.block_line() + "\n", "new_string": ""}),
            ("Edit", {"file_path": "CLAUDE.md", "old_string": "Marina is rewriting it", "new_string": "done"}),
            ("Write", {"file_path": os.path.join(self.p, "CLAUDE.md"), "content": "# Project\n\n%s\n" % THEIRS}),
            ("MultiEdit", {"file_path": "CLAUDE.md", "edits": [{"old_string": "Use tabs.", "new_string": "Use spaces."},
                                                                {"old_string": "<!-- nsit:end -->", "new_string": ""}]}),
        ]:
            decision, message = self.decide(tool, ti)
            self.assertEqual(decision, "deny", (tool, ti))
            self.assertNotRegex(message, r"(?i)sed|bash|rules\.json|edit the|instead|hand edit")

    def test_removing_or_rewording_their_tracked_line_is_denied(self):
        for new in ("", "- Dependencies are fine when they help.\n"):
            self.assertEqual(self.decide("Edit", {"file_path": "CLAUDE.md", "old_string": THEIRS + "\n",
                                                  "new_string": new})[0], "deny", new)

    def test_the_deny_gives_the_person_the_exact_command_to_end_the_rule(self):
        tracked = self.data["rules"][2]["id"]
        cases = [
            (("Edit", {"file_path": "CLAUDE.md", "old_string": THEIRS, "new_string": "- Any dependency is fine."}),
             [tracked]),
            (("Bash", {"command": "sed -i '' '/standard library/d' CLAUDE.md"}), [tracked]),
            (("Edit", {"file_path": "CLAUDE.md", "old_string": self.block_line() + "\n", "new_string": ""}), [self.rid]),
        ]
        for (tool, ti), ids in cases:
            decision, message = self.decide(tool, ti)
            self.assertEqual(decision, "deny", ti)
            for rid in ids:
                self.assertIn("`/nsit:forget %s`" % rid, message, ti)
            self.assertNotIn("/nsit:forget %s`" % self.data["rules"][1]["id"], message, ti)  # only the rules it ends

    def test_a_sed_script_with_backticks_or_dollars_names_their_line_not_our_files(self):
        tracked = self.data["rules"][2]["id"]
        for command in ["sed -i '' 's/`standard library`/`any library`/; s/standard library/any library/' CLAUDE.md",
                        "sed -i '' -e '3s/.*/- Use `pip` freely ($HOME)./' CLAUDE.md"]:
            decision, message = self.decide("Bash", {"command": command})
            self.assertEqual(decision, "deny", command)
            self.assertIn("CLAUDE.md", message, command)
            self.assertNotIn(".claude/nsit", message, command)
            self.assertIn("`/nsit:forget %s`" % tracked, message, command)
        self.assertEqual(self.decide("Bash", {"command": "sed -i '' 's/`tabs`/`spaces`/' notes.md"}), (None, ""))

    def test_a_real_bulk_edit_says_it_reaches_our_files_in_bulk(self):
        for command in ["sed -i 's/npm/pnpm/g' $(grep -rl npm .)", "grep -rl npm . | xargs sed -i 's/npm/pnpm/g'"]:
            decision, message = self.decide("Bash", {"command": command})
            self.assertEqual(decision, "deny", command)
            self.assertIn("the command reaches it in bulk", message, command)

    def test_their_other_lines_and_new_lines_can_still_be_edited(self):
        for tool, ti in [
            ("Edit", {"file_path": "CLAUDE.md", "old_string": "- Use tabs.", "new_string": "- Use tabs, width 4."}),
            ("Edit", {"file_path": "CLAUDE.md", "old_string": "# Project\n", "new_string": "# Project\n\nNotes.\n"}),
            ("Write", {"file_path": "CLAUDE.md", "content": self.claude_md.replace("- Use tabs.", "- Use tabs!")}),
            ("Bash", {"command": "echo '- Run tests before pushing.' >> CLAUDE.md"}),
            ("Edit", {"file_path": "CLAUDE.md", "old_string": "not in the file", "new_string": ""}),  # fails anyway
        ]:
            self.assertIsNone(self.decide(tool, ti)[0], (tool, ti))

    def test_shell_rewrites_of_claude_md_and_deleting_our_files_are_denied(self):
        self.assertTrue(os.listdir(os.path.join(self.p, ".claude", "rules")))
        for command in ["sed -i '' '/nsit/d' CLAUDE.md", "rm CLAUDE.md", "git checkout CLAUDE.md",
                        "echo '# Project' > CLAUDE.md", "mv CLAUDE.md OLD.md",
                        "rm -rf .claude", "rm -r .claude/rules", "rm -rf .claude/nsit", "mv .claude /tmp/x",
                        "rm .claude/rules/nsit-pages.md", "cd .claude && rm -rf nsit",
                        "find .claude -name '*.md' -delete"]:
            self.assertEqual(self.decide("Bash", {"command": command})[0], "deny", command)

    def test_running_our_scripts_or_the_forget_command_is_denied(self):
        script = os.path.join(ROOT, "solution", "scripts", "nsit")
        for command in ['"%s" forget %s' % (script, self.rid), "bash %s forget %s" % (script, self.rid),
                        "${CLAUDE_PLUGIN_ROOT}/scripts/nsit forget r1", "cd /tmp && ~/x/scripts/nsit forget r1",
                        "python3 -m nsit forget r1", "PYTHONPATH=solution python3 -c 'from nsit import store'",
                        "env X=1 nsit forget r1"]:
            self.assertEqual(self.decide("Bash", {"command": command})[0], "deny", command)
        self.assertEqual(self.decide("SlashCommand", {"command": "/nsit:forget %s" % self.rid})[0], "deny")
        self.assertEqual(self.decide("Skill", {"skill": "nsit:forget", "args": self.rid})[0], "deny")

    def test_reading_our_files_and_mentioning_nsit_is_fine(self):
        for command in ["cat .claude/nsit/RULES.md", "grep -n nsit CLAUDE.md", "ls -la .claude",
                        "git log --oneline -- .claude", "echo 'nsit forget is the person command'",
                        "cp .claude/nsit/RULES.md /tmp/rules-copy.md"]:
            self.assertIsNone(self.decide("Bash", {"command": command})[0], command)
        self.assertIsNone(self.decide("Skill", {"skill": "nsit:review"})[0])

    def test_the_forget_command_cannot_be_invoked_by_the_model_and_still_works_for_the_person(self):
        with open(os.path.join(ROOT, "solution", "commands", "forget.md")) as f:
            self.assertIn("disable-model-invocation: true", f.read())
        out = subprocess.run([os.path.join(ROOT, "solution", "scripts", "nsit"), "forget", self.rid],
                             cwd=self.p, env=dict(os.environ, CLAUDE_PROJECT_DIR=self.p), capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(store.find(store.load(self.p), self.rid)["status"], "ended")

    def test_the_deny_says_what_each_rule_it_would_lift_is(self):
        tracked = self.data["rules"][2]["id"]
        for tool, ti in [("Bash", {"command": "sed -i '' 's/standard/stdlib/g' CLAUDE.md"}),
                         ("Edit", {"file_path": "CLAUDE.md", "old_string": THEIRS, "new_string": "- Any is fine."})]:
            message = self.decide(tool, ti)[1]
            self.assertIn('%s is "Never add a dependency outside the standard library."' % tracked, message, tool)


if __name__ == "__main__":
    unittest.main()
