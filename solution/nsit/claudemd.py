"""The person's own lines in CLAUDE.md: the only edits we make outside our block.

Everything outside our markers belongs to the person and stays byte for byte, with one
exception, which is the "keep the instructions clean" job: a single line may be dropped when
a new rule contradicts or duplicates it, or when it points at something that no longer exists.
If CLAUDE.md says `npm test` and we learn it's `pnpm test`, adding our line and leaving theirs
is exactly the contradiction we must not create.

The model never quotes the line back to us (one comma off and nothing would match). It gets
the lines numbered, from numbered(), and answers with a number. Code then checks, before
touching the file:
  - that line is still there, outside our block, with the text we showed (if lines moved,
    the one line with that exact text is used; if there's none or more than one, nothing happens);
  - the new rule really covers it: they talk about the same thing (covers()).
A rule that replaces a line is written in its place (replace_line), with our marker at the end:
the section still says how. The old line is kept in ledger["retired_lines"]; RULES.md shows it
with why it went and which rule replaced it, and it comes back if that rule ends.
"""
import os
import re

from nsit import fsutil, redact, store

START = "<!-- nsit:start -->"
END = "<!-- nsit:end -->"
OURS = re.compile(r" <!-- nsit:(r\d+) -->\s*$")  # a rule of ours written in place of a line of theirs


def marker(rid):
    return " <!-- nsit:%s -->" % rid


def inline_line(project, rid, rel="CLAUDE.md"):
    """(index, line) of rule rid written in place of one of their lines, outside our block, or (None, None)."""
    _, text = _read(project, rel)
    lines = (text or "").split("\n")
    return next(((i, lines[i]) for i in _outside(lines) if lines[i].rstrip().endswith(marker(rid).strip())),
                (None, None))


def inline_body(line, prefix=""):
    """That line as a rendered rule line ("- text — why: … · id: r3"), for hand edits; None when it's gone."""
    if line is None:
        return None
    body = OURS.sub("", line)
    return "- " + (body[len(prefix):] if prefix and body.startswith(prefix) else body.lstrip(" -*+")).strip()

# Words that say nothing about what a line is about.
_FILLER = set("""a an the and or but if then so to of in on at by for from with without into as is are be
was were been being it its this that these those there here we our us you your they their i me my
do does did dont don't doesnt not no never always only just also all any each every some more most
must should shall can could may might will would use uses using used run runs running make makes
when before after while until please keep don t s new old one way""".split())


FENCED = ("work-log",)  # a block a kit or tool owns ("<!-- DO NOT EDIT -->"): its lines are nobody's rules
TAG = re.compile(r"^\s*</?[A-Za-z][\w-]*\s*/?>\s*$")


def _outside(lines):
    """Indexes of the lines that are the person's text: outside our managed block, outside HTML comments (one line or
    several) and a kit's <work-log> block, and not a bare tag line."""
    inside, comment, fenced = False, False, None
    for i, l in enumerate(lines):
        t = l.strip()
        if t == START:
            inside = True
        elif t == END and inside:
            inside = False
        elif inside:
            continue
        elif fenced:
            if re.match(r"^</%s>$" % re.escape(fenced), t):
                fenced = None
        elif comment:
            comment = "-->" not in t
        elif re.match(r"^<(%s)>" % "|".join(FENCED), t):
            fenced = re.match(r"^<([\w-]+)>", t).group(1)
        elif t.startswith("<!--"):
            comment = "-->" not in t[4:]
        elif not TAG.match(t):
            yield i


def _read(project, rel):
    path = os.path.join(project, rel)
    if os.path.isabs(rel) or ".." in rel.replace("\\", "/").split("/"):
        raise ValueError("not a project file: %s" % rel)
    try:
        with open(path, encoding="utf-8") as f:
            return path, f.read()
    except FileNotFoundError:
        return path, None


def user_lines(project, rel="CLAUDE.md"):
    """The person's non-empty lines, as (line number, text)."""
    _, text = _read(project, rel)
    if text is None:
        return []
    lines = text.split("\n")
    return [(i + 1, lines[i]) for i in _outside(lines) if lines[i].strip() and not OURS.search(lines[i])]


BULLET = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s")
BREAK = re.compile(r"^\s*(?:[-*+]\s|\d+[.)]\s|#|```|~~~|\||>|<!--)")


def bullets(project, rel="CLAUDE.md"):
    """{line number of a bullet or paragraph that wraps: (it whole, as one line, [its continuation lines, stripped])}.
    A continuation is a non-empty line right after it that starts no new bullet, heading, fence, table or quote.
    Lines inside a code fence are never joined."""
    lines = user_lines(project, rel)
    out, i, fenced = {}, 0, False
    while i < len(lines):
        n, text = lines[i]
        if re.match(r"^\s*(```|~~~)", text):
            fenced = not fenced
        more, j = [], i + 1
        while not fenced and (BULLET.match(text) or not BREAK.match(text)) and j < len(lines) and \
                lines[j][0] == lines[j - 1][0] + 1 and not BREAK.match(lines[j][1]):
            more.append(lines[j][1].strip())
            j += 1
        if more:
            out[n] = (" ".join([text.strip()] + more), more)
        i = j
    return out


IMPORT = re.compile(r"(?:^|(?<=\s))@((?:\.{1,2}/)?[\w.-][\w./-]*)")  # Claude Code's `@path`, relative to its file
HOPS = 5  # how deep Claude Code follows @imports


def instruction_files(project, rel="CLAUDE.md"):
    """The project files behind CLAUDE.md, as project-relative paths: the file a symlink points at (CLAUDE.md ->
    AGENTS.md is common) and the files it pulls in with @path, as deep as Claude Code follows them. These only say
    names and values: never where one lives. CLAUDE.md itself is left out (callers exclude it by name)."""
    root = os.path.realpath(project)
    out, seen, todo = [], set(), [(rel, 0)]
    while todo:
        name, depth = todo.pop()
        path = os.path.realpath(os.path.join(root, name))
        if path in seen or not path.startswith(root + os.sep) or not os.path.isfile(path):
            continue
        seen.add(path)
        real = os.path.relpath(path, root)
        if real != rel:
            out.append(real)
        if depth >= HOPS:
            continue
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                text = f.read()
        except OSError:
            continue
        text = re.sub(r"`[^`\n]*`", " ", re.sub(r"(?ms)^\s*```.*?^\s*```", " ", text))  # not inside code
        todo += [(os.path.join(os.path.dirname(real), m.group(1)), depth + 1) for m in IMPORT.finditer(text)]
    return sorted(set(out))


def not_instructions(project):
    """git pathspecs that leave out the files behind CLAUDE.md (see instruction_files)."""
    return [":(exclude,literal)%s" % f for f in instruction_files(project)]


def numbered(project, rel="CLAUDE.md"):
    """What the extractor is shown, "L4: - Run tests with `npm test`." one per line, and the
    snapshot {4: "- Run tests with `npm test`."} that retire_line checks its answer against."""
    lines = user_lines(project, rel)
    return "\n".join("L%d: %s" % (n, t) for n, t in lines), dict(lines)


def words(text):
    """The words that say what a line is about: lowercased, plurals folded, filler dropped.
    A path counts whole and by its parts, so `pages/pricing.html` meets `pricing.html`."""
    out = set()
    for w in re.findall(r"[a-z0-9][a-z0-9._/@+-]*", (text or "").lower()):
        w = w.rstrip("._-/")
        for part in {w} | set(w.split("/")):
            if len(part) > 3 and part.endswith("s") and not part.endswith("ss") and "." not in part:
                part = part[:-1]
            if len(part) > 1 and part not in _FILLER:
                out.add(part)
    return out


def anchors(text):
    """The concrete things a text names, exactly: backticked spans, paths, file names, identifiers
    (`tidewatch/export.py`, `make test`, `region_totals`). `paginas/` and `paginas/img/` are different."""
    text = text or ""
    out = {" ".join(a.split()) for a in re.findall(r"`([^`]+)`", text)}
    out |= set(re.findall(r"[A-Za-z0-9][\w-]*(?:[./_][\w-]+)+/?", text))
    return {a.rstrip("/").lower() for a in out if len(a.strip("/")) >= 4}  # not "e.g"


def covers(rule, line):
    """Does the rule talk about what the line talks about? Either both name the very same concrete
    thing (an identical path, command or identifier, so a remark in Spanish can replace an English rule
    about `tidewatch/export.py`), or at least a third of the line's words (and at least one) appear in
    the rule's text, paths or commands. `npm test` vs `pnpm test` share "test"; "Lint with `npm run lint`"
    shares nothing; a freeze on `paginas/` names no path the rule on `paginas/img/` names."""
    line = line.lstrip("-*+ ")
    rule_text = " ".join([rule.get("text", "")] + rule["where"]["paths"] + rule["where"]["commands"])
    if anchors(line) & (anchors(rule_text) | {p.rstrip("/").lower() for p in rule["where"]["paths"]}):
        return True
    mine = words(line)
    shared = mine & words(rule_text)
    return bool(shared) and len(shared) * 3 >= len(mine)


def _locate(lines, number, seen):
    """Index of the line we showed as `seen` at `number`, or None."""
    outside = list(_outside(lines))
    if number - 1 in outside and lines[number - 1].strip() == seen.strip():
        return number - 1
    hits = [i for i in outside if lines[i].strip() == seen.strip()]
    return hits[0] if len(hits) == 1 else None


def _who(project, rule, reason):
    """Who changed a line of theirs, and how: the rule's own source ("said by Ana", "learned from a failure"), or for
    a path gone in git, the commit and its author ("nsit, from git: 1a2b3c4 by Dana")."""
    if rule is not None:
        if rule.get("source") == "failure":
            from nsit import render
            return render.lesson_source(rule)
        return "said by %s" % (rule.get("by") or "user")
    m = re.search(r"\bin ([0-9a-f]{7,40}) \(", reason or "")
    if not m:
        return "nsit, from your uncommitted changes" if "uncommitted" in (reason or "") else "nsit"
    from nsit import capture
    author = capture._run(["git", "show", "-s", "--format=%an", m.group(1)], project).strip()
    return "nsit, from git: %s%s" % (m.group(1), " by %s" % author if author else "")


def _change(project, data, number, seen, reason, rule, rel, date, now=None):
    path, text = _read(project, rel)
    if text is None or not (seen or "").strip():
        return None
    lines = text.split("\n")
    i = _locate(lines, number, seen)
    if i is None or (rule is not None and not covers(rule, lines[i])):
        return None
    old = lines[i]
    if now is None:
        lines.pop(i)
    else:
        lines[i] = now
    fsutil.write_atomic(path, "\n".join(lines))
    record = {"file": rel, "line": old.strip(), "date": date or store.today(), "reason": reason,
              "replaced_by": rule["id"] if rule else "", "by": _who(project, rule, reason)}
    if now is not None and rule is None:  # a path renamed in it; a rule in its place says so itself
        record["now"] = now.strip()
    data.setdefault("retired_lines", []).append(redact.scrub_tree(record, project))
    if rule is not None or now is None:  # the rule watching that line goes with it, now, not at the next re-read
        for r in [r for r in store.active(data) if (r.get("origin") or {}).get("file", "CLAUDE.md") == rel and
                  (r.get("origin") or {}).get("line", "").strip() == old.strip() and r is not rule]:
            if rule is not None:
                store.end(data, r["id"], "replaced by %s" % rule["id"], record["date"], status="replaced")
                r["replaced_by"] = rule["id"]
            else:
                store.end(data, r["id"], "your CLAUDE.md line was removed: " + reason, record["date"])
    return record


def retire_line(project, data, number, seen, reason, rule=None, rel="CLAUDE.md", date=None):
    """Drop line `number`, which we showed as `seen`, from the person's file.

    rule: the rule that replaces it (contradicts or duplicates it); the line is only dropped
    if the rule covers it. None when code found the line stale (it points at nothing).
    Returns the retired-line record, or None when anything doesn't check out."""
    return _change(project, data, number, seen, reason, rule, rel, date)


def replace_line(project, data, number, seen, reason, rule, rel="CLAUDE.md", date=None):
    """Write the rule that replaces line `number` (shown as `seen`) in its place: in its own section, with their
    bullet and indent, and our marker at the end (render keeps it current; it comes back if the rule ends).
    Same checks as retire_line. Returns the retired-line record, or None."""
    path, text = _read(project, rel)
    i = _locate(text.split("\n"), number, seen) if text is not None and (seen or "").strip() else None
    if i is None:
        return None
    was = text.split("\n")[i]
    prefix = re.match(r"^\s*(?:[-*+]|\d+[.)])?\s*", was).group(0)
    rec = _change(project, data, number, seen, reason, rule, rel, date, prefix + rule["text"] + marker(rule["id"]))
    if rec:
        rule["inline"] = {"file": rel, "prefix": prefix, "was": was}
    return rec


def rewrite_line(project, data, number, seen, now, reason, rel="CLAUDE.md", date=None):
    """Put `now` in place of line `number` (a path in it was renamed: the line still holds,
    only where it points moved). The old line goes to history like a removed one."""
    return _change(project, data, number, seen, reason, None, rel, date, now)
