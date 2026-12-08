"""Learn from what went wrong: a command fails, something else works after it, and the next
session uses what worked instead of failing the same way.

At the end of each turn (Stop) the transcript's new Bash calls are read in order:
  - a failed call (or one that exited 0 but printed a clear error line, as `x | tail` hides the
    exit code; a call with a pipe is read from its output and a printed PIPESTATUS only) is a case when calls worked in the next few calls, or other parts of the same call ran
    (`./broken; ./works`: the part the error names failed, the others are candidates), or its error names something
    ("Use ./tools/check instead"): the model is asked whether it is a lasting lesson and picks the
    fix among those; code checks the fix is one of them and that the "failing" pattern matches the
    failed command and not the fix;
  - a lesson becomes a project-wide rule (so the next session sees it in CLAUDE.md), with why
    and where it came from, and the failing form as an advise-level block pattern: run again,
    it climbs the ladder like any rule;
  - a command that keeps failing with no fix found (3 times, in 2 sessions or more) becomes an
    instruction on its own: "`X` keeps failing here (...): find out why before running it again".
Only a one-line summary of an error is kept, scrubbed of secrets; raw stderr is never kept.
How far this session's transcript was read lives in a per-user temp folder (per session id); the failure counts
live in the project, git-ignored.
"""
import hashlib
import json
import os
import re
import tempfile

from nsit import block, capture, claudemd, fsutil, redact, store, trace, untrusted

WINDOW = 5            # calls after a failure that may hold its fix
KEEPS_FAILING = 3     # failures without a fix before it becomes an instruction
SESSIONS = 2          # ... seen in at least this many sessions
# A call refused by a PreToolUse hook (ours or another plugin's), or by the permission system (manual mode with
# nobody to approve, the person saying no), never ran: not a failure to learn from, nor to count as "keeps failing".
DENIED = re.compile(r"PreToolUse:\w+ hook|^nsit: blocked|hook (?:error|denied|blocked)|"
                    r"^This (?:Bash )?command (?:contains multiple operations\. The following parts? requires? approval|"
                    r"requires approval)|^Claude requested permissions? to .* but you haven't granted it yet|"
                    r"^The user doesn't want to proceed with this tool use|^Permission to use \w+ (?:has been|was) denied", re.M)

SYSTEM = untrusted.NOTE + """You look at shell commands that failed in a project. Each numbered case has the failed command, its
error, the commands that worked in the next few calls, and what the error itself names. Decide whether a case teaches
something that will matter next time in this project: a different tool, flag, path, script, order or setup (e.g.
"npm test" fails because the project uses pnpm, "python" is missing and "python3" works, a script was removed and
the error says what replaces it, a command their CLAUDE.md gives that fails for a reason the agent can't fix here
(gone, legacy, access revoked) while another command did the same job). Skip typos, one-off mistakes and failures
fixed by editing code. For each lesson:
- case: its number
- fix: the command that works instead, copied from that case's "worked" or "named" list
- text: one short imperative line that stands alone, under 90 characters ("Run tests with `pnpm test`, not `npm test`.")
- why: why the failing form fails here, short, from the error
- failed_pattern: a regex that matches the failing command form and not the fix
- replaces_line: the L number of the person's CLAUDE.md line that tells to use the failing form (that line is what
  is wrong now), else 0
Return {"lessons": []} when there is nothing lasting. Never copy secrets."""
SCHEMA = {"type": "object", "properties": {"lessons": {"type": "array", "items": {
    "type": "object", "properties": {"case": {"type": "integer"}, "fix": {"type": "string"},
                                     "text": {"type": "string"}, "why": {"type": "string"},
                                     "failed_pattern": {"type": "string"}, "replaces_line": {"type": "integer"}},
    "required": ["case", "fix", "text", "why", "failed_pattern", "replaces_line"]}}}, "required": ["lessons"]}
MAX_CASES = 8
# A clear error line in the output of a call that exited 0 (`./run-tests.sh | tail` hides the exit code):
# a failure candidate for the model, never counted towards keeps-failing on its own.
# A line that says something went wrong, even when the call exited 0 (a `cmd; echo done`, a `| tail`, a script
# that swallows its exit code). Wide on purpose: haiku still decides whether there is a lesson, so recall over
# precision. Case-insensitive, whole words, so "errors: 0" or "0 failed" don't count on their own.
CLEAR_ERROR = re.compile(r"(?im)^.*(?<!\b0 )(?<!\bno )\b(?:error|errors|failed|failure|failures|fail|failing|fatal|abort|"
                         r"aborted|aborting|unauthori[sz]ed|denied|not found|traceback|command not found|"
                         r"no such file or directory|no module named|is not recognized as)\b(?!\s*[:=]?\s*0\b)|"
                         r"\bnon[- ]zero exit|\bexit(?:ed)?(?: code| status| with)?\s*[=:]?\s*[1-9]\d*\b|"
                         # exit codes a command prints itself: `echo "rc=$?"`, `echo PIPESTATUS: ${PIPESTATUS[@]}`
                         r"\b(?:rc|returncode|return code|exit_?code)\s*[=:]\s*[1-9]|\breturned [1-9]\d*\b|"
                         r"\bpipestatus\b\S*\s*[=:]?\s*\(?[\d ]*[1-9]|"
                         # npm/pnpm, an exception class (AssertionError), a test runner's cross
                         r"(?-i:\bERR!|\bERR_[A-Z][A-Z_]+|\b[A-Z]\w*(?:Error|Exception)\b)|[✗✘✖❌]")
# What these print is a file's content, not a result: an "error" in it is no failure.
READERS = {"cat", "less", "more", "head", "tail", "grep", "rg", "awk", "ls", "find", "wc", "diff", "cd", "echo",
           "printf", "pwd", "true", "test", "[", "[[", "read", "sort", "uniq", "tr", "cut", "file", "stat", "which"}
RUNNERS = {"sh", "bash", "zsh", "python", "python3", "node", "npx", "ruby", "perl", "env", "sudo", "exec"}
GIT_READERS = {"show", "log", "diff", "blame", "grep", "status", "ls-files", "rev-parse"}


SHELL_WORDS = {"do", "then", "else", "elif", "if", "while", "until", "!", "{", "time"}  # read past: the command follows
SHELL_ENDS = {"done", "fi", "esac", "}"}


def read_only(command):
    """Every simple command in the line only reads (split as blocking splits it): `cat a && ./run.sh` doesn't.
    The shell's own words are no command: `for f in *.py; do cat "$f"; done` only reads, `...; done > all.txt` doesn't."""
    segs = block._segments(command)
    for seg in segs:
        writes = any(t in (">", ">>") and seg[i + 1:i + 2] != ["/dev/null"] for i, t in enumerate(seg))
        while seg and seg[0] in SHELL_WORDS:
            seg = seg[1:]
        if not seg or seg[0] == "for" or (seg[0] in SHELL_ENDS and not writes):
            continue  # a loop's list: what it runs is in its body, and a $(...) in it is split apart
        name = os.path.basename(seg[0])
        ok = (name in READERS or (name == "sed" and "-n" in seg) or
              (name == "git" and len(seg) > 1 and seg[1] in GIT_READERS))
        writes = any(t in (">", ">>") and seg[i + 1:i + 2] != ["/dev/null"] for i, t in enumerate(seg))
        if not ok or writes or (name == "find" and any(
                t in ("-exec", "-execdir", "-delete", "-ok") for t in seg)):
            return False
    return bool(segs)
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
    value = redact.drop_secrets(value)  # outside the project, but kept all the same
    tmp = "%s.%d" % (path, os.getpid())
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(value, f)
    os.replace(tmp, path)


PRINTERS = {"cat", "head", "tail", "less", "more", "nl", "bat"}  # what they print is a file, as it is


def echoed(command, project=None):
    """Output lines that are no result of the call: the command itself, echoed back (`+ x`, `$ x`), and every line of a
    file a reader in the same call printed (`cat run-tests.sh && ./run-tests.sh`: the script's source is not its error)."""
    lines, segs = set(), block._segments(command or "")
    if command:
        lines |= {" ".join(command.split())} | {" ".join(seg) for seg in segs}
    root = os.path.realpath(project) if project else None
    for seg in segs if root else []:
        name, args = os.path.basename(seg[0]), [a for a in seg[1:] if not a.startswith("-")]
        if name == "sed" and "-n" in seg:
            args = args[1:]  # its first word is the script
        elif name not in PRINTERS:
            continue
        for a in args:
            path = os.path.realpath(os.path.join(root, a))
            if not path.startswith(root + os.sep) or not os.path.isfile(path) or os.path.getsize(path) > 512 * 1024:
                continue
            try:
                with open(path, encoding="utf-8", errors="replace") as f:
                    lines |= {l.strip() for l in f if l.strip()}
            except OSError:
                continue
    return lines


def summary(output, project=None, command=None):
    """One scrubbed line saying what went wrong: never the raw output, never a line that is the command itself or a
    file's source printed in the same call."""
    shown = echoed(command, project)
    lines = [l.strip() for l in str(output or "").splitlines() if l.strip() and not l.startswith("Exit code") and
             l.strip() not in shown and " ".join(re.sub(r"^[$+>]+\s+", "", l.strip()).split()) not in shown]
    picked = [l for l in lines if CLEAR_ERROR.search(l) or re.search(
        r"(?i)error|not found|no such|cannot|can't|denied|missing|fail|unknown|invalid|refus|abort|unauthori", l)]
    pick = " / ".join(picked[:3]) or (lines[0] if lines else "")  # a few lines: "401" alone reads as a one-off
    code = re.match(r"Exit code (\d+)", str(output or ""))
    text = safe_command(" ".join(pick.split()), project)[:240]  # an error may echo the URL or the command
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
                if not read_only(cmd) and PIPE.search(cmd):
                    out.append((cmd, piped(cmd, text, ok), text))
                    continue
                hidden = ok and not read_only(cmd) and CLEAR_ERROR.search(text)
                out.append((cmd, None if hidden else ok, text))
    return out, len(lines)


PIPE = re.compile(r"(?<!\|)\|(?![|&])")


def piped(cmd, text, ok):
    """How a call with a pipe went, from what it printed, not from its last exit code: `x | tail` exits with
    tail's code, and `x | tail; git diff --quiet` with git's. A printed PIPESTATUS with a non-zero, or an error
    line, is a failure (None when the call exited 0); a call that printed something and neither is a success."""
    body = re.sub(r"^Exit code \d+\s*", "", str(text or ""))
    status = pipestatus(cmd, body)
    if (status and any(status)) or CLEAR_ERROR.search(body):
        return None if ok else False
    return True if body.strip() else ok


def pipestatus(cmd, body):
    """The last PIPESTATUS the call printed ([125, 0]), when it printed one: `echo "${PIPESTATUS[@]}"`."""
    if "PIPESTATUS" not in cmd:
        return None
    found = re.findall(r"(?im)^\s*(?:pipestatus\S*\s*[=:]?\s*)?\(?((?:\d+\s+)+\d+)\)?\s*$", body)
    return [int(n) for n in found[-1].split()] if found else None


def signature(command):
    """What makes two failures "the same command": the first three words of its first real part (a leading `cd X &&`,
    what follows `;`, `&&`, `||` or `|`, env assignments and redirections left out), so a record and its lesson agree."""
    parts = [p for p in re.split(r"\s*(?:&&|\|\||;|\|)\s*", command or "") if p.strip()]
    parts = [p for p in parts if not re.match(r"^\s*cd(?:\s|$)", p)] or parts
    words = [w for w in (parts[0] if parts else "").split() if not re.match(r"^(?:\w+=|\d*[<>])", w)]
    return " ".join(words[:3])


def _described(sig, c):
    """A record that waits for its fix says why it is kept, where it came from and where it applies, like any entry."""
    sessions = c.get("sessions") or []
    return dict({"why": "kept until a fix for it is seen; then a lesson replaces it (failed %d×, no fix yet)" % c["n"],
                 "source": "the failed `%s`, session%s %s, %s" % (sig, "s" if len(sessions) > 1 else "",
                                                                 ", ".join(sessions), c.get("date") or store.today()),
                 "where": "`%s` in this repo" % sig},
                **{k: v for k, v in c.items() if k not in ("why", "source", "where")})


def named(output, project=None):
    """What an error points at ("Use ./tools/check instead", "did you mean `pnpm`?"), scrubbed."""
    out = []
    for line in str(output or "").splitlines():
        if not HINT.search(line):
            continue
        for m in NAMED.finditer(line):
            n = safe_command(next(g for g in m.groups() if g).rstrip(".,;:"), project)
            if n and n not in out:
                out.append(n)
    return out[:5]


NOISE = [r"\s*2>&1", r"\s*\|\s*(?:tail|head)\b[^|;&)]*", r"\s*(?:;|&&|\|\|)\s*echo\b[^;&|)]*$"]


SECRETISH = r"[A-Za-z_]*(?:PASS|PW|PWD|SECRET|KEY|TOKEN|CRED|AUTH)[A-Za-z0-9_]*"
FILE_ARG = r"(?:\.{1,2}/?|[\w./-]*\.(?:jsonc?|ya?ml|toml|[cm]?[jt]s|py|ini|cfg|conf|xml))"
SAFE = [  # (pattern, replacement): a command is never kept as typed
    (re.compile(r"(?i)\b([a-z][a-z0-9+.-]*://)[^\s'\"]*@(?=[\w.-]+(?:[:/'\"\s]|$))"), r"\1"),  # user:pass@ (/ or @ in it too)
    (re.compile(r"(?i)\b((?:https?|wss?)://[^\s'\"?#]+)[?#][^\s'\"]*"), r"\1"),           # query string, fragment
    (re.compile(r"(?i)((?:authorization|proxy-authorization|cookie|x-[\w-]*(?:key|token|secret|auth)[\w-]*)\s*:\s*)"
                r"[^'\"\n]+"), r"\1<secret>"),                                               # credential headers
    (re.compile(r"(?i)(\s--(?:password|passwd|pass|token|with-token|api-key|apikey|key|secret|user|auth|access-key|"
                r"secret-key|client-secret|private-key|credentials?)(?:=|\s+))(?!-)(?:'[^']*'|\"[^\"]*\"|\S+)"),
     r"\1<secret>"),                                                                       # --token X, --password=X
    (re.compile(r"(?i)(\b(?:mysql\w*|mariadb\w*)\b[^\n;&|]*?\s-p\s+)(?!-)(?:'[^']*'|\"[^\"]*\"|\S+)"),
     r"\1<secret>"),                                                                       # mysql -p X: always it
    (redact.DB_PASS, r"\1<secret>"),                                                   # redis-cli -a X, mongosh -p X
    (re.compile(r"(\s-u\s+)(?!-)(?!\d+(?:\s|$))(?:'[^']*'|\"[^\"]*\"|\S+)"), r"\1<secret>"),    # -u X
    # -p X (not -p 22, and not a file or "." either: `tsc -p tsconfig.json` names the project, no password)
    (re.compile(r"(\s-p\s+)(?!-)(?!\d+(?:\s|$))(?!%s(?:\s|$))(?:'[^']*'|\"[^\"]*\"|\S+)" % FILE_ARG), r"\1<secret>"),
    (re.compile(r"(\s-[up])(?=[^\s-])(?!\d+(?:\s|$))\S+"), r"\1<secret>"),                   # -uroot, -pX
    (re.compile(r"(?:(?<=^)|(?<=[\s;&|(]))(%s)=(?:'[^']*'|\"[^\"]*\"|\S+)" % SECRETISH), r"\1=<secret>"),  # TOKEN=x cmd
]


def safe_command(command, project=None):
    """The command with what it was typed with taken out: program, subcommands, flags and paths stay; the values of
    -u, -p, --password, --token, --key..., user:password@ and query strings in URLs, credential headers and secret
    env assignments become <secret> (or go), then the usual scrub. `curl -u deploy:pw https://x/y?key=k` ->
    `curl -u <secret> https://x/y`."""
    c = command or ""
    for pattern, repl in SAFE:
        c = pattern.sub(repl, " " + c)[1:]  # a leading space: a flag at the start matches like any other
    return redact.scrub(c, project)


# Claude's redirect-and-inspect habit: `x > "$TMPDIR/x.log" 2>&1; echo "exit $?"; grep -c error "$TMPDIR/x.log"`.
# Output sent to a temp file is no part of how the project does the job (the read-back parts only read: dropped
# with the readers), so the real command is `x`. A file in the project (`> docs/openapi.json`) stays.
TEMP_AT = r"(?:/tmp/|/var/|/private/|\$\{?TMPDIR\b|\$\(mktemp\b)"  # where a temp file lives, or how it is made
TEMP_VAR = re.compile(r"(?:^|(?<=[\s;&|(]))([A-Za-z_]\w*)=(['\"]?)%s[^\s;&|'\"]*\2(?=$|[\s;&|)])" % TEMP_AT)


def _out_to(target):
    """A redirect, or a `| tee`, to `target` (a regex), quoted or not."""
    return re.compile(r"\s*(?<!\S)(?:\d*>>?|&>>?)(?!&)\s*(['\"]?)%s\1|\s*\|\s*tee\b(?:\s+-a)?\s+(['\"]?)%s\2"
                      % (target, target))


TEMP_OUT = _out_to(r"%s[^\s;&|'\"]*" % TEMP_AT)


def no_temp_output(command):
    """The command without output sent to a temp file: `x > /tmp/x.log 2>&1` -> `x 2>&1`. A temp path put in a
    variable first (`LOG=$(mktemp); x > "$LOG"`) goes too, assignment and all."""
    c = command or ""
    names = [m.group(1) for m in TEMP_VAR.finditer(c)]
    c = TEMP_VAR.sub(" ", c)
    for name in names:
        c = _out_to(r"\$\{?%s\}?" % re.escape(name)).sub(" ", c)
    return TEMP_OUT.sub(" ", c)


CUT = re.compile(r"(?<!/)\.\.\.")  # a command shown cut off; Go's `./...` is a path, not a cut


def command_parts(command):
    """The parts of a call that do something, each as a person would type it: no `| tail`, `| head`, `2>&1`,
    subshell parentheses, and none of the parts that only read (`cd x`, `cat y`, `echo ----`):
    `cat a && (./run.sh 2>&1 | tail); ./b` -> [`./run.sh`, `./b`]. None when it can't be shown whole (cut off,
    several lines, a part too long)."""
    c = no_temp_output(safe_command(command or ""))
    if "…" in c or CUT.search(c) or "\n" in c.strip():
        return None
    for pattern in NOISE:
        c = re.sub(pattern, " ", c)
    if "$(" not in c:
        c = re.sub(r"(^|[\s;&|])\(\s*|\s*\)(?=$|[\s;&|])", r"\1 ", c)
    parts = [" ".join(p.split()) for p in re.split(r"\s*(?:&&|;)\s*", c) if p.strip()]
    doing = [p for p in parts if not read_only(p)] or parts
    if not doing or any(len(p) > 100 for p in doing):
        return None
    return doing


def clean_command(command):
    """The whole call as a person would type it: `cat a && (./run.sh 2>&1 | tail)` -> `./run.sh`."""
    parts = command_parts(command)
    c = " && ".join(parts or [])
    return c if c and len(c) <= 100 else None


def segments(command):
    """Every part of a call that does something and can be shown, each on its own, split outside quotes: a part
    that can't be shown (too long, cut off) is left out, not the whole call.
    `x 2>&1; echo "EXIT=$?"; python3 report.py a.csv; python3 -c "<long>"` -> [`x`, `python3 report.py a.csv`]."""
    c = no_temp_output(safe_command(command or ""))
    if "\u2026" in c:
        return []
    out, cur, quote = [], "", None
    i = 0
    while i < len(c):
        ch = c[i]
        if quote:
            quote = None if ch == quote else quote
        elif ch in "'\"":
            quote = ch
        elif c.startswith("&&", i) or ch in ";\n":
            out.append(cur)
            cur, i = "", i + (2 if ch == "&" else 1)
            continue
        cur += ch
        i += 1
    out.append(cur)
    found = []
    for p in out:
        for pattern in NOISE:
            p = re.sub(pattern, " ", p)
        if "$(" not in p:
            p = re.sub(r"(^|[\s;&|])\(\s*|\s*\)(?=$|[\s;&|])", r"\1 ", p)
        p = " ".join(p.split())
        if p and len(p) <= 100 and not CUT.search(p) and p.count("'") % 2 == 0 and p.count('"') % 2 == 0 \
                and not read_only(p) and p not in found:
            found.append(p)
    return found


def culprit(parts, output):
    """Which part of a call printed the error: the one whose script or command name the error lines mention
    (`runtests: 401 Unauthorized` -> `sh tools/runtests.sh`), else the first."""
    errors = " ".join(l for l in str(output or "").splitlines() if CLEAR_ERROR.search(l)).lower()

    def named_in_error(part):  # only what names the program: `sh tools/runtests.sh` -> runtests, not its args
        w = part.split()
        names = [x for j, x in enumerate(w) if (j == 0 and x not in RUNNERS) or "/" in x or
                 re.search(r"\.\w{1,4}$", x) or (j and w[j - 1] == "-m")]
        words = {os.path.splitext(os.path.basename(x))[0].lower() for x in names}
        return sum(1 for w in words if len(w) >= 4 and re.search(r"\b%s\b" % re.escape(w), errors))
    return max(parts, key=lambda p: (named_in_error(p), -parts.index(p)))


def says_nothing(why, text, model_text=""):
    """A lesson's why that only repeats the rule, "use X, not Y" (the error may be the why). Checked against the text
    code keeps and the model's own wording of the rule, less what it put in brackets: "(runtests.sh token revoked)"
    is a reason the why may well repeat, and that wording is thrown away anyway."""
    return restates(why, "%s %s" % (text.split(" (`")[0], re.sub(r"\([^)]*\)", " ", str(model_text or ""))))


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
        parts = command_parts(redact.scrub(cmd, project))
        if not parts:
            continue
        mine = culprit(parts, output)
        # `./broken; echo $?; ./works` in one call: the other parts are candidates too (code still checks the
        # pattern catches the failing part and spares the fix)
        worked = [p for p in parts if p != mine and not read_only(p)]
        for c, good, _ in seq[i + 1:i + 1 + WINDOW]:
            if good is False:  # plainly failed; an unclear one (a runner whose tests failed) still ran: a candidate
                continue
            c = redact.scrub(c, project)
            whole = clean_command(c)  # the call as typed, then each of its parts: one ran fine if the call did
            for w in ([whole] if whole else []) + segments(c):
                if w != mine and w not in worked and not read_only(w):  # reading a file fixes nothing
                    worked.append(w)
        names = named(output, project)
        if worked or names:
            out.append((mine, summary(output, project, cmd), worked, names))
    return out[-MAX_CASES:]


def lesson_rule(raw, failed, error, worked, names=(), session="", seen=None):
    """A model lesson as a rule for store.add, or None when it doesn't hold up: the fix must be one of the
    candidates, and the pattern must match the failed command and not the fix.
    seen: the person's numbered CLAUDE.md lines. A lesson replaces one only when the line names the failing
    command and the lesson talks about what the line does (as for a remark); the line goes to history."""
    if not isinstance(raw, dict):
        return None
    fix = bare(safe_command(" ".join(str(raw.get("fix") or "").split())))
    whole = command_parts(fix)  # the model copied the whole redirect-and-inspect chain: its real command
    if whole and len(whole) == 1:
        fix = bare(whole[0])
    pattern = str(raw.get("failed_pattern") or "")
    if not fix:
        return None
    # Code writes the text, always the same shape: it reads right at every level, a deny on Y included.
    text = lesson_text(fix, failed, error)
    ran = any(fix == bare(w) or fix in map(bare, segments(w)) for w in worked)  # `a && b` worked: so did a
    if not ran and not any(fix == n or fix in n or n in fix for n in names):
        return None
    from nsit import block  # the same matching the hook uses: a pattern it can't hit is no block
    ok = bool(pattern) and block.runs(pattern, failed) and not block.runs(pattern, fix)
    why = " ".join(str(raw.get("why") or "").split())
    if ELSEWHERE.search(fix):
        return None  # a one-off run on a temp or home path is no way the project works
    if CASES.search(why):
        return None  # "cases 2 and 3": our prompt's numbering, no reader sees it; asked once more
    if says_nothing(why, text, raw.get("text")):
        return None  # "use X, not Y" is no reason: look() asks once more
    return {"text": text, "session": session, "source": "failure", "by": "learned from a failure",
            "why": why,  # short: it is loaded every session; what happened goes to RULES.md
            "learned": "`%s` failed, %s; `%s` %s" % (failed, error, fix, "worked" if ran else "named in the error"),
            "block": {"commands": [pattern]} if ok else {}, "level": "advise",
            **_replaced(raw, failed, text, (seen or {}))}


OUTPUT_TO = re.compile(r"\s*(?<!\S)(?:\d*>>?|&>>?)(?!&)\s*[^\s;&|]+|\s*\|\s*tee\b(?:\s+-a)?\s+[^\s;&|]+|"
                       r"\s*(?<!\S)\d*>&\d")  # a redirect starts a word: never the > of <secret>


def bare(command):
    """The command without where its output goes: `x > /tmp/out.json`, `x 2>/tmp/e`, `x | tee /tmp/o` -> `x`.
    Where output goes says nothing about how the project works, and a temp path there makes no fix a one-off."""
    return " ".join(OUTPUT_TO.sub(" ", command or "").split())


ELSEWHERE = re.compile(r"(?:^|[\s=\"'])(?:/tmp/|/var/|/private/|~/|/Users/|/home/|\$\{?TMPDIR)")
CASES = re.compile(r"(?i)\bcases? \d")


def lesson_text(fix, failed, error):
    """"Use `X`, not `Y` (`Y` fails here: 401 Unauthorized)." with the first error line, short."""
    first = re.sub(r"^exit \d+: ", "", error or "").split(" / ")[0].strip()
    if len(first) > 60:
        first = first[:59].rsplit(" ", 1)[0].rstrip(" ,;:(") + "…"
    return "Use `%s`, not `%s` (`%s` fails here%s)." % (fix, failed, failed, ": " + first if first else "")


def _replaced(raw, failed, text, seen):
    """{"replaces_line": n, "replaces_text": line} when the lesson may replace that line of theirs, else {}."""
    n = raw.get("replaces_line")
    line = seen.get(n) if isinstance(n, int) else None
    if not line or signature(failed) not in line or not claudemd.covers(
            {"text": text, "where": {"paths": [], "commands": []}}, line):
        return {}
    return {"replaces_line": n, "replaces_text": line}


FAILURES = "failures.json"


def keeps_failing(project, seq, session, date=None):
    """Count failures by signature across sessions; [(signature, error, count)] that are now due. Counted in the
    project (git-ignored), only one we already keep something in: a wiped and re-cloned project counts from zero."""
    folder = os.path.dirname(store.ledger_path(project))
    if not os.path.isdir(folder):
        return []
    path = os.path.join(folder, FAILURES)
    counts = _load(path, {})
    due = []
    for cmd, ok, output in seq:
        parts = command_parts(cmd) if ok is False else None
        # a failure is counted under the part that failed, as learn pairs it: `cat go.mod && go build` -> go build
        sig = redact.scrub(signature(culprit(parts, output) if parts else cmd), project)
        if not sig:
            continue
        if ok:
            counts.pop(sig, None)
            continue
        if ok is None:
            continue  # only looked like a failure: the model may learn from it, the count doesn't
        c = counts.setdefault(sig, {"n": 0, "sessions": [], "error": "", "date": date or store.today()})
        c["n"] += 1
        c["error"] = summary(output, project, cmd)
        if session not in c["sessions"]:
            c["sessions"].append(session)
        if c["n"] >= KEEPS_FAILING and len(c["sessions"]) >= SESSIONS and not c.get("kept"):
            c["kept"] = date or store.today()
            due.append((sig, c["error"], c["n"], len(c["sessions"])))
    fsutil.ignore(folder, FAILURES)
    _save(path, {k: _described(k, v) for k, v in counts.items() if isinstance(v, dict) and "n" in v})
    return due


def instruction(sig, error, n, sessions, session=""):
    return {"text": "`%s` keeps failing here: find out why before running it again." % sig,
            "why": "it failed %d times in %d sessions, with no fix found" % (n, sessions),
            "learned": "`%s` failed: %s" % (sig, error),
            "by": "learned from a failure", "source": "failure", "session": session,
            "block": {"commands": ["^" + re.escape(sig)]}, "level": "advise"}


def _given(failed, seen):
    """" (their CLAUDE.md L4 says to run it)" when a line of theirs names the failed command: then the
    failure is no one-off, the next session will follow that line into it again."""
    hits = [n for n, line in sorted(seen.items()) if signature(failed) in line]
    return " (their CLAUDE.md L%d says to run it: the next session will run it again)" % hits[0] if hits else ""


def _lessons(answer, found, session, seen=None):
    """(rules that hold up, case numbers whose why only restated the rule)."""
    rules, vague = [], []
    for raw in answer:
        case = raw.get("case") if isinstance(raw, dict) else None
        if not (isinstance(case, int) and 1 <= case <= len(found)):
            continue
        f, e, w, n = found[case - 1]
        r = lesson_rule(raw, f, e, w, n, session=session, seen=seen)
        fix = safe_command(" ".join(str(raw.get("fix") or "").split()))
        if r is None and ((fix and says_nothing(raw.get("why"), lesson_text(fix, f, e), raw.get("text"))) or
                          CASES.search(str(raw.get("why") or ""))):
            vague.append(case)
        elif r and not untrusted.ungrounded(r["text"], " ".join([f, e] + w + n),  # a lesson reminds: no block needed
                                                            extra=r.get("replaces_text", "")):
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
        shown, seen = claudemd.numbered(project)
        text = "\n\n".join("Case %d%s\n%s" % (i + 1, _given(f, seen), untrusted.fence(
            "case", "Failed: %s\nError: %s\nWorked after it: %s\nNamed in the error: %s"
            % (f, e, " | ".join(w) or "-", " | ".join(n) or "-"))) for i, (f, e, w, n) in enumerate(found))
        text += "\n\nThe person's CLAUDE.md lines:\n" + untrusted.fence("claudemd", shown)
        answer = capture.ask_model(text, project, SYSTEM, SCHEMA, "lessons") or []
        tried = [i + 1 for i, (_, _, w, _) in enumerate(found) if w]
        if not answer and tried:  # a failure with a command that did the job after it: asked once more, never lost
            answer = capture.ask_model(
                text + "\n\nYou returned no lesson, but in case(s) %s a command failed and another one ran fine "
                "right after it. If that one is how this project really does the job here, return its lesson; return "
                "[] only if it did something unrelated." % ", ".join(map(str, tried)),
                project, SYSTEM, SCHEMA, "lessons") or []
        kept, vague = _lessons(answer, found, session, seen)
        if vague:  # once more, for the lessons whose why only restated the rule
            again = capture.ask_model(text + "\n\nFor case(s) %s your why only restated the rule. Say why the failing "
                                      "form fails here, from its error." % ", ".join(map(str, vague)),
                                      project, SYSTEM, SCHEMA, "lessons") or []
            kept += _lessons([a for a in again if isinstance(a, dict) and a.get("case") in vague], found, session,
                             seen)[0]
        if not kept:  # an answer that keeps nothing says why, as capture does
            trace.note("drop: lesson answer empty" if not answer else "drop: no lesson held up")
        rules += kept
    fixed = {signature(f) for f, _, _, _ in found}
    for sig, error, n, sessions in keeps_failing(project, seq, session):
        if sig not in fixed:
            rules.append(instruction(sig, error, n, sessions, session))
    learned = [m.group(1) for m in (re.match(r"`([^`]+)` failed", r.get("learned") or "") for r in rules) if m]
    forget_failures(project, learned)  # a lesson now says how it works: its count would only tell it again
    return rules


def forget_failures(project, commands):
    """Drop the failure counts of these commands (a lesson was kept for them)."""
    path = os.path.join(project, ".claude", "nsit", FAILURES)
    counts = _load(path, None)
    if not commands or not isinstance(counts, dict):
        return
    sigs = {redact.scrub(signature(c), project) for c in commands}
    if sigs & set(counts):
        _save(path, {k: v for k, v in counts.items() if k not in sigs})
