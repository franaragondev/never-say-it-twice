"""The concrete values in the person's CLAUDE.md lines, and where the project says them.

A line like "the dev server runs on http://localhost:3000" goes stale without any path or name going away: ops moves
the port in config/dev.json and nobody touches CLAUDE.md. So when we read a line we keep its values (numbers like
ports, versions, env var names, URLs) and the lines of the files that hold each one (outside CLAUDE.md and our
folder). Later, a value gone from every file it was found in makes the line stale, with what took its place when that
is one clear value (the same file line now says 8080). stale.py decides what happens: rewritten in place when every
gone value has one clear replacement, else kept and marked. Never removed. No model: git grep only.
"""
import os
import re

VALUES = [re.compile(r"https?://[^\s`'\"<>()\[\]]+[^\s`'\"<>()\[\].,;:]"),  # a URL
          re.compile(r"(?<![\w.-])v?\d+\.\d+(?:\.\d+)+(?![\w.-]*\w)"),  # a version: 2.2.0, v1.4.2
          re.compile(r"(?<![\w.-])\d{3,6}(?![\w.-]*\w)"),  # a number: a port, a limit
          re.compile(r"\b[A-Z][A-Z0-9]*_[A-Z0-9_]*[A-Z0-9]\b")]  # an env var name: DATABASE_URL
NOT_HERE = [":!CLAUDE.md", ":!**/CLAUDE.md", ":!.claude", ":!*.lock", ":!*-lock.json", ":!*-lock.yaml",
            ":!*.lockb"]
MAX_FILES = 3  # a value in more files than this is too common to say which one the line meant
MAX_LINES = 3  # file lines kept per value and file
MAX_VALUES = 6  # per line


def values_in(text):
    out = []
    for pattern in VALUES:
        out += [m.group(0) for m in pattern.finditer(text)]
    return list(dict.fromkeys(out))[:MAX_VALUES]


def _git(project, *args):
    from nsit import stale
    return stale._git(project, *args)


def found(project, value):
    """{file: [its lines with the value]} outside CLAUDE.md and our folder; {} when too common or nowhere."""
    from nsit import claudemd
    out = _git(project, "grep", "-I", "-n", "-F", "-w", "--untracked", "-e", value, "--", ".", *NOT_HERE,
               *claudemd.not_instructions(project))
    where = {}
    for l in (out or "").splitlines():
        m = re.match(r"^(.+?):\d+:(.*)$", l)
        if m and m.group(1) != ".claude":
            where.setdefault(m.group(1), [])
            if len(where[m.group(1)]) < MAX_LINES:
                where[m.group(1)].append(m.group(2).strip())
    return where if 0 < len(where) <= MAX_FILES else {}


def record(project, data):
    """Keep the values of lines not seen yet; forget lines that are gone. Returns whether anything changed."""
    from nsit import claudemd
    if _git(project, "rev-parse", "--git-dir") is None:
        return False
    lines = [t.strip() for _, t in claudemd.user_lines(project)]
    kept = {k: v for k, v in (data.get("facts") or {}).items() if k in lines}
    for line in lines:
        if line not in kept:
            seen = {v: w for v in values_in(line) for w in [found(project, v)] if w}
            if seen:
                kept[line] = seen
    changed = kept != (data.get("facts") or {})
    if kept:
        data["facts"] = kept
    else:
        data.pop("facts", None)
    return changed


def _new(project, value, where):
    """The one value that now stands where this one stood, on the same file lines, or None."""
    shape = r"([^\s\"',;:)\]}]+)" if not value[:1].isalpha() else r"([A-Z][A-Z0-9_]*)"
    got = []
    for rel, lines in where.items():
        try:
            with open(os.path.join(project, rel), encoding="utf-8") as f:
                now = [l.strip() for l in f.read().splitlines()]
        except (OSError, UnicodeDecodeError):
            continue
        for old in lines:
            pattern = re.compile("^" + re.escape(old).replace(re.escape(value), shape) + "$")
            got += [m.group(1) for l in now for m in [pattern.match(l)] if m and m.group(1) != value]
    got = list(dict.fromkeys(got))
    return got[0] if len(got) == 1 else None


def state(project, data, text):
    """[(value, (why, new value or None))] for the values of this line gone from every file they were in."""
    from nsit import claudemd
    said = set(claudemd.instruction_files(project))  # kept before they were left out: AGENTS.md still says it
    out = []
    for value, where in ((data or {}).get("facts") or {}).get(text.strip(), {}).items():
        there = {f: l for f, l in where.items() if f not in said and os.path.exists(os.path.join(project, f))}
        if not there or _git(project, "grep", "-q", "-I", "-F", "-w", "--untracked", "-e", value, "--",
                             *there) is not None:
            continue  # a file that is gone is the path check's; still said somewhere: fine
        files = ", ".join(sorted(there))
        new = _new(project, value, there)
        if new:
            out.append((value, ("`%s` -> `%s` in %s" % (value, new, files), new)))
        else:
            out.append((value, ("`%s` is no longer in %s, where it was when nsit first read this line"
                                % (value, files), None)))
    return out
