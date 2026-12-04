"""Learn from what went wrong: a command fails, something else works after it, and the next
session uses what worked instead of failing the same way.

At the end of each turn (Stop) the transcript's new Bash calls are read in order:
  - a failed call (or one that exited 0 but printed a clear error line, as `x | tail` hides the
    exit code) is a case when calls worked in the next few calls or its error names something
    ("Use ./tools/check instead"): the model is asked whether it is a lasting lesson and picks the
    fix among those; code checks the fix is one of them and that the "failing" pattern matches the
    failed command and not the fix;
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

from nsit import capture, redact, store, untrusted

WINDOW = 5            # calls after a failure that may hold its fix
KEEPS_FAILING = 3     # failures without a fix before it becomes an instruction
SESSIONS = 2          # ... seen in at least this many sessions
# A call refused by a PreToolUse hook (ours or another plugin's) never ran: not a failure to learn from.
DENIED = re.compile(r"PreToolUse:\w+ hook|^nsit: blocked|hook (?:error|denied|blocked)", re.M)

SYSTEM = untrusted.NOTE + """You look at shell commands that failed in a project. Each numbered case has the failed command, its
error, the commands that worked in the next few calls, and what the error itself names. Decide whether a case teaches
something that will matter next time in this project: a different tool, flag, path, script, order or setup (e.g.
"npm test" fails because the project uses pnpm, "python" is missing and "python3" works, a script was removed and
the error says what replaces it). Skip typos, one-off mistakes and failures fixed by editing code. For each lesson:
- case: its number
- fix: the command that works instead, copied from that case's "worked" or "named" list
- text: one short imperative line that stands alone ("Run tests with `pnpm test`, not `npm test`.")
- why: why the failing form fails here, short, from the error
- failed_pattern: a regex that matches the failing command form and not the fix
Return {"lessons": []} when there is nothing lasting. Never copy secrets."""
SCHEMA = {"type": "object", "properties": {"lessons": {"type": "array", "items": {
    "type": "object", "properties": {"case": {"type": "integer"}, "fix": {"type": "string"},
                                     "text": {"type": "string"}, "why": {"type": "string"},
                                     "failed_pattern": {"type": "string"}},
    "required": ["case", "fix", "text", "why", "failed_pattern"]}}}, "required": ["lessons"]}
MAX_CASES = 8
# A clear error line in the output of a call that exited 0 (`./run-tests.sh | tail` hides the exit code):
# a failure candidate for the model, never counted towards keeps-failing on its own.
CLEAR_ERROR = re.compile(r"(?im)^\s*(?:error|fatal|E)(?:\[\w+\])?:\s|^\s*\w*Error:\s|No module named |command not found|"
                         r"No such file or directory|^Traceback \(most recent call last\)|is not recognized as")
HINT = re.compile(r"(?i)\b(use|try|run|instead|see|did you mean|replaced by|moved to|renamed)\b")
NAMED = re.compile(r"`([^`]{2,80})`|'([^'\s]{2,80})'|\"([^\"\s]{2,80})\"|((?:\./|\.\./|~/)?[\w.-]+/[\w./-]+)")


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
    """Bash calls in the transcript from line `start`: ([(command, ok, output)], lines read).
    ok is None for a call that exited 0 but printed a clear error line."""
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
                ok = not x.get("is_error")
                out.append((cmd, None if ok and CLEAR_ERROR.search(text) else ok, text))
    return out, len(lines)


def signature(command):
    """What makes two failures "the same command": its first three words, without env assignments."""
    words = [w for w in command.split() if not re.match(r"^\w+=", w)]
    return " ".join(words[:3])


def named(output, project=None):
    """What an error points at ("Use ./tools/check instead", "did you mean `pnpm`?"), scrubbed."""
    out = []
    for line in str(output or "").splitlines():
        if not HINT.search(line):
            continue
        for m in NAMED.finditer(line):
            n = redact.scrub(next(g for g in m.groups() if g).rstrip(".,;:"), project)
            if n and n not in out:
                out.append(n)
    return out[:5]


NOISE = [r"\s*2>&1", r"\s*\|\s*(?:tail|head)\b[^|;&]*", r"\s*(?:;|&&)\s*echo\b.*$", r"^\s*cd\s+\S+\s*&&\s*"]


def clean_command(command):
    """The command as a person would type it: no `| tail`, `| head`, `2>&1`, trailing echo or leading cd.
    None when it can't be shown whole (cut off, several lines, too long)."""
    c = command or ""
    if "…" in c or "..." in c:
        return None
    for pattern in NOISE:
        c = re.sub(pattern, "", c)
    c = " ".join(c.split())
    if not c or "\n" in (command or "").strip() or len(c) > 100:
        return None
    return c


def restates(why, text):
    """A why that mostly repeats the rule's own words says nothing about why."""
    mine = set(re.findall(r"\w{4,}", (why or "").lower())) - untrusted.COMMON
    theirs = set(re.findall(r"\w{4,}", (text or "").lower()))
    return not mine or len(mine & theirs) >= 0.7 * len(mine)


def pairs(seq, project=None):
    """[(failed command, error summary, [commands that worked in the next calls], [what the error names])]:
    the model picks the fix among them, so a fix sharing no words with the failure is still found."""
    out = []
    for i, (cmd, ok, output) in enumerate(seq):
        if ok:
            continue
        mine = clean_command(redact.scrub(cmd, project))
        if mine is None:
            continue
        worked = []
        for c, good, _ in seq[i + 1:i + 1 + WINDOW]:
            c = clean_command(redact.scrub(c, project))
            if good and c and c != mine and c not in worked:
                worked.append(c)
        names = named(output, project)
        if worked or names:
            out.append((mine, summary(output, project), worked, names))
    return out[-MAX_CASES:]


def lesson_rule(raw, failed, error, worked, names=(), session=""):
    """A model lesson as a rule for store.add, or None when it doesn't hold up: the fix must be one of the
    candidates, and the pattern must match the failed command and not the fix."""
    if not isinstance(raw, dict):
        return None
    text = " ".join(str(raw.get("text") or "").split())
    fix = " ".join(str(raw.get("fix") or "").split())
    pattern = str(raw.get("failed_pattern") or "")
    if not text or len(text) > 200 or not fix:
        return None
    ran = fix in worked
    if not ran and not any(fix == n or fix in n or n in fix for n in names):
        return None
    try:
        ok = bool(pattern) and re.search(pattern, failed) and not re.search(pattern, fix)
    except re.error:
        ok = False
    why = " ".join(str(raw.get("why") or "").split())
    if restates(why, text):
        return None  # "use X, not Y" is no reason: look() asks once more
    return {"text": text, "session": session, "source": "failure", "by": "learned from a failure",
            "why": "%s (learned: `%s` failed, %s; `%s` %s)" % (why, failed, error, fix,
                                                             "worked" if ran else "named in the error"),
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
        if ok is None:
            continue  # only looked like a failure: the model may learn from it, the count doesn't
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


def _lessons(answer, found, session):
    """(rules that hold up, case numbers whose why only restated the rule)."""
    rules, vague = [], []
    for raw in answer:
        case = raw.get("case") if isinstance(raw, dict) else None
        if not (isinstance(case, int) and 1 <= case <= len(found)):
            continue
        f, e, w, n = found[case - 1]
        r = lesson_rule(raw, f, e, w, n, session=session)
        if r is None and restates(raw.get("why"), raw.get("text")):
            vague.append(case)
        elif r and r["block"] and not untrusted.ungrounded(r["text"], " ".join([f, e] + w + n)):
            rules.append(r)
    return rules, vague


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
        text = "\n\n".join("Case %d\n%s" % (i + 1, untrusted.fence(
            "case", "Failed: %s\nError: %s\nWorked after it: %s\nNamed in the error: %s"
            % (f, e, " | ".join(w) or "-", " | ".join(n) or "-"))) for i, (f, e, w, n) in enumerate(found))
        answer = capture.ask_model(text, project, SYSTEM, SCHEMA, "lessons") or []
        kept, vague = _lessons(answer, found, session)
        if vague:  # once more, for the lessons whose why only restated the rule
            again = capture.ask_model(text + "\n\nFor case(s) %s your why only restated the rule. Say why the failing "
                                      "form fails here, from its error." % ", ".join(map(str, vague)),
                                      project, SYSTEM, SCHEMA, "lessons") or []
            kept += _lessons([a for a in again if isinstance(a, dict) and a.get("case") in vague], found, session)[0]
        rules += kept
    fixed = {signature(f) for f, _, _, _ in found}
    for sig, error, n, sessions in keeps_failing(project, seq, session):
        if sig not in fixed:
            rules.append(instruction(sig, error, n, sessions, session))
    return rules
