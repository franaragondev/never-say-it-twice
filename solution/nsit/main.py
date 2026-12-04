"""Hook dispatcher: reads the hook JSON from stdin and routes it by event.

SessionStart: finds lines and rules that point at things that are gone (stale.py) and fixes
them, saying so in the session.
UserPromptSubmit: keeps the rules the person states (capture.py) and says what it kept where.
Other events come in later PRs.
It exits 0 on any error, so a bug here never blocks the user's session (fail open).
Python 3.8+, standard library only.
"""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def debug_log(event):
    """Append the event name to $NSIT_DEBUG_LOG when set. Only the e2e fixture sets it."""
    path = os.environ.get("NSIT_DEBUG_LOG")
    if not path:
        return
    with open(path, "a", encoding="utf-8") as f:
        f.write("%s %s\n" % (time.strftime("%Y-%m-%dT%H:%M:%S"), event))


def project_dir(hook):
    return os.environ.get("CLAUDE_PROJECT_DIR") or hook.get("cwd") or os.getcwd()


def session_start(hook):
    from nsit import notify, render, stale, store
    project = project_dir(hook)
    current = store.load(project)
    lines, rules, _ = stale.findings(project, current)
    if not rules and all(a == "flag" for a, *_ in lines):
        # nothing to change: say so, but write nothing, not even our folder
        return notify.hook_output("SessionStart", stale.apply(project, current), current)
    with store.update(project) as data:
        events = stale.apply(project, data)
        _, more = render.sync(project, data, (hook.get("session_id") or "")[:8])
    return notify.hook_output("SessionStart", events + more, data)


def user_prompt_submit(hook):
    from nsit import capture, notify, render, store
    if not capture.worth_asking(hook.get("prompt")):
        return None
    project = project_dir(hook)
    rules, seen = capture.extract(project, hook, store.load(project))
    if rules is None:
        return {"systemMessage": "nsit: couldn't reach the model to look for rules in this message; nothing kept"}
    if not rules:
        return None
    session = (hook.get("session_id") or "")[:8]
    with store.update(project) as data:
        events = capture.keep(project, data, rules, seen, session)
        _, more = render.sync(project, data, session)
        new = [render.line(e[1]) for e in events if e[0] == "added"]
    context = "Rules the person just set (they apply now, in this turn too):\n" + "\n".join(new)
    return notify.hook_output("UserPromptSubmit", events + more, data, context)


HANDLERS = {"SessionStart": session_start, "UserPromptSubmit": user_prompt_submit}


def main():
    try:
        data = json.load(sys.stdin)
    except ValueError:
        return 0
    event = data.get("hook_event_name", "")
    debug_log(event)
    handler = HANDLERS.get(event)
    out = handler(data) if handler else None
    if out:  # printing nothing means "no opinion"
        sys.stdout.write(json.dumps(out))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:  # fail open, see module docstring
        sys.exit(0)
