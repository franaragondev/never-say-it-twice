"""Stale because the code moved: lines and rules that point at things that are gone.

Run at SessionStart, with no model. It looks at two things:
  - the person's own CLAUDE.md lines (outside our block);
  - the paths our own rules apply to.
And at two kinds of reference:
  - a path, `scripts/deploy.sh` or docs/setup/: gone only if git shows it was deleted or
    renamed (that is the proof, and it gives the why: which commit, which day), committed or
    not: an uncommitted git mv / rm, a plain rm of a tracked file, a plain mv (same content under
    a new untracked name). A path git never had (a build output, "and/or") is never called
    stale. Without git, paths are left alone. A glob rule follows the folder it lives in;
  - a package.json script, `npm run lint`, `pnpm run e2e`, `npm test`: gone if the project's
    package.json has scripts and this one isn't among them;
  - a make target in code, `make lint`: gone if the Makefile defines every target plainly (no include,
    no pattern or variable targets), not this one, and git shows it was removed. `make -C x`, `make VAR=1 t`, prose "make sure" aside;
  - a value, a port or a version or an env var name (facts.py): gone from every file it was found in when we first
    read the line. Rewritten when one clear value took its place on the same file line, else flagged;
  - a package manager, `npm install`: contradicted when the project's one kind of lockfile is another
    manager's and the line names none of that one. Only flagged: what to write instead is the person's call.

What happens (each change goes to RULES.md history with why, and is announced in the session):
  - every gone reference was renamed and git knows to what -> the line is rewritten in place,
    even when it also names paths that are still there;
  - every reference in a line is gone, none renamed          -> the line is removed;
  - something was deleted with no rename but the line names more, or the line is inside a code
    block -> the line is flagged, left as is;
  - our rule's path was renamed -> the rule follows it; deleted -> the rule ends.
"""
import json
import os
import re
import subprocess
import time

from nsit import claudemd, facts, store

EXTENSIONS = set("""md mdx txt json jsonc yml yaml toml ini cfg conf env lock js mjs cjs jsx ts tsx vue svelte
py rb go rs java kt swift c h cc cpp hpp cs php sh bash zsh ps1 sql html htm css scss sass less xml
csv graphql gql proto tf ipynb""".split())
GLOB = set("*?[]{}")
SCRIPT_RUN = re.compile(r"\b(npm|pnpm|yarn|bun)\s+run(?:-script)?\s+([\w:.@/-]+)")
SCRIPT_BARE = re.compile(r"\b(npm|pnpm|yarn|bun)\s+(test|start)\b")
MAKEFILES = ("GNUmakefile", "makefile", "Makefile")
MAKE_RUN = re.compile(r"(?:^|[;&|(]\s*)make((?:\s+-{1,2}[\w-]+(?:=\S+)?|\s+\w+=\S*)*)((?:\s+[A-Za-z0-9_][\w.-]*)+)")
MAKE_TARGET = re.compile(r"^([^\s#:=][^:=#]*?)\s*::?(?!=)(.*)$")
LOCKS = {"package-lock.json": "npm", "npm-shrinkwrap.json": "npm", "pnpm-lock.yaml": "pnpm", "yarn.lock": "yarn",
         "bun.lockb": "bun", "bun.lock": "bun"}
MANAGER = re.compile(r"\b(npm|pnpm|yarn|bun)\s+(?:run|install|i|ci|add|remove|test|start|exec|dlx|x|build)\b")


def _git(project, *args):
    try:
        out = subprocess.run(["git", "-c", "core.quotepath=off", "-C", project] + list(args),
                             capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=5,
                             env=dict(os.environ, GIT_OPTIONAL_LOCKS="0"))
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout if out.returncode == 0 else None


def history(project, depth=500):
    """{old path: (commit, date, new path or None)} for paths deleted or renamed in the last
    `depth` commits, newest first wins. None when this is not a git repo."""
    out = _git(project, "log", "--relative", "-M", "--diff-filter=DR", "--name-status",
               "--format=@%h %as", "-n", str(depth))
    if out is None:
        return None
    gone, sha, date = _uncommitted(project), "", ""
    for l in out.splitlines():
        if l.startswith("@"):
            sha, date = l[1:].split(" ", 1)
        elif l[:1] in "DR" and "\t" in l:
            parts = l.split("\t")
            gone.setdefault(parts[1], (sha, date, parts[2] if l[0] == "R" and len(parts) > 2 else None))
    return gone


UNCOMMITTED = "your uncommitted changes"


def _uncommitted(project):
    """{old path: (UNCOMMITTED, today, new path or None)} for files git tracks that are gone from the working tree
    now: a `git mv` or `git rm` not yet committed, a plain `rm`, or a plain `mv` (the new file is untracked but has
    the same content). A path git never had is still never ours to call gone."""
    out = _git(project, "diff", "HEAD", "--relative", "-M", "--diff-filter=DR", "--name-status")
    if not out:
        return {}
    today = store.today()
    gone, deleted = {}, []
    for l in out.splitlines():
        parts = l.split("\t")
        if l[:1] == "R" and len(parts) > 2:
            gone[parts[1]] = (UNCOMMITTED, today, parts[2])
        elif l[:1] == "D" and len(parts) > 1:
            deleted.append(parts[1])
    if deleted:  # a plain mv: same content under a new, untracked name
        new = (_git(project, "ls-files", "--others", "--exclude-standard") or "").splitlines()[:200]
        blobs = {}
        if new:
            hashed = _git(project, "hash-object", "--", *new) or ""
            blobs = dict(zip(hashed.splitlines(), new))
        for d in deleted:
            gone[d] = (UNCOMMITTED, today, blobs.get((_git(project, "rev-parse", "HEAD:" + d) or "").strip()))
    return gone


def paths_in(line):
    """The tokens of a line that look like project paths."""
    found = []
    spans = re.findall(r"`([^`]+)`", line)
    bare = re.sub(r"`[^`]*`", " ", line)
    for tok in [t for s in spans for t in s.split()] + bare.split():
        tok = tok.lstrip("('\"").rstrip(".,:;!?)'\"")
        if tok.startswith("./"):
            tok = tok[2:]
        if (not tok or "://" in tok or tok[0] in "/~@$-" or GLOB & set(tok) or "<" in tok
                or tok in (".", "..") or tok.startswith("../")):
            continue
        ext = tok.rsplit(".", 1)[1].lower() if "." in tok.rsplit("/", 1)[-1] else ""
        if ("/" in tok.rstrip("/") or tok.endswith("/") or ext in EXTENSIONS) and tok not in found:
            found.append(tok)
    return found


def scripts_in(line):
    """(as written, script name) for each package.json script the line runs."""
    out = [(m.group(0), m.group(2)) for m in SCRIPT_RUN.finditer(line)]
    return out + [(m.group(0), m.group(2)) for m in SCRIPT_BARE.finditer(line)]


def _scripts(project):
    try:
        with open(os.path.join(project, "package.json"), encoding="utf-8") as f:
            scripts = json.load(f).get("scripts")
    except (OSError, ValueError, AttributeError):
        return None
    return scripts if isinstance(scripts, dict) else None


def makes_in(line, code=False):
    """(as written, target) for each make target the line runs, in backticks (or anywhere when it is code)."""
    out = []
    for span in ([line] if code else re.findall(r"`([^`]+)`", line)):
        for m in MAKE_RUN.finditer(span.strip()):
            if re.search(r"(?:^|\s)(?:-C|-f|--directory|--file|--makefile)\b", m.group(1)):
                continue  # another folder's Makefile
            out += [("make %s" % t, t) for t in m.group(2).split()]
    return out


def _targets(project):
    """The Makefile's targets, or None when there is none or we can't be sure of them all."""
    try:
        name = next(n for n in MAKEFILES if n in os.listdir(project))  # the name as it is on disk
        with open(os.path.join(project, name), encoding="utf-8") as f:
            text = f.read()
    except (OSError, StopIteration, UnicodeDecodeError):
        return None
    found = set()
    for line in text.replace("\\\n", " ").splitlines():
        if line.startswith("\t"):  # a recipe
            continue
        if re.match(r"^-?s?include\b", line):
            return None  # targets from another file
        m = MAKE_TARGET.match(line)
        if not m:
            continue
        names = m.group(1).split()
        if any("%" in n or "$" in n for n in names):
            return None
        found.update(names)
        if names == [".PHONY"]:
            found.update(m.group(2).split())
    return found, name


def _recipes(text):
    """{target: [recipe lines]} of a Makefile's text."""
    out, cur = {}, None
    for line in (text or "").replace("\\\n", " ").splitlines():
        if line.startswith("\t") and cur:
            for t in cur:
                out[t].append(line.strip())
            continue
        m = MAKE_TARGET.match(line)
        cur = [t for t in m.group(1).split() if not t.startswith(".")] if m else None
        for t in cur or []:
            out.setdefault(t, [])
    return out


def _one(found):
    found = list(dict.fromkeys(found))
    return found[0] if len(found) == 1 else None


def renamed_target(project, target, makefile, sha):
    """The target that took this one's place in that commit: the one target it added, else the one target now whose
    recipe holds all of the old one's. None when there is no one clear answer."""
    before, now = _recipes(_git(project, "show", "%s^:%s" % (sha, makefile))), _recipes(
        _git(project, "show", "HEAD:%s" % makefile))
    added = [t for t in now if t not in before]
    old = before.get(target) or []
    return _one(added) or _one(t for t in added + list(now) if old and set(old) <= set(now[t]) and t != target)


def make_state(project, written, target, targets):
    if targets is None or target in targets[0]:
        return None
    # proof: git saw it leave the Makefile (an empty Makefile, or a target never there, is no proof)
    when = (_git(project, "log", "-1", "--format=%h %as", "-S", "%s:" % target, "--", targets[1]) or "").split()
    if len(when) != 2:
        return None
    new = renamed_target(project, target, targets[1], when[0])
    if new:
        return "`%s` was renamed to `make %s` in the %s (%s, %s)" % ((written, new, targets[1]) + tuple(when)), \
            written.replace(target, new)
    return "`%s` is no longer a target in the %s (removed in %s, %s)" % ((written, targets[1]) + tuple(when)), None


def _lock(project):
    """(manager, lockfile) when the project has one kind of lockfile, else None."""
    have = {f: m for f, m in LOCKS.items() if os.path.exists(os.path.join(project, f))}
    return (next(iter(have.values())), next(iter(have))) if len(set(have.values())) == 1 else None


def manager_state(project, line, lock, gone):
    """Why the line's package manager is contradicted by the lockfile, or None."""
    named = {m.group(1) for m in MANAGER.finditer(line)}
    if lock is None or not named or lock[0] in named:
        return None
    old = sorted(f for f, m in LOCKS.items() if m in named and gone and f in gone)
    when = " (%s was deleted in %s, %s)" % (old[0], gone[old[0]][0], gone[old[0]][1]) if old else ""
    return "the lockfile is %s: this project uses %s, not %s%s" % (lock[1], lock[0], "/".join(sorted(named)), when)


def path_state(project, path, gone):
    """None if the path is there (or we can't prove it went); else (why, new path or None)."""
    core = path.rstrip("/")
    if gone is None or os.path.exists(os.path.join(project, core)):
        return None
    if core in gone:
        sha, date, new = gone[core]
        seen = {core}
        while new and new not in seen and not os.path.exists(os.path.join(project, new)) and new in gone:
            seen.add(new)
            new = gone[new][2]  # renamed again, or deleted after the rename
        if new and os.path.exists(os.path.join(project, new)):
            return "`%s` was renamed to `%s` in %s (%s)" % (core, new, sha, date), new
        return "`%s` was deleted in %s (%s)" % (core, sha, date), None
    under = {k: v for k, v in gone.items() if k.startswith(core + "/")}
    if not under:
        return None
    sha, date, _ = max(under.values(), key=lambda v: v[1])
    dirs = {v[2][: -len(k) + len(core)] for k, v in under.items() if v[2] and v[2].endswith(k[len(core):])}
    if len(dirs) == 1 and all(v[2] for v in under.values()):
        new = dirs.pop()
        return "`%s` was moved to `%s` in %s (%s)" % (core, new, sha, date), new
    return "`%s` was removed in %s (%s)" % (core, sha, date), None


def script_state(project, written, name, scripts):
    if scripts is None or name in scripts:
        return None
    if name == "start" and os.path.exists(os.path.join(project, "server.js")):
        return None  # npm start falls back to node server.js
    when = (_git(project, "log", "-1", "--format=%h %as", "-S", '"%s"' % name, "--", "package.json") or "").split()
    new = None
    if len(when) == 2:
        try:
            old = (json.loads(_git(project, "show", "%s^:package.json" % when[0]) or "{}").get("scripts") or {})
        except (ValueError, AttributeError):
            old = {}
        added = [n for n in scripts if n not in old]
        new = _one(n for n in added if scripts[n] == old.get(name)) or _one(added)
    if new:
        return "`%s` was renamed to `%s` in package.json (%s, %s)" % ((written, written.replace(name, new)) +
                                                                     tuple(when)), written.replace(name, new)
    return "`%s` is no longer a script in package.json%s" % (
        written, " (removed in %s, %s)" % tuple(when) if len(when) == 2 else ""), None


NAME = re.compile(r"`([A-Za-z_][A-Za-z0-9_]{2,})(?:\(\))?`")
NOT_CODE = [":!*CLAUDE.md", ":!.claude"]  # where the name is only said, never where it lives
MAX_NAMES = 12  # names looked up per session start: one git grep each, a bounded log for the missing ones
NAMES_TIME = 1.0  # seconds a session start may spend on names, at most
DEPTH = 500  # commits back a name's removal is looked for, as history() does for paths


def _deep(project):
    return (_git(project, "rev-parse", "-q", "--verify", "HEAD~%d" % DEPTH) or "").strip() != ""


def names_in(line):
    """The identifiers a line names in backticks: `formatear_precio()`, `validar_carrito`."""
    return list(dict.fromkeys(NAME.findall(line)))


def name_state(project, name):
    """None if the name is still in the code (tracked or not), or git can't show it leaving; else (why, new name or
    None). Proof: the commit that removed it, with the name there just before. Its new name: the one identifier
    that commit put in its place on the same lines, when there is just one."""
    not_code = NOT_CODE + claudemd.not_instructions(project)  # AGENTS.md behind CLAUDE.md only says it too
    if _git(project, "grep", "-q", "-w", "-F", "--untracked", "-e", name, "--", ".", *not_code) is not None:
        return None
    when = (_git(project, "log", "-1", "--format=%h %as", "-S", name,
                 "HEAD~%d..HEAD" % DEPTH if _deep(project) else "HEAD", "--", ".", *not_code) or "").split()
    if len(when) != 2 or _git(project, "grep", "-q", "-w", "-F", "-e", name, when[0] + "^", "--", ".",
                              *not_code) is None:
        return None
    diff = _git(project, "show", "--format=", "-U0", when[0], "--", ".", *not_code) or ""
    word = r"(?<!\w)%s(?!\w)" % re.escape(name)
    found = []
    for hunk in re.split(r"(?m)^@@.*$", diff)[1:]:  # a line and what took its place: in the same hunk
        lines = hunk.strip("\n").splitlines()
        gone = [l[1:] for l in lines if l.startswith("-") and not l.startswith("---")]
        came = [l[1:] for l in lines if l.startswith("+") and not l.startswith("+++")]
        for old, now in zip(gone, came) if len(gone) == len(came) else []:
            if re.search(word, old):
                m = re.match("^" + re.sub(re.escape(re.escape(name)), r"(\\w+)", re.escape(old)) + "$", now)
                found += [m.group(1)] if m and m.group(1) != name else []
    new = _one(found)
    if new:
        return "`%s` was renamed to `%s` in %s (%s)" % ((name, new) + tuple(when)), new
    return "`%s` is gone from the code (removed in %s, %s)" % ((name,) + tuple(when)), None


def used_instead(data, written):
    """What a lesson of ours says worked in place of this command ("`make check` failed ...; `make ci` worked")."""
    for r in store.active(data or store.empty()):
        m = re.match(r"`%s` failed.*; `([^`]+)` worked$" % re.escape(written), r.get("learned") or "")
        if m:
            return m.group(1)
    return None


def _fenced(lines):
    """Line numbers inside ``` code blocks (the fences themselves included)."""
    inside, out = False, set()
    for n, text in lines:
        if text.strip().startswith("```"):
            inside = not inside
            out.add(n)
        elif inside:
            out.add(n)
    return out


def check_lines(project, gone, rel="CLAUDE.md", data=None):
    """What to do with each of the person's lines that points at something gone:
    [(action, number, text, reasons, new text or None)], action = remove | rewrite | flag.
    A command (a make target, a script) is replaced when something clearly took its place (renamed in the same
    commit, the same recipe, or what a fix of ours used); else the line is kept and flagged, never removed: an
    instruction to run checks must never vanish."""
    lines = claudemd.user_lines(project, rel)
    scripts, targets, lock = _scripts(project), _targets(project), _lock(project)
    fenced = _fenced(lines)
    plan, budget, until = [], {}, time.time() + NAMES_TIME
    for n, text in lines:
        refs = [(p, path_state(project, p, gone)) for p in paths_in(text)]
        commands = [(w, script_state(project, w, s, scripts)) for w, s in scripts_in(text)]
        commands += [(w, make_state(project, w, t, targets)) for w, t in makes_in(text, n in fenced)]
        commands = [(w, (st[0], st[1] or used_instead(data, w)) if st else st) for w, st in commands]
        if gone is not None and time.time() < until:  # names, with git to prove them gone: a few, quickly
            names = [x for x in names_in(text) if x not in budget][:MAX_NAMES - len(budget)]
            budget.update({x: name_state(project, x) for x in names})
            commands += [(x, budget[x]) for x in names_in(text) if x in budget]
        commands += facts.state(project, data, text)  # a value moved on in config: never removed, like a command
        refs += commands
        dead = [(r, st) for r, st in refs if st]
        wrong = manager_state(project, text, lock, gone)
        if not dead and not wrong:
            continue
        reasons = "; ".join([st[0] for _, st in dead] + ([wrong] if wrong else []))
        if n in fenced or wrong:  # a contradicted manager: flagged, whatever else the line names
            plan.append(("flag", n, text, reasons, None))
        elif all(st[1] for _, st in dead):  # every gone path was renamed and git knows to what: live ones stay
            now = text
            for r, st in dead:
                now = now.replace(r.rstrip("/"), st[1])
            plan.append(("rewrite", n, text, reasons, now))
        elif len(dead) < len(refs) or any(st[1] for _, st in dead) or any(st for _, st in commands):
            plan.append(("flag", n, text, reasons, None))  # not all of it gone, or a command: kept and marked
        else:
            plan.append(("remove", n, text, reasons, None))
    return plan


def unmarked(data, lines):
    """Do the flagged lines differ from those RULES.md marks stale?"""
    return [(n, t.strip(), r) for a, n, t, r, _ in lines if a == "flag"] != [
        (x["number"], x["line"], x["reason"]) for x in data.get("stale_lines") or []]


def check_rules(project, data, gone):
    """[(rule, why, new path or None, old path)] for our active rules whose literal path is gone."""
    plan = []
    for r in store.active(data):
        for p in dict.fromkeys(r["where"]["paths"] + r["block"]["paths"]):
            if GLOB & set(p):  # a glob follows the folder it lives in: generated/** -> generated
                p = p[:min(p.index(c) for c in GLOB if c in p)].rsplit("/", 1)[0] if "/" in p else ""
                if not p or GLOB & set(p):
                    continue
            st = path_state(project, p, gone)
            if st:
                plan.append((r, st[0], st[1], p.rstrip("/")))
                break
    return plan


def findings(project, data):
    """Everything stale, without changing anything: (line plan, rule plan, git history)."""
    gone = history(project)
    return check_lines(project, gone, data=data), check_rules(project, data, gone), gone


def apply(project, data, date=None):
    """Fix what findings() found. Returns events for notify."""
    lines, rules, _ = findings(project, data)
    events = []
    marked = [{"file": "CLAUDE.md", "number": n, "line": text.strip(), "reason": reasons}
              for action, n, text, reasons, _ in lines if action == "flag"]
    if marked != (data.get("stale_lines") or []):  # shown in RULES.md until the line is fixed
        if marked:
            data["stale_lines"] = marked
        else:
            data.pop("stale_lines", None)
    for action, n, text, reasons, now in lines:
        if action == "remove":
            rec = claudemd.retire_line(project, data, n, text, "points at nothing: " + reasons, date=date)
            if rec:
                events.append(("retired", rec))
        elif action == "rewrite":
            rec = claudemd.rewrite_line(project, data, n, text, now, reasons, date=date)
            if rec:
                events.append(("rewrote", rec))
        else:
            events.append(("flagged", {"file": "CLAUDE.md", "number": n, "line": text.strip(), "reason": reasons}))
    for r, why, new, old in rules:
        if new:
            for field in ("where", "block"):
                r[field]["paths"] = [new if p.rstrip("/") == old else new.rstrip("/") + p[len(old):]
                                     if p.startswith(old + "/") else p for p in r[field]["paths"]]
            r["text"] = r["text"].replace(old, new)
            events.append(("moved", r, why))
        elif store.end(data, r["id"], why, date):
            events.append(("ended", r, why))
    if any(e[0] == "rewrote" for e in events):
        facts.record(project, data)  # the rewritten line's values, where they are now
    return events
