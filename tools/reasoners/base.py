"""The interface that every reasoner module has.

    from reasoners import get

    # One pass.
    result = get('openllet').reason(data, ontology=[...], rules=[...])
    result.inferred      # an rdflib graph: what the reasoner added
    result.ms            # the times of the pass, by phase

    # Many passes: the warm-up once, then the use.
    with get('openllet').open(ontology=[...], rules=[...]) as session:
        session.warmup_ms            # the time of `open`
        first = session.reason(data)
        second = session.reason(more_data)
        # A pass with changes: the data of the pass before, less and plus.
        third = session.change(added=[...], removed=[...])

`data` is the graph to reason over: an rdflib graph, a path, or a
`prepare.Data`, which several passes over almost the same data share.
`ontology` holds the vocabulary and the `swrl:Imp` rules. `rules` names the rules to apply by their `rdfs:label`, and
None means every enabled rule. A module changes neither `data` nor a file.

`open` does all that depends only on the ontology and the rules: the start
of the JVM, the parse of the ontology, the start of the rule engine, the
compilation of a GraphDB rule set. A pass in an open session is the use.
`reason` of a reasoner is a session with one pass.
"""

from __future__ import annotations

import os
import shutil
import tempfile
import time
import uuid

from . import prepare as prep


class ReasonerError(Exception):
    """A reasoner that is not installed, a rule that is not there, or a pass
    that failed. The text says what to do."""


class ReasonerTimeout(ReasonerError):
    """A pass that did not finish in its time."""


#: The version of the record of a pass. Raise it when a field changes its meaning.
SCHEMA_VERSION = 1

#: The fields of the record of a pass, in the order of the files. A phase of
#: an engine adds a field `ms_<phase>`, and a phase of the warm-up a field
#: `warmup_ms_<phase>`. `records.PHASES` says what each phase means.
FIELDS = (
    # What ran.
    'schema_version', 'reasoner', 'engine_version', 'profile', 'owl2rl', 'unique_names', 'data_values',
    'rule_set', 'rules_run', 'rules_skipped', 'rules_hash',
    # Where in the protocol.
    'mode', 'session', 'pass', 'measured', 'order', 'k', 'n', 'timeout_s',
    # The input and the output.
    'input', 'ontology_hash', 'input_hash', 'triples_in', 'change_added', 'change_removed', 'individuals',
    'entailed', 'rule_triples',
    'new_triples', 'rule_triples_hash', 'expected', 'expected_missing',
    # The outcome.
    'status', 'consistent', 'error',
    # The times.
    'warmup_ms', 'pass_ms', 'python_ms', 'engine_ms', 'tests', 'peak_heap_mb',
)


class Result:
    """What one reasoning pass gave."""

    def __init__(self, name):
        self.name = name
        #: The triples that the reasoner derived and that the input did not hold.
        self.inferred = None
        #: The inferred triples that a rule can produce: those with a
        #: property or a class of a head of the rules that ran. Two engines
        #: compute the same thing when these graphs are equal.
        self.rule_triples = None
        #: False when the reasoner found a contradiction. It then infers
        #: nothing. None when the engine does not test this.
        self.consistent = None
        #: Milliseconds by phase. `pass` is the whole pass. `warmup` is the
        #: time of `open`, in the first pass of a session only. `total` is
        #: their sum. The other keys differ by module, because the engines do
        #: not work in the same phases.
        self.ms = {}
        #: The phases of the warm-up, in the first pass of a session only.
        self.warmup = {}
        #: The labels of the rules that the engine got.
        self.rules = []
        #: (label, reason) of each selected rule that the engine cannot run.
        self.skipped = []
        #: Other facts about the pass that a reader of the result needs.
        self.notes = []
        #: The name and the version of the engine, as the engine gives them.
        self.engine = ''
        #: The milliseconds that the pass waited for the engine: the answer
        #: of the Java process, the HTTP calls, or the call of owlready2. The
        #: rest of `ms['pass']` is the share of Python.
        self.engine_ms = None
        #: Sizes of the pass as numbers: `triples_in`, `individuals`,
        #: `entailed` (what the engine returned, before the comparison with
        #: the input), and where the engine gives them `tests` (entailment
        #: tests of HermiT) and `peak_heap_mb` (the peak heap of the JVM). A
        #: pass with changes adds `change_added` and `change_removed`.
        self.counts = {}
        #: The configuration of the pass that changes what is computed.
        self.options = {}
        #: The SHA-256 sums of the rule set and of the ontology (see prepare).
        self.rules_hash = None
        self.ontology_hash = None
        #: The session of the pass, the number of the pass in it, and 'warm'
        #: or 'cold': cold when the pass is the first of its session, or when
        #: the module has no engine that stays.
        self.session = None
        self.number = None
        self.mode = None

    def record(self, **protocol):
        """The pass as one flat dictionary with the keys of `FIELDS`, one
        `ms_<phase>` per phase of the engine and one `warmup_ms_<phase>` per
        phase of the warm-up. `protocol` gives what only the caller knows:
        `measured`, `input`, `input_hash` and so on. A value that is not
        known is None."""
        rec = dict.fromkeys(FIELDS)
        rec.update(schema_version=SCHEMA_VERSION, reasoner=self.name, engine_version=self.engine,
                   rules_run=list(self.rules), rules_skipped=[label for label, _why in self.skipped],
                   rules_hash=self.rules_hash, ontology_hash=self.ontology_hash,
                   mode=self.mode, session=self.session,
                   status='inconsistent' if self.consistent is False else 'ok', consistent=self.consistent,
                   warmup_ms=self.ms.get('warmup'), pass_ms=self.ms.get('pass'), engine_ms=self.engine_ms)
        rec['pass'] = self.number
        rec.update(self.options)
        rec.update(self.counts)
        if self.inferred is not None:
            rec['new_triples'] = len(self.inferred)
        if self.rule_triples is not None:
            rec['rule_triples'] = len(self.rule_triples)
            rec['rule_triples_hash'] = prep.digest(self.rule_triples)
        if rec['pass_ms'] is not None and self.engine_ms is not None:
            rec['python_ms'] = round(rec['pass_ms'] - self.engine_ms, 1)
        for phase, ms in self.ms.items():
            if phase not in ('total', 'pass', 'warmup'):
                rec['ms_' + phase] = ms
        for phase, ms in self.warmup.items():
            rec['warmup_ms_' + phase] = ms
        rec.update(protocol)
        return rec

    def __repr__(self):
        return '<%s: %s inferred, %s rules, %s skipped, %s ms>' % (
            self.name, len(self.inferred) if self.inferred is not None else '-',
            len(self.rules), len(self.skipped), self.ms.get('total'))


class Session:
    """One open reasoner: the ontology and the rules are read, and the engine
    is ready. `reason(data)` is one pass. Close the session after the last
    pass, or use it in a `with` statement."""

    def __init__(self, reasoner, static, unique_names=False):
        self.reasoner = reasoner
        #: The ontology and the rules, as prepare.static made them.
        self.static = static
        self.unique_names = unique_names
        self.id = uuid.uuid4().hex[:12]
        #: The time of `open` in milliseconds, and its phases.
        self.warmup_ms = None
        self.warmup = {}
        #: The number of passes so far.
        self.passes = 0
        #: The labels of the rules that the engine got, and the rules that it
        #: cannot run. A module can change both when the session opens.
        self.rules = [r.label for r in static.rules]
        self.skipped = list(static.skipped)
        self.rules_hash = None
        self.ontology_hash = None
        #: (the properties, the classes) that a head of the rules that ran
        #: produces. `open` sets it after the engine started.
        self.head_terms = prep.head_terms(static.rules)
        #: What the module keeps for the session: a process, a repository.
        self.state = {}
        self.closed = False
        self._report_warmup = True
        #: What `change` starts from: the part of the pass before (an engine
        #: that takes changes), or its data (the others). `_own` is True when
        #: the data is a copy of the session.
        self._part = None
        self._data = None
        self._own = False

    def reason(self, data, timeout=None, keep=False):
        """One pass over `data`: a graph, a path, or a `prepare.Data`.
        With a `Data`, each triple is prepared once: `Data.add` prepares the
        new triples when the caller adds them, and the pass then types what
        the data uses.

        timeout: seconds for the engine, where the module can stop it.
        keep: keep the work files, and name their folder in the notes.
        """
        reasoner = self.reasoner
        self._ready(timeout)
        t0 = time.perf_counter()
        data = prep.load(data)
        part = prep.data_part(self.static, data, declare=reasoner.declare, skolemize=reasoner.skolemize,
                              unique_names=self.unique_names and reasoner.states_difference)
        # What a pass with changes starts from: the part for an engine that
        # takes changes, and the data for every engine.
        self._own = self._own and data is self._data
        self._part, self._data = part if reasoner.incremental else None, data
        return self._run(part, t0, timeout, keep, reasoner._pass)

    def change(self, added=(), removed=(), timeout=None, keep=False):
        """One pass over the data of the pass before, without the triples
        `removed` and with the triples `added`. A triple in both stays. The
        result is that of `reason` over the changed data. A session without a
        pass before starts from no data.

        An engine that takes changes (GraphDB) gets only the changes, and
        `prepare` prepares only them. Every other engine gets a whole pass:
        the session keeps a copy of the data and changes the copy. So does an
        engine that takes changes when the pass before read a `prepare.Data`
        that grew after that pass: the engine never got the new triples.
        `result.counts` holds `change_added` and `change_removed`: the
        triples that the data gained and lost.
        """
        reasoner = self.reasoner
        part = self._part
        # A part that shares its triples with a Data has the size of the
        # data at its pass. A larger size means that the Data grew since.
        grew = part is not None and part._shared and len(part.facts) != part.triples_in
        if reasoner.incremental and part is not None and not grew:
            self._ready(timeout)
            t0 = time.perf_counter()
            plus, minus = prep.change_part(part, added, removed, skolemize=reasoner.skolemize)
            result = self._run(part, t0, timeout, keep, lambda session, part, work, result, timeout:
                               reasoner._change(session, part, plus, minus, work, result, timeout))
            gained, lost = len(plus), len(minus)
        else:
            if self.closed:
                raise ReasonerError('the session is closed')
            import rdflib
            if not self._own:
                # A copy: the session does not change the graph of the caller.
                copy = rdflib.Graph()
                for t in (self._data if self._data is not None else ()):
                    copy.add(t)
                self._data, self._own = copy, True
            data = self._data
            new = set(added)
            minus = {t for t in removed if t in data} - new
            plus = {t for t in new if t not in data}
            for t in minus:
                data.remove(t)
            for t in plus:
                data.add(t)
            gained, lost = len(plus), len(minus)
            result = self.reason(data, timeout, keep)
            if grew:
                result.notes.append('the data grew after the pass before, so the engine got the whole data')
        result.counts.update(change_added=gained, change_removed=lost)
        return result

    def _ready(self, timeout):
        if self.closed:
            raise ReasonerError('the session is closed')
        if not self.reasoner._alive(self):
            # The engine stopped, for example after a timeout: a new warm-up.
            self._start(timeout)

    def _run(self, part, t0, timeout, keep, engine):
        """The pass over a prepared part. `engine` is `_pass` or `_change`
        of the reasoner. `t0` is the start of the pass."""
        reasoner = self.reasoner
        result = Result(reasoner.name)
        result.rules = list(self.rules)
        result.skipped = list(self.skipped)
        result.notes = list(self.static.notes) + list(part.notes)
        result.options = dict(reasoner.options(), profile=self.static.profile,
                              unique_names=bool(self.unique_names))
        result.counts = {'triples_in': part.triples_in, 'individuals': part.individuals}
        result.ms['prepare'] = _ms(t0)
        work = tempfile.mkdtemp(prefix='reasoner-%s-' % reasoner.name)
        try:
            derived = engine(self, part, work, result, timeout)
        finally:
            if keep:
                result.notes.append('the work files are in %s' % work)
            else:
                shutil.rmtree(work, ignore_errors=True)
        t1 = time.perf_counter()
        result.inferred = part.new(derived)
        result.rule_triples = prep.rule_triples(result.inferred, self.head_terms)
        result.ms['diff'] = _ms(t1)
        result.ms['pass'] = _ms(t0)
        self.passes += 1
        result.session, result.number = self.id, self.passes
        result.mode = 'warm' if reasoner.stays and not self._report_warmup else 'cold'
        result.ms['total'] = result.ms['pass']
        if self._report_warmup:
            result.warmup = dict(self.warmup)
            result.ms['warmup'] = self.warmup_ms
            result.ms['total'] = round(self.warmup_ms + result.ms['pass'], 1)
            self._report_warmup = False
        result.rules_hash, result.ontology_hash = self.rules_hash, self.ontology_hash
        return result

    def _start(self, timeout=None):
        """Start the engine, and time it as the warm-up."""
        t0 = time.perf_counter()
        self.warmup = {}
        self.reasoner._open(self, timeout)
        self.warmup_ms = _ms(t0)
        self._report_warmup = True

    def close(self):
        if not self.closed:
            self.closed = True
            self.reasoner._close(self)

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        self.close()


class Reasoner:
    """The base of the five modules. A module sets `name`, says which SWRL
    built-ins its engine runs, and implements `_pass`. A module with an engine
    that stays between passes also implements `_install`, `_open`, `_alive`
    and `_close`."""

    name = ''
    #: Preparation defaults of the module (see prepare.data_part).
    declare = True
    skolemize = True
    #: False for an engine that compares terms: `unique_names` then adds nothing.
    states_difference = True
    #: True when the engine stays between the passes of a session. False for
    #: a module that starts its engine again in each pass: each pass is cold.
    stays = True
    #: True when the engine takes the changes of a pass (`session.change`)
    #: and withdraws an inference itself. Such a module implements `_change`,
    #: and its data needs no declaration and no statement of difference.
    incremental = False

    def builtin(self, iri):
        """True when the engine runs the SWRL built-in with this IRI."""
        return False

    def refuses(self, rule, rules=()):
        """The reason why the engine cannot run a rule (a prepare.Rule) that
        has no unsupported built-in, or None. `rules` are all selected rules:
        an engine can fail on a rule only next to another one."""
        return None

    def check(self):
        """Raise a ReasonerError when the engine cannot run on this machine."""

    def options(self):
        """The configuration of the module that changes what a pass computes,
        for the record: `owl2rl`, `data_values`."""
        return {}

    def open(self, ontology=(), rules=None, profile='full', unique_names=False, timeout=None):
        """A session: the ontology and the rules are read once, and the
        engine starts. `session.warmup_ms` is the time of this call, less
        what belongs to the installation (the fetch of the libraries, the
        compilation of a bridge).

        profile: 'full' gives the engine the ontology as it is. 'rules' gives
            it the declarations and the rules only, without the other axioms.
        unique_names: state in each pass that all named individuals of the
            data differ. A rule with a DifferentIndividualsAtom needs that
            under OWL.
        timeout: seconds for the start of the engine.
        """
        self.check()
        self._install()
        t0 = time.perf_counter()
        st = prep.static(ontology, rules, builtin=self.builtin, refuse=self.refuses, profile=profile)
        session = Session(self, st, unique_names)
        session.warmup['prepare'] = _ms(t0)
        self._open(session, timeout)
        session.warmup_ms = _ms(t0)
        # The sums that name what ran. They are not part of the warm-up.
        ran = set(session.rules)
        ran_rules = [r for r in st.rules if r.label in ran]
        session.head_terms = prep.head_terms(ran_rules)
        session.rules_hash = prep.rules_hash(ran_rules)
        session.ontology_hash = prep.source_hash(ontology)
        return session

    def reason(self, data, ontology=(), rules=None, unique_names=False, timeout=None, keep=False,
               profile='full'):
        """One pass over `data` with the rules of `ontology`: a session with
        one pass. `result.ms['warmup']` and `result.ms['pass']` give the two
        parts of `result.ms['total']`."""
        with self.open(ontology, rules, profile, unique_names, timeout) as session:
            return session.reason(data, timeout, keep)

    # -- what a module implements

    def _install(self):
        """Fetch and compile what the engine needs, before the warm-up is timed."""

    def _open(self, session, timeout=None):
        """Start the engine for `session.static`. Fill `session.warmup` with
        the phases, and keep the engine in `session.state`."""

    def _alive(self, session):
        """False when the engine of the session stopped and must start again."""
        return True

    def _pass(self, session, part, work, result, timeout):
        """Reason over the data of `part` (a prepare.Part) and return the
        derived triples as an iterable or a graph. Fill `result.ms`,
        `result.engine_ms`, `result.consistent`, `result.counts` and
        `result.notes`."""
        raise NotImplementedError

    def _change(self, session, part, plus, minus, work, result, timeout):
        """A pass with changes, for a module with `incremental`. `part` is
        the data after the change, and `plus` and `minus` are the triples
        that it gained and lost. Return and fill what `_pass` does."""
        raise NotImplementedError

    def _close(self, session):
        """Stop the engine of the session."""


def _ms(t0):
    return round((time.perf_counter() - t0) * 1000, 1)


def write_ntriples(graph, path):
    """Write a graph, a set of triples or a `prepare.Part` as N-Triples in
    UTF-8. The file is also valid Turtle. The lines are those of rdflib
    (`prepare.term_text`). A part writes the lines that its `Data` holds."""
    text = graph.ntriples() if isinstance(graph, prep.Part) else prep.ntriples(graph)
    with open(path, 'wb') as fh:
        fh.write(text.encode('utf-8'))
    return path


def read_ntriples(path):
    """The triples of an N-Triples file as a set, or none when the file is
    not there. The terms are those that rdflib reads (`prepare.parse_ntriples`)."""
    if not os.path.isfile(path) or not os.path.getsize(path):
        return set()
    with open(path, 'rb') as fh:
        return prep.parse_ntriples(fh.read())
