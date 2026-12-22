#!/usr/bin/env python3
"""How the hub's files are found, locked and written.

The one module of `app/core/`. Where a file lives is `app/paths.py`'s
business; `path()` joins one of its names onto a root.

`app/hublib.py` is the published surface. Nothing outside `app/core/`
imports this module directly; see that file's docstring.

**ROOT is the hub root, from `app/paths.py`.** Get it wrong and nothing
raises: every command quietly operates on a folder inside the package,
creating directories rather than failing.

`write_atomic` is one function object under two names: here and
`hublib.write_atomic` (bound at facade import). The builder in the OntoGSN
Workbench binds it a third time at its own import, so do not make it a
wrapper.
"""

from __future__ import annotations

import os
import time
from pathlib import Path

from app import paths

ROOT = paths.ROOT


def path(rel: str, root=None) -> Path:
    """One of the files or folders of `app/paths.py`, under `root` or the hub's."""
    return Path(paths.at(rel, root or ROOT))


# ------------------------------------------------------------------ global lock

class Lock:
    """One exclusive lock for every file mutation in the hub.

    The files of a case are plain files that more than one process can
    write (two sessions at the CLI).
    `msvcrt` on Windows, an O_EXCL lockfile elsewhere; either way: fail loudly
    rather than interleave.
    """

    def __init__(self, root: Path, timeout: float = 5.0):
        self.path = path(paths.LOCK, root)
        self.timeout = timeout
        self._fh = None

    def __enter__(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        deadline = time.monotonic() + self.timeout
        while True:
            try:
                if os.name == "nt":
                    import msvcrt
                    fh = open(self.path, "a+")
                    try:
                        msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
                    except OSError:
                        fh.close()
                        raise
                    self._fh = fh
                else:
                    fd = os.open(str(self.path) + ".x", os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                    self._fh = os.fdopen(fd, "w")
                return self
            except OSError:
                if time.monotonic() >= deadline:
                    raise TimeoutError(
                        "could not take %s within %.1fs: another hub write is "
                        "running; retry, do not delete the lock file" % (self.path, self.timeout))
                time.sleep(0.05)

    def __exit__(self, *exc):
        if self._fh is not None:
            if os.name == "nt":
                import msvcrt
                try:
                    self._fh.seek(0)
                    msvcrt.locking(self._fh.fileno(), msvcrt.LK_UNLCK, 1)
                except OSError:
                    pass
                self._fh.close()
            else:
                self._fh.close()
                try:
                    os.unlink(str(self.path) + ".x")
                except OSError:
                    pass
            self._fh = None
        return False


# ------------------------------------------------------------------ atomic file

def write_atomic(target: Path, text: str) -> None:
    """tmp + fsync + os.replace: a reader never sees a half-written file.
    The line ends are LF on every system."""
    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = str(target) + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
        fh.flush()
        os.fsync(fh.fileno())
    # On Windows a reader that has the file open (a second process) makes
    # the replace fail for a moment: try again, for 2 s.
    for attempt in range(40):
        try:
            os.replace(tmp, target)
            return
        except PermissionError:
            if attempt == 39:
                raise
            time.sleep(0.05)
