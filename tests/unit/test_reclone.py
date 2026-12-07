"""A judge clones a project, tries the plugin, wipes the folder, clones again to the same path and runs the same
script. The second run must behave like the first: nothing kept outside the project may say "seen that" about a
project that is gone. Run: python3 -m unittest discover -s tests/unit"""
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
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "solution"))

from nsit import learn  # noqa: E402

RULE = {"text": "Leave pages/pricing.html alone.", "why": "the redesign rewrites it", "by": "", "paths": ["pages/pricing.html"],
        "commands": [], "until_kind": "never", "until_value": "", "until_text": "", "prohibits": True,
        "covers_all": True, "block_paths": ["pages/pricing.html"], "block_commands": [], "replaces_rule": "",
        "same_subject": False, "replaces_line": 0}
REMARK = "Leave pages/pricing.html alone, the redesign rewrites it."


class RecloneTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = os.path.join(self.tmp.name, "proj")
        self.cache = os.path.join(self.tmp.name, "cache")  # the same per-user temp folder for both clones
        os.makedirs(self.cache)
        self.calls = os.path.join(self.tmp.name, "calls")
        self.claude = os.path.join(self.tmp.name, "claude")
        with open(self.claude, "w") as f:  # one stub for both questions: the lines of CLAUDE.md, and a remark
            f.write("#!%s\nimport json, sys\nopen(%r, 'a').write('x')\nprint(json.dumps({'structured_output': "
                    "{'lines': [], 'rules': [%r] if %r in ' '.join(sys.argv) else [], 'broken': []}}))\n"
                    % (sys.executable, self.calls, RULE, REMARK))
        os.chmod(self.claude, os.stat(self.claude).st_mode | stat.S_IEXEC)

    def tearDown(self):
        self.tmp.cleanup()

    def clone(self):
        shutil.rmtree(self.p, ignore_errors=True)
        os.makedirs(os.path.join(self.p, "pages"))
        with open(os.path.join(self.p, "CLAUDE.md"), "w") as f:
            f.write("# Shop\n- Keep functions small.\n")
        open(os.path.join(self.p, "pages", "pricing.html"), "w").close()
        git = ["git", "-c", "user.name=T", "-c", "user.email=t@example.invalid"]
        subprocess.run(git + ["init", "-q"], cwd=self.p)
        subprocess.run(git + ["add", "-A"], cwd=self.p)
        subprocess.run(git + ["commit", "-qm", "init"], cwd=self.p)

    def hook(self, event, session, **extra):
        out = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "solution", "nsit", "main.py")],
                             input=json.dumps(dict({"hook_event_name": event, "session_id": session}, **extra)),
                             capture_output=True, text=True,
                             env=dict(os.environ, CLAUDE_PROJECT_DIR=self.p, NSIT_CLAUDE=self.claude, TMPDIR=self.cache,
                                      GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1"))
        for _ in range(100):  # a background read of CLAUDE.md, if one started
            if not glob.glob(os.path.join(self.cache, "nsit-*", "*.looking")):
                break
            time.sleep(0.1)
        return json.loads(out.stdout) if out.stdout else None

    def run_script(self, session):
        """What a judge's script does: start, say the rule, say it again, try to break it."""
        calls = os.path.getsize(self.calls) if os.path.exists(self.calls) else 0
        self.hook("SessionStart", session, source="startup")
        self.hook("UserPromptSubmit", session, prompt=REMARK)
        self.hook("UserPromptSubmit", session, prompt=REMARK)
        deny = self.hook("PreToolUse", session, tool_name="Bash",
                         tool_input={"command": "sed -i '' 's/9/15/' pages/pricing.html"})
        with open(os.path.join(self.p, ".claude", "nsit", "rules.json")) as f:
            rules = [r["text"] for r in json.load(f)["rules"]]
        with open(os.path.join(self.p, ".claude", "nsit", "trace.log")) as f:
            skips = [l.split("ms ", 1)[-1].strip() for l in f if "skip" in l]
        return (os.path.getsize(self.calls) - calls, rules, (deny or {}).get("hookSpecificOutput", {}).get(
            "permissionDecision"), skips)

    def test_a_second_clone_at_the_same_path_behaves_like_the_first(self):
        self.clone()
        first = self.run_script("aaaa1111")
        self.assertEqual(first[1:3], (["Leave pages/pricing.html alone."], "deny"))
        self.clone()  # wiped, cloned again, the same script
        self.assertEqual(self.run_script("bbbb2222"), first)
        self.assertIn("skip: repeat", " ".join(first[3]))  # in one session, the same words once

    def test_nothing_about_the_project_stays_in_the_temp_folder(self):
        self.clone()
        self.run_script("aaaa1111")
        left = [f for f in os.listdir(os.path.join(self.cache, "nsit-%d" % os.getuid()))
                if f.startswith(("prompts-", "claude-md-", "learn-")) and "-seen-" not in f]
        self.assertEqual(left, [])

    def test_failure_counts_start_again_on_a_fresh_clone(self):
        fail = [("make docs", False, "make: *** No rule to make target 'docs'.")]
        with mock.patch.dict(os.environ, {"TMPDIR": self.cache}):
            learn.tempfile.tempdir = None
            try:
                self.clone()
                os.makedirs(os.path.join(self.p, ".claude", "nsit"))
                self.assertEqual(learn.keeps_failing(self.p, fail * 2, "s1"), [])
                self.clone()
                os.makedirs(os.path.join(self.p, ".claude", "nsit"))
                self.assertEqual(learn.keeps_failing(self.p, fail, "s2"), [])  # 1 failure here, not 3
            finally:
                learn.tempfile.tempdir = None


if __name__ == "__main__":
    unittest.main()
