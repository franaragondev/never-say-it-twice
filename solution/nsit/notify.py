"""One line in the session for everything the plugin keeps, replaces, ends or removes.

Nothing happens silently: the person sees each change as it happens (the hook's
systemMessage) and Claude gets the same lines as context, so it can mention or undo them.

  nsit: kept "Leave pages/pricing.html alone." -> .claude/rules/nsit-pages-pricing-html.md (undo: /nsit:forget r1)
  nsit: replaced r2 with "Use bun." -> CLAUDE.md (undo: /nsit:forget r4)
  nsit: ended r1 "Leave pages/pricing.html alone." (branch redesign merged) -> history in .claude/nsit/RULES.md
  nsit: took your edit to r2 in CLAUDE.md
  nsit: removed your CLAUDE.md line "Run tests with `npm test`." (contradicted by r4) -> kept in .claude/nsit/RULES.md
  nsit: updated your CLAUDE.md line "Deploy with scripts/deploy.sh" -> "Deploy with tools/deploy.sh" (...)
  nsit: your CLAUDE.md line 9 points at something gone: `npm run lint` is no longer a script in package.json (left as is)
  nsit: r3 "Don't edit src/legacy.js by hand." follows its file: `src/legacy.js` was renamed to `src/old.js` in ab12cd3 (2026-12-01)
"""
FORGET = "/nsit:forget"
INDEX = ".claude/nsit/RULES.md"
CONTEXT_EVENTS = ("SessionStart", "UserPromptSubmit", "PreToolUse", "PostToolUse", "PostToolUseFailure")


def _short(text, width=70):
    text = " ".join(str(text or "").split())
    return text if len(text) <= width else text[: width - 1].rstrip() + "…"


def place(rule, data):
    """Where the rule now lives, as the person would look for it."""
    if rule.get("origin"):
        return "your %s line" % rule["origin"]["file"]
    moment = "before `%s`" % "`, `".join(rule["where"]["commands"]) if rule["where"]["commands"] else ""
    for rel, rec in sorted((data.get("rendered") or {}).items()):
        if rule["id"] in rec.get("ids", []):
            return "%s, and %s" % (rel, moment) if moment and not rule["where"]["paths"] else rel
    return moment or INDEX


def line(event, data):
    """The notice for one event: ("added" | "edited" | "ended", rule, detail) or ("retired", record)."""
    kind = event[0]
    if kind == "retired":
        rec = event[1]
        if rec.get("replaced_by"):  # written in its place: their section still says how
            return 'nsit: %s now stands in place of your %s line "%s" (%s) -> old line kept in %s' % (
                rec["replaced_by"], rec["file"], _short(rec["line"].lstrip("-*+ ")), _short(rec["reason"], 110), INDEX)
        return 'nsit: removed your %s line "%s" (%s) -> kept in %s' % (
            rec["file"], _short(rec["line"].lstrip("-*+ ")), _short(rec["reason"], 110), INDEX)
    if kind == "rewrote":
        rec = event[1]
        return 'nsit: updated your %s line "%s" -> "%s" (%s) -> old line kept in %s' % (
            rec["file"], _short(rec["line"].lstrip("-*+ "), 50), _short(rec["now"].lstrip("-*+ "), 50),
            _short(rec["reason"], 110), INDEX)
    if kind == "flagged":
        rec = event[1]
        return "nsit: your %s line %d is stale: %s. Nothing clearly replaces it, so it is left as you wrote it: " \
               "check before following it" % (rec["file"], rec["number"], _short(rec["reason"], 90))
    rule, detail = event[1], event[2] if len(event) > 2 else ""
    if kind == "confirmed":
        why = (rule.get("confirmed") or [{}])[-1].get("why")
        return 'nsit: your CLAUDE.md line "%s" already says this: left as you wrote it%s (undo: %s %s)' % (
            _short(rule["text"], 60), ", your reason noted in %s" % INDEX if why else "", FORGET, rule["id"])
    if kind == "tracked":
        return 'nsit: watching your CLAUDE.md line "%s": %s (undo: %s %s)' % (
            _short(rule["text"], 60), "blocked if broken" if rule["level"] == "deny"
            else "broken again and again, it gets blocked", FORGET, rule["id"])
    if kind == "blocked":
        return 'nsit: blocked an action that %s (%s "%s")' % (_short(detail, 60), rule["id"], _short(rule["text"], 60))
    if kind == "broken":
        up = event[3] if len(event) > 3 else None
        return 'nsit: %s "%s" was broken (%s, %d× now)%s' % (
            rule["id"], _short(rule["text"], 60), _short(detail, 50), rule.get("violations", 0),
            " -> now %s" % up if up else "")
    if kind == "moved":
        return 'nsit: %s "%s" follows its file: %s' % (rule["id"], _short(rule["text"], 50), _short(detail, 80))
    if kind == "added" and rule.get("replaces"):
        return 'nsit: replaced %s with "%s" -> %s (undo: %s %s)' % (
            rule["replaces"], _short(rule["text"]), place(rule, data), FORGET, rule["id"])
    if kind == "added" and rule.get("source") == "failure":
        return 'nsit: learned "%s" from a failed command -> %s (undo: %s %s)' % (
            _short(rule["text"]), place(rule, data), FORGET, rule["id"])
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
