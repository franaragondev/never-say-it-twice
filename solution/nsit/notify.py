"""One line in the session for everything the plugin keeps, replaces, ends or removes.

Nothing happens silently: the person sees each change as it happens (the hook's
systemMessage) and Claude gets the same lines as context, so it can mention or undo them.

  nsit: kept "Leave pages/pricing.html alone." -> .claude/rules/nsit-pages-pricing-html.md (undo: /nsit:forget r1)
  nsit: replaced r2 with "Use bun." -> CLAUDE.md (undo: /nsit:forget r4)
  nsit: ended r1 "Leave pages/pricing.html alone." (branch redesign merged) -> history in .claude/nsit/RULES.md
  nsit: took your edit to r2 in CLAUDE.md
  nsit: removed your CLAUDE.md line "Run tests with `npm test`." (contradicted by r4) -> kept in .claude/nsit/RULES.md
"""
FORGET = "/nsit:forget"
INDEX = ".claude/nsit/RULES.md"
CONTEXT_EVENTS = ("SessionStart", "UserPromptSubmit", "PreToolUse", "PostToolUse", "PostToolUseFailure")


def _short(text, width=70):
    text = " ".join(str(text or "").split())
    return text if len(text) <= width else text[: width - 1].rstrip() + "…"


def place(rule, data):
    """Where the rule now lives, as the person would look for it."""
    for rel, rec in sorted((data.get("rendered") or {}).items()):
        if rule["id"] in rec.get("ids", []):
            return rel
    if rule["where"]["commands"]:
        return "before `%s`" % "`, `".join(rule["where"]["commands"])
    return INDEX


def line(event, data):
    """The notice for one event: ("added" | "edited" | "ended", rule, detail) or ("retired", record)."""
    kind = event[0]
    if kind == "retired":
        rec = event[1]
        return 'nsit: removed your %s line "%s" (%s) -> kept in %s' % (
            rec["file"], _short(rec["line"].lstrip("-*+ ")), _short(rec["reason"], 50), INDEX)
    rule, detail = event[1], event[2] if len(event) > 2 else ""
    if kind == "added" and rule.get("replaces"):
        return 'nsit: replaced %s with "%s" -> %s (undo: %s %s)' % (
            rule["replaces"], _short(rule["text"]), place(rule, data), FORGET, rule["id"])
    if kind == "added":
        return 'nsit: kept "%s" -> %s (undo: %s %s)' % (_short(rule["text"]), place(rule, data), FORGET, rule["id"])
    if kind == "edited":
        return "nsit: took your edit to %s in %s" % (rule["id"], detail)
    if kind == "ended":
        return 'nsit: ended %s "%s" (%s) -> history in %s' % (
            rule["id"], _short(rule["text"]), _short(detail or rule.get("ended", {}).get("reason"), 50), INDEX)
    return ""


def hook_output(event_name, events, data, context=""):
    """The hook's JSON answer: notices for the person, the same plus any context for Claude.
    None when there is nothing to say (the hook then prints nothing)."""
    notices = [n for n in (line(e, data) for e in events) if n]
    out = {}
    if notices:
        out["systemMessage"] = "\n".join(notices)
    extra = "\n".join(x for x in (context, "\n".join(notices)) if x)
    if extra and event_name in CONTEXT_EVENTS:
        out["hookSpecificOutput"] = {"hookEventName": event_name, "additionalContext": extra}
    return out or None
