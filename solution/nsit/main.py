"""Hook dispatcher: reads the hook JSON from stdin and routes it by event.

Skeleton for now: every event is a no-op. It exits 0 on any error, so a bug here
never blocks the user's session (fail open). Python 3.8+, standard library only.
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


def main():
    try:
        data = json.load(sys.stdin)
    except ValueError:
        return 0
    event = data.get("hook_event_name", "")
    debug_log(event)
    # Handlers come in later PRs. Printing nothing means "no opinion".
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:  # fail open, see module docstring
        sys.exit(0)
