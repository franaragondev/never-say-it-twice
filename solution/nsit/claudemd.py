"""The person's own lines in CLAUDE.md: the only edits we make outside our block.

Everything outside our markers belongs to the person and stays byte for byte, with one
exception, which is the "keep the instructions clean" job: a single, named line may be
dropped when a new rule contradicts or duplicates it, or when it points at something that
no longer exists. If CLAUDE.md says `npm test` and we learn it's `pnpm test`, adding our line
and leaving theirs is exactly the contradiction we must not create.

The line must match exactly one line outside our block, or nothing happens: we never guess.
The removed line is kept in ledger["retired_lines"], and RULES.md shows it with why it went
and which rule replaced it.
"""
import os

from nsit import fsutil, redact, store

START = "<!-- nsit:start -->"
END = "<!-- nsit:end -->"


def _outside(lines):
    """Indexes of the lines outside our managed block."""
    inside = False
    for i, l in enumerate(lines):
        if l.strip() == START:
            inside = True
        elif l.strip() == END and inside:
            inside = False
        elif not inside:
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
    """The person's non-empty lines, as (line number, text): what the extractor may name."""
    _, text = _read(project, rel)
    if text is None:
        return []
    lines = text.split("\n")
    return [(i + 1, lines[i]) for i in _outside(lines) if lines[i].strip()]


def retire_line(project, data, target, reason, replaced_by="", rel="CLAUDE.md", date=None):
    """Drop the one line outside our block whose text is `target` (surrounding spaces ignored).
    Returns the retired-line record, or None when it matches no line or more than one."""
    path, text = _read(project, rel)
    if text is None or not target.strip():
        return None
    lines = text.split("\n")
    hits = [i for i in _outside(lines) if lines[i].strip() == target.strip()]
    if len(hits) != 1:
        return None
    gone = lines.pop(hits[0])
    fsutil.write_atomic(path, "\n".join(lines))
    record = {"file": rel, "line": gone.strip(), "date": date or store.today(), "reason": reason,
              "replaced_by": replaced_by}
    data.setdefault("retired_lines", []).append(redact.scrub_tree(record, project))
    return record
