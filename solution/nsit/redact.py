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
import glob
import os
import re

SHAPES = [
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?(?:-----END [A-Z ]*PRIVATE KEY-----|$)",
    r"\bsk-(?:ant-)?[A-Za-z0-9_-]{20,}",
    r"\b(?:ghp|gho|ghs|ghu|ghr)_[A-Za-z0-9]{30,}",
    r"\bgithub_pat_[A-Za-z0-9_]{30,}",
    r"\bnpm_[A-Za-z0-9]{30,}",
    r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b",
    r"\bxox[abprs]-[A-Za-z0-9-]{10,}",
    r"\b[sr]k_(?:live|test)_[A-Za-z0-9]{16,}",
    r"\bAIza[0-9A-Za-z_-]{35}",
    r"\beyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}",
]
SHAPE = re.compile("|".join("(?:%s)" % s for s in SHAPES))
BEARER = re.compile(r"\b([Bb]earer\s+)[A-Za-z0-9._~+/=-]{20,}")
URL_PASSWORD = re.compile(r"\b([a-z][a-z0-9+.-]*://)[^/\s:@]+:[^/\s@]+(@)")
SECRET_NAME = r"[\w.-]*(?:passw(?:or)?d|pwd|secret|token|api[_-]?key|apikey|access[_-]?key|private[_-]?key|credential|authorization)[\w.-]*"
ASSIGNED = re.compile(r"(?i)\b(%s)(\s*[:=]\s*|\s+(?:is|=)\s+)(['\"]?)([^\s'\"`,;]{4,})\3" % SECRET_NAME)
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
HOME = re.compile(r"(^|[\s\"'`(=])(?:/Users/|/home/|/mnt/[a-z]/Users/)[^/\\\s]+|(^|[\s\"'`(=])[A-Za-z]:\\Users\\[^\\\s]+")
NOT_A_VALUE = re.compile(r"^(?:\$.*|<[^>]*>|\[redacted.*|(.)\1*|true|false|null|none)$", re.I)

_cache = {}


def _plain(value):
    """A value that can't be a secret on its own: a word, a number, a path, a plain URL."""
    v = value.lower()
    return (v.isdigit() or v in ("true", "false", "yes", "no") or re.fullmatch(r"[a-z]+", v) is not None
            or re.fullmatch(r"https?://(localhost|127\.0\.0\.1)[\w:/.-]*", v) is not None
            or re.fullmatch(r"[\w.-]*/[\w./-]*", value) is not None and not re.search(r"\d.*[A-Z]|[A-Z].*\d", value))


def known_values(project):
    """{secret value: its name} from the project's .env files and the secret-looking environment."""
    key = (project, os.environ.get("NSIT_NO_ENV", ""))
    if key in _cache:
        return _cache[key]
    found = {}
    for path in sorted(glob.glob(os.path.join(project, ".env*"))) if project else []:
        if re.search(r"\.(example|sample|template|dist)$", path) or not os.path.isfile(path):
            continue
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                lines = f.read().splitlines()
        except OSError:
            continue
        for l in lines:
            m = re.match(r"\s*(?:export\s+)?([A-Za-z_][\w.]*)\s*=\s*(.*)$", l)
            if not m:
                continue
            name, value = m.group(1), m.group(2).strip()
            if value[:1] in "\"'" and value[-1:] == value[:1] and len(value) > 1:
                value = value[1:-1]
            elif " #" in value:
                value = value.split(" #", 1)[0].strip()
            secretish = re.fullmatch(SECRET_NAME, name, re.I) is not None
            if len(value) >= (4 if secretish else 8) and not NOT_A_VALUE.match(value) and (secretish or not _plain(value)):
                found[value] = name
    for name, value in os.environ.items():
        if (re.fullmatch(r"(?i)[\w]*(token|secret|key|passw(?:or)?d|credential)[\w]*", name)
                and len(value) >= 8 and not NOT_A_VALUE.match(value) and not _plain(value)):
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
    text = BEARER.sub(r"\1[redacted]", text)
    text = URL_PASSWORD.sub(r"\1[redacted]\2", text)
    text = ASSIGNED.sub(lambda m: m.group(0) if NOT_A_VALUE.match(m.group(4)) else
                        "%s%s%s[redacted]%s" % (m.group(1), m.group(2), m.group(3), m.group(3)), text)
    text = EMAIL.sub("[email]", text)
    text = HOME.sub(lambda m: (m.group(1) or m.group(2) or "") + "~", text)
    return text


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
