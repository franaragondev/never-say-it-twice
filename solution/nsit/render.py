"""Render the ledger into the files Claude Code loads, each rule in exactly one place.

  whole project      -> a managed block in CLAUDE.md (loaded every session)
  some paths         -> .claude/rules/nsit-<slug>.md with `paths:` (loaded when a matching file is touched)
  commands only      -> no loaded file: PreToolUse brings it up at that moment
  every rule, ended
  and replaced too   -> .claude/nsit/RULES.md, the readable index and history (never loaded)

We only touch what we own: the text between our CLAUDE.md markers, and .claude/rules/nsit-*.md
files that carry our marker. Everything else in the project stays byte for byte.
"""
import json
import os
import re

from nsit import fsutil, handedits, redact, store

START = "<!-- nsit:start -->"
END = "<!-- nsit:end -->"
OWNED_PREFIX = "<!-- managed by never-say-it-twice"
OWNED = OWNED_PREFIX + ": rendered from .claude/nsit/rules.json; hand edits are taken in -->"
UNTIL = {
    "never": "replaced or removed",
    "branch-merged": "branch {} merged",
    "tag": "tag {} exists",
    "file-exists": "{} exists",
    "file-absent": "{} is gone",
    "date": "{}",
}


def _flat(text):
    """One line, no markdown-breaking newlines, whatever the extractor returned."""
    return " ".join(str(text or "").split())


def where_text(rule):
    w = rule["where"]
    parts = list(w["paths"]) + ["running `%s`" % c for c in w["commands"]]
    return ", ".join(parts) if parts else "whole project"


def until_text(rule):
    u = rule["until"]
    return _flat(u.get("text")) or UNTIL.get(u["kind"], "{}").format(u.get("value", ""))


def line(rule):
    """The rule with its provenance inline: why, who, when, session, where, until, and its id
    (for /nsit:forget, and to match a hand-edited line back to its rule)."""
    return "- %s — why: %s · by: %s · %s · session %s · where: %s · until: %s · id: %s" % (
        _flat(rule["text"]), _flat(rule["why"]) or "not given", _flat(rule["by"]), rule["date"],
        rule["session"] or "n/a", _flat(where_text(rule)), until_text(rule), rule["id"])


def _slug(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:40] or "rules"


def _write(path, content, changed):
    try:
        with open(path, encoding="utf-8") as f:
            if f.read() == content:
                return
    except FileNotFoundError:
        pass
    fsutil.write_atomic(path, content)
    changed.append(path)


def _claude_md(project, rules, changed, seen, old):
    path = os.path.join(project, "CLAUDE.md")
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read()
    except FileNotFoundError:
        text = ""
    before, _, rest = text.partition(START)
    if START in text and END not in rest:
        if "CLAUDE.md" in old:
            seen["CLAUDE.md"] = old["CLAUDE.md"]
        return  # someone broke our markers by hand: never guess where their text starts
    after = rest.partition(END)[2] if rest else ""
    outside = (before.rstrip("\n") + "\n" + after.lstrip("\n")).strip("\n")
    if not rules:
        if START not in text:
            return
        if outside.strip():
            _write(path, outside + "\n", changed)
        else:
            os.remove(path)
            changed.append(path)
        return
    block = "\n".join([START, "## Learned rules",
                       "Kept by never-say-it-twice. Folder rules load from .claude/rules/; "
                       "history in .claude/nsit/RULES.md.", ""] + [line(r) for r in rules] + [END])
    seen["CLAUDE.md"] = {"hash": handedits.digest(block), "ids": [r["id"] for r in rules], "paths": []}
    if START in text:
        new = before + block + after
    else:
        new = (text.rstrip("\n") + "\n\n" if text.strip() else "") + block + "\n"
    _write(path, new, changed)


def _rules_dir(project, rules, changed, seen):
    folder = os.path.join(project, ".claude", "rules")
    groups = {}
    for r in rules:
        groups.setdefault(tuple(sorted(r["where"]["paths"])), []).append(r)
    wanted = {}
    for paths, group in sorted(groups.items()):
        name = "nsit-%s.md" % _slug(paths[0])
        n = 2
        while name in wanted:
            name = "nsit-%s-%d.md" % (_slug(paths[0]), n)
            n += 1
        head = ["---", "paths:"] + ["  - %s" % json.dumps(p) for p in paths] + ["---", OWNED,
                "# Rules for %s" % ", ".join(paths), ""]
        wanted[name] = "\n".join(head + [line(r) for r in group]) + "\n"
        seen[".claude/rules/" + name] = {"hash": handedits.digest(wanted[name]),
                                         "ids": [r["id"] for r in group], "paths": list(paths)}
    for name, content in wanted.items():
        _write(os.path.join(folder, name), content, changed)
    if os.path.isdir(folder):
        for name in sorted(os.listdir(folder)):
            path = os.path.join(folder, name)
            if name.startswith("nsit-") and name.endswith(".md") and name not in wanted:
                with open(path, encoding="utf-8") as f:
                    if OWNED_PREFIX in f.read():
                        os.remove(path)
                        changed.append(path)


def _index(project, data, changed):
    act = [r for r in store.active(data) if not r.get("origin")]
    sections = [
        ("Your CLAUDE.md lines we watch (they stay where you wrote them)",
         [r for r in store.active(data) if r.get("origin")]),
        ("Whole project (CLAUDE.md)", [r for r in act if not any(r["where"].values())]),
        ("Some paths (.claude/rules/)", [r for r in act if r["where"]["paths"]]),
        ("At a moment (brought up before the command runs)",
         [r for r in act if r["where"]["commands"] and not r["where"]["paths"]]),
    ]
    out = ["# Rules learned by never-say-it-twice", OWNED, ""]
    for title, rules in sections:
        if rules:
            out += ["## " + title, ""] + ["%s · level: %s, broken %d×" % (line(r), r["level"], r["violations"])
                                          for r in rules] + [""]
    old = [r for r in data["rules"] if r["status"] != "active"]
    if old:
        out += ["## History", ""] + ["- ~~%s~~ — %s %s: %s · %s" % (
            _flat(r["text"]), r["status"], r["ended"]["date"], _flat(r["ended"]["reason"]),
            line(r)[2:].split(" — ", 1)[1]) for r in old] + [""]
    retired = data.get("retired_lines") or []
    if retired:
        out += ["## Lines removed from your files", ""] + ["- ~~%s~~ — %s %s %s: %s%s" % (
            re.sub(r"^[-*+]\s+", "", _flat(x["line"])), "changed in" if x.get("now") else "removed from",
            x["file"], x["date"], _flat(x["reason"]),
            " · now: %s" % re.sub(r"^[-*+]\s+", "", _flat(x["now"])) if x.get("now")
            else " · replaced by %s" % x["replaced_by"] if x.get("replaced_by") else "") for x in retired] + [""]
    _write(os.path.join(project, ".claude", "nsit", "RULES.md"), "\n".join(out), changed)


def render(project, data):
    """Bring every rendered file in line with the ledger. Returns the paths it changed.
    Records in data["rendered"] what each file held, so hand edits can be found next time:
    the caller saves the ledger afterwards."""
    redact.scrub_tree(data, project)  # hand edits and records may have brought a secret in
    changed, seen = [], {}
    act = [r for r in store.active(data) if not r.get("origin")]  # their own lines stay where they wrote them
    _claude_md(project, [r for r in act if not any(r["where"].values())], changed, seen,
               data.get("rendered") or {})
    _rules_dir(project, [r for r in act if r["where"]["paths"]], changed, seen)
    _index(project, data, changed)
    data["rendered"] = seen
    return changed


def sync(project, data, session="", date=None):
    """Take in hand edits, then render. Returns (changed paths, events) for the session notice."""
    events = handedits.absorb(project, data, START, END, session, date)
    return render(project, data), events
