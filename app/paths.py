"""Where the hub's files live: the one layout every part of the hub uses.

Each name below is a path relative to the hub root, with `/` between the
parts. `at()` joins one onto a root: the hub's own, the root of a world,
or the fixture root a selftest builds (`--root`). Nothing else in the hub
spells a folder name, so a move is a change here and nowhere else.

This repository holds no case at its own root. The names under
`assurance/` are the layout of a root that holds one: a generated world, or
the example of the OntoGSN Workbench.

This module imports nothing from the hub. `app.core`, the tools under
`tools/ac/` and the builder of the OntoGSN Workbench read it.
"""

from __future__ import annotations

import json
from pathlib import Path

#: The hub root: this file sits in `<root>/app/`.
ROOT = Path(__file__).resolve().parent.parent

#: The hub's configuration: what is a setting of this hub and not code. It
#: names the default spec of the auditing process (`process.spec`), the
#: database of a new run (`process.database`), and for a recorded audit
#: the play spec under its root (`recording.play`).
CONFIG = 'hub.json'

#: The files of the case.
ARGUMENT = 'assurance/argument'
#: The one lock every write takes.
LOCK = 'assurance/.hub.lock'
#: The runs of the auditing process, one folder per audit (tools/ac/runner.py).
RUNS = 'assurance/runs'

#: The software auditing process: its spec, pattern and queries.
PROCESS = 'process'
#: The software control auditing pattern, from the "Audit Pattern" sheet of
#: the drawing. The build writes it beside the case.
PATTERN = 'process/audit-pattern.ttl'
#: Our improved copies of vendored OntoGSN queries, at the vendored paths.
ONTOGSN_LOCAL = 'process/ontogsn'
#: The vendored OntoGSN vocabulary, shapes, rules and queries.
ONTOGSN = 'vendor/ontogsn'


def at(rel: str, root=None) -> str:
    """The path of `rel` under `root`, or under the hub's own root."""
    return str(Path(root or ROOT).joinpath(*rel.split('/')))


class ConfigError(Exception):
    """The hub's configuration is missing, unreadable, or lacks a setting."""


_CONFIG = None


def config() -> dict:
    """The hub's configuration (`hub.json` at the hub's own root), read once."""
    global _CONFIG
    if _CONFIG is None:
        try:
            with open(at(CONFIG), encoding='utf-8') as fh:
                data = json.load(fh)
        except (OSError, ValueError) as exc:
            raise ConfigError('%s is not readable (%s)' % (CONFIG, exc))
        if not isinstance(data, dict):
            raise ConfigError('%s holds no object' % CONFIG)
        _CONFIG = data
    return _CONFIG


def setting(section: str, name: str):
    """One setting of the configuration. A missing one is an error: the hub
    does not guess a setting."""
    value = (config().get(section) or {}).get(name)
    if value in (None, ''):
        raise ConfigError('%s names no %s.%s' % (CONFIG, section, name))
    return value


def process_spec() -> str:
    """The path of the default spec of the auditing process: the hub's own,
    whatever root a run is kept under."""
    return at(str(setting('process', 'spec')))
