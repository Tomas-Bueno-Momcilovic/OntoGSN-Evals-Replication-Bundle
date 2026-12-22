"""The SWRLAPI with its Drools engine: a rule engine for SWRL.

The SWRLAPI is the rule library of Protege. It runs the SWRL rules on the
Drools rule engine, with all built-in libraries of the SWRLAPI. It is the only
engine of this package that runs `swrlx:makeOWLThing` as it is written. It is
a rule engine, not an OWL 2 DL reasoner: it finds no contradiction, so
`result.consistent` stays None.

The engine can also apply its OWL 2 RL rules (subclass, inverse, domain and
more). They are off by default, so that only the selected SWRL rules add
triples. `get('swrlapi', owl2rl=True)` turns them on.

A session keeps the Java process and the axioms of the ontology. Each pass
creates a new rule engine: an engine that is created before the data can miss
a rule (see the bridge). So a session saves the start of the JVM, the parse of
the ontology and the first load of Drools, and not the creation of the engine.

Needs a JDK 11 or newer. Maven fetches the library on the first pass.
"""

from __future__ import annotations

import os
import shutil
import tempfile
import time

from . import javabridge
from .base import Reasoner, _ms, read_ntriples, write_ntriples
from .prepare import SWRLB

SOURCES = ('Triples.java', 'SwrlapiBridge.java')
#: The built-in libraries of the SWRLAPI: swrlx, swrlm, temporal, abox, tbox, rbox.
SWRLAPI_BUILTINS = 'http://swrl.stanford.edu/ontologies/built-ins/'


class Swrlapi(Reasoner):
    name = 'swrlapi'

    def __init__(self, owl2rl=False, memory=None):
        self.owl2rl = owl2rl
        #: The heap limit of the Java process, for example '8g'.
        self.memory = memory

    def builtin(self, iri):
        return iri.startswith((SWRLB, SWRLAPI_BUILTINS))

    def options(self):
        return {'owl2rl': bool(self.owl2rl)}

    def check(self):
        javabridge.jdk()

    def _install(self):
        javabridge.classes(self.name, SOURCES)

    def _open(self, session, timeout=None):
        t0 = time.perf_counter()
        work = tempfile.mkdtemp(prefix='reasoner-%s-session-' % self.name)
        session.state['work'] = work
        ontology = write_ntriples(session.static.graph, os.path.join(work, 'ontology.nt'))
        session.warmup['write'] = _ms(t0)
        t0 = time.perf_counter()
        bridge = javabridge.Bridge(self.name, SOURCES, 'SwrlapiBridge',
                                   [ontology, 'on' if self.owl2rl else 'off'],
                                   javabridge.heap(self.memory), timeout)
        session.warmup['process'] = _ms(t0)
        for key in ('load', 'engine', 'first'):
            session.warmup[key] = bridge.ready[key + '_ms']
        session.state['bridge'] = bridge

    def _alive(self, session):
        bridge = session.state.get('bridge')
        return bridge is not None and bridge.alive

    def _pass(self, session, part, work, result, timeout):
        bridge = session.state['bridge']
        t0 = time.perf_counter()
        source = write_ntriples(part, os.path.join(work, 'data.nt'))
        target = os.path.join(work, 'inferred.nt')
        result.ms['write'] = _ms(t0)
        info = bridge.ask('pass', source, target, timeout=timeout)
        ready = bridge.ready
        result.engine = ready['reasoner']
        result.engine_ms = info['ms']
        for key in ('parse_ms', 'add_ms', 'engine_ms', 'import_ms', 'reason_ms', 'read_ms'):
            result.ms[key[:-3]] = info[key]
        result.counts.update(entailed=info['entailed'], peak_heap_mb=info['peak_heap_mb'])
        result.notes.extend(info['notes'])
        result.notes.append('%s read %d rules, with %d OWL 2 RL rules on, and inferred %d axioms'
                            % (ready['reasoner'], info['rules'], info['owl2rl_rules'], info['inferred']))
        if info['rules'] != len(session.static.rules):
            result.notes.append('the engine read %d rules, not the %d that it got'
                                % (info['rules'], len(session.static.rules)))
        t0 = time.perf_counter()
        derived = read_ntriples(target)
        result.ms['read_file'] = _ms(t0)
        return derived

    def _close(self, session):
        bridge = session.state.pop('bridge', None)
        if bridge is not None:
            bridge.close()
        shutil.rmtree(session.state.pop('work', ''), ignore_errors=True)
