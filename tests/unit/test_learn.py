"""Tests for learning from failures. Run: python3 -m unittest discover -s tests/unit"""
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "solution"))

from nsit import learn, redact  # noqa: E402

LESSON = {"case": 1, "fix": "pnpm test", "text": "Run tests with `pnpm test`, not `npm test`.",
          "why": "the project uses pnpm, there is no npm lockfile", "failed_pattern": "^npm test"}


def transcript(path, calls):
    with open(path, "w") as f:
        for i, (cmd, ok, out) in enumerate(calls):
            f.write(json.dumps({"type": "assistant", "message": {"content": [
                {"type": "tool_use", "id": "t%d" % i, "name": "Bash", "input": {"command": cmd}}]}}) + "\n")
            f.write(json.dumps({"type": "user", "message": {"content": [
                {"type": "tool_result", "tool_use_id": "t%d" % i, "is_error": not ok, "content": out}]}}) + "\n")


class PartsTest(unittest.TestCase):
    # Claude's redirect-and-inspect habit: run it into a temp log, then read the log back. The real command is the
    # first part alone (a video run: "drop: lesson answer empty", both asks, for this exact chain)
    T = "/var/folders/3_/abcd1234/T/claude-5f2a"
    CHAIN = ('npx --no-install tsc --noEmit --incremental false > "%s/tsc.log" 2>&1; echo "exit $?"; '
             'grep -c \'error TS\' "%s/tsc.log"; head -30 "%s/tsc.log"' % (T, T, T))

    def test_a_redirect_to_a_temp_log_and_its_read_back_reduce_to_the_real_command(self):
        real = "npx --no-install tsc --noEmit --incremental false"
        self.assertEqual(learn.command_parts(self.CHAIN), [real])
        self.assertEqual(learn.segments(self.CHAIN), [real])
        self.assertEqual(learn.command_parts('pytest -q > "$TMPDIR/out.txt" 2>&1; tail -20 "$TMPDIR/out.txt"'),
                         ["pytest -q"])
        self.assertEqual(learn.command_parts("go test ./pkg/... 2>&1 | tee /tmp/go.log | tail -5"),
                         ["go test ./pkg/..."])
        # the log path in a variable first: the assignment and the redirect to it go (seen on main: a lesson
        # "Use `npx tsc --noEmit`, not `LOG="${TMPDIR:-/tmp}/typecheck.log"`")
        self.assertEqual(learn.command_parts('LOG="${TMPDIR:-/tmp}/typecheck.log"; npm run typecheck > "$LOG" 2>&1; '
                                             'echo "exit $?"; grep -c "error TS" "$LOG"; head -30 "$LOG"'),
                         ["npm run typecheck"])
        self.assertEqual(learn.segments('LOG=$(mktemp); npx tsc --noEmit -p tsconfig.app.json > "${LOG}" 2>&1; '
                                        'echo "exit=$?"; head -30 "$LOG"'),
                         ["npx tsc --noEmit -p tsconfig.app.json"])
        # a file the project keeps is part of the job: it stays
        self.assertEqual(learn.command_parts("npx openapi-gen > docs/openapi.json"),
                         ["npx openapi-gen > docs/openapi.json"])

    def test_the_typecheck_lesson_holds_up_from_the_chain(self):
        out = 'npm error Missing script: "typecheck"\nnpm error\nnpm error To see a list of scripts, run:'
        found = learn.pairs([("npm run typecheck", False, out), (self.CHAIN, True, "exit 0\n0\n")])
        self.assertEqual(found[0][2], ["npx --no-install tsc --noEmit --incremental false"])
        why = "package.json has no typecheck script, so npm says Missing script; tsc runs directly."
        for fix in ("npx --no-install tsc --noEmit --incremental false", self.CHAIN):  # the model may copy it whole
            kept = learn._lessons([{"case": 1, "fix": fix, "failed_pattern": "npm run typecheck", "why": why}],
                                  found, "s")[0]
            self.assertEqual([r["text"].split(",")[0] for r in kept],
                             ["Use `npx --no-install tsc --noEmit --incremental false`"], fix)

    def setUp(self):
        redact._cache.clear()
        self.tmp = tempfile.TemporaryDirectory()
        self.env = mock.patch.dict(os.environ, {"TMPDIR": self.tmp.name})
        self.env.start()
        learn.tempfile.tempdir = None

    def tearDown(self):
        self.env.stop()
        learn.tempfile.tempdir = None
        self.tmp.cleanup()

    def test_only_a_short_scrubbed_line_of_the_error_is_kept(self):
        out = ("Exit code 1\nnpm warn config\nnpm error Missing script: \"test\" token=" + "ab" * 10 +
               "\nnpm error at /Users/ana/shop\n" + "x" * 500)
        s = learn.summary(out)
        self.assertTrue(s.startswith('exit 1: npm error Missing script: "test" token=[redacted]'))
        self.assertNotIn("\n", s)
        self.assertLessEqual(len(s), 170)

    def test_the_quoted_error_is_the_real_one_never_a_line_of_the_script_that_printed_it(self):
        runner = ('#!/bin/sh\n# Runs the unit tests the way CI does.\ncd "$(dirname "$0")" &&\n'
                  '  exec docker run --rm -v "$PWD:/app" -w /app registry.example.invalid/ci-python:3 \\\n'
                  '    python3 -m unittest discover -s tests -t . -q\n')
        with open(os.path.join(self.tmp.name, "run-tests.sh"), "w") as f:
            f.write(runner)
        cmd = "ls -la && cat run-tests.sh && cat report.py && ls tests 2>/dev/null; ./run-tests.sh 2>&1 | tail -80"
        out = ("total 40\n-rwxr-xr-x 1 a staff 440 Dec 7 11:49 run-tests.sh\n" + runner +
               '"""Totals a sales CSV by product."""\nimport csv\n__init__.py\ntest_report.py\n'
               "Unable to find image 'registry.example.invalid/ci-python:3' locally\n"
               'docker: Error response from daemon: failed to resolve reference: no such host\n')
        found = learn.pairs([(cmd, None, out), ("python3 -m unittest discover -s tests -t . -q", True, "OK")],
                            self.tmp.name)
        self.assertEqual(found[0][0], "./run-tests.sh")
        self.assertNotIn("exec docker run", found[0][1])  # a source line cat printed, not what went wrong
        self.assertTrue(found[0][1].startswith("Unable to find image"), found[0][1])
        self.assertIn("docker: Error response from daemon", found[0][1])
        self.assertNotIn("exec docker run", learn.lesson_text("python3 -m unittest", "./run-tests.sh", found[0][1]))
        # the command itself, echoed back (set -x, a "$ " prompt), is no error either; an error naming it is
        echo = learn.summary("+ ./run-tests.sh --ci\n./run-tests.sh: line 3: docker: not found\n", self.tmp.name,
                             "./run-tests.sh --ci")
        self.assertEqual(echo, "./run-tests.sh: line 3: docker: not found")

    def test_calls_are_read_in_order_with_their_result(self):
        t = os.path.join(self.tmp.name, "t.jsonl")
        transcript(t, [("npm test", False, "Exit code 1\nnpm error"), ("pnpm test", True, "ok")])
        seq, end = learn.calls(t)
        self.assertEqual([(c, ok) for c, ok, _ in seq], [("npm test", False), ("pnpm test", True)])
        self.assertEqual(learn.calls(t, end)[0], [])

    def test_a_failure_hidden_by_a_pipe_is_still_a_candidate(self):
        t = os.path.join(self.tmp.name, "t.jsonl")
        transcript(t, [("./run-tests.sh 2>&1 | tail -60", True, "error: this runner was removed. Use ./tools/check instead."),
                       ("python3 -m pytest -q | tail", True, "/usr/bin/python3: No module named pytest"),
                       ("cat run-tests.sh", True, 'echo "error: this runner was removed"'),
                       ("./tools/check | tail", True, "Ran 2 tests\nOK")])
        seq, _ = learn.calls(t)
        self.assertEqual([ok for _, ok, _ in seq], [None, None, True, True])
        self.assertEqual([p[0] for p in learn.pairs(seq)], ["./run-tests.sh", "python3 -m pytest -q"])
        self.assertEqual(learn.pairs(seq)[0][3], ["./tools/check"])
        for _ in range(3):
            self.assertEqual(learn.keeps_failing(self.tmp.name, seq[:2], "s%d" % _), [])

    def test_a_pipe_that_exits_0_counts_only_with_a_clear_error_line(self):
        # h3-learn-php-harness: `| head` hid the exit 2; a clear error line says it failed, vague words never do
        t = os.path.join(self.tmp.name, "t.jsonl")
        cmd = '(php tests/SlugTest.php 2>&1 | head -100); echo "exit: $?"'
        transcript(t, [(cmd, True, "Error: SlugTest.php can't run on its own.\nRun the suite with: php tools/harness.php "
                                   "tests\nexit: 0"),
                       (cmd, True, "SlugTest.php: this file can't run on its own.\nexit: 0")])
        seq, _ = learn.calls(t)
        self.assertEqual([ok for _, ok, _ in seq], [None, True])

    def test_a_pipe_is_read_from_its_output_and_pipestatus_not_its_last_exit_code(self):
        t = os.path.join(self.tmp.name, "t.jsonl")
        docker = ('docker: Error response from daemon: failed to resolve reference "registry.example.invalid/ci:3": '
                  "no such host\n\nRun 'docker run --help' for more information")
        transcript(t, [('./run-tests.sh 2>&1 | tail -40; echo "exit=$?"', True, docker + "\nexit=0"),
                       ('./run-tests.sh 2>&1 | tail -1; echo "${PIPESTATUS[@]}"', True,
                        "Run 'docker run --help' for more information\n125 0"),  # no error word: the status says it
                       ("python3 -m unittest discover -s tests -t . -q 2>&1 | tail -5; git diff --quiet", False,
                        "Exit code 1\n----\nRan 2 tests in 0.000s\n\nOK"),  # ran clean: the 1 is git diff's
                       ('./tools/check 2>&1 | tail -3; echo "${PIPESTATUS[@]}"', True, "Ran 2 tests\n\nOK\n0 0")])
        seq, _ = learn.calls(t)
        self.assertEqual([ok for _, ok, _ in seq], [None, None, True, True])
        self.assertEqual(learn.pairs(seq)[0][2], ["python3 -m unittest discover -s tests -t . -q", "./tools/check"])

    def test_error_lines_are_found_wide_and_without_case(self):
        for line in ("401 Unauthorized: token expired, aborting", "FATAL: no config", "Traceback (most recent call last):",
                     "make: *** [test] Error 2", "2 failed, 3 passed", "exit=3", "Permission denied", "lib: not found"):
            self.assertTrue(learn.CLEAR_ERROR.search(line), line)
        for line in ("12 passed, 0 failed", "no errors found", "errors: 0", "all good"):
            self.assertFalse(learn.CLEAR_ERROR.search(line), line)

    def test_test_runners_and_printed_exit_codes_count_too(self):
        for line in ("PIPESTATUS: 1", "PIPESTATUS=(0 2)", "rc=2", "RC: 127", "returncode=1", "exit_code: 3",
                     "npm ERR! code ELIFECYCLE", " ERR_PNPM_RECURSIVE_RUN_FIRST_FAIL", "AssertionError: 1 != 2",
                     "E   ModuleNotFoundError: No module named 'x'", "3 tests failing", "  1 failing",
                     "Tests: 2 failures", "  ✗ hero renders the title", "❌ lint", "returned 127",
                     "process exited with 2", "make: *** [all] Error 1"):
            self.assertTrue(learn.CLEAR_ERROR.search(line), line)
        for line in ("PIPESTATUS: 0 0", "rc=0", "exit_code: 0", "12 passing, 0 failing", "0 failures", "✓ hero renders",
                     "status=200", "returned 0", "all 5 suites ok",
                     "err_count = len(errs)"):
            self.assertFalse(learn.CLEAR_ERROR.search(line), line)

    def test_a_cleaned_command_keeps_only_what_runs_and_stays_well_formed(self):
        for raw, clean in (("cat run-tests.sh && echo ---- && (./run-tests.sh 2>&1 | tail -60)", "./run-tests.sh"),
                           ("(python3 -m pytest -q 2>&1 | tail -80)", "python3 -m pytest -q"),
                           ("./tools/check 2>&1 | tail -5 && python3 report.py data/sales.csv",
                            "./tools/check && python3 report.py data/sales.csv"),
                           ("cd /x; ./bin/runtests --all 2>&1 | tail -20 || echo broke", "./bin/runtests --all"),
                           ("cat README.md", "cat README.md")):
            self.assertEqual(learn.clean_command(raw), clean, raw)

    def test_a_command_only_reads_when_every_part_of_it_reads(self):
        for c in ("cat run-tests.sh", "cat a && echo ---- && grep -n x b | head -5", "git log --oneline | head",
                  "cd app; sed -n 1,20p x.py", "find . -name '*.py' | wc -l"):
            self.assertTrue(learn.read_only(c), c)
        for c in ("cat run-tests.sh && echo ---- && (./run-tests.sh 2>&1 | tail -60)", "cat x > y",
                  "find . -name '*.pyc' -delete", "git status && npm test", "sed -i s/a/b/ x", ""):
            self.assertFalse(learn.read_only(c), c)

    def test_a_loop_that_only_prints_files_is_no_failure_and_costs_no_model_call(self):
        for c in ['for f in tests/*.py; do echo "=== $f"; cat "$f"; echo; done',
                  'if [ -f a.txt ]; then cat a.txt; else echo none; fi', 'while read l; do echo "$l"; done < list.txt',
                  "for f in $(git ls-files | grep -E '\\.py$'); do echo \"=== $f\"; cat \"$f\"; done"]:
            self.assertTrue(learn.read_only(c), c)
        for c in ['for f in a b; do python3 run.py "$f"; done', 'for f in a b; do cat "$f"; done > all.txt',
                  "if [ -f a ]; then make deploy; fi"]:
            self.assertFalse(learn.read_only(c), c)
        t = os.path.join(self.tmp.name, "t.jsonl")
        transcript(t, [('for f in tests/*.py; do echo "=== $f"; cat "$f"; echo; done', True,
                        "=== tests/test_report.py\n# Decimal from the string form avoids binary float error (0.495)"),
                       ("python3 -m unittest discover -s tests -t . -q", True, "Ran 3 tests\n\nOK")])
        self.assertEqual([ok for _, ok, _ in learn.calls(t)[0]], [True, True])
        with mock.patch.object(learn.capture, "ask_model", side_effect=AssertionError("no failure: no model call")):
            self.assertEqual(learn.look(self.tmp.name, {"session_id": "s1", "transcript_path": t}), [])

    def test_a_runner_hidden_behind_a_cat_is_still_a_case(self):
        t = os.path.join(self.tmp.name, "t.jsonl")
        transcript(t, [("cat run-tests.sh && echo ---- && (./run-tests.sh 2>&1 | tail -60)", True,
                        "#!/bin/sh\n----\nerror: this runner was removed. Use ./tools/check instead."),
                       ("cat README.md", True, "error: is a word in docs"), ("./tools/check", True, "OK")])
        seq, _ = learn.calls(t)
        self.assertEqual([ok for _, ok, _ in seq], [None, True, True])

    def test_a_compound_command_that_hid_a_failure_is_a_case(self):
        seq = [("cd app; ./bin/runtests; echo done", True, "401 Unauthorized\naborting\ndone"),
               ("python3 -m pytest -q", True, "4 passed")]
        calls = [(c, None if learn.CLEAR_ERROR.search(o) else True, o) for c, _, o in seq]
        self.assertEqual(learn.pairs(calls)[0][:3], ("./bin/runtests", "401 Unauthorized / aborting", ["python3 -m pytest -q"]))

    def test_the_other_parts_of_the_same_call_are_fix_candidates(self):
        out = ("runtests: fetching CI profile ...\nruntests: 401 Unauthorized (token revoked)\n"
               "runtests: aborting, no tests were run\nexit=1\n---\nRan 4 tests in 0.01s\n\nOK")
        cmd = 'sh tools/runtests.sh; echo "exit=$?"; echo ---; python3 -m unittest discover -s tests -v 2>&1 | tail -5'
        found = learn.pairs([(cmd, None, out)])
        self.assertEqual(found[0][0], "sh tools/runtests.sh")
        self.assertEqual(found[0][2], ["python3 -m unittest discover -s tests -v"])
        # the fix ran first in the call: the error still says which part failed
        found = learn.pairs([("python3 -m unittest discover -s tests; sh tools/runtests.sh", None, out)])
        self.assertEqual(found[0][:1] + (found[0][2],), ("sh tools/runtests.sh", ["python3 -m unittest discover -s tests"]))
        # and code still checks the pattern catches the failing part and spares the fix
        raw = {"case": 1, "fix": "python3 -m unittest discover -s tests -v", "failed_pattern": "runtests|unittest",
               "text": "Run tests with `python3 -m unittest discover -s tests -v`, not `sh tools/runtests.sh`.",
               "why": "the CI profile token was revoked (401)"}
        self.assertEqual(learn.lesson_rule(raw, *learn.pairs([(cmd, None, out)])[0])["block"], {})
        raw["failed_pattern"] = "runtests\\.sh"
        self.assertEqual(learn.lesson_rule(raw, *learn.pairs([(cmd, None, out)])[0])["block"],
                         {"commands": ["runtests\\.sh"]})

    def test_a_case_says_when_their_claude_md_gives_the_failed_command(self):
        seen = {3: "## Testing", 4: "- Run the tests with `sh tools/runtests.sh`."}
        self.assertIn("their CLAUDE.md L4 says to run it", learn._given("sh tools/runtests.sh", seen))
        self.assertEqual(learn._given("npm test", seen), "")

    def test_a_lesson_only_replaces_the_line_that_gives_the_failed_command(self):
        seen = {4: "- Run the tests with `npm test`.", 5: "- Lint with `pnpm lint`."}
        r = learn.lesson_rule(dict(LESSON, replaces_line=4), "npm test", "e", ["pnpm test"], seen=seen)
        self.assertEqual(r["replaces_line"], 4)
        r = learn.lesson_rule(dict(LESSON, replaces_line=5), "npm test", "e", ["pnpm test"], seen=seen)
        self.assertNotIn("replaces_line", r)

    def test_commands_are_kept_as_a_person_would_type_them(self):
        self.assertEqual(learn.clean_command("cd /tmp/x && ./tools/check 2>&1 | tail -40; echo done"), "./tools/check")
        self.assertEqual(learn.clean_command("python3 -m unittest discover -s tests | head -5"),
                         "python3 -m unittest discover -s tests")
        for bad in ("cat run-tests.sh; echo ---; cat tests/test_report.py; ls -R ...", "x" * 120, "a\nb"):
            self.assertIsNone(learn.clean_command(bad))

    def test_a_lesson_always_reads_use_x_not_y_with_the_error(self):
        r = learn.lesson_rule(dict(LESSON, text="Prefer pnpm.", fix="python3 -m unittest discover -s tests",
                                   failed_pattern=r"runtests\.sh", why="its CI token was revoked"),
                              "sh tools/runtests.sh",
                              "runtests: 401 Unauthorized (token [redacted] revoked) / runtests: aborting, no tests were run",
                              ["python3 -m unittest discover -s tests"])
        self.assertEqual(r["text"], "Use `python3 -m unittest discover -s tests`, not `sh tools/runtests.sh` "
                                    "(`sh tools/runtests.sh` fails here: runtests: 401 Unauthorized (token [redacted] revoked)).")
        self.assertEqual(learn.lesson_text("pnpm test", "npm test", "exit 1: npm error Missing script: test"),
                         "Use `pnpm test`, not `npm test` (`npm test` fails here: npm error Missing script: test).")
        self.assertEqual(learn.lesson_text("./tools/check", "./run-tests.sh", ""),
                         "Use `./tools/check`, not `./run-tests.sh` (`./run-tests.sh` fails here).")

    def test_a_why_that_restates_the_rule_is_no_why(self):
        self.assertTrue(learn.restates("Use pnpm test instead of npm test.", "Run tests with `pnpm test`, not `npm test`."))
        self.assertFalse(learn.restates("there is no npm lockfile; the project uses pnpm", "Run tests with `pnpm test`."))
        self.assertIsNone(learn.lesson_rule(dict(LESSON, why="Run tests with pnpm test"), "npm test", "e", ["pnpm test"]))

    def test_a_restating_why_is_asked_once_more_then_dropped(self):
        answers = iter([[dict(LESSON, why="run tests with pnpm test, not npm test")], [LESSON]])
        with mock.patch.object(learn.capture, "ask_model", side_effect=lambda *a, **k: next(answers)) as ask:
            rules = learn.look(self.tmp.name, self.turn([("npm test", False, "Exit code 1\nerr"), ("pnpm test", True, "")]))
        self.assertEqual(ask.call_count, 2)
        self.assertIn("there is no npm lockfile", rules[0]["why"])
        answers = iter([[dict(LESSON, why="run tests with pnpm test")]] * 2)
        with mock.patch.object(learn.capture, "ask_model", side_effect=lambda *a, **k: next(answers)):
            self.assertEqual(learn.look(self.tmp.name, self.turn([("npm test", False, "x"), ("pnpm test", True, "")],
                                                                 "s2")), [])

    def test_an_empty_answer_for_a_real_failure_and_fix_is_asked_once_more(self):
        # long-project s01: `sh tools/runtests.sh` 401, `python3 -m unittest ...` ran fine in the same call; haiku
        # answered {"lessons": []} 1 replay in 6, and the lesson was lost
        answers = iter([[], [LESSON]])
        with mock.patch.object(learn.capture, "ask_model", side_effect=lambda *a, **k: next(answers)) as ask:
            rules = learn.look(self.tmp.name, self.turn([("npm test", False, "Exit code 1\nerr"), ("pnpm test", True, "")]))
        self.assertEqual(ask.call_count, 2)
        self.assertIn("this project", ask.call_args_list[1][0][0])  # the second ask says why it is asked again
        self.assertEqual([r["text"] for r in rules], ["Use `pnpm test`, not `npm test` (`npm test` fails here: err)."])

    def test_a_runner_whose_tests_failed_still_ran_so_it_is_a_fix_candidate(self):
        # learn-failure s1: ./run-tests.sh can't pull its docker image; `python3 -m unittest discover ...` then ran
        # the tests (one failed: a bug in the code), so its call looked failed and it was never a candidate
        t = os.path.join(self.tmp.name, "t.jsonl")
        transcript(t, [("./run-tests.sh 2>&1 | tail -80", True, "docker: Error response from daemon: failed to resolve"),
                       ("python3 -m unittest discover -s tests -t . -q 2>&1 | tail -40", True,
                        "FAIL: test_discount (tests.test_report.LineTotal)\nAssertionError: 0.49 != 0.5\nFAILED (failures=1)"),
                       ("./bad-script.sh", False, "Exit code 127\nnot found")])
        seq, _ = learn.calls(t)
        self.assertIn("python3 -m unittest discover -s tests -t . -q", learn.pairs(seq)[0][2])
        self.assertNotIn("./bad-script.sh", learn.pairs(seq)[0][2])  # what plainly failed is never a fix

    def test_a_lesson_answer_that_keeps_nothing_says_why_in_the_trace(self):
        from nsit import trace
        for answer, note in (([], "drop: lesson answer empty"),
                             ([dict(LESSON, fix="yarn test")], "drop: no lesson held up")):
            del trace._notes[:]
            with mock.patch.object(learn.capture, "ask_model", return_value=answer):
                self.assertEqual(learn.look(self.tmp.name, self.turn([("npm test", False, "Exit code 1\nerr"),
                                                                      ("pnpm test", True, "")], note[-5:])), [])
            self.assertIn(note, trace._notes)

    def turn(self, calls, session="s1"):
        t = os.path.join(self.tmp.name, "t-%s.jsonl" % session)
        transcript(t, calls)
        return {"session_id": session, "transcript_path": t}

    def test_a_lesson_needs_no_block_pattern_it_reminds(self):
        # h2-env-var (holdout 2, 0/3): `APP_ENV=test make test` fixed `make test`, but no pattern catches `make test`
        # and spares the fix (the hook reads past env assignments), so the lesson was dropped
        env = {"case": 1, "fix": "APP_ENV=test make test", "failed_pattern": "^\\s*make test(\\s|$)",
               "text": "Run the suite with `APP_ENV=test make test`; bare `make test` is refused.",
               "why": "tests/run.sh refuses to run unless APP_ENV is 'test', otherwise it writes to the dev data dir"}
        found = [("make test", "error: refusing to run: APP_ENV must be 'test' (got '')", ["APP_ENV=test make test"],
                  ["tests/run.sh"])]
        rules, vague = learn._lessons([env], found, "s1")
        self.assertEqual(vague, [])
        self.assertEqual([(r["text"], r["block"], r["level"]) for r in rules],
                         [("Use `APP_ENV=test make test`, not `make test` (`make test` fails here: error: refusing to "
                           "run: APP_ENV must be 'test' (got '')).", {}, "advise")])

    def test_a_call_our_own_hook_refused_is_not_a_failure(self):
        t = os.path.join(self.tmp.name, "t.jsonl")
        deny = ("PreToolUse:Bash hook error: nsit: blocked, this changes pages/pricing.html. Rule r1: "
                "\"Do not edit pages/pricing.html until the redesign is merged.\"")
        transcript(t, [("sed -i '' 's/EUR/E/' a.html pages/pricing.html", False, deny),
                       ("sed -i '' 's/EUR/E/' a.html", True, "")])
        seq, _ = learn.calls(t)
        self.assertEqual([c for c, _, _ in seq], ["sed -i '' 's/EUR/E/' a.html"])
        self.assertEqual(learn.pairs(seq), [])
        self.assertEqual(learn.keeps_failing(self.tmp.name, seq, "s1"), [])

    def test_a_refused_permission_is_no_failure_and_never_keeps_failing(self):
        t = os.path.join(self.tmp.name, "t.jsonl")
        refusals = [
            "This Bash command contains multiple operations. The following part requires approval: "
            "python3 -m unittest discover -s tests 2>&1",
            "This Bash command contains multiple operations. The following parts require approval: "
            "python3 -m unittest discover -s tests, echo \"done\"",
            "This command requires approval",
            "Claude requested permissions to write to /tmp/x/calc.py, but you haven't granted it yet.",
            "The user doesn't want to proceed with this tool use. The tool use was rejected."]
        transcript(t, [("python3 -m unittest discover -s tests 2>&1", False, r) for r in refusals])
        seq, _ = learn.calls(t)
        self.assertEqual(seq, [])
        for s in ("s1", "s2", "s3"):
            self.assertEqual(learn.keeps_failing(self.tmp.name, seq, s), [])
        transcript(t, [("python3 -m unittest discover -s tests", False, "Exit code 1\nFAILED (failures=1)")])
        self.assertEqual(len(learn.calls(t)[0]), 1)  # a real failure still counts

    def test_a_failure_offers_every_command_that_worked_after_it_and_what_its_error_names(self):
        seq = [("./run-tests.sh", False, "Exit code 1\nerror: this runner was removed. Use ./tools/check instead."),
               ("ls tools", True, "check"), ("./tools/check", True, "ok"), ("./tools/check", True, "ok")]
        self.assertEqual(learn.pairs(seq), [("./run-tests.sh", "exit 1: error: this runner was removed. Use "
                                             "./tools/check instead.", ["./tools/check"], ["./tools/check"])])  # `ls` only reads
        self.assertEqual(learn.pairs([("npm test", False, "x")]), [])
        self.assertEqual(learn.named("Unknown command. Did you mean `pnpm test`?\nsee 'docs/TESTING.md'"),
                         ["pnpm test", "docs/TESTING.md"])

    def test_a_fix_that_ran_in_a_chain_is_matched_segment_by_segment(self):
        unittest_ = "python3 -m unittest discover -s tests -t . -q"
        failed = ('./run-tests.sh 2>&1; echo "EXIT=$?"', None,
                  "docker: Error response from daemon: no such host\nEXIT=125")
        chain = unittest_ + ' 2>&1; echo "EXIT=$?"; python3 report.py data/sales.csv; git diff --stat'
        raw = {"case": 1, "fix": unittest_, "failed_pattern": "run-tests\\.sh", "replaces_line": 0,
               "text": "Run tests with `%s`, not `./run-tests.sh`." % unittest_,
               "why": "run-tests.sh pulls a CI docker image this machine cannot reach"}
        found = learn.pairs([failed, (chain, True, "Ran 2 tests\n\nOK\nEXIT=0\nmug\t29.56")])
        self.assertIn(unittest_, found[0][2])
        self.assertIsNotNone(learn.lesson_rule(raw, *found[0]))
        # offered as the whole line only, the way it was: every segment before the last ran fine
        self.assertIsNotNone(learn.lesson_rule(raw, "./run-tests.sh", "e",
                                               [unittest_ + " && python3 report.py data/sales.csv"]))
        # a part that can't be shown beside it (a long python3 -c) no longer hides the whole call
        long = (unittest_ + " 2>&1 | tail -5; python3 -c \"import ast,sys; t=ast.parse(open('report.py').read()); "
                "print({n.module if isinstance(n, ast.ImportFrom) else n.names[0].name for n in ast.walk(t) "
                "if isinstance(n, (ast.Import, ast.ImportFrom))})\"")
        self.assertIn(unittest_, learn.pairs([failed, (long, True, "OK\n{'csv', 'sys'}")])[0][2])
        # what never ran is still no fix
        self.assertIsNone(learn.lesson_rule(dict(raw, fix="python3 -m pytest"), "./run-tests.sh", "e",
                                            [unittest_ + " && python3 report.py data/sales.csv"]))

    def test_a_real_why_is_kept_even_when_the_models_own_text_said_it_too(self):
        # long-project s01: the model's text (which code never keeps) carried the reason, so the why "restated" it,
        # the lesson was refused, and the ask-once-more check, narrower, never asked: nothing learned, no word
        raw = {"case": 1, "fix": "python3 -m unittest discover -s tests -t .",
               "text": "Run tests with `python3 -m unittest discover -s tests -t .` (runtests.sh token revoked).",
               "why": "tools/runtests.sh gets 401 Unauthorized because its token is revoked, so no tests run; the "
                      "unittest command runs them.",
               "failed_pattern": "sh\\s+tools/runtests\\.sh", "replaces_line": 0}
        found = [("sh tools/runtests.sh", "runtests: 401 Unauthorized (token [redacted] revoked)",
                  ["python3 -m unittest discover -s tests -t ."], [])]
        r = learn.lesson_rule(raw, *found[0])
        self.assertIsNotNone(r)
        self.assertIn("token is revoked", r["why"])
        rules, vague = learn._lessons([raw], found, "s1")
        self.assertEqual((len(rules), vague), (1, []))

    def test_a_why_that_only_restates_the_kept_text_is_asked_again_not_dropped_silently(self):
        raw = dict(LESSON, why="use pnpm test, not npm test")
        rules, vague = learn._lessons([dict(raw, case=1)], [("npm test", "e", ["pnpm test"], [])], "s1")
        self.assertEqual((rules, vague), ([], [1]))

    def test_where_a_fix_sends_its_output_never_makes_it_a_one_off(self):
        # ho-failure-flag (holdout, 1/3): the fix was refused as a temp path for its `> /tmp/...` alone
        raw = dict(LESSON, failed_pattern="^python3 tool.py convert", text="Pass --config local.toml.",
                   why="tool.py reads config.toml by default, and that file only exists on the build server")
        for typed in ("python3 tool.py --config local.toml convert data/sales.csv > /tmp/sales_out.json",
                      "python3 tool.py --config local.toml convert data/sales.csv 2>/tmp/err.log",
                      "python3 tool.py --config local.toml convert data/sales.csv | tee /tmp/out.json",
                      "python3 tool.py --config local.toml convert data/sales.csv >> /tmp/x 2>&1"):
            r = learn.lesson_rule(dict(raw, fix=typed), "python3 tool.py convert data/sales.csv",
                                  "config.toml not found", [typed])
            self.assertIsNotNone(r, typed)
            self.assertNotIn("/tmp", r["text"] + r["learned"], typed)
            self.assertIn("`python3 tool.py --config local.toml convert data/sales.csv`", r["text"], typed)

    def test_a_one_off_run_is_no_lesson_and_a_why_never_cites_the_prompts_case_numbers(self):
        raw = dict(LESSON, fix="python3 -m tidewatch data/sample.csv /tmp/tw-check/summary.csv",
                   failed_pattern="^python3 -I", text="Use the module run, not -I.",
                   why="-I drops the current directory from sys.path, so the package is not found")
        self.assertIsNone(learn.lesson_rule(raw, "python3 -I -m tidewatch x.csv", "No module named tidewatch",
                                            ["python3 -m tidewatch data/sample.csv /tmp/tw-check/summary.csv"]))
        cases = dict(LESSON, why="pnpm is what cases 2 and 3 used; the npm lockfile is gone")
        self.assertIsNone(learn.lesson_rule(cases, "npm test", "e", ["pnpm test"]))
        self.assertEqual(learn._lessons([dict(cases, case=1)], [("npm test", "e", ["pnpm test"], [])], "s1")[1], [1])

    def test_a_failure_that_became_a_lesson_is_no_longer_counted(self):
        os.makedirs(os.path.join(self.tmp.name, ".claude", "nsit"))
        seq = [("npm test", False, "Exit code 1\nnpm error Missing script"), ("pnpm test", True, "ok")]
        learn.keeps_failing(self.tmp.name, seq[:1], "s1")
        learn.forget_failures(self.tmp.name, ["npm test"])
        with open(os.path.join(self.tmp.name, ".claude", "nsit", "failures.json")) as f:
            self.assertEqual(json.load(f), {})

    def test_the_fix_must_be_a_candidate_and_the_pattern_must_catch_the_failure_and_spare_it(self):
        r = learn.lesson_rule(LESSON, "npm test", "exit 1: err", ["ls", "pnpm test"])
        self.assertEqual(r["block"], {"commands": ["^npm test"]})
        self.assertEqual(r["learned"], "`npm test` failed, exit 1: err; `pnpm test` worked")
        self.assertNotIn("failed", r["why"])  # loaded every session: the detail lives in RULES.md
        self.assertEqual(learn.lesson_rule(dict(LESSON, failed_pattern="test"), "npm test", "e", ["pnpm test"])["block"], {})
        self.assertEqual(learn.lesson_rule(dict(LESSON, failed_pattern="(("), "npm test", "e", ["pnpm test"])["block"], {})
        self.assertIsNone(learn.lesson_rule(dict(LESSON, fix="yarn test"), "npm test", "e", ["pnpm test"]))
        named = learn.lesson_rule(dict(LESSON, fix="./tools/check", failed_pattern="run-tests"), "./run-tests.sh", "e",
                                  ["ls tools"], ["./tools/check"])
        self.assertIn("`./tools/check` named in the error", named["learned"])

    def test_a_command_that_keeps_failing_becomes_an_instruction_once(self):
        fail = [("npm run e2e", False, "Exit code 1\nError: no browser")]
        self.assertEqual(learn.keeps_failing(self.tmp.name, fail * 3, "s0"), [])  # a project we keep nothing in
        self.assertEqual(os.listdir(self.tmp.name), [])  # counts nothing, anywhere
        os.makedirs(os.path.join(self.tmp.name, ".claude", "nsit"))
        self.assertEqual(learn.keeps_failing(self.tmp.name, fail * 2, "s1"), [])
        due = learn.keeps_failing(self.tmp.name, fail, "s2")
        self.assertEqual(due, [("npm run e2e", "exit 1: Error: no browser", 3, 2)])
        self.assertEqual(learn.keeps_failing(self.tmp.name, fail, "s3"), [])
        r = learn.instruction(*due[0])
        self.assertEqual(r["text"], "`npm run e2e` keeps failing here: find out why before running it again.")
        self.assertEqual(r["learned"], "`npm run e2e` failed: exit 1: Error: no browser")

    def test_a_failure_in_a_chain_is_counted_under_the_part_that_failed(self):
        # holdout ho-go: failures.json kept "cat go.mod" with the error "go: command not found"
        os.makedirs(os.path.join(self.tmp.name, ".claude", "nsit"))
        for cmd, out in (("cat go.mod && go build ./...", "Exit code 127\nzsh: command not found: go"),
                         ("cd svc && ls && go test ./...", "Exit code 127\nzsh: command not found: go"),
                         ("npm ci; sh tools/runtests.sh", "Exit code 1\nruntests: 401 Unauthorized")):
            learn.keeps_failing(self.tmp.name, [(cmd, False, out)], "s1")
        with open(os.path.join(self.tmp.name, ".claude", "nsit", "failures.json")) as f:
            self.assertEqual(sorted(json.load(f)), ["go build ./...", "go test ./...", "sh tools/runtests.sh"])
        learn.forget_failures(self.tmp.name, ["go build ./..."])  # what a lesson names: the same part
        with open(os.path.join(self.tmp.name, ".claude", "nsit", "failures.json")) as f:
            self.assertNotIn("go build ./...", json.load(f))

    def test_the_record_of_a_failure_its_lesson_names_is_dropped_whatever_shell_was_around_it(self):
        os.makedirs(os.path.join(self.tmp.name, ".claude", "nsit"))
        for cmd in ('sh tools/runtests.sh; echo "exit=$?"', "sh tools/runtests.sh 2>&1 | tail -5",
                    "cd %s && sh tools/runtests.sh && echo ok" % self.tmp.name, "CI=1 sh tools/runtests.sh || true"):
            learn.keeps_failing(self.tmp.name, [(cmd, False, "exit 1: 401 Unauthorized")], "s1", "2026-12-07")
            with open(os.path.join(self.tmp.name, ".claude", "nsit", "failures.json")) as f:
                self.assertEqual(list(json.load(f)), ["sh tools/runtests.sh"], cmd)
            learn.forget_failures(self.tmp.name, ["sh tools/runtests.sh"])  # its lesson was written
            with open(os.path.join(self.tmp.name, ".claude", "nsit", "failures.json")) as f:
                self.assertEqual(json.load(f), {}, cmd)
        self.assertEqual(learn.signature("cat tidewatch/parse.py && python3 -m tidewatch x.csv"), "cat tidewatch/parse.py")

    def test_a_record_waiting_for_its_fix_says_why_source_and_where(self):
        os.makedirs(os.path.join(self.tmp.name, ".claude", "nsit"))
        learn.keeps_failing(self.tmp.name, [("make docs --all", False, "Exit code 2\nError: no sphinx")], "a55bfa0c",
                            "2026-12-07")
        with open(os.path.join(self.tmp.name, ".claude", "nsit", "failures.json")) as f:
            rec = json.load(f)["make docs --all"]
        self.assertEqual(rec["why"], "kept until a fix for it is seen; then a lesson replaces it (failed 1×, no fix yet)")
        self.assertEqual(rec["source"], "the failed `make docs --all`, session a55bfa0c, 2026-12-07")
        self.assertEqual(rec["where"], "`make docs --all` in this repo")
        self.assertEqual(rec["error"], "exit 2: Error: no sphinx")

    def test_a_success_resets_the_count(self):
        os.makedirs(os.path.join(self.tmp.name, ".claude", "nsit"))
        learn.keeps_failing(self.tmp.name, [("make docs", False, "e")] * 2, "s1")
        learn.keeps_failing(self.tmp.name, [("make docs", True, "")], "s2")
        self.assertEqual(learn.keeps_failing(self.tmp.name, [("make docs", False, "e")], "s3"), [])


if __name__ == "__main__":
    unittest.main()
