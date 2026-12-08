"""Back a rule with a check the project already runs: its linter.

A content rule ("never use requests", "no console.log in src/") is enforced by nsit while Claude works. The project's
own linter can enforce it for everyone, in CI too. When the project has a ruff or eslint config, the matching lint rule
is proposed as a diff (/nsit:lint rN) and made only on the person's yes (/nsit:lint rN yes):
  - ruff: [lint.flake8-tidy-imports.banned-api] "<module or member>".msg, and TID251 in extend-select;
  - eslint, JSON config (.eslintrc.json, .eslintrc, package.json "eslintConfig"): no-restricted-imports for a package,
    no-restricted-properties for a call like console.log;
  - eslint, JavaScript config (eslint.config.js and the like): never edited, only shown what to add.
Their lines stay as they were: new lines are added, nothing is rewritten. The yes is recorded in the rule's history.
"""
import difflib
import json
import os
import re

from nsit import store

RUFF = [("ruff.toml", ""), (".ruff.toml", ""), ("pyproject.toml", "tool.ruff.")]
ESLINT_JSON = [".eslintrc.json", ".eslintrc", "package.json"]
ESLINT_JS = ["eslint.config.js", "eslint.config.mjs", "eslint.config.cjs", "eslint.config.ts", "eslint.config.mts"]
BUILTINS = {"print", "eval", "exec", "input", "open", "require"}  # no import to ban: nothing matches them


def _read(project, rel):
    try:
        with open(os.path.join(project, rel), encoding="utf-8") as f:
            return f.read()
    except (OSError, UnicodeDecodeError):
        return None


def detect(project):
    """[(kind, file, extra)] of the linters configured here: kind ruff (extra: the table prefix), eslint-json
    (extra: the key holding the config, or None), eslint-js."""
    out = []
    for rel, prefix in RUFF:
        text = _read(project, rel)
        if text is not None and (not prefix or re.search(r"(?m)^\[tool\.ruff[\].]", text)):
            out.append(("ruff", rel, prefix))
            break
    for rel in ESLINT_JSON:
        text = _read(project, rel)
        try:
            data = json.loads(text) if text is not None else None
        except ValueError:
            continue
        if isinstance(data, dict) and (rel != "package.json" or isinstance(data.get("eslintConfig"), dict)):
            out.append(("eslint-json", rel, "eslintConfig" if rel == "package.json" else None))
            break
    for rel in ESLINT_JS:
        if _read(project, rel) is not None:
            out.append(("eslint-js", rel, None))
            break
    return out


def _names(rule, kind):
    names = [n for n in (rule.get("block") or {}).get("content") or [] if n not in BUILTINS]
    if kind == "ruff":
        return [n for n in names if re.fullmatch(r"[A-Za-z_][\w.]*", n)]
    return [n for n in names if re.fullmatch(r"[@\w./-]+", n)]


def _message(rule):
    return "%s (nsit rule %s)" % (" ".join(rule["text"].split())[:120], rule["id"])


def _ruff(text, prefix, names, msg):
    """The new text: banned-api entries under their table (made at the end if missing), TID251 selected."""
    lines = text.split("\n")
    table = "[%slint.flake8-tidy-imports.banned-api]" % prefix
    entries = ['"%s".msg = %s' % (n, json.dumps(msg)) for n in names if '"%s".msg' % n not in text]
    stripped = [l.strip() for l in lines]
    if table in stripped:  # at the end of that table, after their entries
        at = next((i for i in range(stripped.index(table) + 1, len(stripped)) if stripped[i].startswith("[")),
                  len(stripped))
        while at > 0 and not stripped[at - 1]:
            at -= 1
        lines[at:at] = entries
    elif entries:
        lines = (lines[:-1] if lines and lines[-1] == "" else lines) + ["", table] + entries + [""]
    new = "\n".join(lines)
    if not re.search(r'"TID(?:25|251)?"|"ALL"', new):
        lint_table = "[%slint]" % prefix
        stripped = [l.strip() for l in new.split("\n")]
        if lint_table in stripped:
            at = stripped.index(lint_table) + 1
            end = next((i for i in range(at, len(stripped)) if stripped[i].startswith("[")), len(stripped))
            if any(s.startswith("extend-select") for s in stripped[at:end]):
                return new, 'add "TID251" to extend-select under %s yourself: banned-api only checks with it' % \
                    lint_table
            parts = new.split("\n")
            parts[at:at] = ['extend-select = ["TID251"]']
            new = "\n".join(parts)
        else:
            new = new.rstrip("\n") + "\n\n%s\nextend-select = [\"TID251\"]\n" % lint_table
    return new, ""


def _eslint(config, names, msg):
    rules = config.setdefault("rules", {})
    for n in names:
        if "." in n and not n.startswith(("@", ".")) and "/" not in n:  # console.log: a call
            obj, prop = n.rsplit(".", 1)
            entry, key = {"object": obj, "property": prop, "message": msg}, "no-restricted-properties"
            current = rules.get(key)
            rules[key] = (current if isinstance(current, list) else ["error"]) + [entry]
        else:
            entry, key = {"name": n, "message": msg}, "no-restricted-imports"
            current = rules.get(key)
            if isinstance(current, list) and len(current) > 1 and isinstance(current[1], dict) and \
                    isinstance(current[1].get("paths"), list):
                current[1]["paths"].append(entry)
            elif isinstance(current, list) and current:
                current.append(entry)
            else:
                rules[key] = ["error", {"paths": [entry]}]
    return config


def proposal(project, rule):
    """{"file", "kind", "new" (None when it is shown only), "diff", "note"}, or a str saying why there is none."""
    found = detect(project)
    if not (rule.get("block") or {}).get("content"):
        return "nsit: %s forbids no package or call, so no lint rule matches it." % rule["id"]
    if not found:
        return "nsit: no eslint or ruff config in this project to back %s with." % rule["id"]
    py = any(p.endswith(".py") or "py" in p for p in rule["where"].get("paths") or []) if rule.get("where") else False
    order = sorted(found, key=lambda f: (f[0] != "ruff") if py else 0)
    msg = _message(rule)
    for kind, rel, extra in order:
        names = _names(rule, "ruff" if kind == "ruff" else "eslint")
        if not names:
            continue
        old = _read(project, rel)
        if kind == "ruff":
            new, note = _ruff(old, extra, names, msg)
            what = "ruff banned-api"
        elif kind == "eslint-json":
            data = json.loads(old)
            config = data.get(extra) if extra else data
            _eslint(config, names, msg)
            new, note = json.dumps(data, indent=2, ensure_ascii=False) + "\n", ""
            what = "eslint " + ", ".join(sorted(k for k in config["rules"] if k.startswith("no-restricted-")))
        else:
            snippet = json.dumps({"rules": _eslint({}, names, msg)["rules"]}, indent=2)
            return {"file": rel, "kind": kind, "new": None, "what": "eslint", "diff": snippet,
                    "note": "nsit won't edit a JavaScript config: add this object to the array %s exports." % rel}
        diff = "".join(difflib.unified_diff(old.splitlines(True), new.splitlines(True), "a/" + rel, "b/" + rel))
        return {"file": rel, "kind": kind, "new": new, "what": what, "diff": diff, "note": note}
    return "nsit: none of what %s forbids is something a lint rule can ban." % rule["id"]


def offer(project, rule):
    """One line for a rule just kept: its check can live in the linter too. "" when it can't."""
    p = proposal(project, rule)
    if isinstance(p, str):
        return ""
    return ("nsit: your linter (%s) can check rule %s for everyone too: /nsit:lint %s shows the change; nothing is "
            "changed until you say yes." % (p["file"], rule["id"], rule["id"]))


def show(project, rule_id):
    rule = store.find(store.load(project), rule_id)
    if rule is None or rule.get("status") != "active":
        return "nsit: %s isn't an active rule. /nsit:review lists them." % rule_id
    p = proposal(project, rule)
    if isinstance(p, str):
        return p
    if p["new"] is None:
        return "%s\n%s" % (p["note"], p["diff"])
    return "nsit: to back %s with %s, this change to %s:\n%s%s\nTo make it: /nsit:lint %s yes" % (
        rule_id, p["what"], p["file"], p["diff"], ("\nAlso: " + p["note"]) if p["note"] else "", rule_id)


def accept(project, rule_id, who):
    """The person's yes: write the change, keep it in the rule's history."""
    rule = store.find(store.load(project), rule_id)
    if rule is None or rule.get("status") != "active":
        return "nsit: %s isn't an active rule. /nsit:review lists them." % rule_id
    p = proposal(project, rule)
    if isinstance(p, str):
        return p
    if p["new"] is None:
        return "nsit: %s Nothing was changed.\n%s" % (p["note"], p["diff"])
    if p["kind"] == "ruff":
        try:  # python 3.11+ can check the result parses; older ones write it as made
            __import__("importlib").import_module("tomllib").loads(p["new"])
        except ImportError:
            pass
        except ValueError as e:
            return "nsit: the change would break %s (%s), so nothing was changed." % (p["file"], e)
    with open(os.path.join(project, p["file"]), "w", encoding="utf-8") as f:
        f.write(p["new"])
    from nsit import render
    with store.update(project) as data:
        r = store.find(data, rule_id)
        r.setdefault("backed", []).append({"file": p["file"], "what": p["what"], "by": who, "date": store.today()})
        render.sync(project, data)
    return "nsit: %s is now also checked by your linter (%s, in %s).%s" % (
        rule_id, p["what"], p["file"], (" " + p["note"]) if p["note"] else "")
