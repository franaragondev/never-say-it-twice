"""Learn from what went wrong: a command fails, something else works after it, and the next
session uses what worked instead of failing the same way.

At the end of each turn (Stop) the transcript's new Bash calls are read in order:
  - a failed call followed, within a few calls, by related calls that worked is a pair: the
    model is asked whether it is a lasting lesson ("npm test fails here, pnpm test works"), and
    code checks its answer: the "failing" pattern must match the failed command and not the fix;
  - a lesson becomes a project-wide rule (so the next session sees it in CLAUDE.md), with why
    and where it came from, and the failing form as an advise-level block pattern: run again,
    it climbs the ladder like any rule;
  - a command that keeps failing with no fix found (3 times, in 2 sessions or more) becomes an
    instruction on its own: "`X` keeps failing here (...): find out why before running it again".
Only a one-line summary of an error is kept, scrubbed of secrets; raw stderr is never kept.
What was read and the failure counts live in a per-user temp folder, not in the project.
"""
import hashlib
import json
import os
import re
import tempfile

from nsit import capture, redact, store

WINDOW = 5            # calls after a failure that may hold its fix
KEEPS_FAILING = 3     # failures without a fix before it becomes an instruction
SESSIONS = 2          # ... seen in at least this many sessions
COMMON = {"cd", "ls", "cat", "echo", "head", "tail", "grep", "pwd", "true", "git", "status", "the", "and", "run",
          "then", "sudo", "env", "bash", "sh"}
# A call refused by a PreToolUse hook (ours or another plugin's) never ran: not a failure to learn from.
DENIED = re.compile(r"PreToolUse:\w+ hook|^nsit: blocked|hook (?:error|denied|blocked)", re.M)

SYSTEM = """You look at shell commands that failed in a project and what worked after them. For each pair, decide
whether it teaches something that will matter next time in this project: a different tool, flag, path, script,
order or setup (e.g. "npm test" fails because the project uses pnpm, "python" is missing and "python3" works).
Skip typos, one-off mistakes and failures fixed by editing code. For each lesson return:
- text: one short imperative line that stands alone ("Run tests with `pnpm test`, not `npm test`.")
- why: why the failing form fails here, short, from the error
- failed_pattern: a regex that matches the failing command form (and not the one that works)
Return {"lessons": []} when there is nothing lasting. Never copy secrets."""
SCHEMA = {"type": "object", "properties": {"lessons": {"type": "array", "items": {
    "type": "object", "properties": {"text": {"type": "string"}, "why": {"type": "string"},
                                     "failed_pattern": {"type": "string"}},
    "required": ["text", "why", "failed_pattern"]}}}, "required": ["lessons"]}


def _cache(project, session, name):
    folder = os.path.join(tempfile.gettempdir(), "nsit-%d" % os.getuid())
    os.makedirs(folder, mode=0o700, exist_ok=True)
    key = hashlib.sha256(os.path.realpath(project).encode("utf-8")).hexdigest()[:24]
    safe = re.sub(r"[^A-Za-z0-9_-]", "", session or "")[:64]
    return os.path.join(folder, "learn-%s-%s" % (key, name % safe if "%s" in name else name))


def _load(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def _save(path, value):
    tmp = "%s.%d" % (path, os.getpid())
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(value, f)
    os.replace(tmp, path)


def summary(output, project=None):
    """One scrubbed line saying what went wrong: never the raw output."""
    lines = [l.strip() for l in str(output or "").splitlines() if l.strip() and not l.startswith("Exit code")]
    pick = next((l for l in lines if re.search(r"(?i)error|not found|no such|cannot|can't|denied|missing|fail|"
                                               r"unknown|invalid|refus", l)), lines[0] if lines else "")
    code = re.match(r"Exit code (\d+)", str(output or ""))
    text = redact.scrub(" ".join(pick.split()), project)[:160]
    return ("exit %s: %s" % (code.group(1), text) if code else text).strip(": ")


def calls(transcript, start=0):
    """Bash calls in the transcript from line `start`: ([(command, ok, output)], lines read)."""
    try:
        with open(transcript, encoding="utf-8", errors="replace") as f:
            lines = f.readlines()
    except (OSError, TypeError):
        return [], start
    asked, out = {}, []
    for l in lines[start:]:
        try:
            e = json.loads(l)
        except ValueError:
            continue
        content = (e.get("message") or {}).get("content") if isinstance(e.get("message"), dict) else None
        for x in content if isinstance(content, list) else []:
            if not isinstance(x, dict):
                continue
            if x.get("type") == "tool_use" and x.get("name") == "Bash":
                asked[x.get("id")] = str((x.get("input") or {}).get("command") or "")
            elif x.get("type") == "tool_result" and x.get("tool_use_id") in asked:
                c = x.get("content")
                text = c if isinstance(c, str) else " ".join(
                    y.get("text", "") for y in c or [] if isinstance(y, dict))
                cmd = asked.pop(x["tool_use_id"])
                if x.get("is_error") and DENIED.search(text):
                    continue  # a hook said no: the command never ran, there is nothing to learn
                out.append((cmd, not x.get("is_error"), text))
    return out, len(lines)


def _words(command):
    return {w for w in re.findall(r"[A-Za-z0-9_.:/-]{3,}", command.lower()) if w not in COMMON}


def signature(command):
    """What makes two failures "the same command": its first three words, without env assignments."""
    words = [w for w in command.split() if not re.match(r"^\w+=", w)]
    return " ".join(words[:3])


def pairs(seq, project=None):
    """[(failed command, error summary, [later related commands that worked])]."""
    out = []
    for i, (cmd, ok, output) in enumerate(seq):
        if ok:
            continue
        mine = _words(cmd)
        fixes = [c for c, good, _ in seq[i + 1:i + 1 + WINDOW] if good and c != cmd and _words(c) & mine]
        if fixes:
            out.append((redact.scrub(cmd, project), summary(output, project), [redact.scrub(c, project) for c in fixes]))
    return out


def lesson_rule(raw, failed, error, fixes, session=""):
    """A model lesson as a rule for store.add, or None when it doesn't hold up."""
    if not isinstance(raw, dict):
        return None
    text = " ".join(str(raw.get("text") or "").split())
    pattern = str(raw.get("failed_pattern") or "")
    try:
        ok = bool(pattern) and re.search(pattern, failed) and not any(re.search(pattern, f) for f in fixes)
    except re.error:
        ok = False
    if not text or len(text) > 200:
        return None
    why = " ".join(str(raw.get("why") or "").split())
    return {"text": text, "session": session, "source": "failure", "by": "learned from a failure",
            "why": "%s (learned: `%s` failed, %s; `%s` worked)" % (why or "it failed here", failed[:80], error,
                                                                 fixes[0][:80]),
            "block": {"commands": [pattern]} if ok else {}, "level": "advise"}


def keeps_failing(project, seq, session, date=None):
    """Count failures by signature across sessions; [(signature, error, count)] that are now due."""
    path = _cache(project, session, "counts")
    counts = _load(path, {})
    due = []
    for cmd, ok, output in seq:
        sig = redact.scrub(signature(cmd), project)
        if not sig:
            continue
        if ok:
            counts.pop(sig, None)
            continue
        c = counts.setdefault(sig, {"n": 0, "sessions": [], "error": ""})
        c["n"] += 1
        c["error"] = summary(output, project)
        if session not in c["sessions"]:
            c["sessions"].append(session)
        if c["n"] >= KEEPS_FAILING and len(c["sessions"]) >= SESSIONS and not c.get("kept"):
            c["kept"] = date or store.today()
            due.append((sig, c["error"], c["n"], len(c["sessions"])))
    _save(path, counts)
    return due


def instruction(sig, error, n, sessions, session=""):
    return {"text": "`%s` keeps failing here (%s): find out why before running it again." % (sig, error[:80]),
            "why": "it failed %d times in %d sessions, with no fix found" % (n, sessions),
            "by": "learned from a failure", "source": "failure", "session": session,
            "block": {"commands": ["^" + re.escape(sig)]}, "level": "advise"}


def look(project, hook):
    """New Bash calls this turn -> rules to keep. None when there is nothing new."""
    session = (hook.get("session_id") or "")[:8]
    seen_path = _cache(project, hook.get("session_id") or "", "seen-%s")
    start = _load(seen_path, 0)
    seq, end = calls(hook.get("transcript_path"), start if isinstance(start, int) else 0)
    _save(seen_path, end)
    if not seq:
        return None
    rules = []
    found = pairs(seq, project)
    if found:
        text = "\n\n".join("Failed: %s\nError: %s\nThen worked: %s" % (f, e, " | ".join(x)) for f, e, x in found)
        answer = capture.ask_model(text, project, SYSTEM, SCHEMA, "lessons") or []
        for raw in answer:
            for f, e, x in found:
                r = lesson_rule(raw, f, e, x, session)
                if r and r["block"]:
                    rules.append(r)
                    break
    fixed = {signature(f) for f, _, _ in found}
    for sig, error, n, sessions in keeps_failing(project, seq, session):
        if sig not in fixed:
            rules.append(instruction(sig, error, n, sessions, session))
    return rules
