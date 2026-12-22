"""
The modules of the hub's tools. `config` holds the paths and the namespaces,
`runner`, `loader` and `play` run the auditing process, `rules` and `stores`
apply the rules and hold the graph of a run, `process` reads the process
spec, and `checks` reads the OntoGSN shapes.

The builder of the assurance case is in the OntoGSN Workbench
(`tools/builder/`). It imports `config`, `checks`, `rules` and
`sparql_order` from a clone of this repository.
"""

import os
import sys

# The hub root, so any submodule can `from app import hublib` regardless of
# which is imported first.
sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.abspath(__file__)))))
