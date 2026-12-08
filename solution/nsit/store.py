"""The ledger: every rule the plugin learned, where it came from, where it applies, when it ends.

One JSON file in the project, .claude/nsit/rules.json, is the single source of truth. The
markdown that Claude and people read (CLAUDE.md block, .claude/rules/) is rendered from it
and never parsed back.

A rule:
  id         "r7"
  text       the rule itself, one short imperative line
  why        the reason given, or what went wrong
  by         who said it ("Marina"), else the git user, else "user"
  date       YYYY-MM-DD it was learned
  session    first 8 characters of the Claude Code session id
  source     "said" (a remark) or "failure" (learned from a failed command)
  where      {"paths": [globs], "commands": [regexes]}: both empty means the whole project
  until      {"kind": "never" | "branch-merged" | "tag" | "file-exists" | "file-absent" | "date",
              "value": "...", "text": "branch redesign merged"}
  block      {"paths": [globs], "commands": [regexes]}: what a deny can check; empty = advise only
  level      "advise" | "remind" | "deny"   (the enforcement ladder, see DECISIONS.md)
  violations how many times it was broken
  status     "active" | "ended" | "replaced"
  ended      {"date": ..., "reason": ...} once not active; replaced_by: the newer rule's id
"""
import contextlib
import glob
import json
import os
import re
import time

try:
    import fcntl
except ImportError:  # not on Windows; we don't support it, but don't crash
    fcntl = None

from nsit import fsutil, redact

LEDGER = os.path.join(".claude", "nsit", "rules.json")
LEVELS = ("advise", "remind", "deny")


def ledger_path(project):
    return os.path.join(project, LEDGER)


def today():
    return time.strftime("%Y-%m-%d")


NOTE = ("Machine ledger of never-say-it-twice, not instructions. The readable rules are rendered from it into CLAUDE.md and "
        ".claude/rules/; .claude/nsit/RULES.md says which file holds each one.")


def empty():
    return {"version": 1, "rules": []}


def key(text):
    """What makes two rules the same rule: the words, without case or punctuation."""
    return " ".join(re.findall(r"\w+", (text or "").lower()))


def load(project):
    """The ledger, or an empty one. A ledger that isn't valid JSON is kept aside, not lost."""
    path = ledger_path(project)
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict) and isinstance(data.get("rules"), list):
            good = [r for r in data["rules"] if _wellformed(r)]
            bad = [r for r in data["rules"] if not _wellformed(r)]
            data["rules"] = [_filled(r) for r in good]
            if bad:  # skipped, never a crash; written back as they were (save)
                data["_malformed"] = bad
            return data
    except FileNotFoundError:
        return empty()
    except ValueError:
        pass
    aside = "%s.broken-%d" % (path, int(time.time()))
    with open(path, encoding="utf-8", errors="replace") as f:
        text = f.read()
    os.replace(path, aside)
    data = empty()
    data["recovered"] = {"from": os.path.basename(aside), "date": today(), "floor": _highest_id(project, text)}
    BROKEN.append(os.path.basename(aside))
    save(project, data)  # at once: the next load must still know a bad ledger sits aside
    return data


BROKEN = []  # ledgers this process found unreadable and set aside: main says so once


def recovering(project, data):
    """While a bad ledger sits aside, render nothing over the files it rendered: the person decides. None once
    they deleted it (they start over); else the one line that says so."""
    rec = data.get("recovered")
    if not rec:
        return None
    if not os.path.exists(os.path.join(os.path.dirname(ledger_path(project)), rec.get("from", ""))):
        return None
    return ("nsit: .claude/nsit/rules.json could not be read; it is kept as %s and your rule files are left as "
            "they are (new rules are still kept): fix it, or delete it to start over" % rec["from"])


def _highest_id(project, text):
    """The highest rule id in a bad ledger's text or in what we rendered, so no id is ever used twice."""
    nums = [int(n) for n in re.findall(r'"id"\s*:\s*"r(\d+)"', text)]
    for f in [os.path.join(project, "CLAUDE.md"), os.path.join(os.path.dirname(ledger_path(project)), "RULES.md")] + \
            sorted(glob.glob(os.path.join(project, ".claude", "rules", "nsit-*.md"))):
        try:
            with open(f, encoding="utf-8", errors="replace") as fh:
                nums += [int(n) for n in re.findall(r"\b(?:id: |\| )r(\d+)\b", fh.read())]
        except OSError:
            pass
    return max(nums, default=0)


def _strs(x):
    return isinstance(x, list) and all(isinstance(i, str) for i in x)


def _wellformed(r):
    """Can the hooks read this rule without guessing? Anything else is skipped and kept as it is."""
    if not (isinstance(r, dict) and isinstance(r.get("id"), str) and re.match(r"^r\d+$", r["id"])
            and isinstance(r.get("text"), str) and r["text"].strip() and isinstance(r.get("status"), str)):
        return False
    if r.get("level", "advise") not in LEVELS:
        return False
    for f in ("why", "by", "date", "session", "source"):
        if f in r and not isinstance(r[f], str):
            return False
    for f in ("where", "block"):
        v = r.get(f)
        if v is not None and not (isinstance(v, dict) and all(_strs(v.get(k, [])) for k in ("paths", "commands",
                                                                                             "content", "fields"))):
            return False
    u = r.get("until")
    return u is None or isinstance(u, dict) and all(isinstance(u.get(k, ""), str) for k in ("kind", "value", "text"))


def _filled(r):
    """The fields every reader expects, filled when a hand-made ledger left them out."""
    for f in ("where", "block"):
        r[f] = r.get(f) or {}
        for k in ("paths", "commands"):
            r[f].setdefault(k, [])
    r.setdefault("until", {"kind": "never", "value": "", "text": ""})
    r.setdefault("level", "advise")
    for f in ("why", "by"):
        r.setdefault(f, "")
    return r


def save(project, data):
    """Write the ledger atomically: a reader sees the old file or the new one, never half.
    Every string is scrubbed of secrets first: the net for anything that took another way in."""
    redact.scrub_tree(data, project)
    _defend(data, project)
    path = ledger_path(project)
    folder = os.path.dirname(path)
    os.makedirs(folder, exist_ok=True)
    ignore = os.path.join(folder, ".gitignore")
    if not os.path.exists(ignore):
        with open(ignore, "w", encoding="utf-8") as f:
            f.write(".lock\n*.tmp\n*.broken-*\n")
    bad = data.get("_malformed") or []
    data = dict({"_note": NOTE}, **{k: v for k, v in data.items() if k not in ("_note", "_malformed")})
    data["rules"] = list(data["rules"]) + list(bad)
    fsutil.write_atomic(path, json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def _defend(data, project):
    """Last line of defense before the ledger is written: an entry whose words still look like a secret after
    scrubbing loses that field; a rule whose text does is ended; a pending remark or retired line is dropped."""
    data["pending"] = [p for p in data.get("pending") or [] if not redact.looks_secret(json.dumps(p), project)]
    if not data["pending"]:
        del data["pending"]
    data["retired_lines"] = [x for x in data.get("retired_lines") or []
                             if not redact.looks_secret(json.dumps(x, ensure_ascii=False), project)]
    if not data["retired_lines"]:
        del data["retired_lines"]
    for r in data.get("rules") or []:
        if redact.looks_secret(r.get("text"), project) and r.get("status") == "active":
            r["status"], r["ended"] = "ended", {"date": today(), "reason": "dropped: its text looked like a secret"}
    for k in list(data):
        if k != "rendered":  # hashes and paths of what we wrote
            data[k] = redact.drop_secrets(data[k], project)


@contextlib.contextmanager
def update(project):
    """Load, change, save under an exclusive lock, so two sessions in one project
    don't lose each other's rules. Use: with update(p) as ledger: add(ledger, ...)."""
    folder = os.path.dirname(ledger_path(project))
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, ".lock"), "a") as lock:
        if fcntl:
            fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            data = load(project)
            yield data
            save(project, data)
        finally:
            if fcntl:
                fcntl.flock(lock, fcntl.LOCK_UN)


def active(data):
    return [r for r in data["rules"] if r.get("status") == "active"]


def find(data, rule_id):
    for r in data["rules"]:
        if r.get("id") == rule_id:
            return r
    return None


def _next_id(data):
    ids = [r.get("id") for r in data["rules"] + (data.get("_malformed") or []) if isinstance(r, dict)]
    nums = [int(i[1:]) for i in ids if isinstance(i, str) and re.match(r"^r\d+$", i)]  # never reused
    floor = (data.get("recovered") or {}).get("floor")
    nums += [floor] if isinstance(floor, int) else []
    return "r%d" % (max(nums, default=0) + 1)


def _normalize(rule, date):
    where = rule.get("where") or {}
    block = rule.get("block") or {}
    until = rule.get("until") or {}
    return {
        "id": "",
        "text": (rule.get("text") or "").strip(),
        "why": (rule.get("why") or "").strip(),
        "by": (rule.get("by") or "user").strip(),
        **({"decided_by": rule["decided_by"].strip()} if (rule.get("decided_by") or "").strip() else {}),
        **({"relayed": True} if rule.get("relayed") is True and (rule.get("decided_by") or "").strip() else {}),
        "date": rule.get("date") or date,
        "session": (rule.get("session") or "")[:8],
        "source": rule.get("source") or "said",
        "where": {"paths": list(where.get("paths") or []), "commands": list(where.get("commands") or [])},
        "until": {"kind": until.get("kind") or "never", "value": until.get("value") or "",
                  "text": until.get("text") or ""},
        "block": dict({"paths": list(block.get("paths") or []), "commands": list(block.get("commands") or [])},
                      **({"content": list(block["content"])} if block.get("content") else {}),
                      **({"fields": list(block["fields"])} if block.get("fields") else {})),
        "level": rule.get("level") if rule.get("level") in LEVELS else "advise",
        "violations": 0,
        "status": "active",
        **({"part": True} if rule.get("part") else {}),
        **({"learned": rule["learned"]} if rule.get("learned") else {}),  # what a failure showed: RULES.md only  # forbids part of what block names: never denies
    }


def end(data, rule_id, reason, date=None, status="ended"):
    """Retire a rule. It stays in the ledger as history; it is no longer rendered as active."""
    r = find(data, rule_id)
    if r is None or r.get("status") != "active":
        return None
    r["status"] = status
    r["ended"] = {"date": date or today(), "reason": reason}
    return r


def add(data, rule, date=None, project=None):
    """Add a rule and return it, keeping the ledger free of duplicates and contradictions.

    - rule["replaces"] names an active rule: that one is retired as replaced by this one.
    - an active rule with the same words exists: it is updated in place, not duplicated.
    Secrets are taken out before anything is kept (project: where to find its .env values).
    """
    rule = redact.scrub_tree(json.loads(json.dumps(rule)), project)
    new = _normalize(rule, date or today())
    if not new["text"]:
        raise ValueError("a rule needs text")
    old = find(data, rule.get("replaces") or "")
    same = next((r for r in active(data) if key(r["text"]) == key(new["text"])), None)
    if same is not None and (old is None or old is same):
        # Only what the new remark actually says overwrites; defaults ("user", "never") don't.
        for field in ("why", "by", "decided_by", "date", "session", "where", "until", "block"):
            given = rule.get(field)
            if isinstance(given, dict):
                given = any(given.values())
            if given:
                same[field] = new[field]
        return same
    new["id"] = _next_id(data)
    if old is not None and old.get("status") == "active":
        end(data, old["id"], "replaced by %s" % new["id"], new["date"], status="replaced")
        old["replaced_by"] = new["id"]
        new["replaces"] = old["id"]
    data["rules"].append(new)
    return new
