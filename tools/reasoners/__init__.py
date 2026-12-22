"""Five reasoners behind one interface, apart from the hub and the runner.

    import sys; sys.path.insert(0, 'tools')
    from reasoners import get, NAMES

    result = get('swrlapi').reason(data, ontology=[...], rules=[...])

`README.md` in this folder explains the modules, the installation and the
limits of each engine. Nothing in this package imports the hub (`app/`) or the
runner (`tools/ac/`).
"""

from __future__ import annotations

import importlib

from .base import Reasoner, ReasonerError, ReasonerTimeout, Result  # noqa: F401
from .prepare import rules as list_rules  # noqa: F401

#: name -> (module, class)
_MODULES = {
    'swrlapi': ('swrlapi', 'Swrlapi'),
    'openllet': ('openllet', 'Openllet'),
    'owlready': ('owlready', 'Owlready'),
    'hermit': ('hermit', 'Hermit'),
    'graphdb': ('graphdb', 'GraphDB'),
}
NAMES = tuple(_MODULES)


def get(name, **configuration):
    """The reasoner with this name. The keyword arguments are the
    configuration of the module, for example `url` of GraphDB."""
    if name not in _MODULES:
        raise ReasonerError('the reasoner is one of %s, not %r' % (', '.join(NAMES), name))
    module, cls = _MODULES[name]
    return getattr(importlib.import_module('.' + module, __name__), cls)(**configuration)
