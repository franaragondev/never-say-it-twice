"""Rules the person wrote themselves: their own CLAUDE.md lines that the agent keeps breaking.

A line like "- Never edit files in generated/" is only advice: nothing stops the agent. At
SessionStart, when CLAUDE.md changed since we last looked (by hash), its lines go through the
extractor once. The ones that forbid something code can check (a path, a command) are tracked
as rules with that pattern:
  - the line stays where the person wrote it; we never render it again;
  - who, when and the commit come from git blame (else the git user and today); why: only the
    reason their line or its section states, else none ("why: not given");
  - an explicit prohibition ("never edit data/reference/") denies from the first try, like a remark
    that forbids something; anything softer starts at advise and climbs the ladder, broken by the
    agent (PreToolUse) or named in a correction from the person (capture);
  - a deny quotes their line and says where it lives;
  - when the line is changed or removed, the tracked rule follows or ends.
If the model can't be reached, nothing is saved and the next session tries again.
"""
import hashlib
import os
import re
import subprocess
import tempfile
import time

from nsit import capture, claudemd, redact, store, untrusted

SYSTEM = untrusted.NOTE + """You read the person's CLAUDE.md lines (numbered L1, L2, ...) and pick the ones that forbid something
code can check: editing certain files or folders, or running certain commands. For each, return its L number,
block_paths (project globs, like "generated/**" or "pages/pricing.html") and block_commands (regexes, like
"^npm publish"), and when it ends (until_kind: never, branch-merged, tag, file-exists, file-absent, date; until_value;
until_text: their words for the end, at most 10, no comment of yours; "" if never), and why: the reason the line or
its section states, in their words, or "" when none is stated (never make one up), and prohibits: true when the line plainly forbids it ("never", "don't", "do not",
"no"), false for a preference ("prefer", "use X"), and covers_all: true only when block_paths/block_commands are
exactly what it forbids ("never edit X by hand" is all of X: every edit you make is by hand), false when it forbids
only part of a file (a section, a function, some lines). Skip advice, style and anything a path or a command can't check.
Return {"lines": []} when there are none."""
SCHEMA = {
    "type": "object",
    "properties": {"lines": {"type": "array", "items": {
        "type": "object",
        "properties": {"line": {"type": "integer"},
                       "block_paths": {"type": "array", "items": {"type": "string"}},
                       "block_commands": {"type": "array", "items": {"type": "string"}},
                       "until_kind": {"enum": list(capture.UNTIL)},
                       "until_value": {"type": "string"}, "until_text": {"type": "string"},
                       "why": {"type": "string"}, "prohibits": {"type": "boolean"},
                       "covers_all": {"type": "boolean"}},
        "required": ["line", "block_paths", "block_commands", "until_kind", "until_value", "until_text", "why",
                     "prohibits", "covers_all"]}}},
    "required": ["lines"],
}


# The line itself must say no: haiku's "prohibits" alone never turns a preference into a block.
EDIT = re.compile(r"(?i)\b(edit|touch|chang|modif|writ|delet|renam|mov)\w*")
NEGATION = re.compile(r"(?i)\b(never|don'?t|do not|must not|no|not|nunca|jamás|prohibido)\b")


# Code's own read of a line the model skipped: an edit verb right before a path that exists. After "over", "instead
# of", "rather than" or "avoid" it is a preference ("prefer the build over editing generated/"); after a no, a
# prohibition ("never edit data/vat.txt"). "Edit generated/ only through the build" is neither: left to the model.
PLAIN = re.compile(r"(?i)\b(?P<how>over|instead of|rather than|avoid|never|don'?t|do not|must not|no)\s+"
                   r"(?:edit|touch|chang|modif|writ|delet)\w*\s+(?:any\s+|the\s+|files?\s+in\s+)*`?(?P<path>[\w./-]+)")


def plain(project, n, full):
    """The answer code gives for line n when the model gave none, or None."""
    m = PLAIN.search(full)
    paths = capture.named_paths(project, m.group("path"))[:1] if m else []
    if not paths:
        return None
    no = m.group("how").casefold() not in ("over", "instead of", "rather than", "avoid")
    return {"line": n, "block_paths": paths, "block_commands": [], "until_kind": "never", "until_value": "",
            "until_text": "", "why": "", "prohibits": no, "covers_all": no}


def filled(project, answer, seen):
    """The model's answer, plus code's own for a line it skipped (haiku, 1 run in 6) that plainly names what not to
    edit."""
    answer, whole = list(answer or []), claudemd.bullets(project)
    answered = {item.get("line") for item in answer if isinstance(item, dict)}
    for n in sorted(seen):
        if n not in answered and not seen[n].lstrip().startswith("#"):
            item = plain(project, n, (whole.get(n) or (seen[n],))[0])
            answer += [item] if item else []
    return answer


def digest(project):
    """A hash of the person's lines (outside our block): what decides whether to look again."""
    text = "\n".join(t.strip() for _, t in claudemd.user_lines(project))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def tracked(data):
    return [r for r in store.active(data) if r.get("origin")]


def _marks(project):
    """The per-user temp folder path for this project's "a look is running" marker. Only that marker: nothing
    there may outlive the look (a wiped and re-cloned project at the same path must start from nothing)."""
    folder = os.path.join(tempfile.gettempdir(), "nsit-%d" % os.getuid())
    os.makedirs(folder, mode=0o700, exist_ok=True)
    if os.stat(folder).st_uid != os.getuid():
        return None
    key = hashlib.sha256(os.path.realpath(project).encode("utf-8")).hexdigest()[:24]
    return os.path.join(folder, "claude-md-" + key)


def nothing_to_watch(project):
    """These lines hold nothing checkable: noted in the ledger, so we don't ask again, but only in a project we
    already keep something in, or whose lines state values we keep an eye on (facts.py). Elsewhere nothing is noted,
    and the next session asks again in the background."""
    from nsit import facts
    if not os.path.isdir(os.path.dirname(store.ledger_path(project))) and not facts.record(project, store.empty()):
        return  # nothing kept here, and no values of theirs to keep an eye on
    with store.update(project) as data:
        data["claude_md"] = {"hash": digest(project)}
        facts.record(project, data)


def due(project, data):
    """Should SessionStart look at the lines? Only when they changed, and there is something to look at."""
    h = digest(project)
    if h == (data.get("claude_md") or {}).get("hash"):
        return False
    return bool(claudemd.user_lines(project)) or bool(tracked(data))


def _blame(project, number):
    """(author, YYYY-MM-DD, short commit) of a CLAUDE.md line from git blame, or ("", "", ""). A CLAUDE.md that
    is a symlink (to AGENTS.md, say) is blamed in the file it points to: the symlink itself has one line."""
    name = os.path.relpath(os.path.realpath(os.path.join(project, "CLAUDE.md")), os.path.realpath(project))
    if name.startswith(".."):
        return "", "", ""  # a symlink out of the project: not its history
    try:
        out = subprocess.run(["git", "-C", project, "blame", "-L", "%d,%d" % (number, number), "--porcelain",
                              "--", name], capture_output=True, text=True, encoding="utf-8", errors="replace",
                             timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return "", "", ""
    author = re.search(r"^author (.+)$", out, re.M)
    when = re.search(r"^author-time (\d+)$", out, re.M)
    if not author or author.group(1) == "Not Committed Yet":
        return "", "", ""
    return (author.group(1), time.strftime("%Y-%m-%d", time.gmtime(int(when.group(1)))) if when else "",
            out.split(" ", 1)[0][:7])


def section(project, number):
    """The line's section: its heading and the lines under it, where a reason may be stated."""
    lines = claudemd.user_lines(project)
    i = next((k for k, (n, _) in enumerate(lines) if n == number), None)
    if i is None:
        return ""
    start = max([k for k in range(i + 1) if lines[k][1].lstrip().startswith("#")] or [0])
    end = next((k for k in range(i + 1, len(lines)) if lines[k][1].lstrip().startswith("#")), len(lines))
    return "\n".join(t for _, t in lines[start:end])


def stated_why(project, number, answer):
    """The model's reason for a line only if it is in the line's own section; else "" (rendered "not given")."""
    why = " ".join(str(answer or "").split())
    if not why or untrusted.foreign(why, section(project, number)) > 1:  # their words, at most one changed
        return ""
    return why


def numbered(project):
    """What the model is shown: each bullet whole, on the number of its first line (a bullet that wraps over several
    lines is one rule, not fragments), and the snapshot of those first lines."""
    whole = claudemd.bullets(project)
    skip = {n + k + 1 for n, (_, more) in whole.items() for k in range(len(more))}
    lines = [(n, whole[n][0] if n in whole else t) for n, t in claudemd.user_lines(project) if n not in skip]
    seen = {n: t for n, t in claudemd.user_lines(project) if n not in skip}
    return "\n".join("L%d: %s" % (n, t) for n, t in lines), seen


def number_of(project, rule):
    """Where the rule's line is now in CLAUDE.md, or None."""
    for n, text in claudemd.user_lines(project):
        if text.strip() == rule["origin"]["line"]:
            return n
    return None


def _names(item, line):
    """Does the line itself name one of the patterns the model gave for it (a path's or a command's words)?"""
    words = re.findall(r"[a-z0-9]{3,}", line.lower())
    pats = list(item.get("block_paths") or []) + list(item.get("block_commands") or [])
    return any(all(w in words for w in re.findall(r"[a-z0-9]{3,}", p.lower())) for p in pats if
               re.findall(r"[a-z0-9]{3,}", p.lower()))


def reconcile(project, data, answer, seen, session="", date=None):
    """Bring tracked rules in line with the model's answer about the current lines. Returns events."""
    want, whole = {}, claudemd.bullets(project)
    for item in filled(project, answer, seen):
        n = item.get("line") if isinstance(item, dict) else None
        if n not in seen:
            continue
        if seen[n].lstrip().startswith("#"):  # a heading forbids nothing: the model meant the line under it, if any
            n = min((k for k in seen if k > n), default=None)
            if n is None or seen[n].lstrip().startswith("#") or not _names(item, (whole.get(n) or (seen[n],))[0]):
                continue
        full, more = whole[n] if n in whole and whole[n][0].startswith(seen[n].strip()) else (seen[n].strip(), [])
        verb = EDIT.search(full)
        if verb and item.get("prohibits") is True and NEGATION.search(full) and not item.get("block_paths") and \
                not item.get("block_commands"):  # "never edit generated/": the folder it names, if it exists
            item = dict(item, block_paths=capture.named_paths(project, full[verb.end():])[:1])
        spec = capture.checked(dict(item, text=re.sub(r"^(?:[-*+]|\d+[.)])\s+", "", full).strip(), why="", by="",
                                    paths=item.get("block_paths"), commands=[], prohibits=True,
                                    replaces_rule="", replaces_line=0), data)
        if spec and spec["block"] and untrusted.ungrounded(" ".join(spec["block"]["paths"] + spec["block"]["commands"]),
                                                            full):
            continue  # a pattern the line itself doesn't name
        if spec and any(spec["block"].values()) and seen[n].strip() not in (data.get("ignored_lines") or []):
            forbids = item.get("prohibits") is True and bool(NEGATION.search(full))
            # a prohibition of part of a file: remind when it's edited, never deny (preferences climb as before)
            named = bool(capture.PART.search(full))  # a field, a section, what it holds: part, whatever else it says
            part = not spec["block"]["commands"] and (named or forbids and item.get("covers_all") is not True and
                                                      not capture.BY_HAND.search(full))  # a command, or "by hand": whole
            field = capture.field_named(full) if part and forbids and spec["block"]["paths"] else ""
            if field:  # one named field: blocked where an edit changes it, nowhere else
                spec, part = dict(spec, block=dict(spec["block"], fields=[field])), False
            want[seen[n].strip()] = (n, dict(spec, stated=item.get("why"), part=part, more=more,
                                             level="remind" if part and forbids else "deny" if forbids else "advise"))
    events = []
    here = {line.strip() for line in seen.values()}
    for r in tracked(data):
        # A line of theirs ends only when it is gone from the file (or the person stopped it with /nsit:forget).
        # The model not returning it on a re-read ends nothing: the rule keeps what it had.
        if r["origin"]["line"] not in want and r["origin"]["line"] in here:
            continue
        if r["origin"]["line"] not in want:
            why = "your CLAUDE.md line changed or was removed"
            if store.end(data, r["id"], why, date):
                events.append(("ended", r, why))
    have = {r["origin"]["line"]: r for r in tracked(data)}
    user = capture._run(["git", "config", "user.name"], project).strip()
    for line, (n, spec) in want.items():
        r = have.get(line)
        why = stated_why(project, n, spec.get("stated"))
        if r is not None:
            r["block"], r["until"], r["where"]["paths"] = spec["block"], spec["until"], spec["block"]["paths"]
            r["why"], r["text"] = why, spec["text"]
            r["origin"]["more"] = spec["more"]
            continue
        by, when, commit = _blame(project, n)
        r = store.add(data, dict(spec, why=why, by=by or user or "user", date=when or date,
                                 source="claude-md", session=session,
                                 where={"paths": spec["block"]["paths"]}), date, project)
        r["origin"] = dict({"file": "CLAUDE.md", "line": line, "more": spec["more"]},  # more: its continuation lines
                           **({"commit": commit} if commit else {}))
        events.append(("tracked", r))
    data["claude_md"] = {"hash": digest(project)}
    from nsit import facts
    facts.record(project, data)  # the values their lines state, and where the project says them
    return events


LOOK_TIMEOUT = int(os.environ.get("NSIT_LOOK_TIMEOUT") or 90)  # in the background: a big file may take a while


def look_answer(project, shown, seen, timeout=None):
    """The model's answer about the numbered lines ([] when there are none), or None when it can't be reached.
    Its failures are not capture's: they never say capture is off (the look just runs again next session)."""
    if not seen:
        return []
    return capture.ask_model(redact.scrub("The person's CLAUDE.md lines:\n" + untrusted.fence("claudemd", shown), project),
                             project, SYSTEM, SCHEMA, "lines", timeout=timeout, status=False)


def looking_file(project):
    """Marks a background look in progress, so two sessions starting together don't both ask."""
    mark = _marks(project)
    return mark + ".looking" if mark else None
