"""A planted key never reaches the model call: the fake claude binary records everything it gets.
Run: python3 -m unittest discover -s tests/unit"""
import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
# Built at run time, so no key shape sits in the repo.
GH = "ghp_" + "Zx9Qw" * 7 + "a"
AWS = "AKIA" + "QX7RT2LM" * 2


def line(kind, content):
    return json.dumps({"type": kind, "message": {"role": kind, "content": content}}) + "\n"


class ScrubBeforeSendingTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = os.path.join(self.tmp.name, "proj")
        os.makedirs(self.p)
        self.sent = os.path.join(self.tmp.name, "sent")
        stub = os.path.join(self.tmp.name, "claude")
        with open(stub, "w") as f:
            f.write("#!%s\nimport json, sys\nopen(%r, 'a').write(json.dumps(sys.argv) + '\\n')\n"
                    "print(json.dumps({'structured_output': {'rules': [], 'lessons': [], 'lines': []}}))\n"
                    % (sys.executable, self.sent))
        os.chmod(stub, os.stat(stub).st_mode | stat.S_IEXEC)
        with open(os.path.join(self.p, "CLAUDE.md"), "w") as f:
            f.write("# App\n\n- Deploy with `DEPLOY_KEY=%s ./deploy.sh`, never by hand.\n" % AWS)
        self.t = os.path.join(self.tmp.name, "t.jsonl")
        with open(self.t, "w") as f:
            f.write(line("user", "the CI token is %s, keep it handy" % GH))
            f.write(line("assistant", [{"type": "tool_use", "id": "1", "name": "Bash",
                                        "input": {"command": "./deploy.sh --token %s" % GH}}]))
            f.write(line("user", [{"type": "tool_result", "tool_use_id": "1", "is_error": True,
                                   "content": "Exit code 1\nerror: token %s rejected" % GH}]))
            f.write(line("assistant", [{"type": "tool_use", "id": "2", "name": "Bash",
                                        "input": {"command": "make deploy"}}]))
            f.write(line("user", [{"type": "tool_result", "tool_use_id": "2", "content": "deployed"}]))
        self.env = dict(os.environ, CLAUDE_PROJECT_DIR=self.p, NSIT_CLAUDE=stub, TMPDIR=self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def hook(self, event, **extra):
        subprocess.run([sys.executable, "-I", os.path.join(ROOT, "solution", "nsit", "main.py")],
                       input=json.dumps(dict({"hook_event_name": event, "session_id": "abc12345",
                                              "transcript_path": self.t}, **extra)),
                       capture_output=True, text=True, env=self.env)

    def sent_text(self):
        with open(self.sent) as f:
            return f.read()

    def test_no_planted_key_reaches_any_model_call(self):
        self.hook("SessionStart")  # looks over the CLAUDE.md lines
        self.hook("UserPromptSubmit", prompt="From now on deploy with the key %s, never %s by hand." % (GH, AWS))
        self.hook("Stop")  # the failed deploy goes to the lesson call
        sent = self.sent_text()
        # one call per moment, and the lesson call once more: this stub answers nothing, and an empty answer to a
        # failure with a fix after it is asked again; that second text must be scrubbed too
        self.assertEqual(len(sent.splitlines()), 4, "one call per moment, the empty lesson answer asked again")
        for key in (GH, AWS):
            self.assertNotIn(key, sent)
        self.assertIn("[redacted", sent)
        self.assertIn("never", sent)  # the rest of what was said still goes


if __name__ == "__main__":
    unittest.main()
