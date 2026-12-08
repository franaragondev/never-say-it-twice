"""Secrets never reach a file we write.

Everything the plugin keeps (ledger, CLAUDE.md block, .claude/rules/, RULES.md history) comes
from things people said or wrote, and people paste keys. So every string is scrubbed before it
is stored, and once more as the ledger is saved (a net for anything that took another way in).

What is taken out:
  - known key shapes: Anthropic/OpenAI sk-, GitHub gh*_ and github_pat_, npm_, AWS AKIA,
    Slack xox*-, Stripe sk_/rk_ live/test, Google AIza, JWTs, private-key blocks,
    "Bearer <token>", and the user and password in a URL (scheme, user, colon, password, at-sign);
  - the value in password=..., api_key: ..., client_secret "...", and the like;
  - any value from the project's .env files (.env, .env.local, .env.production, ...;
    not .env.example/.sample/.template), and from the environment's *TOKEN*, *SECRET*,
    *KEY*, *PASSWORD* variables;
  - email addresses, and the user name in home paths (/Users/ana/x -> ~/x).
A secret becomes "[redacted]" (or "[redacted: STRIPE_KEY]" when we know its name), so the
rule still reads ("use [redacted: STRIPE_KEY] for staging") and the judge sees nothing kept.
"""
import math
import os
import re
import subprocess

# Strong prefixes: short bodies count too. A key split over lines keeps going on the next line.
SHAPES = [
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?(?:-----END [A-Z ]*PRIVATE KEY-----|$)",
    r"\bsk-(?:ant|proj|svcacct|admin)-[A-Za-z0-9_-]{6,}",
    r"\bsk-[A-Za-z0-9_-]{20,}",
    r"\b(?:ghp|gho|ghs|ghu|ghr)_[A-Za-z0-9]{20,}",
    r"\bgithub_pat_[A-Za-z0-9_]{20,}",
    r"\bglpat-[A-Za-z0-9_-]{16,}",
    r"\bnpm_[A-Za-z0-9]{20,}",
    r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b",
    r"\bxox[abprs]-[A-Za-z0-9-]{10,}",
    r"\bxapp-\d-[A-Za-z0-9-]{10,}",
    r"\b[srp]k_(?:live|test)_[A-Za-z0-9]{8,}",
    r"\bwhsec_[A-Za-z0-9]{16,}",
    r"\bhf_[A-Za-z0-9]{20,}",
    r"\bSG\.[A-Za-z0-9_-]{16,}\.[A-Za-z0-9_-]{16,}",
    r"\bAIza[0-9A-Za-z_-]{35}",
    r"\b(?:AC|SK)[0-9a-f]{30,34}\b",
    r"\beyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{2,}",
    r"hooks\.slack\.com/services/[A-Za-z0-9/]+",
    r"\b[Aa]ccount[Kk]ey=[A-Za-z0-9+/=]{8,}",
]
SHAPE = re.compile(r"(?:%s)(?:(?:\\n|\n)[A-Za-z0-9_+/=.-]{6,}(?=\s|$))*" % "|".join("(?:%s)" % s for s in SHAPES))
BEARER = re.compile(r"\b([Bb]earer\s+)[A-Za-z0-9._~+/=-]{20,}")
AUTH_HEADER = re.compile(r"(?i)\b(authorization\s*[:=]\s*)(?:(?:basic|bearer|token|digest|negotiate)\s+)?(?!<\w+>)[^\s'\"]+")
# user:password@host, the password may hold / or @: up to the last @ before a host
URL_PASSWORD = re.compile(r"(?i)\b([a-z][a-z0-9+.-]*://)[^\s'\"/@:]*:[^\s'\"]*@(?=[\w.-]+(?:[:/\s'\"]|$))")
QUERY = re.compile(r"(?i)([?&](?:key|api[_-]?key|apikey|token|access[_-]?token|auth|sig|signature|password|secret|"
                   r"client[_-]?secret|code)=)[^&\s'\"#]+")
CLI = re.compile(r"(?i)\b((?:curl|wget|http)\b[^\n]*?\s(?:-u|--user)[\s=]+)(['\"]?)(?!<\w+>)[^\s'\"]+\2|"
                 r"\b((?:mysql\w*|mariadb\w*)\b[^\n]*?\s-p)(?=\S)(?!<\w+>)\S+")
# the password flags of database shells: redis-cli -a X / --pass X, mongosh and mongo -p X / --pass(word) X
DB_PASS = re.compile(r"(?i)\b((?:redis-cli\b[^\n;&|]*?\s(?:-a\s*|--pass(?:=|\s+))|"
                     r"(?:mongosh|mongo)\b[^\n;&|]*?\s(?:-p\s*|--pass(?:word)?(?:=|\s+))))"
                     r"(?!-)(?!<\w+>|\[redacted)([^\s'\"]+)")
SECRET_NAME = (r"[\w.-]*(?:passw(?:or)?d|passphrase|pass|pwd|pw|secret|token|api[_-]?key|apikey|access[_-]?key|"
               r"private[_-]?key|accountkey|key|credentials?|creds?|auth(?!or)|authorization)[\w.-]*")
QUOTED = re.compile(r"(?i)\b(%s)([\"']?\s*[:=]\s*)([\"'])((?:(?!\3)[^\n]){1,200})\3" % SECRET_NAME)
ASSIGNED = re.compile(r"(?i)\b(%s)([\"']?)(\s*[:=]\s*|\s+(?:is|es|=)\s+)(['\"]?)([^\s'\"`,;]{4,})\4" % SECRET_NAME)
SAID = re.compile(r"(?i)\b(contraseña|clave|password|passwd|secreto|secret|token)\b((?:\s+[\w-]{1,12}){0,4}?\s+"
                  r"(?:is|es|=|:)\s+)(['\"]?)([^\s'\"`,;]{4,})\3")
# A password said in prose, in any of our languages, with no digit needed: "the staging password is bluebird",
# "use password bluebird", "la contraseña de staging es bluebird", "a senha é bluebird". The next value goes, unless
# it is a word that talks about the password rather than being it ("is in 1password", "is required").
PASS_NAME = r"(?:passwords?|pass|passwd|pwd|pw|passphrase|contraseñas?|claves?|mots? de passe|senhas?)"
OF = r"(?:\s+(?:for|of|de|del|para|pour|do|da|du)\s+(?:the\s+|la\s+|el\s+|le\s+|o\s+|a\s+)?[\w.-]+)?"
IS = r"\s*(?::|=|\s(?:is|es|est|é|era|was)\b)\s*"
PASS_IS = re.compile(r"(?i)\b(%s%s%s)(['\"]?)([^\s'\"`,;]{2,})\2" % (PASS_NAME, OF, IS))
PASS_USE = re.compile(r"(?i)\b((?:use|uses|using|with|enter|type|try|usa|usar|con|utilise[rz]?|avec|com)\s+"
                      r"(?:the\s+|la\s+|le\s+|a\s+)?(?:[\w-]+\s+){0,2}?%s%s\s+)(['\"]?)([^\s'\"`,;]{2,})\2"
                      % (PASS_NAME, OF))
# a password straight after a comma or a user, no verb: "user admin, password bluebird", "login admin password x"
PASS_AFTER = re.compile(r"(?i)((?:,|\b(?:user(?:name)?|login|usuario|utilisateur)\s+[\w.@-]+,?)\s*%s\s+)()"
                        r"([^\s'\"`,;]{2,})" % PASS_NAME)
# a user and a password given as a pair: "credentials: admin / bluebird"
PAIR = re.compile(r"(?i)\b((?:credentials?|creds|login)\s*[:=]\s*(?:\[redacted\]|[\w.@-]+)\s*/\s*)()([^\s'\"`,;]{2,})")
# key / token / secret said in prose: one token of 12+ characters with no space is a value, word-made or not
KEY_IS = re.compile(r"(?i)\b((?:api[ _-]?keys?|keys?|tokens?|secrets?|secretos?)%s%s)(['\"]?)([^\s'\"`,;]{12,})\2" % (OF, IS))
STOP = {"in", "stored", "set", "required", "the", "a", "an", "my", "our", "on", "at", "from", "empty", "changed", "en",
        "el", "la",
        # what a sentence says about a password, never the password: kept from the plain rule text of #77
        "read", "optional", "never", "not", "only", "always", "also", "now", "still", "kept", "managed", "hashed",
        "rotated", "passed", "handled", "short-lived", "este", "esta", "está", "dans", "est", "é", "no", "nunca", "type",
        "field", "manager", "reset", "le", "les", "o", "os", "do", "da", "de", "del", "is", "es", "was", "for", "to",
        "via", "per", "por", "pour", "with", "con", "avec", "com", "same", "misma", "mismo", "one", "uno", "una",
        "policy", "rules", "length", "hash", "flow", "prompt", "form", "input", "strength", "rotation", "entry", "helper",
        # verbs right after the name, never the password: "values, passwords said in prose"
        "said", "says", "are", "were", "be", "must", "should", "can", "will", "stay", "stays", "need", "needs"}


def _said_value(value, key=False):
    """Is this the value after a password-type (or key-type) name in prose, rather than words about it?"""
    v = value.rstrip(".!?:)").lower()
    if not v or NOT_A_VALUE.match(v) or v in STOP or re.search(r"(?:ed|ing)$", v) and len(v) > 5 and not key:
        return False
    if re.search(r"[/.(=]", value.rstrip(".!?:)")) or value.startswith(("$", "<", "[", "`")):
        return False  # a path, a file, code (config.auth.password, getSecret(), process.env.X), a placeholder
    if key and re.search(r"[a-z][A-Z]", value) and _wordmade(value.rstrip(".!?:)")):
        return False  # an identifier of the code (userId2Locale), not key material
    return True


def _said_sub(pattern, key=False):
    def one(m):
        if not _said_value(m.group(3), key):
            return m.group(0)
        tail = re.search(r"[.!?:)]+$", m.group(3))
        return "%s%s[redacted]%s%s" % (m.group(1), m.group(2), m.group(2), tail.group(0) if tail else "")
    return lambda text: pattern.sub(one, text)


PROSE = [_said_sub(PASS_IS), _said_sub(PASS_USE), _said_sub(PAIR), _said_sub(PASS_AFTER), _said_sub(KEY_IS, key=True)]
# a long base64-looking run (both cases, not words): a blob of key material
BLOB = re.compile(r"(?<![\w/.+=-])[A-Za-z0-9+_=-]{32,}(?![\w/])(?!\.\w)")
# a password typed in prose: mixed case and digits, switching back and forth (Tr0ub4dor3x), not UTF8Decoder
STRONG = re.compile(r"(?<![\w/.-])(?=[^\s]*[A-Z])(?=[^\s]*[a-z])(?=[^\s]*\d)[A-Za-z0-9!@#$%^&*]{10,64}(?![\w/-])(?!\.\w)")
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
HOME = re.compile(r"(^|[\s\"'`(=])(?:/Users/|/home/|/mnt/[a-z]/Users/)[^/\\\s]+|(^|[\s\"'`(=])[A-Za-z]:\\Users\\[^\\\s]+")
NOT_A_VALUE = re.compile(r"^(?:\$.*|<[^>]*>|\[redacted.*|(.)\1*|true|false|null|none)$", re.I)
WORDS = re.compile(r"(?:[A-Z][a-z]+|[a-z]{2,}|[A-Z]{2,}(?![a-z])|\d{1,4}|[_-])+")  # two-letter words too: By, To
PIECES = re.compile(r"[A-Z]?[a-z]+|[A-Z]+(?![a-z])|\d+")
PASSWORDISH = re.compile(r"(?i)^[\w.-]*(?:passw(?:or)?d|passphrase|pass|pwd|pw|secreto?|contraseña|clave)[\w.-]*$")
ENGLISH_END = re.compile(r"(?:tion|sion|able|ible|ment|ness|ing|ed|ly|ive|ous|ful|less|ary|ory|ence|ance)$")
ENV_SECRET = re.compile(r"(?i)(PASS|PW|SECRET|KEY|TOKEN|CRED|AUTH(?!OR))")
ENV_NOT_SECRET = {"PWD", "OLDPWD"}  # shell state, not a secret: replacing the folder name everywhere helps nobody
SKIP_DIRS = {".git", "node_modules", "vendor", "dist", "build", ".next", ".venv", "venv", "__pycache__", "target"}


def _wordmade(token):
    """An identifier made of words: base64ToUint8Array, i18nKey2Value, sumPointsScoredByTeam, createdAt.
    Most of its letters sit in pieces of 2+ letters with a vowel (or short acronyms); a password or a random
    run breaks into one-letter and vowel-less bits (Tr0ub4dor3x: Tr, ub, dor, x)."""
    if not re.fullmatch(r"[A-Za-z0-9_-]+", token or "") or re.fullmatch(r"[A-Za-z]{0,4}[0-9a-fA-F]{16,}", token):
        return False  # a hex run (ids, keys) is never made of words
    letters = good = 0
    for part in re.split(r"[_-]+", token):
        for p in PIECES.findall(part):
            if p.isdigit():
                continue
            letters += len(p)
            if (len(p) >= 2 and re.search("[aeiouyAEIOUY]", p)) or (p.isupper() and 2 <= len(p) <= 5):
                good += len(p)
    return letters >= 4 and good >= 0.8 * letters


def _prose_value_ok(name, value):
    """`name is value` in a sentence: is the value prose rather than a secret?
    After a password-type name (pass, password, secret, contraseña, clave...): code (words joined by = . ( or a backtick),
    or one plain lowercase word with no digit (hashed, optional), not one long non-English run (correcthorsebattery).
    After key, token or auth: a word or a word-made identifier (createdAt, refreshAccessToken)."""
    value = value.rstrip(".!?:)")  # the end of the sentence is not part of it
    if PASSWORDISH.match(name):
        parts = [p for p in re.split(r"[=./()`]+", value) if p]
        if re.search(r"[=.(`]", value) and parts and all(_plain(p) or _wordmade(p) for p in parts):
            return True  # type=password, config.auth.password, getSecret(): code made of words, not a password
        return (re.fullmatch(r"[a-z]+", value) is not None
                and not (len(value) >= 12 and not ENGLISH_END.search(value)))
    return _plain(value) or _wordmade(value)


def _alternations(token):
    kinds = ["d" if c.isdigit() else "a" for c in token if c.isalnum()]
    return sum(1 for a, b in zip(kinds, kinds[1:]) if a != b)


_cache = {}


def _plain(value):
    """A value that can't be a secret on its own: a word, a number, a path, a plain URL."""
    v = value.lower()
    return (v.isdigit() or v in ("true", "false", "yes", "no") or re.fullmatch(r"[a-z]+", v) is not None
            or re.fullmatch(r"https?://(localhost|127\.0\.0\.1)[\w:/.-]*", v) is not None
            or re.fullmatch(r"[\w.-]*/[\w./-]*", value) is not None and not re.search(r"\d.*[A-Z]|[A-Z].*\d", value))


def _env_files(project):
    """The project's .env files, in subfolders too (not .env.example and the like): a walk that skips dependency
    and build folders, plus what git tracks."""
    found = set()
    if not project or not os.path.isdir(project):
        return []
    root_depth = project.rstrip(os.sep).count(os.sep)
    for root, dirs, files in os.walk(project):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not os.path.islink(os.path.join(root, d))]
        if root.count(os.sep) - root_depth >= 5:
            dirs[:] = []
        found.update(os.path.join(root, f) for f in files if f.startswith(".env"))
    try:
        out = subprocess.run(["git", "ls-files", "-z", "--", ":(glob)**/.env*"], cwd=project, capture_output=True,
                             text=True, encoding="utf-8", errors="replace", timeout=5).stdout
        found.update(os.path.join(project, f) for f in out.split("\0") if f)
    except (OSError, subprocess.SubprocessError):
        pass
    return sorted(f for f in found if os.path.isfile(f) and not re.search(r"\.(example|sample|template|dist)$", f))


def _env_pairs(text):
    """(name, value) pairs of a .env file; a quoted value may run over several lines."""
    lines, i = text.splitlines(), 0
    while i < len(lines):
        m = re.match(r"\s*(?:export\s+)?([A-Za-z_][\w.]*)\s*=\s*(.*)$", lines[i])
        i += 1
        if not m:
            continue
        name, value = m.group(1), m.group(2).strip()
        q = value[:1]
        if q in "\"'" and not (len(value) > 1 and value.endswith(q)):
            parts = [value[1:]]
            while i < len(lines) and not lines[i].rstrip().endswith(q):
                parts.append(lines[i])
                i += 1
            if i < len(lines):
                parts.append(lines[i].rstrip()[:-1])
                i += 1
            for part in parts:  # each line of a multi-line value is a secret on its own
                if len(part.strip()) >= 8:
                    yield name, part.strip()
            continue
        if q in "\"'" and len(value) > 1:
            value = value[1:-1]
        elif " #" in value:
            value = value.split(" #", 1)[0].strip()
        yield name, value


def known_values(project):
    """{secret value: its name} from the project's .env files and the secret-looking environment."""
    key = (project, os.environ.get("NSIT_NO_ENV", ""))
    if key in _cache:
        return _cache[key]
    found = {}
    for path in _env_files(project):
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                text = f.read()
        except OSError:
            continue
        for name, value in _env_pairs(text):
            secretish = re.fullmatch(SECRET_NAME, name, re.I) is not None or ENV_SECRET.search(name) is not None
            if len(value) >= (4 if secretish else 8) and not NOT_A_VALUE.match(value) and (secretish or not _plain(value)):
                found[value] = name
            m = re.search(r"://[^\s/@:]*:([^\s]+)@[\w.-]+", value)  # the password inside a URL, on its own too
            if m and len(m.group(1)) >= 4:
                found.setdefault(m.group(1), name)
    for name, value in os.environ.items():  # a secret name counts whatever the value looks like
        if name not in ENV_NOT_SECRET and ENV_SECRET.search(name) and len(value) >= 4 and not NOT_A_VALUE.match(value):
            found.setdefault(value, name)
    _cache[key] = found
    return found


def scrub(text, project=None):
    """The text with every secret taken out."""
    if not isinstance(text, str) or not text:
        return text
    for value, name in sorted(known_values(project).items(), key=lambda kv: -len(kv[0])):
        if value in text:
            text = text.replace(value, "[redacted: %s]" % name)
    text = SHAPE.sub("[redacted]", text)
    text = URL_PASSWORD.sub(r"\1[redacted]@", text)
    text = QUERY.sub(r"\1[redacted]", text)
    text = AUTH_HEADER.sub(r"\1[redacted]", text)
    text = BEARER.sub(r"\1[redacted]", text)
    text = CLI.sub(lambda m: (m.group(1) + m.group(2) + "[redacted]" + m.group(2)) if m.group(1) else
                   m.group(3) + "[redacted]", text)
    text = DB_PASS.sub(r"\1[redacted]", text)
    text = QUOTED.sub(lambda m: m.group(0) if NOT_A_VALUE.match(m.group(4)) else
                      "%s%s%s[redacted]%s" % (m.group(1), m.group(2), m.group(3), m.group(3)), text)
    text = ASSIGNED.sub(lambda m: m.group(0) if NOT_A_VALUE.match(m.group(5)) or
                        (not re.search("[:=]", m.group(3)) or m.group(3).strip() == "=" and " " in m.group(3))
                        and _prose_value_ok(m.group(1), m.group(5)) else
                        "%s%s%s%s[redacted]%s" % (m.group(1), m.group(2), m.group(3), m.group(4), m.group(4)), text)
    text = SAID.sub(lambda m: m.group(0) if NOT_A_VALUE.match(m.group(4)) or _prose_value_ok(m.group(1), m.group(4)) else
                    "%s%s%s[redacted]%s" % (m.group(1), m.group(2), m.group(3), m.group(3)), text)
    for said in PROSE:
        text = said(text)
    text = BLOB.sub(lambda m: m.group(0) if _wordmade(m.group(0)) or not re.search("[A-Z]", m.group(0))
                    or not re.search("[a-z]", m.group(0)) else "[redacted]", text)
    text = STRONG.sub(lambda m: "[redacted]" if _alternations(m.group(0)) >= 4 and not _wordmade(m.group(0))
                      else m.group(0), text)
    text = EMAIL.sub("[email]", text)
    text = HOME.sub(lambda m: (m.group(1) or m.group(2) or "") + "~", text)
    return text


DROPPED = "[dropped: looked like a secret]"
TOKEN = re.compile(r"[A-Za-z0-9+/=_.~-]{20,}")


def _entropy(t):
    return -sum(t.count(c) / len(t) * math.log2(t.count(c) / len(t)) for c in set(t))


def _wordlike(t):
    """A path, identifier or hex id: its parts are words, numbers or short."""
    if re.fullmatch(r"[0-9a-f]+|[0-9A-F]+", t):
        return True  # commit ids, digests
    # a filesystem path: machine-made folder names (macOS temp folders, build caches) are lowercase runs
    path = re.match(r"(?:~|\.{1,2})?/", t) is not None
    return all(WORDS.fullmatch(part) or _wordmade(part) or len(part) < 12 or path and re.fullmatch(r"[a-z0-9]+", part)
               for part in re.split(r"[/._~-]+", t) if part)


def looks_secret(text, project=None):
    """Last line of defense, after scrub: would scrub still take something, or is there a long, random-looking
    token that isn't a word, a path or a hex id? Then the text must not be written."""
    if not isinstance(text, str) or not text:
        return False
    if scrub(text, project) != text:
        return True
    for t in TOKEN.findall(text):
        if _wordlike(t):
            continue
        e = _entropy(t)
        if (len(t) >= 20 and e >= 4.0) or (len(t) >= 32 and e >= 3.6):
            return True
    return False


def drop_secrets(obj, project=None):
    """Every string that still looks like a secret becomes DROPPED, in place where it can. Returns it."""
    if isinstance(obj, dict):
        for k in list(obj):
            obj[k] = drop_secrets(obj[k], project)
        return obj
    if isinstance(obj, list):
        obj[:] = [drop_secrets(x, project) for x in obj]
        return obj
    return DROPPED if looks_secret(obj, project) else obj


def safe_lines(text, project=None):
    """The text without the lines that still look like a secret."""
    return "\n".join(l for l in text.split("\n") if not looks_secret(l, project))


def scrub_tree(obj, project=None):
    """Scrub every string in a JSON-like structure, in place where it can. Returns it."""
    if isinstance(obj, dict):
        for k in list(obj):
            obj[k] = scrub_tree(obj[k], project)
        return obj
    if isinstance(obj, list):
        obj[:] = [scrub_tree(x, project) for x in obj]
        return obj
    return scrub(obj, project)
