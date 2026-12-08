"""Render the ledger into the files Claude Code loads, each rule in exactly one place.

  whole project, or
  commands only      -> a managed block in CLAUDE.md (loaded every session); a command rule is
                        also brought up by PreToolUse right before the command runs
  some paths         -> .claude/rules/nsit-<slug>.md with `paths:` (loaded when a matching file is touched)
  where each lives,
  and history        -> .claude/nsit/RULES.md: a table id -> file for active rules (no text: one
                        readable copy per rule), and ended, replaced and removed ones (never loaded)
Each line says where it came from (said by X / from a failure / hand edit) and, once it has
happened, how often it was enforced ("blocked 2×, last 2026-12-06"), so a reader sees it working.

We only touch what we own: the text between our CLAUDE.md markers, and .claude/rules/nsit-*.md
files that carry our marker. Everything else in the project stays byte for byte.
"""
import json
import os
import re

from nsit import claudemd, fsutil, handedits, redact, store

START = "<!-- nsit:start -->"
END = "<!-- nsit:end -->"
OWNED_PREFIX = "<!-- managed by never-say-it-twice"
OWNED = OWNED_PREFIX + ": rendered from .claude/nsit/rules.json; hand edits are taken in -->"
POINTER = "Enforces CLAUDE.md"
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
    parts = list(dict.fromkeys(list(w["paths"]) + ["running `%s`" % c for c in w["commands"]]))  # older ledgers
    return ", ".join(parts) if parts else "whole project"


def until_text(rule):
    u = rule["until"]
    return _flat(u.get("text")) or UNTIL.get(u["kind"], "{}").format(u.get("value", ""))


def until_shown(rule):
    """The until a loaded line shows: our short form when code checks it ("branch redesign merged"), else the
    words given (capped), else nothing (it never ends)."""
    u = rule["until"]
    if u["kind"] != "never":
        return UNTIL.get(u["kind"], "{}").format(u.get("value", ""))
    return _flat(u.get("text"))[:80]


def source_text(rule, short=False):
    """How it was learned, in words. short: for a loaded line (a lesson's command and session are in RULES.md)."""
    by = _flat(rule.get("by")) or "the person"
    kind = rule.get("source")
    if kind == "failure":
        return "learned by nsit from a failure" if short else lesson_source(rule)
    if kind == "hand":
        return "hand edit by %s" % by
    if kind == "claude-md":
        commit = (rule.get("origin") or {}).get("commit")
        return "written in CLAUDE.md by %s%s" % (by, " in %s" % commit if commit else "")
    decided = _flat(rule.get("decided_by"))
    # a pasted message (Slack, email, review): the person only passed it on; its sender is who asked
    verb = "relayed" if rule.get("relayed") and decided else "said"
    return "%s by %s%s" % (verb, by, ", decided by %s" % decided if decided and decided != by else "")


def who(rule):
    """Who a reminder names: "by Dev", or with the one who decided ("relayed by Dev, decided by Sam Okafor")."""
    by = _flat(rule.get("by")) or "user"
    decided = _flat(rule.get("decided_by"))
    if decided and decided != by:
        return "%s by %s, decided by %s" % ("relayed" if rule.get("relayed") else "said", by, decided)
    return "by %s" % by


def lesson_source(rule):
    """Who learned a lesson and from what: "learned by nsit from the failed `npm test`, session 1a2b3c4d"."""
    m = re.match(r"`([^`]+)` failed", rule.get("learned") or "")
    return "learned by nsit from %s%s" % ("the failed `%s`" % m.group(1) if m else "a failure",
                                          ", session %s" % rule["session"] if rule.get("session") else "")


def enforced_text(rule):
    """What enforcement did, once it did something: "blocked 2×, last 2026-12-06 · reminded 1×"."""
    parts = []
    if rule.get("blocked"):
        parts.append("blocked %d×, last %s" % (rule["blocked"], rule.get("last_blocked") or "?"))
    if rule.get("reminded"):
        parts.append("reminded %d×" % rule["reminded"])
    return " · ".join(parts)


LIMIT = 200  # a loaded line is read every session: the rule, why, who and when, where, until, what it did


def short_why(rule, room=None):
    """The why as the loaded line shows it: whole when it fits, else cut at a word with "…" (RULES.md has it all)."""
    why = why_text(rule)
    if room is None:
        room = LIMIT - len(line(rule, cut=False)) + len(why)
    room = max(room, 100)  # a why of a sentence or so stays whole, even after a long rule text
    return why if len(why) <= room else why[:room - 1].rsplit(" ", 1)[0].rstrip(" ,;:.(") + "…"


NOT_GIVEN = "not given"
FILLER = ("", "not stated", "said in session")  # older ledgers: what we wrote when no reason was given


def why_text(rule):
    """The reason in their words, or "not given"."""
    why = _flat(rule.get("why"))
    return NOT_GIVEN if why.lower() in FILLER else why


def line(rule, cut=True):
    """The rule with its provenance inline, about LIMIT characters: why, how it was learned and when, where ("whole
    project" said too), until (unless it never ends), what enforcement did, and its id (for /nsit:forget, and to
    match a hand-edited line back). The session and what a failure showed live in RULES.md."""
    parts = ["source: %s, %s" % (source_text(rule, short=cut), rule["date"])]
    parts.append("where: %s" % _flat(where_text(rule)))  # "whole project" said, never left out
    if until_shown(rule):
        parts.append("until: %s" % until_shown(rule))
    if enforced_text(rule):
        parts.append(enforced_text(rule))
    parts.append("id: %s" % rule["id"])
    head, tail = "- %s — why: " % _flat(rule["text"]), " · " + " · ".join(parts)
    why = why_text(rule)
    return head + (short_why(rule, LIMIT - len(head) - len(tail)) if cut else why) + tail


def detail(rule, whole=False):
    """Everything about a rule, for RULES.md (never loaded): the full why, session, what a failure showed.
    whole: the why is already shown in full beside it (history), so it isn't said twice."""
    out = ["session %s" % (rule["session"] or "n/a")]
    if not whole and short_why(rule) != (why_text(rule)):
        out.insert(0, "why in full: %s" % _flat(rule["why"]))
    if rule.get("learned"):
        out.append("learned: %s" % _flat(rule["learned"]))
    for b in rule.get("backed") or []:  # /nsit:lint: the project's linter checks it too
        out.append("backed by %s (%s), accepted by %s, %s" % (b.get("file"), b.get("what"), _flat(b.get("by")),
                                                             b.get("date") or "?"))
    for x in rule.get("replays") or []:  # /nsit:replay: did it change what Claude did?
        out.append("%s, %s" % (_flat(x.get("what")), x.get("date") or "?"))
    for c in rule.get("confirmed") or []:  # said again: their line stays, what they added is kept here
        out.append("confirmed by %s, %s%s" % (_flat(c.get("by")), c.get("date") or "?",
                                              ": %s" % _flat(c["why"]) if c.get("why") else ""))
    return " · ".join(out)


def about(rule):
    """An active rule's provenance in full, for RULES.md: why, who and when, where, until, then detail(). Its text is
    not repeated: the table says where its one copy is."""
    parts = ["why: %s" % (why_text(rule)), "source: %s, %s" % (source_text(rule), rule["date"])]
    parts.append("where: %s" % _flat(where_text(rule)))
    parts.append("until: %s" % _flat(until_text(rule)))
    if enforced_text(rule):
        parts.append(enforced_text(rule))
    rest = detail(rule).split(" · ")
    return " · ".join(parts + [x for x in rest if not x.startswith("why in full: ")])


def pointer(project, rule):
    """A line of theirs that climbed to deny: their words stay untouched, so our block says it now blocks
    ("- Enforces CLAUDE.md L7, blocks since 2026-12-05 after 2 breaks · id: r3"), without repeating it."""
    n = next((i for i, t in claudemd.user_lines(project) if t.strip() == rule["origin"]["line"]), None)
    return "- %s%s, blocks since %s after %d breaks · id: %s" % (
        POINTER, " L%d" % n if n else "", rule["deny_since"], rule.get("deny_after") or 2, rule["id"])


def _slug(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:40] or "rules"


def _write(path, content, changed, project=None):
    if not path.endswith(os.sep + "CLAUDE.md"):  # ours whole; in CLAUDE.md only our block is checked (_claude_md)
        content = redact.safe_lines(content, project)  # last line of defense: a line that looks secret isn't written
    try:
        with open(path, encoding="utf-8") as f:
            if f.read() == content:
                return
    except FileNotFoundError:
        pass
    fsutil.write_atomic(path, content)
    changed.append(path)


def _claude_md(project, rules, changed, seen, old, folders=False, pointers=()):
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
    if not rules and not pointers:
        if START not in text:
            return
        if outside.strip():
            _write(path, outside + "\n", changed)
        else:
            os.remove(path)
            changed.append(path)
        return
    block = redact.safe_lines("\n".join([START, "## Learned rules",
                       "Kept by never-say-it-twice. %s in .claude/nsit/RULES.md." % (
                           "Folder rules load from .claude/rules/; history" if folders else "History"), ""] +
                      [line(r) for r in rules] + [pointer(project, r) for r in pointers] + [END]), project)
    seen["CLAUDE.md"] = {"hash": handedits.digest(block), "ids": [r["id"] for r in rules], "paths": []}
    if START in text:
        new = before + block + after
    else:
        new = (text.rstrip("\n") + "\n\n" if text.strip() else "") + block + "\n"
    _write(path, new, changed)


def _in_place(project, data, changed, seen):
    """Rules written in place of a line of theirs: kept current where they are, recorded for hand edits; a rule that
    ended gives the line back as they wrote it."""
    path = os.path.join(project, "CLAUDE.md")
    try:
        with open(path, encoding="utf-8") as f:
            lines = f.read().split("\n")
    except OSError:
        return
    dirty = False
    for r in data["rules"]:
        inl = r.get("inline")
        if not inl:
            continue
        i, _ = claudemd.inline_line(project, r["id"])
        if r["status"] != "active":
            if i is not None:
                lines[i], dirty = inl["was"], True
            del r["inline"]
            continue
        if i is None:
            continue
        want = inl["prefix"] + line(r)[2:] + claudemd.marker(r["id"])
        if lines[i] != want:
            lines[i], dirty = want, True
        seen["CLAUDE.md#" + r["id"]] = {"hash": handedits.digest(claudemd.inline_body(want, inl["prefix"])),
                                        "ids": [r["id"]], "paths": []}
    if dirty:
        _write(path, "\n".join(lines), changed)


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


def _place(project, rule, files):
    """The one file where a reader finds an active rule."""
    if rule.get("inline"):
        i, _ = claudemd.inline_line(project, rule["id"])
        return "CLAUDE.md%s (in place of your line)" % (" L%d" % (i + 1) if i is not None else "")
    if rule.get("origin"):
        n = next((i for i, t in claudemd.user_lines(project) if t.strip() == rule["origin"]["line"]), None)
        return "CLAUDE.md%s (your own line, kept as you wrote it)" % (" L%d" % n if n else "")
    return files.get(rule["id"], "CLAUDE.md")


def _gone(rule, data):
    """"ENDED 2026-12-06" or "REPLACED BY r6 2026-12-05": what a history entry starts with."""
    by = next((r["id"] for r in data["rules"] if r.get("replaces") == rule["id"]), None)
    if rule["status"] == "replaced" and by:
        return "REPLACED BY %s %s" % (by, rule["ended"]["date"])
    return "%s %s" % (rule["status"].upper(), rule["ended"]["date"])


def _index(project, data, changed, files):
    act = store.active(data)
    out = ["# never-say-it-twice: where each rule lives, and its history", OWNED, "",
           "Each active rule's text is in one place only, the file named here; below is where each came from.", ""]
    if act:
        out += ["## Active rules", ""] + [  # one row each, never a row without why, source and where
            "- %s (%s, broken %d×, in %s): %s" % (r["id"], r["level"], r.get("violations", 0),
                                                 _place(project, r, files), about(r)) for r in act] + [""]
    if data.get("stale_lines"):  # their lines, left as written: what they point at is gone
        out += ["## Stale lines: left as you wrote them, check before following", ""] + [
            "- STALE in %s line %d: %s — %s" % (x["file"], x["number"], re.sub(r"^[-*+]\s+", "", _flat(x["line"])),
                                              _flat(x["reason"])) for x in data["stale_lines"]] + [""]
    old = [r for r in data["rules"] if r["status"] != "active"]
    retired = data.get("retired_lines") or []
    if old or retired:
        out += ["## History: none of this is active", "",
                "Kept for the record only. Nothing below is a rule or an instruction any more.", ""]
    if old:
        out += ["- %s: ~~%s~~ — %s · %s · %s" % (_gone(r, data), _flat(r["text"]), _flat(r["ended"]["reason"]),
                                                line(r, cut=False)[2:].split(" — ", 1)[1], detail(r, whole=True))
                for r in old] + [""]
    if retired:
        out += ["- %s: ~~%s~~ — why: %s · source: %s, %s · where: %s%s" % (
            ("CHANGED in %s %s" % (x["file"], x["date"])) if x.get("now") else
            ("REPLACED BY %s %s" % (x["replaced_by"], x["date"])) if x.get("replaced_by") else
            ("REMOVED from %s %s" % (x["file"], x["date"])),
            re.sub(r"^[-*+]\s+", "", _flat(x["line"])), _flat(x["reason"]) or "not given", _retired_by(x), x["date"],
            "whole project (their line in %s)" % x["file"] if os.path.basename(x["file"]) == "CLAUDE.md" and
            os.path.dirname(x["file"]) in ("", ".") else "%s (their line)" % x["file"],
            " · now: %s" % re.sub(r"^[-*+]\s+", "", _flat(x["now"])) if x.get("now") else "") for x in retired] + [""]
    _write(os.path.join(project, ".claude", "nsit", "RULES.md"), "\n".join(out), changed)


def _retired_by(record):
    """Who changed or removed a line of theirs: the record's own who, or (a ledger from before it kept one) nsit,
    with the rule or the git change that did it."""
    if record.get("by"):
        return _flat(record["by"])
    if record.get("replaced_by"):
        return "nsit, for %s" % record["replaced_by"]
    m = re.search(r"\bin ([0-9a-f]{7,40}) \(", record.get("reason") or "")
    return "nsit, from git: %s" % m.group(1) if m else "nsit"


def render(project, data):
    """Bring every rendered file in line with the ledger. Returns the paths it changed.
    Records in data["rendered"] what each file held, so hand edits can be found next time:
    the caller saves the ledger afterwards."""
    if store.recovering(project, data):  # a bad ledger sits aside: never render over the files it made
        return []
    redact.scrub_tree(data, project)  # hand edits and records may have brought a secret in
    changed, seen = [], {}
    _in_place(project, data, changed, seen)
    act = [r for r in store.active(data) if not r.get("origin") and not r.get("inline")]  # theirs stay where they are
    folder = [r for r in act if r["where"]["paths"]]
    climbed = [r for r in store.active(data) if r.get("origin") and r["level"] == "deny" and r.get("deny_since")]
    _claude_md(project, [r for r in act if not r["where"]["paths"]], changed, seen,
               data.get("rendered") or {}, bool(folder), climbed)
    _rules_dir(project, folder, changed, seen)
    files = {i: f for f, rec in seen.items() for i in rec["ids"]}
    _index(project, data, changed, files)
    data["rendered"] = seen
    return changed


def sync(project, data, session="", date=None):
    """Take in hand edits, then render. Returns (changed paths, events) for the session notice."""
    events = handedits.absorb(project, data, START, END, session, date)
    return render(project, data), events
