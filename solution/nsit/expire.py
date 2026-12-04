"""Expiry: a rule ends when its condition is met ("until the redesign is merged").

Checked at SessionStart for every rule, and at PreToolUse for a rule about to block (so a
merge in the middle of a session lifts the block at once). No model.

  branch-merged  the branch's tip is in the default branch (origin/HEAD, else main or master,
                 else HEAD). Not while you are on that branch. A branch is only called merged
                 once we have seen it unmerged, or when its tip came in through a merge commit,
                 so a new branch with no commits of its own doesn't end the rule. Its tip is
                 remembered, so a branch deleted after merging still counts.
  tag            the tag exists ("until 2.0 ships").
  file-exists    the path exists; file-absent: it doesn't.
  date           that day has come.
Without git, branch and tag rules wait (they are never ended on a guess).
"""
import os
import subprocess

from nsit import store


def _git(project, *args):
    try:
        out = subprocess.run(["git", "-C", project] + list(args), capture_output=True, text=True, timeout=5,
                             env=dict(os.environ, GIT_OPTIONAL_LOCKS="0"))
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout.strip() if out.returncode == 0 else None


def _sha(project, ref):
    return _git(project, "rev-parse", "-q", "--verify", ref + "^{commit}")


def default_branch(project):
    head = _git(project, "symbolic-ref", "-q", "--short", "refs/remotes/origin/HEAD")
    for ref in [head, "main", "master", "origin/main", "origin/master"]:
        if ref and _sha(project, ref):
            return ref
    return "HEAD"


def _branch(project, rule):
    """(why it ended or None, until fields to remember)."""
    until = rule["until"]
    name = until["value"]
    if _git(project, "branch", "--show-current") == name:
        return None, {}
    tip = _sha(project, name) or _sha(project, "origin/" + name) or until.get("tip")
    if not tip:
        return None, {}
    target = default_branch(project)
    merged = _git(project, "merge-base", "--is-ancestor", tip, target) is not None
    remember = {"tip": tip} if tip != until.get("tip") else {}
    if not merged:
        return None, dict(remember, seen_unmerged=True) if not until.get("seen_unmerged") else remember
    first_parents = (_git(project, "rev-list", "--first-parent", target) or "").split()
    if not until.get("seen_unmerged") and tip in first_parents:
        return None, remember  # contained, but never seen apart nor merged in: likely just created
    into = target if target != "HEAD" else (_git(project, "branch", "--show-current") or "HEAD")
    return "branch %s was merged into %s (%s)" % (name, into, tip[:7]), remember


def check(project, rule, today=None):
    """(why the rule's condition is met or None, until fields to remember)."""
    until = rule.get("until") or {}
    kind, value = until.get("kind"), until.get("value") or ""
    if kind == "branch-merged" and value:
        return _branch(project, rule)
    if kind == "tag" and value and _sha(project, "refs/tags/" + value):
        return "tag %s exists" % value, {}
    if kind == "file-exists" and value and os.path.exists(os.path.join(project, value)):
        return "%s now exists" % value, {}
    if kind == "file-absent" and value and not os.path.exists(os.path.join(project, value)):
        return "%s is gone" % value, {}
    if kind == "date" and value and (today or store.today()) >= value:
        return "%s has come" % value, {}
    return None, {}


def due(project, data, today=None):
    """[(rule, why or None, fields to remember)] for active rules where something is to do."""
    out = []
    for r in store.active(data):
        why, remember = check(project, r, today)
        if why or remember:
            out.append((r, why, remember))
    return out


def apply(project, data, today=None):
    """End the rules whose condition is met; remember what was seen. Returns events."""
    events = []
    for r, why, remember in due(project, data, today):
        r["until"].update(remember)
        if why and store.end(data, r["id"], why, today):
            events.append(("ended", r, why))
    return events
