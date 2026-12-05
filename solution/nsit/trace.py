"""trace.py: one line per hook call in .claude/nsit/trace.log, so a hook that failed open can still be seen.

    2026-12-05T20:41:04Z abcd1234 PreToolUse deny 312ms
    2026-12-05T20:40:37Z abcd1234 UserPromptSubmit parked 25034ms model timeout

Only the event, the outcome, the time it took and a fixed word for why we failed open (model timeout, model missing,
model error, no python, timeout, exception: <class>). Never prompt text, paths outside the project, or values.
A project where we keep nothing gets a trace only when a hook failed open. Capped at CAP bytes; ignored by git."""
import os
import time

CAP = 64 * 1024
NAME = "trace.log"
_notes = []


def note(reason):
    """Why this call failed open, in a fixed word or two (never text from outside)."""
    if reason not in _notes:
        _notes.append(reason)


def outcome(event, out):
    """What this call did, from the hook output we return."""
    out = out or {}
    spec = out.get("hookSpecificOutput") or {}
    if spec.get("permissionDecision") == "deny":
        return "deny"
    if event == "UserPromptSubmit" and any(n.startswith("model") for n in _notes):
        return "parked"
    if spec.get("additionalContext"):
        return "context"
    return "message" if out.get("systemMessage") else "silent"


def write(project, session, event, result, ms):
    """Append one line; never raises."""
    try:
        folder = os.path.join(project, ".claude", "nsit")
        if not os.path.isdir(folder) and result != "failed-open":  # a model failure is said at SessionStart
            return
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, NAME)
        _ignored(folder)
        safe = "".join(c for c in str(session or "")[:8] if c.isalnum()).lower()
        line = "%s %s %s %s %dms%s\n" % (time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), safe,
                                          "".join(c for c in str(event) if c.isalnum())[:40] or "unknown", result,
                                          ms, (" " + "; ".join(_notes)) if _notes else "")
        if os.path.exists(path) and os.path.getsize(path) + len(line) > CAP:
            with open(path, encoding="utf-8", errors="replace") as f:
                keep = f.read()[-CAP // 2:]
            keep = keep[keep.find("\n") + 1:]
            with open(path, "w", encoding="utf-8") as f:
                f.write(keep)
        with open(path, "a", encoding="utf-8") as f:
            f.write(line)
    except (OSError, ValueError):
        pass


def _ignored(folder):
    ignore = os.path.join(folder, ".gitignore")
    try:
        with open(ignore, encoding="utf-8") as f:
            have = f.read().split()
    except OSError:
        have = []
    if NAME not in have:
        with open(ignore, "a", encoding="utf-8") as f:
            f.write(NAME + "\n")
