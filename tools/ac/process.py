"""The software auditing process: the boxes and arrows of the process
diagram, mapped to their SPARQL queries.

A spec under process/ (`<name>.json`) names a template argument and one
step per box or arrow of the diagram. A step is an activity -- a box, a
SPARQL update that writes the case -- or a transfer -- an arrow, a SPARQL
read: the competency question the next activity relies on. Each step names
the diagram element it stands for and its query files (a box can have
several write operations, one file each, in the order they run). The page
shows them, and the runner runs them over an audit (tools/ac/runner.py).

A step also says how far OntoGSN proper covers its box or arrow
(`ontogsn`): `covered`, `partial` (the query works, but the case lacks
data the step makes or relies on), or `needs-augmentation` (OntoGSN proper
cannot express the step). `missing` says what is missing. A box or arrow
that OntoGSN proper cannot write or read has a step with no query, so the
page can show its coverage.

A step's `augmentation` lists what it runs in the OntoGSN Augmentation:
the OntoGSN queries it reuses and the Augmentation's own, in
process/augmentation/, in the order they run; an arrow lists the
competency queries the drawing names on it. `role` is the lane of a box,
whose agent its Augmentation queries write.
"""

from __future__ import annotations

import json
import os

from ac import config

PROCESS_DIR = os.path.join(config.ROOT, 'process')
COVERAGE = ('covered', 'partial', 'needs-augmentation')


class ProcessError(Exception):
    """A spec, a query or the data it needs is not usable. The message says
    which and why."""


# ------------------------------------------------------------------- the spec

class Step:
    def __init__(self, spec, data, index):
        self.index = index
        self.id = str(data.get('step', index))
        self.activity = data.get('activity')
        self.transfer = data.get('transfer')
        if bool(self.activity) == bool(self.transfer):
            raise ProcessError('%s: step %s is an activity or a transfer, one of the two'
                               % (spec.name, self.id))
        self.kind = 'activity' if self.activity else 'transfer'
        self.diagram = self.activity or self.transfer
        # A box can stand for several write operations, one query file each,
        # run in the order given; an arrow for one read. A box or arrow that
        # OntoGSN proper cannot express has none, and says so in `ontogsn`.
        self.queries = [str(q) for q in (data.get('queries') or
                                         ([data['query']] if data.get('query') else []))]
        self.ontogsn = data.get('ontogsn')
        if self.ontogsn is not None and self.ontogsn not in COVERAGE:
            raise ProcessError('%s: step %s: ontogsn is one of %s' % (spec.name, self.id, ', '.join(COVERAGE)))
        self.missing = data.get('missing') or ''
        if not self.queries and self.ontogsn != 'needs-augmentation' and not self.missing:
            raise ProcessError('%s: step %s names no query and says nothing about what is missing'
                               % (spec.name, self.id))
        self.query = self.queries[0] if self.queries else None
        self.about = data.get('about') or data.get('question') or ''
        self.question = data.get('question') or ''
        # The step in the OntoGSN Augmentation: the queries it runs there, the
        # OntoGSN ones it reuses among them, and the lane whose agent it
        # writes (`role`). A path is relative to the spec, so an arrow can
        # name a competency query of the vendored Augmentation.
        self.augmentation = [str(q) for q in data.get('augmentation') or []]
        self.role = data.get('role')
        self.texts = {}
        for q in self.queries + self.augmentation:
            try:
                with open(os.path.normpath(os.path.join(spec.dir, q)), encoding='utf-8') as fh:
                    self.texts[q] = fh.read()
            except OSError as exc:
                raise ProcessError('%s: step %s: %s' % (spec.name, self.id, exc))
        self.text = self.texts[self.query] if self.query else None

    def describe(self):
        return {'step': self.id, 'kind': self.kind, 'diagram': self.diagram, 'query': self.query,
                'queries': list(self.queries), 'about': self.about, 'question': self.question,
                'ontogsn': self.ontogsn, 'missing': self.missing,
                'role': self.role, 'augmentation': list(self.augmentation)}


class Spec:
    def __init__(self, path, data):
        self.path = path
        self.dir = os.path.dirname(path)
        self.name = os.path.splitext(os.path.basename(path))[0]
        self.about = data.get('about', '')
        self.template_id = data.get('template') or ''
        if not self.template_id:
            raise ProcessError('%s: names no template argument' % self.name)
        self.steps = [Step(self, s, i) for i, s in enumerate(data.get('steps') or [])]
        if not self.steps:
            raise ProcessError('%s: no steps' % self.name)

    def queries(self):
        """Every query file the steps name, with its text."""
        return {q: t for st in self.steps for q, t in st.texts.items()}


def load_specs(process_dir=None):
    """Every `*.json` under process/, as Specs, in name order."""
    process_dir = process_dir or PROCESS_DIR
    if not os.path.isdir(process_dir):
        return []
    specs = []
    for name in sorted(os.listdir(process_dir)):
        if not name.endswith('.json'):
            continue
        path = os.path.join(process_dir, name)
        try:
            with open(path, encoding='utf-8') as fh:
                data = json.load(fh)
        except (OSError, ValueError) as exc:
            raise ProcessError('%s: not readable as JSON (%s)' % (name, exc))
        specs.append(Spec(path, data))
    return specs


def view(root, name=None):
    """What the Audit page and the report show: the named spec (or the
    first) with its steps and the text of every query they name."""
    root = os.path.abspath(root)
    specs = load_specs(os.path.join(root, 'process'))
    if name:
        specs = [s for s in specs if s.name == name]
    if not specs:
        return None
    spec = specs[0]
    return {'name': spec.name, 'about': spec.about, 'template': spec.template_id,
            'steps': [st.describe() for st in spec.steps], 'queries': spec.queries()}
