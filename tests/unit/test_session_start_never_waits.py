"""SessionStart never waits on the model: reading the person's CLAUDE.md lines runs in the background, its notices
come with the next hook, and a slow or failed look never says capture is off. Capture is said to be off after one
hard failure (no claude, not logged in) or two timeouts in a row, never after one.
Run: python3 -m unittest discover -s tests/unit"""
import glob
import json
import os
import stat
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "solution"))

from nsit import store  # noqa: E402

LINES = {"lines": [{"line": 2, "block_paths": ["generated/**"], "block_commands": [], "until_kind": "never",
                    "until_value": "", "until_text": "", "why": "", "prohibits": True, "covers_all": True}]}


class NeverWaitsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = os.path.join(self.tmp.name, "proj")
        self.cache = os.path.join(self.tmp.name, "cache")
        os.makedirs(self.p)
        os.makedirs(self.cache)
        with open(os.path.join(self.p, "CLAUDE.md"), "w") as f:
            f.write("# Shop\n- Never edit generated/: it is built from src/.\n")

    def tearDown(self):
        self.tmp.cleanup()

    def stub(self, sleep, answer):
        path = os.path.join(self.tmp.name, "claude")
        with open(path, "w") as f:
            f.write("#!%s\nimport json, time\ntime.sleep(%r)\nprint(json.dumps({'structured_output': %r}))\n"
                    % (sys.executable, sleep, answer))
        os.chmod(path, os.stat(path).st_mode | stat.S_IEXEC)
        return path

    def hook(self, claude, event="SessionStart", **extra):
        t = time.time()
        out = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "solution", "nsit", "main.py")],
                             input=json.dumps(dict({"hook_event_name": event, "session_id": "s1", "source": "startup"},
                                                   **extra)),
                             capture_output=True, text=True,
                             env=dict(os.environ, CLAUDE_PROJECT_DIR=self.p, NSIT_CLAUDE=claude, TMPDIR=self.cache,
                                      NSIT_TIMEOUT="2", NSIT_LOOK_TIMEOUT="4"))
        return (json.loads(out.stdout) if out.stdout else None), time.time() - t

    def settle(self):
        """Wait for a background look to finish."""
        for _ in range(100):
            if not glob.glob(os.path.join(self.cache, "nsit-*", "*.looking")):
                return
            time.sleep(0.1)
        self.fail("the background look never finished")

    def test_a_slow_look_never_holds_the_session_start_and_is_said_at_the_next_hook(self):
        slow = self.stub(3, LINES)
        out, took = self.hook(slow)
        self.assertLess(took, 2, out)
        self.assertNotIn("capture is off", (out or {}).get("systemMessage", ""))
        self.settle()
        rule = store.load(self.p)["rules"][0]
        self.assertEqual((rule["level"], rule["origin"]["line"]), ("deny", "- Never edit generated/: it is built from src/."))
        out, _ = self.hook(slow, "UserPromptSubmit", prompt="ok")
        self.assertIn("watching your CLAUDE.md line", out["systemMessage"])
        out, _ = self.hook(slow, "UserPromptSubmit", prompt="ok")  # said once
        self.assertIsNone(out)

    def test_a_second_session_on_an_unchanged_claude_md_starts_no_look_and_its_first_prompt_never_waits(self):
        calls = os.path.join(self.tmp.name, "calls")
        path = os.path.join(self.tmp.name, "claude")
        with open(path, "w") as f:  # counts every model call, and each one is slow
            f.write("#!%s\nimport json, time\nopen(%r, 'a').write('x')\ntime.sleep(3)\n"
                    "print(json.dumps({'structured_output': %r}))\n" % (sys.executable, calls, LINES))
        os.chmod(path, 0o755)
        self.hook(path)
        self.settle()
        self.assertEqual(open(calls).read(), "x")  # session 1 looked once
        self.hook(path, source="startup", session_id="s2")
        self.assertFalse(glob.glob(os.path.join(self.cache, "nsit-*", "*.looking")), "nothing changed: no look")
        _, took = self.hook(path, "UserPromptSubmit", prompt="ok", session_id="s2")
        self.assertLess(took, 2)
        self.assertEqual(open(calls).read(), "x")  # and no model call at all

    def test_a_look_that_times_out_says_nothing_and_tries_again(self):
        stuck = self.stub(10, LINES)
        self.hook(stuck)
        self.settle()
        out, _ = self.hook(stuck)
        self.assertNotIn("capture is off", (out or {}).get("systemMessage", ""))
        self.assertFalse(os.path.exists(os.path.join(self.p, ".claude")))

    def test_one_capture_timeout_is_not_capture_off_two_in_a_row_are(self):
        os.remove(os.path.join(self.p, "CLAUDE.md"))
        stuck = self.stub(10, {"rules": []})
        prompt = "from now on we keep prices in cents everywhere"
        self.hook(stuck, "UserPromptSubmit", prompt=prompt)
        out, _ = self.hook(stuck)
        self.assertNotIn("capture is off", (out or {}).get("systemMessage", ""))
        self.hook(stuck, "UserPromptSubmit", prompt=prompt + " please")
        out, _ = self.hook(stuck)
        self.assertIn("capture is off (no answer in 2 s, twice in a row)", out["systemMessage"])

    def test_the_look_waits_for_the_ledger_lock_and_keeps_what_a_hook_wrote_meanwhile(self):
        import fcntl
        os.makedirs(os.path.join(self.p, ".claude", "nsit"))
        lock = open(os.path.join(self.p, ".claude", "nsit", ".lock"), "a")
        fcntl.flock(lock, fcntl.LOCK_EX)  # a hook is writing
        try:
            self.hook(self.stub(0.5, LINES))
            time.sleep(2)  # its answer is in long before the lock is free
            self.assertTrue(glob.glob(os.path.join(self.cache, "nsit-*", "*.looking")), "it must wait, not write")
            data = store.load(self.p)
            store.add(data, {"text": "Use pnpm.", "why": "", "by": "Ana"})
            store.save(self.p, data)  # what the hook holding the lock writes
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)
            lock.close()
        self.settle()
        self.assertEqual(sorted(r["text"][:9] for r in store.load(self.p)["rules"]), ["Never edi", "Use pnpm."])

    def test_an_answer_about_lines_that_changed_meanwhile_is_dropped_and_asked_again(self):
        self.hook(self.stub(1.5, LINES))
        time.sleep(0.5)
        with open(os.path.join(self.p, "CLAUDE.md"), "w") as f:
            f.write("# Shop\n- Be kind.\n- Never edit generated/: it is built from src/.\n")  # line 2 is another line
        self.settle()
        self.assertEqual(store.load(self.p)["rules"], [])

    def test_a_look_past_its_deadline_leaves_no_process_behind(self):
        pids = os.path.join(self.tmp.name, "pids")
        path = os.path.join(self.tmp.name, "claude")
        with open(path, "w") as f:  # a model call that starts a child of its own, then hangs
            f.write("#!%s\nimport os, subprocess, time\nchild = subprocess.Popen(['sleep', '60'])\n"
                    "open(%r, 'w').write('%%d %%d' %% (os.getpid(), child.pid))\ntime.sleep(60)\n" % (sys.executable, pids))
        os.chmod(path, 0o755)
        self.hook(path)
        self.settle()
        time.sleep(0.5)
        for pid in map(int, open(pids).read().split()):
            try:
                os.kill(pid, 0)
                alive = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True).stdout
                self.assertTrue(alive.strip().startswith("Z"), "process %d still running" % pid)  # a zombie is gone
            except ProcessLookupError:
                pass

if __name__ == "__main__":
    unittest.main()
