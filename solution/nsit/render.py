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

from nsit import store

START = "<!-- nsit:start -->"
END = "<!-- nsit:end -->"
OWNED = "<!-- managed by never-say-it-twice: rendered from .claude/nsit/rules.json, edits here are overwritten -->"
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
    """The rule with its provenance inline: why, who, when, session, where, until."""
    return "- %s — why: %s · by: %s · %s · session %s · where: %s · until: %s" % (
        _flat(rule["text"]), _flat(rule["why"]) or "not given", _flat(rule["by"]), rule["date"],
        rule["session"] or "n/a", _flat(where_text(rule)), until_text(rule))


def _slug(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:40] or "rules"


def _write(path, content, changed):
    try:
        with open(path, encoding="utf-8") as f:
            if f.read() == content:
                return
    except FileNotFoundError:
        pass
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)
    changed.append(path)


def _claude_md(project, rules, changed):
    path = os.path.join(project, "CLAUDE.md")
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read()
    except FileNotFoundError:
        text = ""
    before, _, rest = text.partition(START)
    if START in text and END not in rest:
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
    if START in text:
        new = before + block + after
    else:
        new = (text.rstrip("\n") + "\n\n" if text.strip() else "") + block + "\n"
    _write(path, new, changed)


def _rules_dir(project, rules, changed):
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
    for name, content in wanted.items():
        _write(os.path.join(folder, name), content, changed)
    if os.path.isdir(folder):
        for name in sorted(os.listdir(folder)):
            path = os.path.join(folder, name)
            if name.startswith("nsit-") and name.endswith(".md") and name not in wanted:
                with open(path, encoding="utf-8") as f:
                    if OWNED in f.read():
                        os.remove(path)
                        changed.append(path)


def _index(project, data, changed):
    act = store.active(data)
    sections = [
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
    _write(os.path.join(project, ".claude", "nsit", "RULES.md"), "\n".join(out), changed)


def render(project, data):
    """Bring every rendered file in line with the ledger. Returns the paths it changed."""
    changed = []
    act = store.active(data)
    _claude_md(project, [r for r in act if not any(r["where"].values())], changed)
    _rules_dir(project, [r for r in act if r["where"]["paths"]], changed)
    _index(project, data, changed)
    return changed
