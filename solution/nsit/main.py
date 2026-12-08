"""Hook dispatcher: reads the hook JSON from stdin and routes it by event.

SessionStart: finds lines and rules that point at things that are gone (stale.py) and fixes
them, saying so in the session.
UserPromptSubmit: keeps the rules the person states (capture.py) and says what it kept where; brings up
the soft rules the prompt touches, before Claude acts (block.at_prompt).
PreToolUse: the enforcement ladder (block.py): refuses, reminds or counts a break.
Rules end when their condition is met (expire.py): at SessionStart, and before a rule blocks.
Stop: learns from failed commands and what worked after them (learn.py).
Other events come in later PRs.
It exits 0 on any error, so a bug here never blocks the user's session (fail open).
Python 3.8+, standard library only.
"""
import json
import os
import signal
import subprocess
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
    """The session's notices, plus one line when the last model call failed: capture is off, blocking isn't."""
    from nsit import capture
    out = _session_start(hook)
    if hook.get("source") in quiet_sources():
        from nsit import quiet, store
        project = project_dir(hook)
        hush = quiet.tell(project, store.load(project))
        if hush:
            out = out or {}
            out["systemMessage"] = "\n".join(x for x in (out.get("systemMessage"), hush) if x)
    why = capture.last_failure()
    if why:
        out = out or {}
        msg = "nsit: capture is off (%s): rules already kept are still enforced" % why
        out["systemMessage"] = "\n".join(x for x in (out.get("systemMessage"), msg) if x)
    return out


def quiet_sources():
    from nsit import quiet
    return quiet.NEW


def _session_start(hook):
    from nsit import expire, notify, quiet, render, stale, store, written
    project = project_dir(hook)
    session = (hook.get("session_id") or "")[:8]
    current = store.load(project)
    quiet.session(project, current, hook.get("source"))
    lines, rules, _ = stale.findings(project, current)
    if written.due(project, current) and not os.environ.get("NSIT_REPLAY"):  # the model reads their lines in the background: startup never waits on it
        _look_later(project, hook)
    over = current.get("recovered") and not store.recovering(project, current)  # they deleted the bad ledger
    if not over and not rules and not expire.due(project, current) and not current.get("later") and \
            all(a == "flag" for a, *_ in lines) and not stale.unmarked(current, lines):
        # nothing to change: say so, but write nothing, not even our folder
        return notify.hook_output("SessionStart", stale.apply(project, current), current)
    with store.update(project) as data:
        if over:
            data.pop("recovered", None)
        events = stale.apply(project, data) + expire.apply(project, data)
        _, more = render.sync(project, data, session)
        out = notify.hook_output("SessionStart", events + more, data)
        return _said_later(data, out)


LOOK = "nsit-look"  # the background look at their CLAUDE.md lines: this same script, detached


def _look_later(project, hook):
    """Start the look in a detached process, unless one is already running."""
    from nsit import written
    mark = written.looking_file(project)
    try:
        if mark is None or time.time() - os.path.getmtime(mark) < written.LOOK_TIMEOUT + 30:
            return
    except OSError:
        pass
    try:
        with open(mark, "w", encoding="utf-8") as f:
            f.write(str(os.getpid()))
        proc = subprocess.Popen([sys.executable, "-I", os.path.abspath(__file__)], stdin=subprocess.PIPE,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True,
                                env=dict(os.environ, CLAUDE_PROJECT_DIR=project))
        proc.stdin.write(json.dumps({"hook_event_name": LOOK, "session_id": hook.get("session_id") or "",
                                     "cwd": project}).encode("utf-8"))
        proc.stdin.close()
    except OSError:
        try:
            os.remove(mark)
        except OSError:
            pass


def look(hook):
    """In the background: ask the model about their lines, apply the answer, keep the notices for the next hook."""
    from nsit import notify, render, store, written
    project = project_dir(hook)
    session = (hook.get("session_id") or "")[:8]
    try:
        current = store.load(project)
        if not written.due(project, current):
            return None
        shown, seen = written.numbered(project)
        asked = written.digest(project)
        answer = written.look_answer(project, shown, seen, timeout=written.LOOK_TIMEOUT)
        if answer is None:
            return None  # tried again next session; never said as capture being off
        answer = written.filled(project, answer, seen)
        if not answer and not written.tracked(current):
            if written.digest(project) == asked:  # never note lines the model didn't see
                written.nothing_to_watch(project)  # nothing checkable: noted in the ledger, if there is one
            return None
        with store.update(project) as data:  # the same lock every hook that writes takes
            if written.digest(project) != asked:
                return None  # their lines changed while the model read them: its numbers are stale; next session asks
            events = written.reconcile(project, data, answer, seen, session)
            _, more = render.sync(project, data, session)
            said = [notify.line(e, data) for e in events + more]
            if any(said):
                data["later"] = (data.get("later") or []) + [x for x in said if x]
    finally:
        try:
            os.remove(written.looking_file(project))
        except (OSError, TypeError):
            pass
    return None


def _said_later(data, out):
    """Add the background look's notices to this hook's answer, once (data is being saved by the caller)."""
    later = data.pop("later", None)
    if not later:
        return out
    out = dict(out or {})
    out["systemMessage"] = "\n".join([x for x in (out.get("systemMessage"),) if x] + later)
    return out


def _tell_later(project, out):
    """The same, for a hook that doesn't otherwise write the ledger."""
    from nsit import store
    if not store.load(project).get("later"):
        return out
    with store.update(project) as data:
        return _said_later(data, out)


def take_in(project, session, found, done, corrected, park=None, over=()):
    """Keep what capture found, drop the parked messages it read, park this one if the model was out of reach.
    (events, data, the lines of new rules)."""
    from nsit import block, capture, expire, quiet, render, store
    events = []
    with store.update(project) as data:
        data["pending"] = [p for p in capture.fresh_pending(data) if p not in done]
        if park is not None:
            capture.park(project, data, park, session)
        if not data["pending"]:
            del data["pending"]
        for rules, seen, s, d in found:
            events += capture.keep(project, data, rules, seen, s, d)
        if found:
            events += expire.apply(project, data)  # remembers a branch as unmerged; ends one already merged
        for rule, why in over:  # said to be over: ended, unless what capture kept already replaced it
            if store.end(data, rule["id"], why):
                events.append(("ended", store.find(data, rule["id"]), why))
        for rule, how in corrected:  # the person had to say it again: that counts as a break
            r = store.find(data, rule["id"])
            if r is not None and r.get("status") == "active":
                events.append(("broken", r, "you corrected it: " + how, block.count(data, r)))
        if events:
            _, more = render.sync(project, data, session)
            events += more
        new = [render.line(e[1]) for e in events if e[0] == "added"]
    quiet.came_up(project, [e[1].get("id") for e in events if len(e) > 1 and isinstance(e[1], dict)])  # said again
    return events, data, new


CATCH_UP = 15  # seconds a lift deny may spend reading this session's parked messages


def read_parked(project, session, deadline, only_session=False):
    """Read parked messages (the model was out of reach when they were said) until the deadline, oldest first, or
    only this session's newest. The events, [("read",)] when read with nothing to keep, [] when none was read."""
    from nsit import capture, store
    data = store.load(project)
    parked = capture.fresh_pending(data)
    if only_session:
        parked = [p for p in parked if session and p.get("session") == session][-capture.PENDING_PER_CALL:]
    found, done, corrected, over = [], [], [], []
    for p in parked:
        rules, seen, late, ended = capture.extract_all(project, p, data, deadline)
        if rules is None:
            break
        done.append(p)
        corrected += late
        over += ended or []
        if rules:
            found.append((rules, seen, p.get("session", ""), p.get("date")))
    if not done:
        return []
    return take_in(project, session, found, done, corrected, over=over)[0] or [("read",)]


def catch_up(project, session):
    """Before a deny that would lift a rule: read this session's parked messages once (the model was slow when
    they were said; the person may have just changed their mind)."""
    return read_parked(project, session, time.time() + CATCH_UP, only_session=True)


def _context(event, text):
    """Context for Claude alone (no notice for the person), or None."""
    return {"hookSpecificOutput": {"hookEventName": event, "additionalContext": text}} if text else None


LOOK_WAIT = 15  # seconds the prompt waits for a look still reading their lines (the hook's timeout is 40)


def _await_look(project, until):
    """Wait, until `until`, for the background look at their CLAUDE.md lines started at SessionStart. Without it a
    first edit can come before the rule exists, and that break is never counted (written-rule, 1 run in 3)."""
    from nsit import written
    mark = written.looking_file(project)
    while mark and time.time() < until:
        try:
            if time.time() - os.path.getmtime(mark) >= written.LOOK_TIMEOUT + 30:
                return  # left by a look that died
        except OSError:
            return  # done
        time.sleep(0.1)


def user_prompt_submit(hook):
    from nsit import block, capture, expire, notify, quiet, render, store, trace
    project = project_dir(hook)
    session = (hook.get("session_id") or "")[:8]
    start = time.time()
    _await_look(project, start + LOOK_WAIT)  # their written rules exist before Claude acts on this prompt
    current = store.load(project)
    pending = capture.fresh_pending(current)
    raw = hook.get("prompt") or ""
    hook = dict(hook, prompt=capture.typed(raw))  # only what the person typed goes on: never harness text
    why_not = "not typed" if raw.strip() and not hook["prompt"] else \
        capture.skip(hook.get("prompt"), project, hook.get("session_id") or "", current)
    ask = not why_not
    if why_not:
        trace.note("skip: " + why_not)
    # soft rules this prompt touches, before Claude acts: matched on its words, no model call
    up = []
    soft = block.at_prompt(current, hook.get("prompt") or "", up)
    quiet.came_up(project, up)
    before = ("Before you act: the person set these rules and this request touches them:\n" +
              "\n".join(soft)) if soft else ""
    if not ask and not pending and not current.get("pending"):
        return _context("UserPromptSubmit", before)
    found, failed, done, corrected = [], False, [], []
    over = []
    if ask:  # this prompt only, inside one budget: parked ones are read at Stop (or before a lift deny)
        rules, seen, corrected, over = capture.extract_all(project, hook, current, start + capture.BUDGET)
        failed = rules is None
        if failed:  # out of reach: what their words say ended still ends
            over = capture.said_over(project, current, hook["prompt"])
        if rules:
            found.append((rules, seen, session, None))
    stale = len(current.get("pending") or []) != len(pending)
    if not (found or failed or done or stale or corrected or over):
        return _context("UserPromptSubmit", before)
    events, data, new = take_in(project, session, found, done, corrected, hook if failed else None, over)
    if ask and not failed:
        capture.asked(project, hook.get("session_id") or "", hook.get("prompt"), [e[1]["id"] for e in events if e[0] == "added"])
    context = "Rules the person set (they apply now, in this turn too):\n" + "\n".join(new) if new else ""
    context = "\n\n".join(x for x in (context, before) if x)
    out = notify.hook_output("UserPromptSubmit", events, data, context) or {}
    from nsit import lint
    offers = [lint.offer(project, e[1]) for e in events if e[0] == "added" and (e[1].get("block") or {}).get("content")]
    if any(offers):  # its check can live in their linter too: proposed, never made
        out["systemMessage"] = "\n".join(x for x in [out.get("systemMessage")] + offers if x)
    # failed: parked, and read again at Stop. The person hears of it only if that fails too (see stop)
    return out or None


def pre_tool_use(hook):
    from nsit import block, expire, notify, quiet, render, store
    project = project_dir(hook)
    session = (hook.get("session_id") or "")[:8]
    data = store.load(project)
    tool, tool_input = hook.get("tool_name"), hook.get("tool_input") or {}
    decision, message, hits = block.check(project, data, tool, tool_input, hook.get("cwd"))
    ended = []
    if decision == "deny" and message.startswith(block.LIFTING):
        caught = catch_up(project, session)
        if caught:  # what they said may have ended the rule: look again, and say what was kept
            data = store.load(project)
            decision, message, hits = block.check(project, data, tool, tool_input, hook.get("cwd"))
            ended = [e for e in caught if e[0] != "read"]
    if any(expire.check(project, r)[0] for r, _ in hits):  # its condition was met mid-session
        with store.update(project) as data:
            ended = expire.apply(project, data)
            render.sync(project, data, session)
        decision, message, hits = block.check(project, data, tool, tool_input, hook.get("cwd"))
    up = block.came_up(project, data, tool, tool_input, hook.get("cwd"), hits)
    if decision == "deny":
        seen = notify.line(("blocked",) + hits[0], data) if hits else message.split(". To end")[0]

        def count():  # shown on the rule's line ("blocked 2×, last ..."): a reader sees it working
            quiet.came_up(project, up)
            if not hits:
                return
            with store.update(project) as d:
                r = store.find(d, hits[0][0]["id"])
                if r is not None:
                    r["blocked"] = r.get("blocked", 0) + 1
                    r["last_blocked"] = store.today()
                    render.sync(project, d, session)
        # main prints the deny first, then counts: a failure there is traced and never cancels it
        return {"systemMessage": seen,
                "hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                       "permissionDecisionReason": message},
                AFTER: count}
    quiet.came_up(project, up)
    if ended and not hits:
        return notify.hook_output("PreToolUse", ended, data)
    moments = block.moments(data, tool, tool_input)
    if not hits:
        return notify.hook_output("PreToolUse", [], data, "\n".join(moments)) if moments else None
    events, remind = [], list(moments)
    with store.update(project) as data:
        for rule, what in hits:
            r = store.find(data, rule["id"])
            if r is None or r.get("status") != "active":
                continue
            if r.get("part"):  # the rule forbids part of this file: touching it is no break, only the moment
                r["reminded"] = r.get("reminded", 0) + 1
                remind.append("This %s. Rule %s covers part of it: \"%s\" (why: %s; %s). Leave that part as it "
                              "is." % (what, r["id"], r["text"], r["why"], render.who(r)))
                continue
            if r["level"] == "remind":
                r["reminded"] = r.get("reminded", 0) + 1
                remind.append("This %s, which breaks rule %s: \"%s\" (why: %s; %s). Unless the person asked "
                              "for exactly this, stop and do it another way." % (what, r["id"], r["text"], r["why"],
                                                                                   render.who(r)))
            events.append(("broken", r, what, block.count(data, r)))
        render.sync(project, data, session)
    quiet.broke(project, [e[1]["id"] for e in events])  # the person may correct it at the next prompt
    return notify.hook_output("PreToolUse", ended + events, data, "\n".join(remind))


def stop(hook):
    from nsit import capture, learn, notify, render, store
    if hook.get("stop_hook_active"):
        return None
    start = time.time()
    project = project_dir(hook)
    session = (hook.get("session_id") or "")[:8]
    rules = learn.look(project, hook)
    parked = []  # what was said while the model was out of reach: read now, after the turn, with the time left
    if capture.fresh_pending(store.load(project)):
        parked = [e for e in read_parked(project, session, start + capture.BUDGET) if e[0] != "read"]
    unread = _still_parked(project, session)
    if not rules:
        out = notify.hook_output("Stop", parked, store.load(project)) if parked else None
        return _say_unread(out, unread)
    events = parked
    from nsit import claudemd
    with store.update(project) as data:
        for r in rules:
            line_no, line = r.pop("replaces_line", 0), r.pop("replaces_text", "")
            mine = {k: sorted(v) for k, v in r["block"].items() if v}
            new = next((x for x in store.active(data) if mine and {k: sorted(v) for k, v in x["block"].items() if v}
                        == mine), None)
            if new is None:
                new = store.add(data, r, None, project)
                events.append(("added", new))
            if line_no:  # their line said to use what just failed: same safeguards as a remark (retire_line checks)
                rec = claudemd.replace_line(project, data, line_no, line, "a failure showed it is wrong: %s"
                                            % new["why"].split(" (learned:")[0], new)
                if rec:
                    events.append(("retired", rec))
        if events:
            render.sync(project, data, session)
    return _say_unread(notify.hook_output("Stop", events, data), unread)


def _still_parked(project, session):
    """How many of this session's parked messages Stop couldn't read either, not said yet (each said once)."""
    from nsit import capture, store
    if not any(p.get("session") == session and not p.get("told") for p in capture.fresh_pending(store.load(project))):
        return 0
    n = 0
    with store.update(project) as data:
        for p in data.get("pending") or []:
            if p.get("session") == session and not p.get("told") and p in capture.fresh_pending(data):
                p["told"] = True
                n += 1
    return n


def _say_unread(out, n):
    """The out-of-reach notice, once the second try (at Stop) has failed too."""
    if not n:
        return out
    from nsit import capture
    msg = ("nsit: couldn't reach the model (%s); kept %d message%s to look for rules in later (pending, not applied "
           "yet)" % (capture.last_failure() or "no answer in time", n, "" if n == 1 else "s"))
    out = out or {}
    out["systemMessage"] = "\n".join(x for x in (out.get("systemMessage"), msg) if x)
    return out


def instructions_loaded(hook):
    """Claude Code loaded an instruction file. One of our rule files loading because Claude touched a file in its
    paths (or reached its folder) is the rule really coming up, read or written: quiet.py counts it. CLAUDE.md and
    whatever loads at session start say nothing about one rule. Never any output."""
    from nsit import quiet, store
    if hook.get("load_reason") not in ("path_glob_match", "nested_traversal"):
        return None
    project = project_dir(hook)
    path = hook.get("file_path") or ""
    rel = os.path.relpath(os.path.realpath(path), os.path.realpath(project)) if os.path.isabs(path) else path
    if rel == "CLAUDE.md" or rel.startswith(".."):
        return None
    quiet.came_up(project, ((store.load(project).get("rendered") or {}).get(rel) or {}).get("ids") or [])
    return None


HANDLERS = {"SessionStart": session_start, "InstructionsLoaded": instructions_loaded, "UserPromptSubmit": lambda hook: _tell_later(project_dir(hook),
                                                                                    user_prompt_submit(hook)),
            "PreToolUse": pre_tool_use, "Stop": stop, LOOK: look}


AFTER = "_after"  # a handler's bookkeeping, run once its answer is out


class _Late(Exception):
    """Raised by the alarm just before Claude Code would kill this hook."""


def _budget(event):
    """Seconds this hook may take: its timeout in hooks.json, less 2 (then we stop ourselves, and say so)."""
    try:
        with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "hooks", "hooks.json"),
                  encoding="utf-8") as f:
            spec = json.load(f)["hooks"][event]
        return max(1, int(spec[0]["hooks"][0]["timeout"]) - 2)
    except (OSError, ValueError, KeyError, IndexError, TypeError):
        return 0


def _say_recovering(hook, event, out):
    """One line when this call found the ledger unreadable, and at each SessionStart until the person decides."""
    try:
        from nsit import store
        project = project_dir(hook)
        line = store.recovering(project, store.load(project)) if store.BROKEN or event == "SessionStart" else None
    except Exception:
        return out
    if not line:
        return out
    out = dict(out or {})
    out["systemMessage"] = "\n".join(x for x in (out.get("systemMessage"), line) if x)
    return out


def _crash_log():
    if os.environ.get("NSIT_DEBUG_LOG"):  # e2e only: say what broke instead of hiding it
        import traceback
        with open(os.environ["NSIT_DEBUG_LOG"], "a", encoding="utf-8") as f:
            f.write("CRASH " + traceback.format_exc().replace("\n", "\n  ") + "\n")


def main():
    from nsit import trace
    start = time.time()
    try:
        data = json.load(sys.stdin)
    except ValueError:
        return 0
    event = data.get("hook_event_name", "") if isinstance(data, dict) else ""
    if not isinstance(data, dict):
        return 0
    debug_log(event)
    handler = HANDLERS.get(event)
    result, out, after = "silent", None, None
    budget = _budget(event)
    alarm = budget and hasattr(signal, "SIGALRM")
    if alarm:
        def late(*_):
            raise _Late()
        signal.signal(signal.SIGALRM, late)
        signal.alarm(budget)
    try:
        out = handler(data) if handler else None
        after = out.pop(AFTER, None) if isinstance(out, dict) else None
        result = trace.outcome(event, out)
    except _Late:
        result, out = "failed-open", None
        trace.note("timeout")
    except Exception as e:  # fail open, see module docstring
        result, out = "failed-open", None
        trace.note("exception: " + type(e).__name__)
        _crash_log()
    if handler:
        out = _say_recovering(data, event, out)
    if out:  # printing nothing means "no opinion"
        sys.stdout.write(json.dumps(out))
        sys.stdout.flush()
    if after:
        try:
            after()
        except (Exception, _Late) as e:
            trace.note("bookkeeping: " + type(e).__name__)
            _crash_log()
    if alarm:
        signal.alarm(0)
    if handler:
        try:
            trace.write(project_dir(data), data.get("session_id"), event, result, int((time.time() - start) * 1000))
        except Exception:
            pass
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:  # fail open, see module docstring
        if os.environ.get("NSIT_DEBUG_LOG"):  # e2e only: say what broke instead of hiding it
            import traceback
            with open(os.environ["NSIT_DEBUG_LOG"], "a", encoding="utf-8") as f:
                f.write("CRASH " + traceback.format_exc().replace("\n", "\n  ") + "\n")
        sys.exit(0)
