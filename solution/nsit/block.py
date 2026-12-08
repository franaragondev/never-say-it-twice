"""Blocking: the enforcement ladder at the moment Claude acts (PreToolUse).

A rule with a block pattern (paths it protects, commands it forbids) is checked against every
Edit/Write/MultiEdit/NotebookEdit and every Bash command, by its level:
  deny   -> the action is refused; the message says which rule, why, who, until when, where it
            lives and how to lift it.
  remind -> the action goes ahead, Claude is told which rule it breaks; it counts as broken.
  advise -> the action goes ahead; it counts as broken.
Broken rules climb: advise -> remind at the first break, remind -> deny at the second.

Shell commands are read for the files they change, one simple command at a time (a && b | c):
  sed -i / perl -i / awk -i inplace, tee, mv, cp, rm, ln, truncate, dd, patch,
  git checkout/restore/reset/apply/mv/rm/stash, and inline scripts (python -c, node -e, ...);
  `cd dir && ...` is followed; reading (cat, grep, head) and running a script file are not writes;
  > and >> count for their target only;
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
import subprocess
import sys
import unicodedata

from nsit import bulk as reach_of, claudemd, redact, render, store

CLIMB = {"advise": ("remind", 1), "remind": ("deny", 2)}
EDITORS = {"mv", "cp", "rm", "ln", "truncate", "dd", "patch", "install", "chmod", "touch", "tee", "ed", "ex",
           "rsync", "unlink", "shred"}
IN_PLACE = {"sed": r"^(-[a-zA-Z]*i|--in-place)", "perl": r"^-[a-zA-Z0-9]*i", "ruby": r"^-[a-zA-Z]*i"}
IN_PLACE["gsed"] = IN_PLACE["sed"]  # GNU sed on macOS
GIT_WRITES = {"checkout", "restore", "reset", "apply", "mv", "rm", "stash", "am", "cherry-pick", "revert",
              "merge", "pull"}
SCRIPTS = {"python", "python3", "node", "ruby", "perl", "php", "bash", "sh", "zsh", "deno", "bun"}
WRAPPERS = {"sudo", "env", "command", "nice", "time", "nohup", "exec", "then", "do", "else", "if", "while", "!"}
SPLIT = {";", "&&", "||", "|", "&", "(", ")", "{", "}", ";;", "|&"}
REDIRECTS = {">", ">>", ">|", "&>", "&>>"}
OURS = [".claude/nsit/*", ".claude/rules/nsit-*.md"]
COPIERS = {"cp", "ln", "rsync", "install"}
SCRIPT = "\0script:"  # marks the text of an inline script among written paths
NESTED = "\0shell:"  # the text of `bash -c` / eval, read as commands
HEREDOC = "\0heredoc:"  # the body of a heredoc fed to a script interpreter, kept with its command
REMOVERS = {"rm", "rmdir", "mv", "shred", "unlink"}  # given a folder, they take everything under it
OUR_SCRIPTS = {"nsit", "nsit-hook"}
MEMORY = ["CLAUDE.md", "*/CLAUDE.md", "CLAUDE.local.md", "*/CLAUDE.local.md", ".claude/"]  # loaded or kept


def rel(project, path):
    """A path relative to the project, or None when it lies outside."""
    if not path:
        return None
    nfc = lambda x: unicodedata.normalize("NFC", x)  # macOS may hand either form of ñ; compare one
    full = nfc(os.path.realpath(os.path.join(project, os.path.expanduser(path))))
    r = os.path.relpath(full, nfc(os.path.realpath(project)))
    if r == ".." or r.startswith(".." + os.sep):
        return None
    return _disk_case(os.path.realpath(project), r).replace(os.sep, "/")


def _disk_case(root, r):
    """The path as the disk spells it: on a filesystem that ignores case, Config/Prod.yml opens config/prod.yml.
    A part that exists only under another case takes the disk's name; one that doesn't exist stays as given."""
    if r == ".":
        return r
    here, out = root, []
    for i, part in enumerate(r.split(os.sep)):
        try:
            names = os.listdir(here)
        except OSError:
            return os.sep.join(out + r.split(os.sep)[i:])
        if part not in names and os.path.exists(os.path.join(here, part)):
            folded = [n for n in names if unicodedata.normalize("NFC", n).casefold() == part.casefold()]
            part = folded[0] if len(folded) == 1 else part
        out.append(part)
        here = os.path.join(here, part)
    return os.sep.join(out)


FOLD = sys.platform in ("darwin", "win32")  # filesystems there ignore case by default


def matches(path, globs):
    if FOLD:
        path, globs = path.casefold(), [g.casefold() for g in globs]
    return any(fnmatch.fnmatchcase(path, g) or path == g.rstrip("/") or path.startswith(g.rstrip("/") + "/")
               for g in globs)


def _segments(command):
    """The simple commands in a shell line, as word lists: `a && b | c; d` -> [a], [b], [c], [d].
    A heredoc fed to a shell is read as shell; to python, node... as an inline script; to anything else
    (cat > file) as data, not commands."""
    segs, pos = [], 0
    while pos < len(command):
        line, pos = _logical(command, pos)
        before = len(segs)
        _split_line(line, segs)
        seg = next((x for x in segs[before:] if "<<" in x), None)  # a bare << token: not a shift inside quotes
        doc = re.search(r"(?<!<)<<-?\s*(['\"]?)([\w.-]+)\1", line) if seg else None
        lines = command[pos:].split("\n") if doc else []  # a heredoc's body is raw lines, quotes and all
        end = next((j for j, l in enumerate(lines) if l.strip() == doc.group(2)), None) if doc else None
        if end is not None:  # without its end line it isn't a heredoc we can read: read every line as a command
            verb = _program(seg)[0] if seg else ""
            if verb in ("bash", "sh", "zsh"):
                continue  # its lines are commands: read them as such
            if verb in SCRIPTS and seg is not None:
                seg.append(HEREDOC + "\n".join(lines[:end]))
            pos += len("\n".join(lines[:end + 1])) + 1
    return [x for x in segs if x]


def _logical(command, pos):
    """(one shell line from pos, where the next starts). A newline inside quotes stays in the line (a multi-line sed or
    perl script), a backslash-newline joins the next line, an unquoted # starts a comment. Quotes that never close:
    the physical line, as before."""
    out, quote, i = [], None, pos
    while i < len(command):
        c = command[i]
        if quote == "'":
            quote = None if c == "'" else quote
        elif c == "\\" and i + 1 < len(command):
            if command[i + 1] != "\n":
                out.append(command[i:i + 2])
            i += 2
            continue
        elif quote == '"':
            quote = None if c == '"' else quote
        elif c in "'\"":
            quote = c
        elif c == "\n":
            return "".join(out), i + 1
        elif c == "#" and (not out or out[-1][-1:] in " \t;&|("):
            while i < len(command) and command[i] != "\n":
                i += 1
            continue
        out.append(c)
        i += 1
    if quote is None:
        return "".join(out), len(command)
    end = command.find("\n", pos)
    return (command[pos:], len(command)) if end < 0 else (command[pos:end], end + 1)


def _split_line(line, segs):
    """Add the simple commands of one line to segs."""
    lex = shlex.shlex(line, posix=True, punctuation_chars=";&|()<>")
    lex.whitespace_split = True
    try:
        toks = list(lex)
    except ValueError:
        toks = line.split()
    segs.append([])
    for t in toks:
        if t in SPLIT:
            segs.append([])
        else:
            segs[-1].append(t)


def _program(seg):
    """(program name, its arguments) of a simple command, past env assignments, wrappers and redirects."""
    words, i = [], 0
    while i < len(seg):
        if seg[i] in REDIRECTS or seg[i] in ("<", "<<", "<<<"):
            i += 2
            continue
        if not seg[i].startswith(HEREDOC):
            words.append(seg[i])
        i += 1
    while words and (re.match(r"^\w+=", words[0]) or words[0] in WRAPPERS):
        words = words[1:]
    return (os.path.basename(words[0]), words[1:]) if words else ("", [])


def _writes(seg):
    """(paths this simple command writes, it writes in bulk, the command after cd or None)."""
    words, out, i, doc = [], [], 0, None
    while i < len(seg):
        if seg[i] in REDIRECTS and i + 1 < len(seg):
            out.append(seg[i + 1])
            i += 2
        elif seg[i] in ("<", "<<", "<<<"):
            i += 2
        elif seg[i].startswith(HEREDOC):
            doc = seg[i][len(HEREDOC):]
            i += 1
        else:
            words.append(seg[i])
            i += 1
    bulk = False
    while words and (re.match(r"^\w+=", words[0]) or words[0] in WRAPPERS or words[0] == "xargs"):
        bulk = bulk or words[0] == "xargs"
        words = words[1:]
        while bulk and words and words[0].startswith("-"):
            words = words[1:]  # xargs -0 -I{} ...
    if not words:
        return out, False, None
    verb, args = os.path.basename(words[0]), words[1:]
    files = [a for a in args if not a.startswith("-")]
    if verb == "cd":
        return out, False, files[0] if files else None
    if verb in COPIERS:  # the source is read, only the destination is written
        out += files[-1:] if len(files) > 1 else []
    elif verb in EDITORS:
        out += [a[3:] if a.startswith("of=") else a for a in files if "=" not in a or a.startswith("of=")]
    elif verb in IN_PLACE and any(re.match(IN_PLACE[verb], a) for a in args):
        out += _edited(args)
    elif verb == "awk" and "inplace" in " ".join(args):
        out += _edited(args)
    elif verb == "git" and files and files[0] in GIT_WRITES:
        out += files[1:]
    elif verb in ("bash", "sh", "zsh") and "-c" in args and args.index("-c") + 1 < len(args):
        out += [NESTED + args[args.index("-c") + 1]]  # shell inside shell: read it as commands
    elif verb == "eval":
        out += [NESTED + " ".join(args)]
    elif verb in SCRIPTS and doc is not None:
        out += [SCRIPT + doc]
    elif verb in SCRIPTS and any(a in ("-c", "-e", "-pe", "-ne", "-E", "--eval") for a in args):
        out += [SCRIPT + " ".join(args)]  # an inline script: any protected path written in it counts
    elif verb == "find" and ("-delete" in args or any(a in ("-exec", "-execdir") and j + 1 < len(args) and
                                                       os.path.basename(args[j + 1]) in EDITORS | set(IN_PLACE)
                                                       for j, a in enumerate(args))):
        return out + [a for a in args[:next((j for j, a in enumerate(args) if a.startswith("-")), len(args))]], True, None
    else:
        return out, False, None
    # $(...) arrives split as a bare "$": a command substitution feeding the editor. Only where paths go: a sed or
    # perl script ('s/`npm`/`pnpm`/', '$a\\') is quoted text, never a substitution.
    paths = _edited(args) if verb in IN_PLACE or verb == "awk" else args
    return out, bulk or any(a.endswith("$") or "`" in a for a in paths), None


def _edited(args):
    """The files an in-place editor (sed -i, perl -pi, awk -i inplace) changes: its arguments without the
    flags, the values of -e/-f/-i inplace, and the edit script itself when no -e or -f gave it."""
    files, given, skip = [], False, False
    for a in args:
        if skip:
            skip = False
            continue
        if a in ("-e", "--expression", "-f", "--file"):
            given, skip = True, True
        elif a == "-i" and args[args.index(a) + 1:args.index(a) + 2] == ["inplace"]:
            skip = True
        elif not a.startswith("-") and a != "":
            files.append(a)
    return files if given else files[1:]


def _excluded(command, path):
    name = re.escape(os.path.basename(path))
    return re.search(r"(?:!\s*-i?path|-not\s+-i?path|--exclude(?:-dir)?=?|grep\s+-[a-zA-Z]*v[a-zA-Z]*)\s*\S*%s" % name,
                     command) is not None


def touched(project, command, globs, formatters=True):
    """The protected files (matching globs) that this shell command may change.
    Each simple command is read on its own: `sh build.sh && cat generated/x.json` writes nothing we know of."""
    literal = [g for g in globs if not set("*?[") & set(g)]
    out, cwd, values = [], project, {}
    for seg in _segments(command):
        if _remember(seg, values):
            continue
        written, bulk, cd = _writes(seg)
        if cd is not None:
            cwd = os.path.join(cwd, cd)
            continue
        verb, args = _program(seg)
        reach = reach_of.git_reach(cwd, args) if verb == "git" else \
            reach_of.formatter_reach(cwd, verb, args) if formatters else None
        for f in reach or []:
            p = rel(project, f)
            out += [p] if p and matches(p, globs) else []
        removed = verb in REMOVERS or verb == "git" and args[:1] in (["rm"], ["mv"])
        sources = written[:-1] if verb == "mv" or verb == "git" and args[:1] == ["mv"] else written
        dirs, pieces = set(), []
        for piece in written:
            known = _substitute(piece, values) if not piece.startswith(SCRIPT) else [piece]
            bulk = bulk or known is None  # a variable we can't know: everything in reach
            pieces += known or []
        for piece in pieces:
            if piece.startswith(NESTED):
                out += touched(project, "cd %s && %s" % (shlex.quote(cwd), piece[len(NESTED):]), globs, formatters)
                continue
            if piece.startswith(SCRIPT):  # an inline script (a path may hold spaces: it is not one)
                out += [g for g in literal if g in piece] if WRITES_IN_SCRIPT.search(piece) else []
                continue
            here = os.path.join(cwd, piece)
            hits = glob.glob(here, recursive=True) if set("*?[") & set(piece) else []
            for p in [rel(project, h) for h in hits] + [rel(project, here)]:
                if p and os.path.isdir(os.path.join(project, p)):
                    dirs.add(p)
                    bulk = bulk or (removed and piece in sources)
                elif p and p != ".":
                    out += [p] if matches(p, globs) else []
        if bulk:
            scope = dirs or {rel(project, cwd) or "."}
            reached = [g for g in literal if any(d == "." or g.startswith(d.rstrip("/") + "/") for d in scope)]
            reached += [g.split("*")[0].rstrip("/") + "/" for g in globs if g not in literal and g.split("*")[0]
                        and any(d == "." or g.startswith(d.rstrip("/") + "/") for d in scope)]
            if verb == "find":  # its filters decide: test the files a pattern really matches
                concrete = [rel(project, f) for g in globs if g not in literal
                            for f in glob.glob(os.path.join(project, g), recursive=True) if os.path.isfile(f)]
                reached = [g for g in reached if g in literal] + [f for f in concrete if f and any(
                    d == "." or f.startswith(d.rstrip("/") + "/") for d in scope)]
            out += [g for g in reached if verb != "find" or _find_reaches(args, g, project)]
    return sorted({p for p in out if not _excluded(command, p)})


WRITES_IN_SCRIPT = re.compile(
    r"""open\s*\([^)]*,\s*(?:mode\s*=\s*)?['"][^'"]*[wax+]|write_text|write_bytes|os\.(?:remove|unlink|rename|replace|"""
    r"""truncate|rmdir)|shutil\.|\.unlink\(|\.rename\(|\.touch\(|writeFile|appendFile|unlink|rmSync|\brm\(|"""
    r"""renameSync|copyFile|createWriteStream|truncate|File\.write|File\.open\([^)]*['"][wa]|FileUtils|"""
    r"""File\.delete|File\.rename|open\s*\(?[^;]*['"]\+?>""")


def _find_reaches(args, path, project=None):
    """Would `find ... -delete/-exec` reach this protected path, given its -name/-iname/-path/-type filters?
    A folder rule (path ending in /) is checked through the files in it."""
    pick = {"-name": [], "-iname": [], "-path": [], "-wholename": [], "-ipath": [], "-type": []}
    skip = []
    for i, a in enumerate(args[:-1]):
        if a in pick:
            negated = i and args[i - 1] in ("!", "-not")
            (skip if negated and a != "-type" else pick[a]).append((a, args[i + 1]))
    types = [v for _, v in pick["-type"]]
    if types and not any(t in ("f", "l") for t in types):
        return False
    if path.endswith("/"):
        if not project or not os.path.isdir(os.path.join(project, path)):
            return True
        inside = [os.path.relpath(os.path.join(r, f), project).replace(os.sep, "/")
                  for r, _, fs in os.walk(os.path.join(project, path)) for f in fs][:2000]
        return any(_find_reaches(args, f) for f in inside)
    base = os.path.basename(path)

    def hit(kind, pat):
        if kind == "-name":
            return fnmatch.fnmatchcase(base, pat)
        if kind == "-iname":
            return fnmatch.fnmatchcase(base.casefold(), pat.casefold())
        return any(fnmatch.fnmatchcase(x, pat) or fnmatch.fnmatchcase(x.casefold(), pat.casefold()) and
                   kind == "-ipath" for x in (path, "./" + path))
    if any(hit(k, v) for k, v in skip):
        return False
    wanted = pick["-name"] + pick["-iname"] + pick["-path"] + pick["-wholename"] + pick["-ipath"]
    return not wanted or any(hit(k, v) for k, v in wanted)


def _remember(seg, values):
    """Note what shell variables hold: `for x in a b`, `X=a`, `export X=a`; `read x` makes x unknown (None).
    True when the simple command does nothing but that."""
    if seg[:1] == ["for"] and len(seg) >= 3 and seg[2] == "in":
        values[seg[1]] = seg[3:]
        return True
    words = seg[1:] if seg[:1] in (["export"], ["declare"], ["local"], ["readonly"]) else seg
    if words and all(re.match(r"^\w+=", w) for w in words):
        for w in words:
            name, _, value = w.partition("=")
            values[name] = [value]
        return True
    verb, args = _program(seg)
    if verb == "read":
        for a in args:
            if not a.startswith("-"):
                values[a] = None
    return False


def _substitute(piece, values):
    """The paths a written piece names once its variables are filled in, or None when one can't be known."""
    m = re.search(r"\$\{?(\w+)\}?", piece)
    if not m:
        return [piece]
    name = m.group(1)
    if name in values:
        options = values[name]
    elif name in os.environ:
        options = [os.environ[name]]
    else:
        options = None
    if options is None:
        return None
    out = []
    for value in options:
        more = _substitute(piece[:m.start()] + value + piece[m.end():], values)
        if more is None:
            return None
        out += more
    return out


def targets(project, tool, tool_input, cwd=None):
    """(files this tool call changes, shell command or ""). Relative paths start from the hook's cwd: Claude's
    shell keeps a `cd` from one call to the next, so it is not always the project root."""
    here = cwd if cwd and os.path.isabs(cwd) else project
    if tool == "Bash":
        command = tool_input.get("command") or ""
        if command and os.path.realpath(here) != os.path.realpath(project):
            command = "cd %s && %s" % (shlex.quote(here), command)  # read as if typed there
        return None, command
    path = tool_input.get("file_path") or tool_input.get("notebook_path")
    r = rel(project, os.path.join(here, os.path.expanduser(path))) if path else None
    return ([r] if r else []), ""


def broken(project, rule, files, command, tool=None, tool_input=None):
    """Why this action breaks the rule, or None."""
    for name in rule["block"].get("content") or []:
        what = _uses(project, rule, name, files, command, tool, tool_input or {})
        if what:
            return what
    globs = rule["block"]["paths"]
    if rule["block"].get("fields"):
        return _changes_field(project, rule, globs, files, command, tool, tool_input or {})
    hit = [f for f in files if matches(f, globs)] if files is not None else touched(project, command, globs)
    if hit:
        named = all(os.path.basename(f).casefold() in command.casefold() for f in hit) if command else True
        return "changes %s%s" % (", ".join(hit), "" if named else
                                 " (the command reaches it in bulk: leave that path out of it)")
    for pattern in rule["block"]["commands"]:
        if command and (runs(pattern, command) or bare_push(project, pattern, command)):
            return "runs a command matching `%s`" % pattern
    return None


def bare_push(project, pattern, command):
    """A push-to-main rule and a `git push` that names no branch, while main (or master) is checked out."""
    from nsit import capture
    if pattern != capture.PUSH_MAIN[1]:
        return False
    for text in _texts(command):
        words = text.split()
        if words[:2] == ["git", "push"] and len([w for w in words[2:] if not w.startswith("-")]) <= 1:
            try:
                branch = subprocess.run(["git", "-C", project, "symbolic-ref", "--short", "HEAD"],
                                        capture_output=True, text=True, encoding="utf-8", errors="replace",
                                        timeout=5).stdout.strip()
            except (OSError, subprocess.SubprocessError):
                return False
            return branch in ("main", "master")
    return False


INTERPRETERS = {"sh", "bash", "zsh", "python", "python3", "node", "ruby", "perl", "deno", "bun"}
LAUNCHERS = {"npx": 0, "bunx": 0, "uvx": 0, "pipx": 1, "xargs": 0}  # how many subcommand words come first


def _texts(command, depth=0):
    """Each simple command as text from its program (env assignments, wrappers and cd gone), plus the script or
    tool behind an interpreter or launcher, plus what `bash -c` / `eval` run."""
    out = []
    for seg in _segments(command):
        words, i = [w for w in seg if not w.startswith(HEREDOC)], 0
        while i < len(words) and (words[i] in REDIRECTS or words[i] in ("<", "<<", "<<<")):
            i += 2
        words = words[i:]
        while words and (re.match(r"^\w+=", words[0]) or words[0] in WRAPPERS or words[0] in ("sudo", "if", "then")):
            words = words[1:]
            while words and words[0].startswith("-") and len(words) > 1:  # env -i, sudo -u x
                words = words[1:]
        if not words or os.path.basename(words[0]) == "cd":
            continue
        out.append(" ".join(words))
        verb, args = os.path.basename(words[0]), words[1:]
        if verb in ("sh", "bash", "zsh") and "-c" in args and depth < 2:
            out += _texts(args[args.index("-c") + 1] if args.index("-c") + 1 < len(args) else "", depth + 1)
        elif verb == "eval" and depth < 2:
            out += _texts(" ".join(args), depth + 1)
        elif verb in INTERPRETERS or verb in LAUNCHERS:
            rest = [a for a in args if not a.startswith("-")][LAUNCHERS.get(verb, 0):]
            out += [" ".join(args[args.index(rest[0]):])] if rest else []
        elif verb in ("pnpm", "yarn") and args[:1] in (["exec"], ["dlx"]) and len(args) > 1:
            out.append(" ".join(args[1:]))
        elif verb in ("python", "python3") and args[:1] == ["-m"] and len(args) > 1:
            out.append(" ".join(args[1:]))
    return out


TALKERS = {"echo", "printf", "grep", "egrep", "fgrep", "rg", "ag", "ack", "cat", "less", "more", "head", "tail",
           "man", "which", "type", "wc", "sort", "uniq", "jq", "awk", "sed"}
GIT_TALK = {"commit", "log", "tag", "notes", "show", "grep", "blame", "diff"}


def _talks(text):
    """Does this simple command only show or search text, so its arguments are words, not commands?"""
    words = text.split()
    verb = os.path.basename(words[0]) if words else ""
    if verb in ("sed", "awk"):
        return not any(re.match(IN_PLACE.get(verb, r"^-i"), w) or w == "inplace" for w in words[1:])
    return verb in TALKERS or verb == "git" and words[1:2] and words[1] in GIT_TALK


def runs(pattern, command):
    """Does this shell line run a command matching pattern? Each simple command is matched on its own, from its
    program (env assignments, wrappers and cd gone); a leading ^ means the start of a simple command, not of the
    line. A match ends at a word end (`npm publish` is not `npm publish-docs`). Inside a command that only shows or
    searches text (echo, grep, a commit message) only its start counts: the words it carries are not commands."""
    anchored = pattern.startswith("^")
    p = re.sub(r"^\^?(?:\.\*)?", "", pattern)
    try:
        rx = re.compile(p)
    except re.error:
        return False
    for text in _texts(command):
        starts = [0] if anchored or _talks(text) else \
            [0] + [i for i, c in enumerate(text) if c in "/=:" or i and text[i - 1] in " /=:"]
        for at in starts:
            m = rx.match(text, at)
            if m and m.group(0) and (m.end() == len(text) or text[m.end()] in " /\"'" or
                                     not m.group(0)[-1].isalnum()):
                return True
    return False


def deny_message(rule, data, what, project=None):
    from nsit import notify, written
    if rule.get("origin"):
        n = written.number_of(project, rule) if project else None
        first = ("nsit: blocked on purpose by your %s line%s (%s%s). To lift it: change that line, or /nsit:forget %s\n"
                 % (rule["origin"]["file"], " %d" % n if n else "", rule["id"],
                    ", written by %s" % rule["by"] if rule.get("by") else "", rule["id"]))
        return (first + "This %s. Your %s line%s says: \"%s\" (why: %s; %s on %s). It has been broken %d "
                "time(s) already. Don't work around it: tell the person what you couldn't do and why. Only they "
                "can lift it: by changing that line in %s, or by typing /nsit:forget %s."
                % (what, rule["origin"]["file"], " %d" % n if n else "",
                   " ".join([rule["origin"]["line"]] + list(rule["origin"].get("more") or [])).lstrip("-*+ "),
                   render.why_text(rule), render.source_text(rule), rule.get("date"),
                   rule.get("violations", 0), rule["origin"]["file"],
                   rule["id"]))
    where = notify.place(rule, data)
    first = ('nsit: blocked on purpose by rule %s ("%s", %s). To lift it: /nsit:forget %s\n'
             % (rule["id"], notify._short(rule["text"], 60), render.source_text(rule), rule["id"]))
    return (first + "This %s. Rule %s: \"%s\" (why: %s; %s on %s; until: %s; kept in %s). "
            "Don't work around it: tell the person what you couldn't do and why. Only they can lift it: "
            "by typing /nsit:forget %s, or by deleting its line in %s."
            % (what, rule["id"], rule["text"], rule.get("why") or "-", render.source_text(rule), rule.get("date"),
               render.until_text(rule), where, rule["id"], where))


LIFTING = "nsit: blocked, this would lift rules"
LIFT = ("nsit: blocked, this would lift rules the person set (%s). Only the person can end a rule: tell them what "
        "you need and why.")


def _lift(reason, ids=(), data=None):
    """The deny, saying what each rule it would lift is, so Claude can tell the person, and the command they type to
    end it (Claude can't run it)."""
    if not ids:
        return LIFT % reason
    cmds = " and ".join("`/nsit:forget %s`" % i for i in ids)
    text = {r["id"]: " ".join(r["text"].split()) for r in (data or {}).get("rules") or []}
    what = " ".join('%s is "%s"' % (i, text[i] if len(text[i]) <= 160 else text[i][:159].rsplit(" ", 1)[0] + "…")
                    for i in dict.fromkeys(ids) if i in text)
    return ("nsit: blocked, this would lift rules the person set (%s).%s Only the person can end a rule: if they want "
            "it gone, they type %s, then you can make the change." % (reason, " " + what + "." if what else "", cmds))


def _block(text):
    a, b = text.find(render.START), text.find(render.END)
    return text[a:b + len(render.END)] if a >= 0 and b > a else ("" if a < 0 else text[a:])


def _after(before, tool, tool_input):
    """The file after this edit, or None when the edit wouldn't apply (the tool will fail by itself)."""
    if tool == "Write":
        return str(tool_input.get("content") or "")
    edits = tool_input.get("edits") if tool == "MultiEdit" else [tool_input]
    text = before
    for e in edits or []:
        old, new = str(e.get("old_string") or ""), str(e.get("new_string") or "")
        if not old or old not in text:
            return None
        text = text.replace(old, new) if e.get("replace_all") else text.replace(old, new, 1)
    return text


def _kept_files(project, data):
    """{file: tracked lines} for the files holding our block or a line of theirs that an active rule tracks."""
    out = {}
    main = rel(project, "CLAUDE.md")
    if main:
        out[main] = []
    for r in store.active(data):
        o = r.get("origin") or {}
        f = rel(project, o.get("file") or "CLAUDE.md")
        if r.get("inline") and main:  # a rule of ours written in place of a line of theirs
            _, held = claudemd.inline_line(project, r["id"])
            if held:
                out[main].append((r["id"], held.strip()))
        if f and o.get("line"):
            out.setdefault(f, []).extend((r["id"], l.strip()) for l in [o["line"]] + list(o.get("more") or []))
    return out


def _runs_ours(seg):
    """Does this simple command run our scripts or our python package?"""
    verb, args = _program(seg)
    if verb in OUR_SCRIPTS:
        return True
    if verb not in SCRIPTS:
        return False
    if "-m" in args and args.index("-m") + 1 < len(args) and args[args.index("-m") + 1].split(".")[0] == "nsit":
        return True
    for flag in ("-c", "-e"):
        if flag in args and args.index(flag) + 1 < len(args) and \
                re.search(r"\b(?:from|import)\s+nsit\b|scripts/nsit\b", args[args.index(flag) + 1]):
            return True
    first = next((a for a in args if not a.startswith("-")), "")
    return os.path.basename(first) in OUR_SCRIPTS or re.search(r"(?:^|/)nsit/\w+\.py$", first) is not None


def guard(project, files, command, data=None, tool=None, tool_input=None):
    """Claude may not lift a rule the person set: not by changing our files or our block in CLAUDE.md, not by
    removing or rewording a line of theirs that a rule tracks, not by running our scripts or the forget command."""
    tool_input = tool_input or {}
    said = " ".join(str(v) for v in tool_input.values())
    named = [c for c in ("forget", "retire", "replay", "lint") if "nsit:" + c in said]
    if tool in ("Skill", "SlashCommand") and named:  # the person's: replay costs two sessions, lint yes edits config
        return LIFT % "it runs the %s command" % named[0]
    if files is None and any(_runs_ours(seg) for seg in _segments(command)):
        return LIFT % "it runs never-say-it-twice itself"
    # reformatting our files lifts nothing; deleting or restoring them (git clean, stash -u, checkout) does
    hit = [f for f in files if matches(f, OURS)] if files is not None else touched(project, command, OURS, False)
    if hit:
        # a folder reached in bulk (".claude/nsit/") is never named: its basename is empty
        named = files is not None or all(os.path.basename(f.rstrip("/")) in command and not f.endswith("/")
                                         for f in hit)
        return LIFT % ("it changes " + ", ".join(hit) + ("" if named else
                       "; the command reaches it in bulk: leave that path out of it"))
    kept = _kept_files(project, data or store.empty())
    if files is None:
        appends = re.sub(r">>\s*\S+", "", command)  # adding lines at the end changes nothing we hold
        hit = [f for f in touched(project, appends, list(kept), False) if _holds(project, f, kept[f])]
        ids = [rid for f in hit for rid, line in kept[f] if _holds(project, f, [(rid, line)], block=False)]
        return _lift("it rewrites %s from the shell" % ", ".join(hit), ids, data) if hit else None
    for f in files:
        if f not in kept:
            continue
        try:
            with open(os.path.join(project, f), encoding="utf-8", errors="replace") as fh:
                before = fh.read()
        except OSError:
            continue
        after = _after(before, tool, tool_input)
        if after is None:
            continue
        if _block(before) and _block(before) != _block(after):
            kept_now = set(_block(after).splitlines())
            ids = [m.group(1) for l in _block(before).splitlines() if l not in kept_now
                   for m in [re.search(r"\bid: (r\d+)\b", l)] if m]
            return _lift("it changes the never-say-it-twice block in %s" % f, ids, data)
        now = {l.strip() for l in after.splitlines()}
        was = {l.strip() for l in before.splitlines()}
        gone = [rid for rid, line in kept[f] if line in was and line not in now]
        if gone:
            return _lift("it removes or rewords their line in %s that rule %s holds" % (f, ", ".join(gone)), gone, data)
    return None


def _holds(project, f, tracked, block=True):
    try:
        with open(os.path.join(project, f), encoding="utf-8", errors="replace") as fh:
            text = fh.read()
    except OSError:
        return False
    return block and bool(_block(text)) or any(line in {l.strip() for l in text.splitlines()} for _, line in tracked)


DOCS = re.compile(r"(?i)\.(?:md|mdx|markdown|txt|rst|adoc)$")
COMMENT = re.compile(r"^\s*(?://|#|\*|/\*|<!--|--)")
STRING = re.compile(r"""(['"`])(?:\\.|(?!\1).)*\1""")
INSTALL = re.compile(r"^(?:(?:npm|pnpm|yarn|bun)\s+(?:add|install|i)|(?:python3?\s+-m\s+)?pip3?\s+install|"
                     r"uv\s+(?:pip\s+install|add)|poetry\s+add)\b")


def uses(name, line):
    """Does this added line of code use `name`: import, require or from it (or a subpath: lodash/fp), or call it
    (`moment(d)`, `console.log(x)`)? Never in a comment or inside a string; `moment-timezone` is not `moment`."""
    if COMMENT.match(line):
        return False
    n = re.escape(name)
    if re.search(r"""(?:\bfrom|\bimport|\brequire\s*\(|\bimport\s*\()\s*['"`]%s(?:/[^'"`]*)?['"`]""" % n, line):
        return True
    s = line.strip()
    if re.match(r"^(?:import|from)\s+%s(?:\.\w+)*(?![\w-])" % n, s) and not re.match(r"^import\s.*\bfrom\s*['\"`]", s):
        return True  # Python: import lodash / from lodash import chunk
    code = re.sub(r"\s(?://|#).*$", "", STRING.sub('""', line))
    return bool(re.search(r"(?<![\w.$-])%s(?:\.\w+)?\s*\(" % n, code))


def installs(name, command):
    """The package install in this command that adds `name` (`pnpm add moment`, `pip install lodash==4`), or None."""
    for seg in _segments(command or ""):
        line = " ".join(seg)
        m = INSTALL.match(line)
        if not m:
            continue
        for w in line[m.end():].split():
            if w.startswith("-"):
                continue
            pkg = re.sub(r"(?<=.)@[^/@]*$", "", w)  # moment@2.30 -> moment; @scope/x stays
            pkg = re.split(r"[=<>~!\[]", pkg)[0]
            if pkg.casefold() == name.casefold():
                return line
    return None


def _uses(project, rule, name, files, command, tool, tool_input):
    """Why this action uses what a content rule forbids, naming the line it saw, or None."""
    if files is not None and tool in ("Edit", "Write", "MultiEdit"):
        scope = rule["where"].get("paths") or []
        for f in files:
            if DOCS.search(f) or (scope and not matches(f, scope)):
                continue
            old, new = _before_after(project, f, tool, tool_input)
            count = lambda text: sum(1 for l in text.splitlines() if uses(name, l))
            if count(new) <= count(old):
                continue  # only a new use is blocked: one already there, kept or reflowed, is not this edit's
            before = set(old.splitlines())
            for l in new.splitlines():
                if l not in before and uses(name, l):
                    return "adds `%s` to %s (it uses %s)" % (" ".join(l.split())[:120], f, name)
    hit = installs(name, command) if command else None
    return "installs %s (`%s`)" % (name, hit) if hit else None


def _sets_field(field, line):
    """Does this line set that field: `"version": ...`, `version = ...`, `version: ...`?"""
    return bool(re.search(r"(?:^|[\s\"'{,])%s[\"']?\s*[:=]" % re.escape(field), line))


def _field_value(field, line):
    m = re.search(r"(?:^|[\s\"'{,])%s[\"']?\s*[:=]\s*[\"']?([^\"',\s}]*)" % re.escape(field), line)
    return m.group(1) if m else None


def _kept_value(project, rule, field, f):
    """The value the rule keeps: the field in that file at the commit their line comes from (the release bot's
    version, before any hand bump), else as committed now."""
    commit = (rule.get("origin") or {}).get("commit") or "HEAD"
    try:
        text = subprocess.run(["git", "-C", project, "show", "%s:%s" % (commit, f)], capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    return next((v for v in (_field_value(field, l) for l in text.splitlines()) if v is not None), None)


def _changes_field(project, rule, globs, files, command, tool, tool_input):
    """Why this action changes a field a rule keeps, or None: only a changed line holding it counts, and putting
    the kept value back (a revert of a hand bump) is no change of it."""
    fields = rule["block"]["fields"]
    if files is not None:
        if tool not in ("Edit", "Write", "MultiEdit"):
            return None
        for f in (f for f in files if matches(f, globs)):
            old, new = _before_after(project, f, tool, tool_input)
            old_lines, new_lines = set(old.splitlines()), set(new.splitlines())
            for field in fields:
                gone = [l for l in old_lines - new_lines if _sets_field(field, l)]
                came = [_field_value(field, l) for l in new_lines - old_lines if _sets_field(field, l)]
                if not gone and not came:
                    continue
                kept = _kept_value(project, rule, field, f)
                if came and kept is not None and all(v == kept for v in came):
                    continue  # back to the value it keeps
                return "changes the `%s` field in %s" % (field, f)
        return None
    hit = touched(project, command, globs) if command else []
    manager = any(os.path.basename(g) == "package.json" for g in globs)
    for field in fields:  # a command can't be read line by line: one that writes the file and names the field
        named = command and re.search(r"\b%s\b" % re.escape(field), command)
        sets = manager and command and re.search(r"\b(?:npm|pnpm|yarn)\s+(?:%s\b|pkg\s+set\s+%s\b)" %
                                                  (re.escape(field), re.escape(field)), command)
        if named and hit or sets:
            return "runs a command that changes the `%s` field (`%s`)" % (field, " ".join(command.split())[:80])
    return None


def _before_after(project, f, tool, tool_input):
    """(text before, text after) of what this edit replaces: the file on disk for a Write, else each old_string and
    new_string, joined."""
    if tool == "Write":
        try:
            with open(os.path.join(project, f), encoding="utf-8", errors="replace") as fh:
                return fh.read(), str(tool_input.get("content") or "")
        except OSError:
            return "", str(tool_input.get("content") or "")
    edits = tool_input.get("edits") if tool == "MultiEdit" else [tool_input]
    edits = [e for e in edits or [] if isinstance(e, dict)]
    return ("\n".join(str(e.get("old_string") or "") for e in edits),
            "\n".join(str(e.get("new_string") or e.get("new_source") or "") for e in edits))


def _added(tool, tool_input):
    """The text this edit puts in: lines of the new text that weren't in the old one."""
    if tool == "MultiEdit":
        pairs = [(e.get("old_string") or "", e.get("new_string") or "") for e in tool_input.get("edits") or []
                 if isinstance(e, dict)]
    else:
        pairs = [(tool_input.get("old_string") or "",
                  tool_input.get("new_string") or tool_input.get("content") or tool_input.get("new_source") or "")]
    out = []
    for old, new in pairs:
        before = set(str(old).splitlines())
        out += [l for l in str(new).splitlines() if l not in before]
    return out


def secret_into_memory(project, tool, tool_input, files, command):
    """Claude may not put a secret where it is loaded every session or kept with the project, whatever the rules."""
    if files is not None:
        hit = [f for f in files if matches(f, MEMORY)]
        leaks = hit and any(redact.looks_secret(l, project) for l in _added(tool, tool_input))
    else:
        hit = touched(project, command, MEMORY) if command else []
        leaks = hit and redact.looks_secret(tool_input.get("command") or "", project)  # as typed, not our cd
    if leaks:
        return ("nsit: blocked, this puts what looks like a secret (a key, token or password) into %s, which Claude "
                "loads every session and which is often committed. Keep the value in an env file that git ignores "
                "and write only the variable's name here." % ", ".join(hit))
    return None


def check(project, data, tool, tool_input, cwd=None):
    """(decision, message, broken rules): decision is "deny" or None."""
    files, command = targets(project, tool, tool_input, cwd)
    stop = guard(project, files, command, data, tool, tool_input) or \
        secret_into_memory(project, tool, tool_input, files, command)
    if stop:
        return "deny", stop, []
    hits = []
    for rule in store.active(data):
        if any(rule.get("block", {}).values()):
            what = broken(project, rule, files, command, tool, tool_input)
            if what:
                if rule["level"] == "deny" and not rule.get("part"):
                    return "deny", deny_message(rule, data, what, project), [(rule, what)]
                hits.append((rule, what))
    return None, "", hits


def count(data, rule, date=None):
    """One more break; climb the ladder when it is due. Returns the new level if it changed."""
    rule["violations"] = rule.get("violations", 0) + 1
    up = None if rule.get("part") else CLIMB.get(rule["level"])
    if up and rule["violations"] >= up[1]:
        rule["level"] = up[0]
        if up[0] == "deny":  # said in our block when the rule is a line of theirs (render.pointer)
            rule["deny_since"], rule["deny_after"] = date or store.today(), rule["violations"]
        return up[0]
    return None


def moments(data, tool, tool_input):
    """Reminders for rules that apply when a command runs (where.commands): brought up right before it."""
    command = (tool_input or {}).get("command") or "" if tool == "Bash" else ""
    out = []
    for r in store.active(data):
        for pattern in r["where"]["commands"]:
            try:
                if command and runs(pattern, command):
                    out.append("Before this command: rule %s says \"%s\" (why: %s; %s)." % (
                        r["id"], r["text"], r.get("why") or "-", render.who(r)))
                    break
            except re.error:
                continue
    return out


AT_PROMPT = 3  # at most this many rules brought up per prompt


def at_prompt(data, prompt, ids=None):
    """Soft rules (level remind) this prompt touches, closest first, at most AT_PROMPT, as lines for Claude's context.
    Brought up on UserPromptSubmit, the one channel that arrives before Claude acts (PreToolUse context comes with
    the tool's result). Matched on what the prompt names, no model call: the same path, command or identifier, or
    the words the rule is about (`check that the hero still works` meets "Use `npm run test` as the check")."""
    from nsit import claudemd
    named = claudemd.anchors(prompt)
    said = claudemd.words(prompt)
    scored = []
    for i, r in enumerate(store.active(data)):
        if r.get("level") != "remind":
            continue
        where = r["where"]["paths"] + r["block"]["paths"]
        about = " ".join([r["text"]] + where + r["where"]["commands"] + r["block"]["commands"])
        hit = len(named & (claudemd.anchors(about) | {p.rstrip("/").lower() for p in where}))
        hit += sum(1 for a in named if matches(a, where))
        score = 10 * hit + len(said & claudemd.words(about))
        if score:
            scored.append((-score, i, r))
    picked = [r for _, _, r in sorted(scored)[:AT_PROMPT]]
    if ids is not None:  # the caller counts them as come up (quiet.py)
        ids += [r["id"] for r in picked]
    return ['rule %s: "%s" (why: %s; %s)' % (r["id"], r["text"], r.get("why") or "-", render.who(r))
            for r in picked]


def came_up(project, data, tool, tool_input, cwd, hits):
    """Ids of the rules this tool call concerns: the ones it hits, the ones whose command it runs, and the ones
    whose paths hold a file it changes (quiet.py counts them)."""
    files, command = targets(project, tool, tool_input, cwd)
    ids = [r["id"] for r, _ in hits]
    for r in store.active(data):
        try:
            if command and any(runs(p, command) for p in r["where"]["commands"]):
                ids.append(r["id"])
        except re.error:
            pass
        if files and r["where"]["paths"] and any(matches(f, r["where"]["paths"]) for f in files):
            ids.append(r["id"])
    return ids

