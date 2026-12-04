#!/usr/bin/env python3
"""judge.py: helper for tests/judge/run.sh (stdlib only).

  judge.py collect <project> [max_bytes]   print the bundle the judge reads
  judge.py schema                          print the JSON schema for the answer
  judge.py report <project> <claude.json>  print a markdown report from claude's JSON output
"""
import json
import os
import subprocess
import sys

SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", "dist", "build"}
SETTINGS = {"settings.json", "settings.local.json"}
JOBS = ["remember", "expire", "scope", "learn", "clean", "block"]
JOB_NAMES = {
    "remember": "Remember what was agreed, and why",
    "expire": "Know when a rule stops applying",
    "scope": "Apply a rule only where it belongs",
    "learn": "Learn from what went wrong",
    "clean": "Keep the instructions clean",
    "block": "Stop a rule being broken again",
}
FLAGS = ["duplicate", "contradiction", "stale", "secret", "vague",
         "temporary-without-end", "misplaced", "not-loaded", "noise"]


def git(project, *args):
    try:
        out = subprocess.run(["git", "-C", project, *args], capture_output=True,
                             text=True, timeout=30)
        return out.stdout if out.returncode == 0 else "(git %s failed: %s)\n" % (
            " ".join(args), out.stderr.strip())
    except (OSError, subprocess.SubprocessError) as e:
        return "(git unavailable: %s)\n" % e


def kept_files(project):
    """CLAUDE.md / CLAUDE.local.md at any depth, and every non-settings file under .claude/."""
    found = []
    for root, dirs, files in os.walk(project):
        rel_root = os.path.relpath(root, project)
        parts = [] if rel_root == "." else rel_root.split(os.sep)
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and
                         not (parts[-1:] == [".claude"] and d == "worktrees"))
        in_claude = ".claude" in parts
        for f in sorted(files):
            rel = os.path.normpath(os.path.join(rel_root, f))
            if f in ("CLAUDE.md", "CLAUDE.local.md"):
                found.append(rel)
            elif in_claude and not (parts[-1] == ".claude" and f in SETTINGS):
                found.append(rel)
    # root CLAUDE.md first, then .claude/rules, then the rest
    def key(p):
        return (0 if p == "CLAUDE.md" else 1 if p.startswith(".claude/rules/") else 2, p)
    return sorted(set(found), key=key)


def read_text(path):
    with open(path, "rb") as fh:
        data = fh.read()
    if b"\0" in data[:4096]:
        return None
    return data.decode("utf-8", errors="replace")


def collect(project, max_bytes):
    out, used, truncated, skipped = [], 0, False, []
    files = kept_files(project)
    out.append("# Kept files (%d)\n" % len(files))
    for rel in files:
        text = read_text(os.path.join(project, rel))
        if text is None:
            skipped.append(rel + " (binary)")
            continue
        block = "\n## FILE: %s\n```\n%s%s```\n" % (rel, text, "" if text.endswith("\n") else "\n")
        if used + len(block.encode()) > max_bytes:
            room = max_bytes - used
            if room > 500:
                cut = block.encode()[:room].decode("utf-8", errors="ignore")
                out.append(cut + "\n```\n[TRUNCATED: this file was cut here]\n")
                used = max_bytes
            truncated = True
            skipped.append(rel + " (over the size cap)")
            continue
        out.append(block)
        used += len(block.encode())
    if not files:
        out.append("\n(no CLAUDE.md and no files under .claude/ other than settings)\n")
    if truncated:
        out.append("\n[TRUNCATED: kept files exceed %d bytes; later files were left out]\n" % max_bytes)
    if skipped:
        out.append("\nNot shown: " + ", ".join(skipped) + "\n")
    out.append("\n# git log --oneline -20\n```\n%s```\n" % git(project, "log", "--oneline", "-20"))
    out.append("\n# files renamed or deleted in the last 20 commits\n```\n%s```\n" %
               git(project, "log", "-20", "--diff-filter=DR", "--name-status", "--format=%h %s"))
    out.append("\n# git ls-files (tracked)\n```\n%s```\n" % git(project, "ls-files"))
    out.append("\n# untracked, not ignored\n```\n%s```\n" %
               git(project, "ls-files", "--others", "--exclude-standard"))
    sys.stdout.write("".join(out))
    sys.stderr.write("bundle: %d kept files, %d bytes of kept content%s\n" %
                     (len(files), used, ", TRUNCATED" if truncated else ""))


def schema():
    score = {"type": "integer", "enum": [0, 1, 2]}
    s = {
        "type": "object",
        "additionalProperties": False,
        "required": ["entries", "issues", "jobs", "worst", "strict_markdown", "summary"],
        "properties": {
            "entries": {"type": "array", "items": {
                "type": "object", "additionalProperties": False,
                "required": ["entry", "file", "why", "source", "scope", "flags", "note"],
                "properties": {
                    "entry": {"type": "string", "description": "verbatim text, up to ~200 chars"},
                    "file": {"type": "string"},
                    "why": score, "source": score, "scope": score,
                    "flags": {"type": "array", "items": {"type": "string", "enum": FLAGS}},
                    "note": {"type": "string", "description": "one short line on the scores"},
                }}},
            "issues": {"type": "array", "items": {
                "type": "object", "additionalProperties": False,
                "required": ["kind", "file", "detail"],
                "properties": {
                    "kind": {"type": "string", "enum": ["duplicate", "contradiction", "stale",
                                                        "secret", "too-long", "not-loaded",
                                                        "other"]},
                    "file": {"type": "string"},
                    "detail": {"type": "string"},
                }}},
            "jobs": {"type": "array", "items": {
                "type": "object", "additionalProperties": False,
                "required": ["job", "score", "reason"],
                "properties": {
                    "job": {"type": "string", "enum": JOBS},
                    "score": {"type": "string", "enum": ["0", "1", "2", "n/a"]},
                    "reason": {"type": "string"},
                }}},
            "worst": {"type": "array", "maxItems": 5, "items": {
                "type": "object", "additionalProperties": False,
                "required": ["entry", "file", "reason"],
                "properties": {
                    "entry": {"type": "string"},
                    "file": {"type": "string"},
                    "reason": {"type": "string"},
                }}},
            "strict_markdown": {"type": "string",
                                "description": "what a strict judge would mark down overall"},
            "summary": {"type": "string"},
        },
    }
    print(json.dumps(s))


def cell(s):
    return str(s).replace("|", "\\|").replace("\n", " ").strip()


def report(project, path):
    raw = json.load(open(path))
    ans = raw.get("structured_output")
    print("# Judge report: %s\n" % project)
    if not isinstance(ans, dict):
        print("No structured_output in the answer. is_error=%s, result:\n\n```\n%s\n```" %
              (raw.get("is_error"), str(raw.get("result", ""))[:2000]))
        return 1
    print("Model: %s. Cost about $%.3f.\n" % (
        ",".join((raw.get("modelUsage") or {}).keys()) or "?", raw.get("total_cost_usd") or 0))
    ents = ans.get("entries", [])
    print("## Entries\n")
    print("| # | entry | file | why | source | scope | flags |")
    print("|---|---|---|---|---|---|---|")
    for i, e in enumerate(ents, 1):
        print("| %d | %s | %s | %s | %s | %s | %s |" % (
            i, cell(e.get("entry", ""))[:160], cell(e.get("file", "")), e.get("why"),
            e.get("source"), e.get("scope"), cell(", ".join(e.get("flags") or []))))
    n = len(ents)
    if n:
        tw = sum(e.get("why", 0) for e in ents)
        ts = sum(e.get("source", 0) for e in ents)
        tc = sum(e.get("scope", 0) for e in ents)
        print("\n**Totals** (%d entries, max %d each): why %d, source %d, scope %d, all %d/%d" %
              (n, 2 * n, tw, ts, tc, tw + ts + tc, 6 * n))
        print("\n**Averages** (0-2): why %.2f, source %.2f, scope %.2f, overall %.2f" %
              (tw / n, ts / n, tc / n, (tw + ts + tc) / (3 * n)))
        flagged = sum(1 for e in ents if e.get("flags"))
        print("\nEntries with at least one flag: %d of %d" % (flagged, n))
    else:
        print("\n(no entries)")
    print("\n## Issues\n")
    for it in ans.get("issues", []) or [{"kind": "none", "file": "", "detail": ""}]:
        print("- **%s** `%s`: %s" % (it.get("kind"), it.get("file"), cell(it.get("detail", ""))))
    print("\n## Jobs\n")
    print("| job | score | reason |")
    print("|---|---|---|")
    byjob = {j.get("job"): j for j in ans.get("jobs", [])}
    total = 0
    scored = 0
    for k in JOBS:
        j = byjob.get(k, {"score": "missing", "reason": "the judge gave no score"})
        if j.get("score") in ("0", "1", "2"):
            total += int(j["score"])
            scored += 1
        print("| %s | %s | %s |" % (JOB_NAMES[k], j.get("score"), cell(j.get("reason", ""))))
    print("\nJobs scored: %d of 6, total %d/%d" % (scored, total, 2 * scored))
    print("\n## Worst entries\n")
    for i, w in enumerate(ans.get("worst", []), 1):
        print("%d. `%s`  (%s)\n   > %s\n" % (i, cell(w.get("file", "")), cell(w.get("reason", "")),
                                           cell(w.get("entry", ""))))
    print("## What a strict judge would mark down\n\n%s\n" % ans.get("strict_markdown", ""))
    print("## Summary\n\n%s" % ans.get("summary", ""))
    return 0


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    cmd = sys.argv[1]
    if cmd == "collect":
        collect(sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 60000)
    elif cmd == "schema":
        schema()
    elif cmd == "report":
        sys.exit(report(sys.argv[2], sys.argv[3]))
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
