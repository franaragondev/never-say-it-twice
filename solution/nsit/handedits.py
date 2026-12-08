"""Take in hand edits to what we rendered, instead of overwriting them.

Each render records, per file, a hash of what we wrote and which rule ids were in it
(ledger["rendered"]). Before the next render we compare. If a person or Claude changed our
block in CLAUDE.md or one of our .claude/rules files, we read the edit back:

  a line removed              -> its rule ends ("removed by hand from CLAUDE.md")
  text, why or until changed  -> the rule takes the new words
  a new "- " line             -> a new rule, by "hand edit"
  the whole block/file gone   -> every rule that was in it ends

An edited "until" can't be checked by code any more, so it becomes a rule a person ends.
"""
import hashlib
import os
import re

from nsit import store

FIELD = re.compile(r"^(why|by|where|until|id): (.*)$")


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def parse_line(text):
    """Read one rendered rule line back: text plus the fields we know. Tolerant of hand edits."""
    body = text[2:].strip() if text.startswith("- ") else text.strip()
    rule_text, _, rest = body.partition(" — ")
    out = {"text": rule_text.strip()}
    for part in rest.split(" · ") if rest else []:
        m = FIELD.match(part.strip())
        if m:
            out[m.group(1)] = m.group(2).strip()
    return out


def body_of(project, rel, start, end):
    """The part of a rendered file that is ours, or None if it's gone. For CLAUDE.md that is the
    text between our markers; markers broken by hand count as "not readable" (False)."""
    if "#" in rel:  # "CLAUDE.md#r3": a rule written in place of a line of theirs
        from nsit import claudemd
        return claudemd.inline_body(claudemd.inline_line(project, rel.split("#")[1])[1])
    try:
        with open(os.path.join(project, rel), encoding="utf-8", errors="replace") as f:
            text = f.read()
    except FileNotFoundError:
        return None
    if rel != "CLAUDE.md":
        return text
    if start not in text:
        return None
    rest = text.partition(start)[2]
    if end not in rest:
        return False
    return start + rest.partition(end)[0] + end


def absorb(project, data, start, end, session="", date=None):
    """Fold hand edits into the ledger. Returns events: (what, rule, detail) tuples."""
    events = []
    if store.recovering(project, data):  # those files are not this ledger's to read back
        return events
    for rel, rec in sorted((data.get("rendered") or {}).items()):
        body = body_of(project, rel, start, end)
        if body is False or (body is not None and digest(body) == rec.get("hash")):
            continue
        # "- Enforces CLAUDE.md L7, ..." only points at a line of theirs: not a rule to read back
        lines = [parse_line(l) for l in (body or "").splitlines()
                 if l.startswith("- ") and not l.startswith("- Enforces CLAUDE.md")]
        seen = {l.get("id") for l in lines}
        for rid in rec.get("ids", []):
            if rid not in seen:
                r = store.end(data, rid, "removed by hand from %s" % rel.split("#")[0], date)
                if r:
                    events.append(("ended", r, "removed by hand from %s" % rel.split("#")[0]))
        for l in lines:
            r = store.find(data, l.get("id") or "")
            if r is not None and r.get("status") == "active" and r["id"] in rec.get("ids", []):
                if _take_edit(r, l):
                    events.append(("edited", r, rel))
            elif l["text"]:
                new = store.add(data, {
                    "text": l["text"], "why": l.get("why") or "added by hand in %s" % rel,
                    "by": l.get("by") or "hand edit", "session": session, "source": "hand",
                    "where": {"paths": rec.get("paths", [])}}, date, project)
                events.append(("added", new, rel))
    return events


def _take_edit(rule, line):
    changed = False
    if line["text"] and line["text"] != rule["text"]:
        rule["text"], changed = line["text"], True
    from nsit import render  # late import: render imports us
    if line.get("why") and line["why"] not in (rule["why"], "not given", render.short_why(rule)):
        rule["why"], changed = line["why"], True
    until = line.get("until")
    if until and until not in (rule["until"].get("text"), _until_default(rule), render.until_shown(rule)):
        rule["until"] = {"kind": "never", "value": "", "text": until}
        changed = True
    return changed


def _until_default(rule):
    from nsit import render  # late import: render imports us
    return render.until_text(rule)
