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
QUIET = 10  # sessions without coming up before /nsit:review asks whether it is still needed
NEW = ("startup", "clear", None)  # a resume or a compaction is the same session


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
    _save(project, seen)


def quiet(project, data):
    """[(rule, sessions since it last came up)] for our own rules quiet for QUIET sessions or more, quietest first."""
    seen = _load(project)
    n = seen["sessions"]
    out = [(r, n - seen["last"].get(r["id"], n)) for r in store.active(data)
           if not r.get("origin") and (r.get("until") or {}).get("kind", "never") == "never"]
    return sorted([(r, k) for r, k in out if k >= QUIET], key=lambda x: -x[1])
