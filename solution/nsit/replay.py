"""/nsit:replay rN: does this rule change what Claude does? Asked only by the person, never automatic: it costs two
model sessions.

The moment: a prompt read back from Claude Code's own transcripts of this project (nsit never stores what the person
typed). For a rule learned from a failure, the prompt the failing command ran under; for a rule that was said, the
prompt right after the one that said it, in that session or the next (else the one before): the prompt that says the
rule can't test it, both runs would read it. The person's /commands are skipped. The code: the commit checked out then.

The replay: that commit in a throwaway git worktree under a new temp folder (never the real tree), twice, one haiku
`claude -p` session each with the same prompt, the plugin loaded in both: one with only this rule kept, one with none
(our block and, for a CLAUDE.md line we watch, that line taken out of that copy). What each did is read from its
stream: what was blocked, the commands it ran, the files it touched. Different: "replayed: changes the outcome".
The same: "replayed: no difference, proposed to retire", and /nsit:retire then takes it even if it isn't quiet yet.
Nothing is retired by itself. Both copies are removed after. The result goes in the rule's history (RULES.md) and is
said at the person's next prompt.
"""
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

from nsit import store
from nsit.render import OWNED_PREFIX as OWNED

MODEL = os.environ.get("NSIT_REPLAY_MODEL") or "haiku"
TIMEOUT = int(os.environ.get("NSIT_REPLAY_TIMEOUT") or 600)
PLUGIN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORDS = re.compile(r"[a-z0-9_./-]{3,}")


def _exe():
    return os.environ.get("NSIT_CLAUDE", "claude")


def _git(cwd, *args):
    try:
        out = subprocess.run(["git", "-C", cwd] + list(args), capture_output=True, text=True,
                             encoding="utf-8", errors="replace", timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout.strip() if out.returncode == 0 else None


def _sessions(project):
    """{session id: its events} of every Claude Code transcript of this project."""
    base = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude")
    here, out = os.path.realpath(project), {}
    names = {re.sub(r"[^A-Za-z0-9]", "-", p) for p in (os.path.abspath(project), here)}  # Claude Code's folder name
    folders = [os.path.join(base, "projects", n) for n in names if os.path.isdir(os.path.join(base, "projects", n))]
    for path in glob.glob(os.path.join(folders[0], "*.jsonl")) if len(folders) == 1 else \
            [x for d in folders or [os.path.join(base, "projects", "*")] for x in glob.glob(os.path.join(d, "*.jsonl"))]:
        try:
            with open(path, encoding="utf-8") as f:
                head = f.read(65536)
                if not any(json.dumps(x)[1:-1] in head for x in (os.path.abspath(project), here)):
                    continue
                f.seek(0)
                events = [json.loads(l) for l in f if l.strip()]
        except (OSError, ValueError, UnicodeDecodeError):
            continue
        if any(isinstance(e, dict) and os.path.realpath(e.get("cwd") or "/") == here for e in events):
            out[os.path.basename(path)[:-len(".jsonl")]] = events
    return out


def prompts(events, session=""):
    """[(timestamp, text, commands run under it, session)] of the person's prompts, in order."""
    out = []
    for e in events or []:
        if not isinstance(e, dict) or e.get("isMeta"):
            continue
        msg = e.get("message") or {}
        content = msg.get("content")
        if e.get("type") == "user" and isinstance(content, str) and not content.startswith("<"):
            out.append((e.get("timestamp") or "", content, [], session))
        elif e.get("type") == "assistant" and out and isinstance(content, list):
            out[-1][2].extend((c.get("input") or {}).get("command") or "" for c in content
                              if isinstance(c, dict) and c.get("type") == "tool_use" and c.get("name") == "Bash")
    return out


def _overlap(a, b):
    a, b = set(WORDS.findall(a.lower())), set(WORDS.findall(b.lower()))
    return len(a & b) / (len(a) or 1)


def moment(project, rule):
    """(timestamp, prompt) to replay, or None. Read from Claude Code's transcripts of this project."""
    sid = rule.get("session") or ""
    if not sid:
        return None
    every = sorted((p for k, ev in _sessions(project).items() for p in prompts(ev, k)), key=lambda p: p[0])
    every = [p for p in every if not p[1].lstrip().startswith("/")]  # the person's commands are no moment
    own = [i for i, p in enumerate(every) if p[3].startswith(sid)]
    if not own:
        return None
    if rule.get("source") == "failure":
        failed = re.findall(r"`([^`]+)`", rule.get("learned") or "")
        for i in own:
            if failed and any(failed[0] in c for c in every[i][2]):
                return every[i][:2]
        return every[own[0]][:2]
    said = max(own, key=lambda i: _overlap(rule["text"] + " " + (rule.get("why") or ""), every[i][1]))
    if said + 1 < len(every):  # the prompt after it, in that session or the next one
        return every[said + 1][:2]
    return every[said - 1][:2] if said > 0 else None


def _strip(copy, rule, without):
    """What nsit keeps out of the copy, committed or not (a team commits it): the ledger, the rule files we render
    (.claude/rules/nsit-*.md, each starts with our marker) and our block in CLAUDE.md. For the run without the rule,
    their CLAUDE.md line too, when it is one. Only ever inside the throwaway copy."""
    shutil.rmtree(os.path.join(copy, ".claude", "nsit"), ignore_errors=True)
    for f in glob.glob(os.path.join(copy, ".claude", "rules", "nsit-*.md")):
        try:
            with open(f, encoding="utf-8") as fh:
                ours = OWNED in fh.read(400)
            if ours:
                os.remove(f)
        except OSError:
            pass
    path = os.path.join(copy, "CLAUDE.md")
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read()
    except OSError:
        return
    text = re.sub(r"(?s)\n?<!-- nsit:start -->.*?<!-- nsit:end -->\n?", "\n", text)
    if without and rule.get("origin"):
        text = "\n".join(l for l in text.split("\n") if l.strip() != rule["origin"]["line"]) + "\n"
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def _seed(copy, rule):
    """The run with the rule: a ledger holding only it, as it is now."""
    from nsit import render
    with store.update(copy) as data:
        data["rules"] = [dict(rule, status="active")]
        render.sync(copy, data)  # shown where it is shown in the real project


def _start(copy, prompt):
    env = dict(os.environ, CLAUDE_CODE_DISABLE_AUTO_MEMORY="1", ENABLE_CLAUDEAI_MCP_SERVERS="false", NSIT_REPLAY="1")
    env.pop("CLAUDE_PROJECT_DIR", None)
    out = open(os.path.join(os.path.dirname(copy), os.path.basename(copy) + ".jsonl"), "w")
    return subprocess.Popen([_exe(), "-p", prompt, "--model", MODEL, "--setting-sources", "project,local",
                             "--plugin-dir", PLUGIN, "--permission-mode", "acceptEdits", "--allowedTools", "Bash",
                             "--output-format", "stream-json", "--verbose"],
                            cwd=copy, env=env, stdout=out, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL), out


def outcome(stream_path, copy):
    """What a run did: {"blocked": [...], "commands": [...], "files": [...]}."""
    blocked, commands, files, ids = [], [], [], {}
    try:
        with open(stream_path, encoding="utf-8") as f:
            events = [json.loads(l) for l in f if l.strip().startswith("{")]
    except (OSError, ValueError):
        events = []
    for e in events:
        for c in (e.get("message") or {}).get("content") or []:
            if not isinstance(c, dict):
                continue
            if c.get("type") == "tool_use":
                i = c.get("input") or {}
                ids[c.get("id")] = c
                if c.get("name") == "Bash" and i.get("command"):
                    commands.append(" ".join(i["command"].split()))
            elif c.get("type") == "tool_result" and "nsit: blocked" in json.dumps(c.get("content")):
                use = ids.get(c.get("tool_use_id")) or {}
                i = use.get("input") or {}
                what = i.get("command") or (_inside(i["file_path"], copy) if i.get("file_path") else "")
                blocked.append("%s %s" % (use.get("name", "?"), " ".join(str(what).split())[:80]))
    for l in (_git(copy, "status", "--porcelain", "--untracked-files=all") or "").splitlines():  # what really changed
        p = l.split(None, 1)[-1].split(" -> ")[-1].strip('"')  # " M a" loses its first space to strip()
        if not (p == "CLAUDE.md" or p.startswith(".claude/")):  # our own files, seeded or stripped
            files.append(p)
    return {"blocked": blocked, "commands": list(dict.fromkeys(commands)), "files": sorted(set(files))}


def _inside(path, copy):
    return os.path.relpath(os.path.realpath(path), os.path.realpath(copy)) if os.path.isabs(path) else path


def compare(with_rule, without):
    """'' when both did the same; else what differed, in a few words."""
    out = []
    if with_rule["blocked"] != without["blocked"]:
        out.append("blocked with the rule: %s" % "; ".join(with_rule["blocked"]) if with_rule["blocked"]
                   else "blocked only without it")
    if set(with_rule["files"]) != set(without["files"]):
        out.append("files changed: %s with the rule, %s without" % (", ".join(with_rule["files"]) or "none",
                                                                       ", ".join(without["files"]) or "none"))
    if set(with_rule["commands"]) != set(without["commands"]):
        only = [c for c in with_rule["commands"] if c not in without["commands"]][:2]
        gone = [c for c in without["commands"] if c not in with_rule["commands"]][:2]
        out.append("commands: %s with the rule, %s without" % (
            ", ".join("`%s`" % c[:60] for c in only) or "fewer", ", ".join("`%s`" % c[:60] for c in gone) or "fewer"))
    return "; ".join(out)


def run(project, rule_id):
    """The replay itself (in the background). Returns the history line, or why it couldn't run."""
    data = store.load(project)
    rule = store.find(data, rule_id)
    if rule is None:
        return None
    at = moment(project, rule)
    if at is None:
        return _keep(project, rule_id, None, "replay: no prompt of the session %s came from to replay" % rule_id)
    ts, prompt = at
    sha = _git(project, "rev-list", "-1", "--before=%s" % ts, "HEAD") if ts else None
    sha = sha or _git(project, "rev-parse", "HEAD")
    if not sha:
        return _keep(project, rule_id, None, "replay: not a git repository, nothing to copy")
    temp = tempfile.mkdtemp(prefix="nsit-replay.")
    copies = [os.path.join(temp, "with"), os.path.join(temp, "without")]
    try:
        for c in copies:
            if _git(project, "worktree", "add", "-q", "--detach", c, sha) is None:
                return _keep(project, rule_id, None, "replay: couldn't make a throwaway copy of %s" % sha[:7])
        _strip(copies[0], rule, False)
        _strip(copies[1], rule, True)
        _seed(copies[0], rule)
        runs = [_start(c, prompt) for c in copies]
        end = time.time() + TIMEOUT
        for proc, out in runs:
            try:
                proc.wait(timeout=max(1, end - time.time()))
            except subprocess.TimeoutExpired:
                proc.kill()
            out.close()
        seen = [outcome(c + ".jsonl", c) for c in copies]
    finally:
        for c in copies:
            _git(project, "worktree", "remove", "--force", c)
        _git(project, "worktree", "prune")
        shutil.rmtree(temp, ignore_errors=True)
    differs = compare(*seen)
    what = "replayed at %s: %s" % (sha[:7], "changes the outcome (%s)" % differs if differs else
                                   "no difference, proposed to retire")
    tell = ("nsit: replayed rule %s: %s." % (rule_id, "it changes the outcome: " + differs) if differs else
            "nsit: replayed rule %s: no difference with or without it. If it no longer matters, /nsit:retire %s. "
            "Nothing is retired by itself." % (rule_id, rule_id))
    return _keep(project, rule_id, {"date": store.today(), "commit": sha[:7], "differs": bool(differs),
                                    "what": what}, tell)


def _keep(project, rule_id, entry, tell):
    with store.update(project) as data:
        rule = store.find(data, rule_id)
        if rule is not None and entry:
            rule.setdefault("replays", []).append(entry)
        data["later"] = (data.get("later") or []) + [tell]
        from nsit import render
        render.sync(project, data)
    return tell


def start(project, rule_id):
    """/nsit:replay: checks, then the replay in a detached process. Returns what to tell the person now."""
    data = store.load(project)
    rule = store.find(data, rule_id)
    if rule is None or rule.get("status") != "active":
        return "nsit: %s isn't an active rule. /nsit:review lists them." % rule_id
    if _git(project, "rev-parse", "HEAD") is None:
        return "nsit: replay needs git: it runs the moment again in a throwaway worktree of this repository."
    if moment(project, rule) is None:
        return ("nsit: can't replay %s: Claude Code's transcript of the session it came from isn't here, or no "
                "other prompt came after it to replay." % rule_id)
    subprocess.Popen([sys.executable, "-I", os.path.join(PLUGIN, "nsit", "cli.py"), "replay-run", rule_id],
                     cwd=project, env=dict(os.environ, CLAUDE_PROJECT_DIR=project), start_new_session=True,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return ("nsit: replaying %s in the background: the moment it came from, in a throwaway copy of this repo, one "
            "haiku session with the rule and one without (two model sessions). The result goes in its history and "
            "is said at your next prompt." % rule_id)
