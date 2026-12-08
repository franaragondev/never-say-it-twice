"""The person's commands: /nsit:forget and /nsit:review run scripts/nsit, which runs this.

Claude can't edit the plugin's files (block.py guards them), so this is how a rule is lifted:
by the person, on purpose, and it stays in the history with that reason.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from nsit import expire, notify, quiet, render, stale, store  # noqa: E402

USAGE = ("usage: /nsit:forget <rule id, like r3>  ·  /nsit:retire <rule id>  ·  /nsit:replay <rule id>  ·  "
         "/nsit:lint <rule id> [yes]  ·  "
         "/nsit:review")


def project_dir():
    return os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()


def forget(project, rule_id):
    rule_id = (rule_id or "").strip()
    if not re.fullmatch(r"r\d+", rule_id):
        return "nsit: name a rule by its id, like r3. " + USAGE
    if not os.path.exists(store.ledger_path(project)):
        return "nsit: no rules are kept in this project yet."
    with store.update(project) as data:
        r = store.find(data, rule_id)
        if r is None or r.get("status") != "active":
            return "nsit: %s isn't an active rule. /nsit:review lists them." % rule_id
        store.end(data, rule_id, "forgotten by the person (/nsit:forget)")
        if r.get("origin"):
            data.setdefault("ignored_lines", []).append(r["origin"]["line"])
        render.sync(project, data)
    if r.get("origin"):
        return ('nsit: no longer enforcing your CLAUDE.md line "%s" (%s). The line itself stays: edit it there if it '
                "should go." % (r["text"], rule_id))
    return 'nsit: forgot %s "%s" -> history in %s' % (rule_id, r["text"], notify.INDEX)


def _who(project):
    import subprocess
    try:
        name = subprocess.run(["git", "-C", project, "config", "user.name"], capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=5).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        name = ""
    return name or "the person"


def retire(project, rule_id):
    """A rule that went quiet, retired by the person in one step. Never done by us."""
    rule_id = (rule_id or "").strip()
    if not re.fullmatch(r"r\d+", rule_id):
        return "nsit: name a rule by its id, like r3. " + USAGE
    if not os.path.exists(store.ledger_path(project)):
        return "nsit: no rules are kept in this project yet."
    n = quiet.since(project, rule_id)
    last = (store.find(store.load(project), rule_id) or {}).get("replays") or [{}]
    same = last[-1].get("differs") is False  # /nsit:replay showed no difference: the person may retire it now
    if n < quiet.limit() and not same:
        r = store.find(store.load(project), rule_id)
        if r is None or r.get("status") != "active":
            return "nsit: %s isn't an active rule. /nsit:review lists them." % rule_id
        return ("nsit: %s isn't quiet: it came up %s ago. /nsit:forget %s ends it anyway."
                % (rule_id, quiet.sessions(n), rule_id))
    with store.update(project) as data:
        why = "no difference when replayed (%s)" % last[-1].get("commit") if same and n < quiet.limit() else \
            "never came up in %s" % quiet.sessions(n)
        r = store.end(data, rule_id, "retired: %s (confirmed by %s)" % (why, _who(project)), status="retired")
        if r is None:
            return "nsit: %s isn't an active rule. /nsit:review lists them." % rule_id
        if r.get("origin"):
            data.setdefault("ignored_lines", []).append(r["origin"]["line"])
        render.sync(project, data)
    if r.get("origin"):
        return ('nsit: retired %s: we no longer watch your CLAUDE.md line "%s". The line itself stays: delete it '
                "there if it should go." % (rule_id, r["text"]))
    return 'nsit: retired %s "%s" -> history in %s' % (rule_id, r["text"], notify.INDEX)


def _rule(r, data):
    return ("- %s [%s, broken %d×] %s\n    why: %s · by %s · %s · until: %s · in: %s"
            % (r["id"], r["level"], r.get("violations", 0), r["text"], r.get("why") or "-", r.get("by") or "user",
               r.get("date"), render.until_text(r), notify.place(r, data)))


def review(project):
    data = store.load(project)
    act = store.active(data)
    out = ["nsit review: %d active rule(s) in %s" % (len(act), os.path.basename(os.path.abspath(project)))]
    ours = [r for r in act if not r.get("origin")]
    theirs = [r for r in act if r.get("origin")]
    if ours:
        out += ["", "Kept by nsit:"] + [_rule(r, data) for r in ours]
    if theirs:
        out += ["", "Your CLAUDE.md lines we enforce (they stay where you wrote them):"] + [_rule(r, data) for r in theirs]
    lines, rules, _ = stale.findings(project, data)
    due = [(r, why) for r, why, _ in expire.due(project, data) if why]
    if lines or rules or due:
        out += ["", "Looks stale (fixed at the next session start):"]
        out += ["- your CLAUDE.md line %d: %s (%s)" % (n, reasons, action) for action, n, _, reasons, _ in lines]
        out += ["- %s: %s" % (r["id"], why) for r, why, _, _ in rules]
        out += ["- %s: its condition is met: %s" % (r["id"], why) for r, why in due]
    hush = quiet.quiet(project, data)
    if hush:
        out += ["", "Not come up in %s or more on this machine (still needed? /nsit:retire <id> retires one; "
                    "we retire none ourselves):" % quiet.sessions(quiet.limit())]
        out += ["- %s (%s): %s" % (r["id"], quiet.sessions(n), r["text"]) for r, n in hush]
    if data.get("pending"):
        out += ["", "%d remark(s) waiting for the model (it couldn't be reached)." % len(data["pending"])]
    old = [r for r in data["rules"] if r.get("status") != "active"][-5:]
    if old:
        out += ["", "Recently ended:"] + ["- %s %s (%s %s: %s)" % (r["id"], r["text"], r["status"],
                                                                  r["ended"]["date"], r["ended"]["reason"]) for r in old]
    if not act and not old:
        out += ["", "Nothing kept yet. Rules come from what you say, the CLAUDE.md lines a check can enforce, "
                    "and commands that fail."]
    out += ["", "End a rule: /nsit:forget <id>. Full history: %s" % notify.INDEX]
    return "\n".join(out)


def main(args):
    project = project_dir()
    if args[:1] == ["forget"]:
        return forget(project, args[1] if len(args) > 1 else "")
    if args[:1] == ["retire"]:
        return retire(project, args[1] if len(args) > 1 else "")
    if args[:1] == ["lint"]:  # back a rule with the project's linter: shown, then made on the person's yes
        from nsit import lint
        rid = (args[1] if len(args) > 1 else "").strip()
        if not re.fullmatch(r"r\d+", rid):
            return "nsit: name a rule by its id. " + USAGE
        return lint.accept(project, rid, _who(project)) if args[2:3] == ["yes"] else lint.show(project, rid)
    if args[:1] == ["replay"]:
        from nsit import replay
        rid = (args[1] if len(args) > 1 else "").strip()
        return replay.start(project, rid) if re.fullmatch(r"r\d+", rid) else "nsit: name a rule by its id. " + USAGE
    if args[:1] == ["replay-run"] and len(args) > 1:  # the detached half of /nsit:replay
        from nsit import replay
        return replay.run(project, args[1]) or ""
    if args[:1] == ["review"]:
        return review(project)
    return USAGE


if __name__ == "__main__":
    print(main(sys.argv[1:]))
