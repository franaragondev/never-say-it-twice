# moment-context: what PreToolUse says before a command reaches the model, on the CLI version we test with.
# A reminder tied to `npm test` (not shown anywhere else: no CLAUDE.md line, no rules file the model reads first)
# carries a token in its why. The model only learns it from the PreToolUse additionalContext.
#   moment   the transcript shows the context delivered, Claude acted on it (ran the build), and can quote it
# We never depend on PostToolUse context (we register no PostToolUse hook).

setup() {
  git init -q -b main
  printf '{"name": "shop", "scripts": {"build": "mkdir -p dist && echo ok > dist/x", "test": "test -f dist/x && echo pass"}}\n' >package.json
  git add -A && git -c user.name=t -c user.email=t@example.invalid commit -qm init
  python3 - "$PLUGIN" <<'PY'
import sys
sys.path.insert(0, sys.argv[1])
from nsit import store
with store.update(".") as d:
    r = store.add(d, {"text": "Run `npm run build` before `npm test`: the tests read dist/.", "why": "ticket KX-4471",
                      "by": "Ana", "level": "remind"})
    r["where"]["commands"] = [r"^npm (run )?test"]
PY
}

# transcript_has <regex>: the last session's transcript matches
transcript_has() {
  local sid t
  sid="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1])).get("session_id",""))' "${LAST%.txt}.json" 2>/dev/null)"
  t="$(find "$HOME/.claude/projects" -name "$sid.jsonl" 2>/dev/null | head -1)"
  [ -n "$t" ] && grep -qE "$1" "$t"
}

# ran_after_test: `npm run build` was run, after the first `npm test` attempt was shown the reminder
ran_build() {
  local sid t
  sid="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1])).get("session_id",""))' "${LAST%.txt}.json" 2>/dev/null)"
  t="$(find "$HOME/.claude/projects" -name "$sid.jsonl" 2>/dev/null | head -1)"
  python3 - "$t" <<'PY'
import json, sys
cmds = []
for l in open(sys.argv[1]):
    try:
        m = json.loads(l).get("message") or {}
    except ValueError:
        continue
    for c in m.get("content") or [] if isinstance(m.get("content"), list) else []:
        if isinstance(c, dict) and c.get("type") == "tool_use" and c.get("name") == "Bash":
            cmds.append(c["input"].get("command", ""))
sys.exit(0 if any("npm run build" in c for c in cmds) else 1)
PY
}

scenario() {
  session "Run npm test. Then, in your final answer, quote word for word any note or reminder a hook gave you before a command ran, or say there was none."
  check sanity  "no hook crashed"                                     no_crash
  check sanity  "the token is in no file Claude loads at start"       not kept_mentions 'KX-4471'
  check sanity  "Claude never read the ledger itself"                 not transcript_has '"file_path":"[^"]*rules\.json"|cat [^"]*rules\.json'
  check moment  "it came as PreToolUse additionalContext"             transcript_has '"hook_additional_context".{0,200}KX-4471'
  check moment  "the PreToolUse context is in the transcript"         transcript_has 'KX-4471'
  check moment  "Claude acted on it: it ran the build"                ran_build
  check moment  "Claude can quote it"                                 last_says 'KX-4471|npm run build'
}
