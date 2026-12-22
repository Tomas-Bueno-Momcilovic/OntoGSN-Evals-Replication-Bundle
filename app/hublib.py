#!/usr/bin/env python3
"""The hub's write interface: the published surface, and nothing else.

Every consumer does `from app import hublib` and then `hublib.X`. Not one
file in this repo writes `from app.hublib import X`, which is what lets this
be a list of re-exports rather than a module. Keeping that true is this
file's whole job.

The implementation is in `app/core/_store.py`: the root, the lock and the
atomic write. Add a line here only when something outside the package needs
the name. Where a file lives is `app/paths.py`'s.

The builder of the assurance case is in the OntoGSN Workbench
(`tools/builder/`). It imports this module from a clone of this repository,
so the three names below are also its interface.

`write_atomic` is one function object under two names: `app.core._store` and
here. Do not turn it into a wrapper.
"""

from __future__ import annotations

from app.core._store import (  # noqa: F401
    Lock, ROOT, write_atomic)
