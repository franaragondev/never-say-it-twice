"""Bulk operations: commands that change many files at once without naming them. Each answers the question
"which files would this really change?", so a protected file is denied only when it is reached:
  git checkout/restore . , stash, reset --hard, clean, apply: git says which files (dirty, untracked, the diff
    against a named commit, the files in a patch); switching branch doesn't count.
"""
import os
import re
import subprocess

_seen = {}


def _git(cwd, *args):
    """git's output, or None. Asked once per hook process: touched() runs once per rule."""
    if (cwd, args) not in _seen:
        _seen[(cwd, args)] = _run_git(cwd, args)
    return _seen[(cwd, args)]


def _run_git(cwd, args):
    try:
        r = subprocess.run(["git", "-C", cwd, *args], capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout if r.returncode == 0 else None


def _from_root(cwd, names):
    root = (_git(cwd, "rev-parse", "--show-toplevel") or "").strip()
    return [os.path.join(root, n) for n in names if n] if root else []


def _is_ref(cwd, word):
    return _git(cwd, "rev-parse", "--verify", "-q", word + "^{commit}") is not None


def git_reach(cwd, args):
    """Absolute paths a bulk git command would change, or None when it isn't one."""
    if not args:
        return None
    sub, rest = args[0], args[1:]
    if "--" in rest:
        before, specs = rest[:rest.index("--")], rest[rest.index("--") + 1:]
    else:
        before, specs = rest, []
    words = [a for a in before if not a.startswith("-")]
    flags = [a for a in before if a.startswith("-")]

    def dirty(specs, untracked=False, ignored=False):
        out = _git(cwd, "status", "--porcelain", "-z", "--untracked-files=" + ("all" if untracked else "no"),
                   *(["--ignored=matching"] if ignored else []), "--", *(specs or ["."])) or ""
        return _expand(_from_root(cwd, [e[3:] for e in out.split("\0") if len(e) > 3]))

    def changed(ref, specs):
        return _from_root(cwd, (_git(cwd, "diff", "--name-only", ref, "--", *(specs or ["."])) or "").splitlines())

    if sub in ("checkout", "restore"):
        source = next((f.split("=", 1)[1] for f in flags if f.startswith(("--source=", "-s="))), None)
        if words and _is_ref(cwd, words[0]) and not os.path.exists(os.path.join(cwd, words[0])):
            if not specs and sub == "checkout":
                return None  # switching branch: not an edit
            source, words = words[0], words[1:]
        specs = specs + words
        if sub == "checkout" and not specs:
            return None
        return changed(source, specs) if source else dirty(specs)
    if sub == "stash":
        if words[:1] in (["pop"], ["apply"]):
            return _from_root(cwd, (_git(cwd, "stash", "show", "--name-only", *words[1:2]) or "").splitlines())
        if words[:1] in ([], ["push"], ["save"]):
            return dirty(specs, untracked=bool({"-u", "--include-untracked", "-a", "--all"} & set(flags)),
                         ignored=bool({"-a", "--all"} & set(flags)))
        return None
    if sub == "reset" and "--hard" in flags:
        ref = words[0] if words else "HEAD"
        return dirty([]) + changed(ref, [])
    if sub == "clean" and any(re.match(r"^-[a-zA-Z]*f", f) or f == "--force" for f in flags):
        out = _git(cwd, "clean", "-n", *[f.replace("f", "") if not f.startswith("--") else f for f in flags
                                         if f != "--force" and f.strip("-f")], "--", *(specs + words)) or ""
        return _expand([os.path.join(cwd, l[len("Would remove "):]) for l in out.splitlines()
                        if l.startswith("Would remove ")])
    if sub == "apply" and words:
        try:
            with open(os.path.join(cwd, words[0]), encoding="utf-8", errors="replace") as f:
                names = re.findall(r"^\+\+\+ (?:b/)?(\S+)", f.read(), re.M)
        except OSError:
            return None
        return [os.path.join(cwd, n) for n in names if n != "/dev/null"]
    return None


def _expand(paths):
    """Folders become the files under them."""
    out = []
    for p in paths:
        if os.path.isdir(p):
            for root, _, files in os.walk(p):
                out += [os.path.join(root, f) for f in files]
        else:
            out.append(p)
    return out
