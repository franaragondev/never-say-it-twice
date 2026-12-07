"""Writing files in someone else's project: all or nothing.

A crash, a full disk or a killed hook mid-write must never leave CLAUDE.md (or any file we
write) cut in half. We write a temp file next to the target and os.replace() it: a reader sees
the old file or the new one, nothing in between.
"""
import os
import stat
import tempfile


def write_atomic(path, content):
    """Write text to path atomically. Keeps the file's permissions. If path is a symlink
    (CLAUDE.md -> AGENTS.md is common), the file it points to is written and the link stays.
    Line ends stay as they were: a file whose first line ends in CRLF gets CRLF (we read with universal newlines)."""
    target = os.path.realpath(path)
    folder = os.path.dirname(target) or "."
    os.makedirs(folder, exist_ok=True)
    try:
        mode = stat.S_IMODE(os.stat(target).st_mode)
    except FileNotFoundError:
        mode = None
    if _crlf(target):
        content = content.replace("\r\n", "\n").replace("\n", "\r\n")
    fd, tmp = tempfile.mkstemp(dir=folder, prefix=".nsit-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            f.write(content)
            f.flush()
            os.fsync(f.fileno())
        if mode is not None:
            os.chmod(tmp, mode)
        os.replace(tmp, target)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


def _crlf(path):
    """Does the file's first line end in CRLF?"""
    try:
        with open(path, "rb") as f:
            head = f.read(65536)
    except OSError:
        return False
    end = head.find(b"\n")
    return end > 0 and head[end - 1:end] == b"\r"


def ignore(folder, name):
    """Make git ignore `name` in folder (a line in its .gitignore), once."""
    path = os.path.join(folder, ".gitignore")
    try:
        with open(path, encoding="utf-8") as f:
            have = f.read().split()
    except OSError:
        have = []
    if name not in have:
        with open(path, "a", encoding="utf-8") as f:
            f.write(name + "\n")
