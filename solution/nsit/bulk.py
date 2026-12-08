"""Bulk operations: commands that change many files at once without naming them. Each answers the question
"which files would this really change?", so a protected file is denied only when it is reached:
  git checkout/restore . , stash, reset --hard, clean, apply: git says which files (dirty, untracked, the diff
    against a named commit, the files in a patch); switching branch doesn't count;
  formatters (prettier, eslint --fix, black, ruff, isort, gofmt, rustfmt, biome...), run directly, through
    npx/pnpm/yarn/bunx/uvx/python -m, or as an npm script: the files under the paths given, of the types the tool
    rewrites, minus what the command or an ignore file leaves out.
"""
import fnmatch
import glob
import json
import os
import re
import shlex
import subprocess

RUNNERS = {"npx", "bunx", "uvx", "pipx"}
JS = {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".vue", ".svelte"}
WEB = JS | {".json", ".css", ".scss", ".less", ".html", ".md", ".mdx", ".yaml", ".yml", ".graphql", ".hbs"}
PY = {".py", ".pyi"}
# tool: (extensions it rewrites, does it write? given its arguments, paths when none are given)
FORMATTERS = {
    "prettier": (WEB, lambda a: "--write" in a or "-w" in a, []),
    "eslint": (JS, lambda a: "--fix" in a, ["."]),
    "biome": (JS | {".json", ".css"}, lambda a: "--write" in a or "--apply" in a or "--fix" in a, ["."]),
    "black": (PY, lambda a: not {"--check", "--diff"} & set(a), []),
    "ruff": (PY, lambda a: a[:1] == ["format"] and not {"--check", "--diff"} & set(a) or "--fix" in a, ["."]),
    "isort": (PY, lambda a: not {"--check", "--check-only", "-c", "--diff"} & set(a), []),
    "autopep8": (PY, lambda a: "-i" in a or "--in-place" in a, []),
    "gofmt": ({".go"}, lambda a: "-w" in a, []),
    "rustfmt": ({".rs"}, lambda a: "--check" not in a, []),
    "stylelint": ({".css", ".scss", ".less"}, lambda a: "--fix" in a, []),
}
TAKES_VALUE = {"--ignore-path", "--config", "-c", "--ignore-pattern", "--exclude", "--extend-exclude", "--ext",
               "--line-length", "-l", "--parser", "--plugin", "--cache-location", "--target-version", "-t",
               "--stdin-filename", "--rule", "--log-level", "--config-path"}
IGNORE_FILES = {"prettier": ".prettierignore", "eslint": ".eslintignore"}


_seen = {}


def _git(cwd, *args):
    """git's output, or None. Asked once per hook process: touched() runs once per rule."""
    if (cwd, args) not in _seen:
        _seen[(cwd, args)] = _run_git(cwd, args)
    return _seen[(cwd, args)]


def _run_git(cwd, args):
    try:
        r = subprocess.run(["git", "-C", cwd, *args], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=5)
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


def _tool(verb, args):
    """(formatter name, its arguments) behind runners: npx prettier, pnpm exec prettier, python -m black..."""
    while True:
        if verb in RUNNERS or verb in ("pnpm", "yarn", "bun") and args[:1] in (["exec"], ["dlx"], ["x"]):
            args = args[1:] if verb not in RUNNERS else args
            args = [a for a in args if a not in ("--yes", "-y")]
        elif verb in ("python", "python3") and args[:1] == ["-m"]:
            args = args[1:]
        elif verb in ("poetry", "uv", "pipenv") and args[:1] == ["run"]:
            args = args[1:]
        else:
            return verb, args
        if not args:
            return "", []
        verb, args = os.path.basename(args[0]), args[1:]
        verb = verb.split("@")[0] if not verb.startswith("@") else verb.split("/")[-1].split("@")[0]


def _script(cwd, verb, args):
    """The command line of `npm run x`, `pnpm x`, `yarn x`, or None."""
    if verb not in ("npm", "pnpm", "yarn", "bun"):
        return None
    if args[:1] in (["run"], ["run-script"]):
        args = args[1:]
    elif verb == "npm" or not args:
        return None
    here = cwd
    while True:
        try:
            with open(os.path.join(here, "package.json"), encoding="utf-8") as f:
                return (json.load(f).get("scripts") or {}).get(args[0]) if args else None
        except (OSError, ValueError):
            pass
        up = os.path.dirname(here)
        if up == here:
            return None
        here = up


def _files_under(cwd, path):
    full = os.path.join(cwd, path)
    if os.path.isfile(full):
        return [full]
    out = _git(cwd, "ls-files", "-z", "-co", "--exclude-standard", "--", path)
    if out is not None:
        return [os.path.join(cwd, f) for f in out.split("\0") if f]
    found = []
    for root, dirs, files in os.walk(full):
        dirs[:] = [d for d in dirs if d not in {".git", "node_modules", "dist", "build", ".next", ".venv"}]
        found += [os.path.join(root, f) for f in files]
    return found


def formatter_reach(cwd, verb, args, depth=0):
    """Absolute paths a formatter would rewrite, or None when this isn't one."""
    line = _script(cwd, verb, args)
    if line is not None:
        if depth:
            return None
        out = []
        for part in re.split(r"&&|\|\||;", line):
            try:
                words = shlex.split(part)
            except ValueError:
                continue
            if words:
                out += formatter_reach(cwd, os.path.basename(words[0]), words[1:], depth + 1) or []
        return out
    tool, args = _tool(verb, args)
    if tool not in FORMATTERS:
        return None
    exts, writes, default = FORMATTERS[tool]
    if not writes(args):
        return []
    paths, negated, skip = [], [], False
    for a in args:
        if skip:
            skip = False
            continue
        if a in TAKES_VALUE:
            skip = True
        elif a.startswith("!"):
            negated.append(a[1:])
        elif not a.startswith("-") and not (tool == "ruff" and a in ("format", "check")) and \
                not (tool == "biome" and a in ("format", "check", "lint")):
            paths.append(a)
    ignore = []
    name = IGNORE_FILES.get(tool)
    if name:
        try:
            with open(os.path.join(cwd, name), encoding="utf-8", errors="replace") as f:
                ignore = [l.strip() for l in f if l.strip() and not l.startswith("#")]
        except OSError:
            pass
    out = []
    for path in paths or default:
        for p in (glob.glob(os.path.join(cwd, path), recursive=True) if set("*?[") & set(path) else [path]):
            for f in _files_under(cwd, p):
                r = os.path.relpath(f, cwd)
                if os.path.splitext(f)[1] in exts and not any(
                        fnmatch.fnmatch(r, g) or r.startswith(g.rstrip("/") + "/") for g in negated + ignore):
                    out.append(f)
    return out
