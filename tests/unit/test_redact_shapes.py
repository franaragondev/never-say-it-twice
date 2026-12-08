"""Every secret shape the red team found is taken out; plain rule text stays readable.
Run: python3 -m unittest discover -s tests/unit"""
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "solution"))

from nsit import redact  # noqa: E402

# (text, what must not survive)
SECRETS = [
    ("use redis://:S3cretPassw0rd@cache.internal:6379/0", "S3cretPassw0rd"),
    ("DATABASE_URL is postgres://app:pa/ss9Xw@db:5432/app", "ss9Xw"),
    ("postgres://" "app:p@ss9Xw@db:5432/app", "ss9Xw"),
    ('{"api_key": "a1B2c3D4e5F6g7H8"}', "a1B2c3D4e5F6g7H8"),
    ('"private_key": "-----BEGIN ' 'PRIVATE KEY-----\\nMIIEvQIBADANBgkqhkiG9w0BAQEFAASC\\n-----END PRIVATE KEY-----\\n"',
     "MIIEvQIBADANBgkqhkiG9w0BAQEFAASC"),
    ('"private_key_id": "8f3a9b2c1d4e5f60718293a4b5c6d7e8f9a0b1c2"', "8f3a9b2c1d4e5f60718293a4b5c6d7e8f9a0b1c2"),
    ("curl -H 'Authorization: Basic dXNlcjpzM2NyZXRwYXNz' https://api", "dXNlcjpzM2NyZXRwYXNz"),
    ("curl -u admin:Hunt3r2Pass https://api.example.com", "Hunt3r2Pass"),
    ("GET https://api.x.com/v1?key=Zx81kLmQ2rT9vWp4Ys7 failed", "Zx81kLmQ2rT9vWp4Ys7"),
    ("set the webhook secret to whsec_5f3kLmQ2rT9vWp4Ys7Zx81abcd", "whsec_5f3kLmQ2rT9vWp4Ys7Zx81abcd"),
    ("sk_live_51HxYzAbCdEfGh", "51HxYzAbCdEfGh"),
    ("rk_live_51HxYzAbCdEfGhIjKlMn", "51HxYzAbCdEfGhIjKlMn"),
    ("post to https://hooks.slack.com/services/T0123ABCD/B0456EFGH/abcdEFGHijklMNOPqrstUVwx", "abcdEFGHijklMNOPqrstUVwx"),
    ("xapp-1-A0123-4567-abcdef0123456789abcdef", "abcdef0123456789abcdef"),
    ("hf_AbCdEfGhIjKlMnOpQrStUvWxYz012345", "AbCdEfGhIjKlMnOpQrStUvWxYz012345"),
    ("glpat-AbCdEfGhIjKlMnOpQrSt", "AbCdEfGhIjKlMnOpQrSt"),
    ("SG.AbCdEfGhIjKlMnOpQrStUv.AbCdEfGhIjKlMnOpQrStUvWxYz0123456789abcdefg", "AbCdEfGhIjKlMnOpQrStUvWxYz0123456789abcdefg"),
    ("aws secret is wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY", "bPxRfiCYEXAMPLEKEY"),
    ("AWS_SECRET_ACCESS_KEY=wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY", "bPxRfiCYEXAMPLEKEY"),
    ("eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0.abc", "eyJzdWIiOiIxIn0"),
    ("the staging password: Tr0ub4dor&3 works", "Tr0ub4dor&3"),
    ("log in with admin / Tr0ub4dor3x on staging", "Tr0ub4dor3x"),
    ("password=\"abc'def123\"", "def123"),
    ("mysql -uroot -pS3cr3tPw0rd app", "S3cr3tPw0rd"),
    ("redis-cli -a S3cretPw", "S3cretPw"),
    ("redis-cli -h db -a S3cretPw ping", "S3cretPw"),
    ("redis-cli -aS3cretPw ping", "S3cretPw"),
    ("redis-cli --pass S3cretPw ping", "S3cretPw"),
    ("redis-cli --pass=S3cretPw ping", "S3cretPw"),
    ("mongosh -u admin -p S3cretPw", "S3cretPw"),
    ("mongosh --password S3cretPw", "S3cretPw"),
    ("mongosh --password=S3cretPw", "S3cretPw"),
    ("mongo --pass S3cretPw", "S3cretPw"),
    ("mongo -pS3cretPw", "S3cretPw"),
    ("PGPASSWORD=S3cr3tPw0rd psql -h db", "S3cr3tPw0rd"),
    ("-----BEGIN " "OPENSSH PRIVATE KEY-----\nb3BlbnNzaC1rZXktdjEAAAAABG5vbmUAAAAEbm9uZQ\n-----END OPENSSH PRIVATE KEY-----",
     "b3BlbnNzaC1rZXktdjEAAAAABG5vbmUAAAAEbm9uZQ"),
    ("key part one sk-ant-api03-AbCdEfGh\nIjKlMnOpQrStUvWxYz0123456789", "IjKlMnOpQrStUvWxYz0123456789"),
    ("key part one sk-ant-api03-AbCdEfGh\nIjKlMnOpQrStUvWxYz0123456789", "AbCdEfGh"),
    ("secret blob: QWxhZGRpbjpvcGVuIHNlc2FtZSBhbmQgbW9yZSBzZWNyZXRz", "QWxhZGRpbjpvcGVuIHNlc2FtZSBhbmQgbW9yZSBzZWNyZXRz"),
    ("branch feature/ghp_" "AbCdEfGhIjKlMnOpQrStUvWxYz0123456789 merged", "AbCdEfGhIjKlMnOpQrStUvWxYz0123456789"),
    ("AC1234567890abcdef1234567890abcd SK1234567890abcdef1234567890abcd", "1234567890abcdef1234567890abcd"),
    ("DefaultEndpointsProtocol=https;AccountName=x;AccountKey=Zm9vYmFyYmF6cXV4Zm9vYmFyYmF6cXV4Zm9vYmFy==;"
     "EndpointSuffix=core.windows.net", "Zm9vYmFyYmF6cXV4"),
    ("sk-" "proj-AbCdEfGhIjKlMnOpQrStUvWx", "AbCdEfGhIjKlMnOpQrStUvWx"),
    ("//registry.npmjs.org/:_authToken=npm_" "AbCdEfGhIjKlMnOpQrStUvWxYz0123456789", "AbCdEfGhIjKlMnOpQrStUvWxYz0123456789"),
    ("API_KEY = 'abc def ghi jkl'", "abc def ghi jkl"),
    ("la contraseña es Tr0ub4dor3x", "Tr0ub4dor3x"),
    ("la clave de la API es Zx81kLmQ2rT9vWp4Ys7", "Zx81kLmQ2rT9vWp4Ys7"),
    ("client_secret: 9a8b7c6d5e4f3a2b1c0d", "9a8b7c6d5e4f3a2b1c0d"),
    ("db_pass=Zx81kLmQ2rT9", "Zx81kLmQ2rT9"),
    ("SMTP_PW=hunter22x and SESSION_CRED=abcd1234", "hunter22x"),
    ("SMTP_PW=hunter22x and SESSION_CRED=abcd1234", "abcd1234"),
    # the staging password said in prose: a digit after a password-type name is a secret, word-made or not
    ("the password is Hunter2Xyz9", "Hunter2Xyz9"),
    ("la contraseña es Patata2024x", "Patata2024x"),
    ("password is qwertyuiop12", "qwertyuiop12"),
    # a password said in prose with no digit (reported: all five came out untouched)
    ("the staging password is bluebird", "bluebird"),
    ("use password bluebird for staging", "bluebird"),
    ("la contraseña de staging es bluebird", "bluebird"),
    ("the db pass is hunter", "hunter"),
    ("api key is abcdefghijklmnop", "abcdefghijklmnop"),
    ("the staging password is bluebird, use it for the smoke test", "bluebird"),
    ("the password for staging is bluebird", "bluebird"),
    ("Password: bluebird", "bluebird"),
    ("pwd = bluebird", "bluebird"),
    ("the passphrase is correct horse", "correct"),
    ("la clave es bluebird", "bluebird"),
    ("usa la contraseña bluebird en staging", "bluebird"),
    ("le mot de passe est bluebird", "bluebird"),
    ("le mot de passe de staging est bluebird", "bluebird"),
    ("a senha é bluebird", "bluebird"),
    ("a senha do staging é bluebird", "bluebird"),
    ("the token is abcdefghijklmnopqrst", "abcdefghijklmnopqrst"),
    ("secret: correcthorsebatterystaple", "correcthorsebatterystaple"),
    ("el token es abcdefghijklmnop", "abcdefghijklmnop"),
    # as a model writes it back into a rule
    ("The smoke test logs in as admin with the staging password bluebird.", "bluebird"),
    ("Smoke tests use the staging password bluebird.", "bluebird"),
    ("Use staging password bluebird for smoke tests.", "bluebird"),
    ("Smoke test credentials: admin / bluebird.", "bluebird"),
    ("usa la contraseña de staging bluebird para el smoke test", "bluebird"),
    # red team on #208: pw as a name, and a password straight after a comma or a user
    ("pw is bluebird", "bluebird"),
    ("staging db: user admin, password bluebird", "bluebird"),
    ("staging db: admin, password bluebird", "bluebird"),
    ("login admin password bluebird", "bluebird"),
]

# plain rule text that must come out unchanged
PLAIN = [
    "Leave pages/pricing.html alone until the redesign branch is merged.",
    "Run tests with `pnpm test`, not `npm test`.",
    "Use `python3 -m unittest discover -s tests -v`, not `sh tools/runtests.sh`.",
    "Export tide heights in metres, rounded to two decimals, in tidewatch/export.py.",
    "Never edit src/components/ProductCard/ProductCardImageGallery.tsx by hand.",
    "The UTF8Decoder in lib/Vue3Router.ts handles it; commit 8f3a9b2c1d4e5f60718293a4b5c6d7e8f9a0b1c2.",
    "Use the author: Marina, and the primary key id.",
    "ssh -p 22 deploy and run npm run build:prod",
    "curl -fsS -u <secret> https://staging.example.com/healthz",  # a placeholder is not a value
    "curl -H 'Authorization: <secret>' https://api.x.com/v1/items",
    # prose that names auth, key, token or pass and identifiers made of words (reported on #77)
    "Auth is handled by NextAuth in src/auth.ts.",
    "The sort key is createdAt, not id.",
    "Use base64ToUint8Array from lib/encoding.ts.",
    "Token is refreshed by refreshAccessToken in lib/session.ts.",
    "Call useQueryClient2Provider3Hook only once.",
    "Look up labels with i18nKey2Value, never by hand.",
    "Points are summed in sumPointsScoredByTeam in lib/standings.ts.",
    "The primary key is id and the cache key is userId2Locale.",
    "Password is hashed with bcrypt in src/auth/hash.ts.",
    "The API key is read from process.env.API_KEY, never hardcoded.",
    "Auth tokens live in httpOnly cookies; the session token is rotated hourly.",
    "Pass is optional for guests.",
    "The password field is type=password in LoginForm.tsx",  # code after a password name, not a password
    "The password is read from config.auth.password, never logged.",
    "The secret is passed as getSecret() from lib/vault.ts.",
    # must stay: what is said about a password, not the password
    "the password is in 1password",
    "password is required",
    "The password is stored in the vault, never in the repo.",
    "The staging password is set in the CI secrets.",
    "The password is changed every 90 days.",
    "Ask Sam, the password is on the team wiki.",
    "la contraseña está en 1password",
    "la contraseña es la del vault",
    "design tokens live in theme/",
    "The token is short-lived.",
    "The API key is in .env.local, never committed.",
    "Use a password manager for staging.",
    "Reset the password from the admin page.",
    "Use the same password policy as prod.",
    "Use the password reset flow from the admin page.",
    "Log in with the staging password manager entry.",
    "Use the password hashing helper in lib/auth.ts.",
    "the pass rate is 95 percent",
    "use pass-through mode for the proxy",
    "redis-cli -h db -p 6379 ping",
    "mongosh --port 27017 --quiet",
    "tar -a -cf out.tar.zst dist",
    "Text is scrubbed of secrets (key shapes, `.env` values, passwords said in prose) before it is sent",
    "Two users, passwords are hashed with argon2.",
    "For the admin, password must be rotated monthly.",
    "The pw field stays empty for guests.",
    "Ask for the user, password reset is on the admin page.",
]


class ShapesTest(unittest.TestCase):
    def setUp(self):
        redact._cache.clear()

    def test_every_red_team_secret_is_taken_out(self):
        missed = [(text, secret, redact.scrub(text)) for text, secret in SECRETS if secret in redact.scrub(text)]
        self.assertEqual(missed, [])

    def test_plain_rule_text_stays_as_it_is(self):
        self.assertEqual([t for t in PLAIN if redact.scrub(t) != t], [])


class EnvFilesTest(unittest.TestCase):
    def setUp(self):
        redact._cache.clear()
        self.tmp = tempfile.TemporaryDirectory()
        self.p = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()
        redact._cache.clear()

    def write(self, rel, text):
        path = os.path.join(self.p, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(text)

    def test_env_files_in_subfolders_and_multi_line_values_count(self):
        self.write("apps/api/.env.local", 'DB_URL=postgres://' 'u:longsecretvalue1@db/app\n'
                                          'CERT="-----BEGIN CERT-----\nQWxhZGRpbjpvcGVu\nZW5kb2ZjZXJ0\n-----END CERT-----"\n')
        self.write("packages/web/.env", "SESSION_AUTH=plainword\n")
        subprocess.run(["git", "init", "-q", self.p])
        for text, secret in [("connect with longsecretvalue1 now", "longsecretvalue1"),
                             ("the cert line ZW5kb2ZjZXJ0 is here", "ZW5kb2ZjZXJ0"),
                             ("SESSION_AUTH is plainword here", "plainword")]:
            self.assertNotIn(secret, redact.scrub(text, self.p), text)

    def test_secret_env_names_count_whatever_the_value(self):
        with mock.patch.dict(os.environ, {"DEPLOY_TOKEN": "hello", "MY_PW": "simpleword", "PWD": "/tmp/x"}):
            redact._cache.clear()
            self.assertEqual(redact.scrub("say hello and simpleword in /tmp/x"),
                             "say [redacted: DEPLOY_TOKEN] and [redacted: MY_PW] in /tmp/x")



class PendingTest(unittest.TestCase):
    """Red-team P4: the model is out of reach, so the remark is kept as pending. It is scrubbed like everything else."""

    def test_a_parked_remark_keeps_no_secret(self):
        from nsit import capture, store
        redact._cache.clear()
        prompts = ["From now on always test against staging. The Stripe webhook secret is whsec_5f3kLmQ2rT9vWp4Ys7Zx81abcd "
                   'and the config is {"api_key": "a1B2c3D4e5F6g7H8"}, db pass is correcthorsebattery',
                   "Remember for this project: deploys go through Slack https://hooks.slack.com/services/T0123ABCD/"
                   "B0456EFGH/abcdEFGHijklMNOPqrstUVwx and the HF token hf_AbCdEfGhIjKlMnOpQrStUvWxYz012345, run "
                   "mysql -uroot -pS3cr3tPw0rd app to check"]
        with tempfile.TemporaryDirectory() as p:
            data = store.empty()
            for prompt in prompts:
                capture.park(p, data, {"prompt": prompt, "turns": [prompt]}, "s2")
            store.save(p, data)
            with open(store.ledger_path(p)) as f:
                kept = f.read()
        for secret in ("5f3kLmQ2rT9vWp4Ys7Zx81abcd", "a1B2c3D4e5F6g7H8", "correcthorsebattery",
                       "abcdEFGHijklMNOPqrstUVwx", "AbCdEfGhIjKlMnOpQrStUvWxYz012345", "S3cr3tPw0rd"):
            self.assertNotIn(secret, kept)
        self.assertIn("always test against staging", kept)  # the remark itself is still there to look at later


if __name__ == "__main__":
    unittest.main()
