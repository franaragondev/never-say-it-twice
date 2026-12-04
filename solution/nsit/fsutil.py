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
    (CLAUDE.md -> AGENTS.md is common), the file it points to is written and the link stays."""
    target = os.path.realpath(path)
    folder = os.path.dirname(target) or "."
    os.makedirs(folder, exist_ok=True)
    try:
        mode = stat.S_IMODE(os.stat(target).st_mode)
    except FileNotFoundError:
        mode = None
    fd, tmp = tempfile.mkstemp(dir=folder, prefix=".nsit-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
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
