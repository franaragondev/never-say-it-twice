"""Blocking: the enforcement ladder at the moment Claude acts (PreToolUse).

A rule with a block pattern (paths it protects, commands it forbids) is checked against every
Edit/Write/MultiEdit/NotebookEdit and every Bash command, by its level:
  deny   -> the action is refused; the message says which rule, why, who, until when, where it
            lives and how to lift it.
  remind -> the action goes ahead, Claude is told which rule it breaks; it counts as broken.
  advise -> the action goes ahead; it counts as broken.
Broken rules climb: advise -> remind at the first break, remind -> deny at the second.

Shell commands are read for the files they change, not only the ones they name:
  sed -i / perl -i / awk -i inplace, tee, mv, cp, rm, ln, truncate, dd, patch,
  git checkout/restore/reset/apply/mv/rm/stash, and scripts (python -c, node -e, ...);
  > and >> count for their target only (2>/dev/null is no write);
  globs are expanded (sed -i ... pages/*.html), and bulk edits (find -exec, xargs, $(...),
  grep -rl ...) count for every protected file under the folders they reach, unless the
  command leaves the file out (! -path, -not -path, --exclude, grep -v).
Our own files (.claude/nsit/, .claude/rules/nsit-*.md) are always protected from Claude:
a rule is lifted by the person, not by the agent it binds.
"""
import fnmatch
import glob
import os
import re
import shlex

from nsit import render, store

CLIMB = {"advise": ("remind", 1), "remind": ("deny", 2)}
WRITES = re.compile(r"""(?x)
    \bsed\b[^|;&]*\s-[a-zA-Z]*i | \bperl\b[^|;&]*\s-[a-zA-Z]*i | \bawk\b[^|;&]*inplace | \btee\b |
    \b(?:mv|cp|rm|ln|truncate|dd|patch|install|chmod|touch|ed|ex)\b |
    \bgit\s+(?:checkout|restore|reset|apply|mv|rm|stash|am|cherry-pick|revert|merge|pull)\b |
    \b(?:python3?|node|ruby|perl|php|bash|sh|zsh|deno|bun)\b""")
REDIRECT = re.compile(r"(?:^|[^0-9&>])>>?\s*([^\s;&|<>]+)")
BULK = re.compile(r"\bfind\b|\bxargs\b|\$\(|`|\bgit\s+ls-files\b|\bgrep\b[^|;&]*\s-[a-zA-Z]*[rlR]|\*\*")
OURS = [".claude/nsit/*", ".claude/rules/nsit-*.md"]


def rel(project, path):
    """A path relative to the project, or None when it lies outside."""
    if not path:
        return None
    full = os.path.realpath(os.path.join(project, os.path.expanduser(path)))
    r = os.path.relpath(full, os.path.realpath(project))
    return None if r == ".." or r.startswith(".." + os.sep) else r.replace(os.sep, "/")


def matches(path, globs):
    return any(fnmatch.fnmatch(path, g) or path == g.rstrip("/") or path.startswith(g.rstrip("/") + "/")
               for g in globs)


def _tokens(command):
    try:
        return shlex.split(command, comments=True)
    except ValueError:
        return command.split()


def _excluded(command, path):
    name = re.escape(os.path.basename(path))
    return re.search(r"(?:!\s*-i?path|-not\s+-i?path|--exclude(?:-dir)?=?|grep\s+-[a-zA-Z]*v[a-zA-Z]*)\s*\S*%s" % name,
                     command) is not None


def touched(project, command, globs):
    """The protected files (matching globs) that this shell command may change."""
    redirects = [t for t in REDIRECT.findall(command) if t != "/dev/null" and not t.startswith("&")]
    verb = WRITES.search(command) is not None
    if not verb and not redirects:
        return []
    named, dirs = set(), set()
    words = redirects + ([w for t in _tokens(command) for w in re.split(r"[\s<>|;&=,()'\"]+", t)] if verb else [])
    for piece in words:
        if not piece or piece.startswith("-"):
            continue
        hits = glob.glob(os.path.join(project, piece), recursive=True) if set("*?[") & set(piece) else []
        for p in [rel(project, h) for h in hits] + [rel(project, piece)]:
            if p and p != ".":
                (dirs if os.path.isdir(os.path.join(project, p)) else named).add(p)
    out = [p for p in named if matches(p, globs)]
    literal = [g for g in globs if not set("*?[") & set(g)]
    if verb:
        out += [g for g in literal if g in command]  # inside a -c / -e script, say
    if verb and BULK.search(command):
        scope = dirs or {"."}
        out += [g for g in literal if any(d == "." or g.startswith(d.rstrip("/") + "/") for d in scope)]
    return sorted({p for p in out if not _excluded(command, p)})


def targets(project, tool, tool_input):
    """(files this tool call changes, shell command or "")."""
    if tool == "Bash":
        return None, tool_input.get("command") or ""
    path = tool_input.get("file_path") or tool_input.get("notebook_path")
    r = rel(project, path)
    return ([r] if r else []), ""


def broken(project, rule, files, command):
    """Why this action breaks the rule, or None."""
    globs = rule["block"]["paths"]
    hit = [f for f in files if matches(f, globs)] if files is not None else touched(project, command, globs)
    if hit:
        return "changes %s" % ", ".join(hit)
    for pattern in rule["block"]["commands"]:
        try:
            if command and re.search(pattern, command):
                return "runs a command matching `%s`" % pattern
        except re.error:
            continue
    return None


def deny_message(rule, data, what, project=None):
    from nsit import notify, written
    if rule.get("origin"):
        n = written.number_of(project, rule) if project else None
        return ("nsit: blocked, this %s. Your %s line%s says: \"%s\" (written by %s on %s). It has been broken %d "
                "time(s) already. Don't work around it: tell the person what you couldn't do and why. Only they "
                "can lift it: change that line in %s, or /nsit:forget %s."
                % (what, rule["origin"]["file"], " %d" % n if n else "", rule["origin"]["line"].lstrip("-*+ "),
                   rule.get("by") or "user", rule.get("date"), rule.get("violations", 0), rule["origin"]["file"],
                   rule["id"]))
    where = notify.place(rule, data)
    return ("nsit: blocked, this %s. Rule %s: \"%s\" (why: %s; said by %s on %s; until: %s; kept in %s). "
            "Don't work around it: tell the person what you couldn't do and why. Only they can lift it: "
            "/nsit:forget %s, or delete its line in %s."
            % (what, rule["id"], rule["text"], rule.get("why") or "-", rule.get("by") or "user", rule.get("date"),
               render.until_text(rule), where, rule["id"], where))


def guard(project, files, command):
    """Claude may not edit our files: that would lift a rule the person set."""
    hit = [f for f in files if matches(f, OURS)] if files is not None else touched(project, command, OURS)
    if hit:
        return ("nsit: blocked, this changes %s, which holds the rules the person set. To end a rule they run "
                "/nsit:forget <id>; ask them." % ", ".join(hit))
    return None


def check(project, data, tool, tool_input):
    """(decision, message, broken rules): decision is "deny" or None."""
    files, command = targets(project, tool, tool_input)
    stop = guard(project, files, command)
    if stop:
        return "deny", stop, []
    hits = []
    for rule in store.active(data):
        if any(rule.get("block", {}).values()):
            what = broken(project, rule, files, command)
            if what:
                if rule["level"] == "deny":
                    return "deny", deny_message(rule, data, what, project), [(rule, what)]
                hits.append((rule, what))
    return None, "", hits


def count(data, rule, date=None):
    """One more break; climb the ladder when it is due. Returns the new level if it changed."""
    rule["violations"] = rule.get("violations", 0) + 1
    up = CLIMB.get(rule["level"])
    if up and rule["violations"] >= up[1]:
        rule["level"] = up[0]
        return up[0]
    return None
