"""A command is never kept as typed: credentials in it never reach a kept file or the model.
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

from nsit import learn  # noqa: E402
from test_learn import transcript  # noqa: E402

PASS = "Hunt3r2Pass"
LESSON = {"case": 1, "fix": "curl -fsS -u deploy:%s https://staging.example.com/healthz" % PASS,
          "text": "Check staging health at /healthz, not /api/health.", "why": "the /api/health endpoint returns 404 on staging",
          "failed_pattern": "/api/health", "replaces_line": 0}


class RedTeamF1Test(unittest.TestCase):
    """The red-team repro: curl -u deploy:<password> failed, the same with /healthz worked."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = os.path.join(self.tmp.name, "proj")
        os.makedirs(self.p)
        self.t = os.path.join(self.tmp.name, "t.jsonl")
        self.sent = os.path.join(self.tmp.name, "sent.txt")
        stub = os.path.join(self.tmp.name, "claude")
        with open(stub, "w") as f:
            f.write("#!%s\nimport json, sys\nopen(%r, 'a').write(' '.join(sys.argv))\n"
                    "print(json.dumps({'structured_output': {'lessons': [%r]}}))\n" % (sys.executable, self.sent, LESSON))
        os.chmod(stub, os.stat(stub).st_mode | stat.S_IEXEC)
        self.env = dict(os.environ, CLAUDE_PROJECT_DIR=self.p, NSIT_CLAUDE=stub, TMPDIR=self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_the_password_in_curl_u_is_never_kept_nor_sent(self):
        transcript(self.t, [("curl -fsS -u deploy:%s https://staging.example.com/api/health" % PASS, False,
                             "Exit code 22\ncurl: (22) The requested URL returned error: 404"),
                            ("curl -fsS -u deploy:%s https://staging.example.com/healthz" % PASS, True, "ok")])
        subprocess.run([sys.executable, "-I", os.path.join(ROOT, "solution", "nsit", "main.py")],
                       input=json.dumps({"hook_event_name": "Stop", "session_id": "s1", "transcript_path": self.t}),
                       capture_output=True, text=True, env=self.env)
        with open(self.sent) as f:
            self.assertNotIn(PASS, f.read())
        kept = []
        for root, _, files in os.walk(self.p):
            for name in files:
                with open(os.path.join(root, name), encoding="utf-8") as f:
                    kept.append(f.read())
        self.assertTrue(kept, "the lesson is still kept, without the password")
        self.assertIn("/healthz", "".join(kept))
        self.assertRegex("".join(kept), r"Use `curl [^`]*healthz`, not `curl [^`]*` \(`curl[^`]*` fails here: ")
        self.assertNotIn(PASS, "".join(kept))
        self.assertNotIn("deploy:", "".join(kept))


class SafeCommandTest(unittest.TestCase):
    def test_program_subcommand_and_flags_stay_values_of_secret_flags_go(self):
        cases = {
            "curl -fsS -u deploy:%s https://staging.example.com/healthz" % PASS:
                "curl -fsS -u <secret> https://staging.example.com/healthz",
            "curl -H 'Authorization: Bearer " "abcdef0123456789abcdef' https://api.x.com/v1/items?key=Zx81kLmQ2rT9":
                "curl -H 'Authorization: <secret>' https://api.x.com/v1/items",
            "mysql -uroot -pS3cr3tPw0rd app": "mysql -u<secret> -p<secret> app",
            "psql postgres://app:pa/ss9Xw@db:5432/app -c 'select 1'": "psql postgres://db:5432/app -c 'select 1'",
            "deploy --token=abc123def456 --env staging": "deploy --token=<secret> --env staging",
            "gh auth login --with-token ghp_x --hostname h": "gh auth login --with-token <secret> --hostname h",
            "API_TOKEN=abc123def456 npm run deploy": "API_TOKEN=<secret> npm run deploy",
            "git push https://" "user:tok3n@github.com/o/r.git main": "git push https://github.com/o/r.git main",
            "npm test": "npm test",
            # -p is also a project file, a port, parents: a file or "." after it is no password
            "npx --no-install tsc --noEmit -p tsconfig.json": "npx --no-install tsc --noEmit -p tsconfig.json",
            "tsc -p apps/web/tsconfig.build.json": "tsc -p apps/web/tsconfig.build.json",
            "tsc --noEmit -p .": "tsc --noEmit -p .",
            "./deploy.sh -p hunter2 --env staging": "./deploy.sh -p <secret> --env staging",
            "mysql -u root -p hunter2.json app": "mysql -u <secret> -p <secret> app",
            "redis-cli -a S3cretPw": "redis-cli -a <secret>",
            "redis-cli -h db -a S3cretPw ping": "redis-cli -h db -a <secret> ping",
            "redis-cli -aS3cretPw ping": "redis-cli -a<secret> ping",
            "redis-cli --pass S3cretPw ping": "redis-cli --pass <secret> ping",
            "mongosh -u admin -p S3cretPw": "mongosh -u <secret> -p <secret>",
            "mongosh --password=S3cretPw": "mongosh --password=<secret>",
            "mongo -pS3cretPw": "mongo -p<secret>",
            "redis-cli -h db -p 6379 ping": "redis-cli -h db -p 6379 ping",
            "tar -a -cf out.tar.zst dist": "tar -a -cf out.tar.zst dist",
            "python3 -m unittest discover -s tests -v": "python3 -m unittest discover -s tests -v",
        }
        for typed, kept in cases.items():
            self.assertEqual(learn.safe_command(typed), kept, typed)


    def test_a_typecheck_lesson_with_tsc_p_holds_up(self):
        # a real project: no typecheck script, `npx --no-install tsc --noEmit -p tsconfig.json` worked. Its -p value
        # became <secret>, the model wrote the fix without it, no candidate matched: "drop: no lesson held up"
        out = 'npm error Missing script: "typecheck"\nnpm error\nnpm error To see a list of scripts, run:'
        found = learn.pairs([("npm run typecheck", False, out),
                             ("npx --no-install tsc --noEmit -p tsconfig.json", True, "")])
        raw = {"case": 1, "fix": "npx --no-install tsc --noEmit -p tsconfig.json", "failed_pattern": "npm run typecheck",
               "why": "package.json has no typecheck script, so npm says Missing script; tsc runs directly."}
        kept = learn._lessons([raw], found, "s")[0]
        self.assertEqual(len(kept), 1)
        self.assertIn("`npx --no-install tsc --noEmit -p tsconfig.json`", kept[0]["text"])
        self.assertNotIn("<secret>", kept[0]["text"])

    def test_an_error_echoing_the_url_keeps_no_credentials(self):
        out = "Exit code 6\ncurl: (6) Could not resolve host for https://" "deploy:%s@staging.example.com/x?token=t0k3n" % PASS
        self.assertNotIn(PASS, learn.summary(out))
        self.assertNotIn("t0k3n", learn.summary(out))
        named = learn.named("error: use https://" "deploy:%s@staging.example.com/healthz instead" % PASS)
        self.assertTrue(named and all("healthz" in n and PASS not in n and "deploy" not in n for n in named), named)


if __name__ == "__main__":
    unittest.main()
