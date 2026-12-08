"""quiet.py: rules that haven't come up in a while, proposed for retiring in /nsit:review. Never ended by us.

Counted on this machine, in .claude/nsit/seen.json (git-ignored: a count bumped every session would be noise in
the team's diffs): how many sessions started here, and for each rule the session it last came up in. A rule comes
up when it blocks, reminds or is broken, when the prompt brings it up, when its command runs or a file in its
paths is changed, and when the person says it again. A rule that ends by itself (an until code checks) is left to that.
"""
import json
import os

from nsit import fsutil, store

NAME = "seen.json"
QUIET = 10  # sessions without coming up before we ask whether it is still needed (NSIT_QUIET_SESSIONS lowers it)
NEW = ("startup", "clear", None)  # a resume or a compaction is the same session


def sessions(n):
    """"1 session", "3 sessions"."""
    return "%d session%s" % (n, "" if n == 1 else "s")


def limit():
    try:
        return max(1, int(os.environ.get("NSIT_QUIET_SESSIONS") or QUIET))
    except ValueError:
        return QUIET


def _path(project):
    return os.path.join(os.path.dirname(store.ledger_path(project)), NAME)


def _load(project):
    try:
        with open(_path(project), encoding="utf-8") as f:
            seen = json.load(f)
        if isinstance(seen.get("sessions"), int) and isinstance(seen.get("last"), dict):
            return seen
    except (OSError, ValueError, AttributeError):
        pass
    return {"sessions": 0, "last": {}}


def _save(project, seen):
    folder = os.path.dirname(_path(project))
    ignore = os.path.join(folder, ".gitignore")
    try:
        with open(ignore, encoding="utf-8") as f:
            have = f.read().split()
    except OSError:
        have = []
    if NAME not in have:
        with open(ignore, "a", encoding="utf-8") as f:
            f.write(NAME + "\n")
    fsutil.write_atomic(_path(project), json.dumps(seen) + "\n")


def session(project, data, source=None):
    """A session started: count it, and start the clock for rules seen for the first time."""
    if not os.path.isdir(os.path.dirname(_path(project))):
        return  # nothing kept here: write nothing
    seen = _load(project)
    if source in NEW:
        seen["sessions"] += 1
    active = {r["id"] for r in store.active(data)}
    seen["last"] = {k: v for k, v in seen["last"].items() if k in active}
    for rid in sorted(active):  # this session is the first it could have come up in
        seen["last"].setdefault(rid, max(seen["sessions"] - 1, 0))
    _save(project, seen)


def came_up(project, ids):
    ids = [i for i in dict.fromkeys(ids) if i]
    if not ids or not os.path.isdir(os.path.dirname(_path(project))):
        return
    seen = _load(project)
    for rid in ids:
        seen["last"][rid] = seen["sessions"]
        if rid in seen.get("told", []):  # it matters again: should it go quiet later, it is said again
            seen["told"].remove(rid)
    _save(project, seen)


def quiet(project, data):
    """[(rule, sessions since it last came up)] for rules quiet for limit() sessions or more, quietest first: ours and
    the CLAUDE.md lines we watch (those are only proposed: their line is theirs to change)."""
    seen = _load(project)
    n = seen["sessions"]
    out = [(r, n - seen["last"].get(r["id"], n)) for r in store.active(data)
           if (r.get("until") or {}).get("kind", "never") == "never"]
    return sorted([(r, k) for r, k in out if k >= limit()], key=lambda x: -x[1])


def since(project, rid):
    """Sessions since rid last came up, on this machine."""
    seen = _load(project)
    return seen["sessions"] - seen["last"].get(rid, seen["sessions"])


def tell(project, data):
    """The rules that just went quiet, each said once: a rule that works by being read looks quiet too, so the person
    decides. Nothing is ended here."""
    if not os.path.isdir(os.path.dirname(_path(project))):
        return ""
    seen = _load(project)
    told = seen.setdefault("told", [])
    new = [(r, n) for r, n in quiet(project, data) if r["id"] not in told]
    if not new:
        return ""
    told += [r["id"] for r, _ in new]
    _save(project, seen)
    out = []
    for r, n in new:
        what = "your CLAUDE.md line" if r.get("origin") else "rule"
        out.append('nsit: %s %s "%s" hasn\'t come up in %s. If it no longer matters, /nsit:retire %s%s. '
                   "To keep it, do nothing: nsit never retires a rule by itself."
                   % (what, r["id"], r["text"], sessions(n), r["id"],
                      " (we stop watching it; the line stays for you to delete)" if r.get("origin") else ""))
    return "\n".join(out)


def broke(project, ids):
    """A rule was broken in this session: a correction from the person may count it until the next session is over."""
    ids = [i for i in dict.fromkeys(ids) if i]
    if not ids or not os.path.isdir(os.path.dirname(_path(project))):
        return
    seen = _load(project)
    for rid in ids:
        seen.setdefault("broke", {})[rid] = seen["sessions"]
    _save(project, seen)


def fresh_break(project, rid, take=False):
    """Was rid broken in this session or the one before, and not corrected yet? take: it is corrected now."""
    seen = _load(project)
    when = seen.get("broke", {}).get(rid) if isinstance(seen.get("broke"), dict) else None
    fresh = isinstance(when, int) and when >= seen["sessions"] - 1
    if take and when is not None and os.path.isdir(os.path.dirname(_path(project))):
        del seen["broke"][rid]
        _save(project, seen)
    return fresh
