"""The runner of a process: it moves a run through the boxes and arrows of
process/<name>.json, and leaves the work to the queries.

The runner only orchestrates. It holds no name of the process that it runs:
no key, no variable, no box, no arrow and no file. The spec and the queries
hold them, and tools/selftest_runner.py makes sure that none comes back.
process/README.md gives an example from the auditing process for each rule
below.

A run is one cycle of the process, named by the cycle (by default the year),
and kept in assurance/runs/<run>/:

    run.ttl      the graph of the run: the graphs that the spec starts a run
                 from, and everything the box queries wrote. While the run
                 works, a store holds the graph (tools/ac/stores.py): rdflib,
                 Oxigraph or GraphDB, named when the run starts
    domain.ttl   the run's own domain ontology, in the run's own namespace,
                 filled by simulated data entry; nothing outside the run
    steps.json   every action taken, in order, with its values: data entry,
                 a box run, a choice between arrows, a closed task, a
                 snapshot; and the tasks and work items that follow from them
    snapshots/   the graph as it stood at a point of the run (snapshot()):
                 <label>.ttl, the states a demo of the run can show

What the runner does, and what it leaves to the queries:

* A **work item** is what a box works on, named by its keys (the spec's
  `keys.order`). The values that go with a key (`keys.values`) go with the
  item from box to box.
* An **identifier** (a key, or an entry of the domain) is the runner's to
  make, never typed: from the label of the entry, or the next number after
  a class prefix, as the spec's `domain.identifiers` say. An entry whose
  words are entered again keeps the identifier it has.
* A **box** runs its queries (the step's `augmentation` list) with the
  item's keys and values, the values entered for it, its lane's role and
  the time. Which values a box takes is read from its queries' `BOUND(?x)`
  filters. A box can fan out over the rows of a domain read (`run.fanout`),
  and run one query once per row of a domain read (`run.rows`).
* **Instantiation** goes through a registered mechanism. A box that
  registers (`run.register`) writes, for each variable that the spec's
  `instantiation` names, a data reference on the element that introduces
  the variable, and the query that instantiates it. A box that
  instantiates a variable (`run.instantiates`) runs its CONSTRUCT queries
  once, before it fans out, over the run and the domain together, and adds
  what they build to the run. Each copy names the domain element it came
  from, so a fan-out read sees only the elements that the cycle registered.
* After a box the **rules** run: all the ones the spec selects
  (`rules.select`), after every box and until nothing changes, so that the
  arrows read a complete graph. A run applies them under one
  engine, chosen when it starts (`rules.engine` by default): the SPARQL
  twins or the SWRL twins (tools/ac/rules.py). The SWRL twins run in
  the reasoners that tools/ac/rules.py names, each with the rules that it
  runs. The log records, per box, what each rule that ran added and
  removed, and its time. For the SWRL twins it records the passes of each
  reasoner, and not each rule, and once the warm-up of a reasoner. The
  rules that the spec names as guarded (`rules.guarded`) run after the
  others, in an entry of their own: a value of theirs enters only where the
  element has none of that property.
* A reasoner only adds. So a run under the SWRL twins keeps the **inferred
  triples** apart from the triples of its boxes (`Layer` of
  tools/ac/rules.py). The graph of the run, and `run.ttl`, stay the union
  of the two, and `inferred.nt` holds the inferred ones. After a box, the
  reasoners derive from the triples of the boxes alone, and an inferred
  triple that no longer follows leaves the graph. The log records what
  that changed (`inferred`). A box can state a triple that is inferred
  already. The store says what each write of a box states (`write_stated`
  of tools/ac/stores.py), and such a triple counts as a triple of the box
  from then on: it stays when its premise goes.
* The log also records the **time of every query** of an action, per file
  (`queries`: its kind, runs, rows, triples added and removed, and
  milliseconds), and the time of the whole action (`ms`), so that the
  runner's own work shows as the difference. tools/ac/timing.py sums them.
  The time of a query is the time that the store's engine worked (the
  clock of tools/ac/stores.py), so the times of two stores compare.
* The **store** holds the graph of the run and its domain, each as one part.
  The runner reads and writes them only through the store. The store can
  return the triples that a write added and removed: the log counts them
  per query. For that, the store reads the graph again after the write.
  A play that is measured leaves that read out (`Run.counts`): nothing in
  the process depends on it. A store with the option `stage` runs a write
  of a box with its INSERT template in a staging graph, and moves the
  staged triples into the graph of the run, under both engines. The log
  records the move apart, as a query of the kind `stated`. Another store,
  such as the store of hub.json, reads what a write states before the
  write, under the SWRL twins only, and the log records that read so.
* An **arrow** (`from`, `to`, `path`, `guard`) carries items from one box
  to the next. After a box, each arrow out of it runs its read with the
  item at hand as the input. An arrow without a read passes the item on. A
  read without rows closes its arrow. Each row is one item that goes on, in
  row order, each item once. A column that is a key is a key of the item.
  A column that the arrow hands over (`run.hand`) is a value for the next
  box. Every other column is dropped. The values of the item come from the
  latest registered item with the same keys. One open arrow makes the next
  tasks, one per item. Several open arrows make one choice, which the
  actor settles.
* The data must be **complete**. The runner refuses a row that names no
  item, or that lacks a key which the next box needs and does not make.
  It does not guess.

The data model is the spec's, not this module's (Flow): the keys of a work
item in the order they nest and the values that go with each (`keys`), the
type and the choices of each variable (`variables`), and what the runner
itself needs (`runner`): the graphs a run starts from, the reads of the
template argument and of the lanes, and the variables that get the template
argument, the name of the run, the lane of a box and the time. The start box
is the box that no arrow enters. A read takes only the values that it tests
with `BOUND(?x)`. The default spec is the one that hub.json names.

The domain ontology is simulated and the runner depends on no other: what a
domain read returns becomes the bindings of the process queries. Only an
instantiation mechanism and the fan-out reads see the run and the domain
together; every other process query reads the run alone.
"""

from __future__ import annotations

import base64
import contextlib
import datetime
import json
import os
import re
import unicodedata
from time import perf_counter

from ac import config
from ac import process as _process
from ac import stores
from app import paths

XSD = 'http://www.w3.org/2001/XMLSchema#'

#: An identifier goes into IRIs and ids: letters, digits and dots, never the
#: - or _ the ids are joined with.
CODE = re.compile(r'^[A-Za-z0-9.]+$')
IRI = re.compile(r'^https?://[^\s<>"{}|\\^`]+[#/]$')
#: A query names the values it takes by testing them: BOUND(?x).
BOUND = re.compile(r'BOUND\(\?(\w+)\)')
#: The types a spec gives a variable (`variables.<name>.type`). A variable
#: without one is bound as plain text.
BOOLEAN, IRI_TYPE, LANE, DATETIME, IDENTIFIER = 'boolean', 'iri', 'lane', 'dateTime', 'identifier'
#: What a spec says of the runner itself (`runner.binds`): the variable that
#: gets the template argument, the name of the run, the lane of a box, the
#: time of an action, and, when the spec names it, the run's namespace.
TEMPLATE, RUN, LANE_OF_BOX, TIME, NAMESPACE = 'template', 'run', 'lane', 'time', 'namespace'
#: The top-level words of a run's state (steps.json). A value that a run
#: keeps (`runner.keeps`) is stored beside them, under its own name.
STATE_WORDS = ('run', 'spec', 'log', 'tasks', 'items', 'counters', 'namespace', 'rules', 'created', 'machine',
               'snapshots', 'database')
#: The parts of a run's store: the graph of the run, and its domain.
RUN_PART, DOMAIN_PART = 'run', 'domain'


# ------------------------------------------- queries, names and files of a run

def _ordered():
    """The join order the build and the rules use (ac.sparql_order): rdflib's
    own forms cross products of typed patterns, and a query that finds an
    agent over gsn:supportedBy* takes minutes over a case of fourteen claims.
    A reader of a run's graph outside the store enters it around one query.
    The store rdflib takes it itself (tools/ac/stores.py)."""
    from ac.sparql_order import greedy_order
    return greedy_order()


#: The file of a run with its inferred triples, under the SWRL twins.
INFERRED = 'inferred.nt'
#: The end of the name of the read that says what a write states, in the
#: `queries` of a log entry.
STATED = ' (stated)'


class RunError(Exception):
    """A run, a step or a value that cannot be used. The message says why.
    When the rules after a box did not finish, `rules` holds what they did
    up to there, in the form of the `rules` of a log entry."""

    rules = None


def _now():
    return datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat()


def _moment():
    """The time of an action, to the microsecond. A fast store runs several
    boxes in one second, and two reports of one mechanism need two times:
    the rules and the shapes take the newest report by its time."""
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def identifier_of(label):
    """The identifier a label makes: its letters, digits and dots, without
    spaces, accents or other signs ("Quillmark 30" makes Quillmark30)."""
    text = unicodedata.normalize('NFKD', str(label))
    text = ''.join(c for c in text if not unicodedata.combining(c))
    return re.sub(r'[^A-Za-z0-9.]', '', text).strip('.')


def labels_of(value, lines=False):
    """The labels in a value: a list, or text with one label per line or
    between commas; with `lines`, per line only, so that a text with a comma
    stays one label. Each label once, in order."""
    split = r'[\r\n]+' if lines else r'[,\r\n]+'
    items = value if isinstance(value, (list, tuple)) else re.split(split, str(value or ''))
    out = []
    for item in items:
        item = str(item).strip()
        if item and item not in out:
            out.append(item)
    return out


def process_file(root, name):
    """A file of the process: the root's own (a root can keep a copy of the
    pattern in its own namespace), else the hub's."""
    own = paths.at(paths.PROCESS + '/' + name, root)
    return own if os.path.isfile(own) else paths.at(paths.PROCESS + '/' + name, config.ROOT)


def default_store():
    """The store a new run keeps its graph in when none is given: the one
    the hub's configuration names (hub.json, `process.database`)."""
    try:
        return str(paths.setting('process', 'database'))
    except paths.ConfigError as exc:
        raise RunError(str(exc))


def default_flow():
    """The spec a run follows when none is given: the one the hub's
    configuration names (hub.json, `process.spec`)."""
    try:
        return Flow(paths.process_spec())
    except paths.ConfigError as exc:
        raise RunError(str(exc))


def run_dir(root, name):
    return paths.at(paths.RUNS + '/' + name, root)


def list_runs(root=None):
    folder = paths.at(paths.RUNS, root or config.ROOT)
    if not os.path.isdir(folder):
        return []
    return sorted(n for n in os.listdir(folder) if os.path.isfile(os.path.join(folder, n, 'steps.json')))


def default_name(root=None):
    """The name a new run gets when none is given. A run is one audit
    cycle: the year, then year.2, year.3 and so on."""
    taken = set(list_runs(root))
    year = str(datetime.date.today().year)
    if year not in taken:
        return year
    n = 2
    while '%s.%d' % (year, n) in taken:
        n += 1
    return '%s.%d' % (year, n)


# -------------------------------------------------------------------- the spec

class Flow:
    """The spec as the runner reads it: the boxes, the arrows out of each, the
    data model (the keys of a work item, the variables), the runner settings,
    the domain, and what each box's queries need.

    The data model comes from here: the keys, the variables, the lanes and
    the files are the spec's, not the code's. A spec that lacks a part the
    runner needs is refused when it is read."""

    def __init__(self, spec_path):
        self.path = spec_path
        self.dir = os.path.dirname(spec_path)
        with open(spec_path, encoding='utf-8') as fh:
            self.data = json.load(fh)
        self.spec = _process.Spec(spec_path, self.data)
        self.steps = {s['step']: s for s in self.data['steps']}
        self.boxes = {k: s for k, s in self.steps.items() if 'activity' in s}
        self.out = {}
        entered = set()
        for s in self.data['steps']:
            if 'transfer' in s:
                if s.get('from') not in self.boxes or s.get('to') not in self.boxes:
                    raise RunError('arrow %s has no flow: give it "from" and "to" in the spec' % s['step'])
                self.out.setdefault(s['from'], []).append(s)
                entered.add(s['to'])
        self.domain = self.data.get('domain') or {}
        self._text = {}
        self._rules = {}
        self._inputs = {}
        self._demands = {}
        self._lane = {st.id: st.role for st in self.spec.steps}
        # The data model: the keys of a work item in the order they nest, and
        # the values that go with each key from box to box.
        model = self.data.get('keys') or {}
        self.keys = tuple(model.get('order') or ())
        self.carry = {value: key for key, values in (model.get('values') or {}).items() for value in values}
        self.variables = self.data.get('variables') or {}
        # The runner's own settings: the graphs a run starts from, its reads,
        # and the variables that get what the runner itself knows.
        own = self.data.get('runner') or {}
        self.runner = own
        self.binds = dict(own.get('binds') or {})
        self.keeps = tuple(own.get('keeps') or ())
        lacking = [what for what, has in (
            ('keys.order', self.keys), ('runner.graphs', own.get('graphs')),
            ('runner.template', own.get('template')), ('runner.lanes', own.get('lanes')),
            ('runner.words', '{name}' in str(own.get('words') or '')),
            ('runner.binds', all(self.binds.get(w) for w in (TEMPLATE, RUN, LANE_OF_BOX, TIME))),
            ('domain.terms', self.domain.get('terms')), ('domain.namespace', self.domain.get('namespace')),
            ('domain.space', self.domain.get('space'))) if not has]
        if lacking:
            raise RunError('the spec %s lacks %s' % (self.spec.name, ', '.join(lacking)))
        clash = [n for n in self.keeps if n in STATE_WORDS]
        if clash:
            raise RunError('the spec %s keeps %s, which a run stores something else under'
                           % (self.spec.name, ', '.join(clash)))
        # The start box: the one box that no arrow enters.
        starts = [b for b in self.boxes if b not in entered]
        if len(starts) != 1:
            raise RunError('the spec %s has %d boxes that no arrow enters, not one: %s'
                           % (self.spec.name, len(starts), ', '.join(starts)))
        self.first = starts[0]

    def text(self, name):
        if name not in self._text:
            with open(os.path.normpath(os.path.join(self.dir, name)), encoding='utf-8') as fh:
                self._text[name] = fh.read()
        return self._text[name]

    def queries(self, box):
        return list(self.boxes[box].get('augmentation') or [])

    def inputs(self, name):
        """The values a query takes: the ones it tests with BOUND()."""
        if name not in self._inputs:
            self._inputs[name] = frozenset(BOUND.findall(self.text(name)))
        return self._inputs[name]

    def needs(self, box):
        """(every value some query of the box tests, the ones all of them test)."""
        sets = [set(self.inputs(q)) for q in self.queries(box)]
        if not sets:
            return set(), set()
        return set().union(*sets), set.intersection(*sets)

    # ------------------------------------------------- the data model

    def kind_of(self, name):
        """The type of a variable: boolean, iri, lane, dateTime, identifier,
        or None for plain text."""
        return (self.variables.get(name) or {}).get('type')

    def system(self):
        """The variables the runner binds itself: never asked for in a form."""
        return set(self.binds.values())

    def identifiers(self):
        """The variables whose value is an identifier: the keys, and the
        variables the spec types so."""
        return set(self.keys) | {n for n, v in self.variables.items() if v.get('type') == IDENTIFIER}

    def words(self, name):
        """The variable that holds the words of `name`: its label."""
        return str(self.runner['words']).replace('{name}', name)

    def worded(self, name):
        """The variable whose words `name` holds, or None."""
        head, tail = str(self.runner['words']).split('{name}', 1)
        if name.startswith(head) and name.endswith(tail) and len(name) > len(head) + len(tail):
            return name[len(head):len(name) - len(tail)]
        return None

    def term(self, cls):
        """A class of the domain's vocabulary, as an IRI."""
        return str(self.domain['terms']) + str(cls)

    def guarded(self):
        """The selected rules that are guarded under the SWRL twins
        (`rules.guarded`): a value of theirs enters only where the element
        has none of that property (tools/ac/rules.py, Reasoners)."""
        return list((self.data.get('rules') or {}).get('guarded') or [])

    def settings(self, box):
        return self.boxes[box].get('run') or {}

    def hand(self, arrow):
        """The columns of an arrow's read that it hands over as values, not
        as keys (its `run.hand`)."""
        return tuple((arrow.get('run') or {}).get('hand') or ())

    def replaced(self):
        """The variables whose value takes the place of another after a box
        (`variables.<name>.replaces`), as {variable: the one it replaces}."""
        return {name: v['replaces'] for name, v in self.variables.items() if v.get('replaces')}

    def makes(self, name):
        """Whether `name` is an identifier the process makes: one the runner
        numbers, not an entry of the domain."""
        return self.scheme(name) not in (None, 'label') and name not in self.kinds()

    def demands(self, box):
        """The keys an item must bring to a box: the ones every query of the
        box tests, less the ones the box makes or its own domain reads
        supply."""
        if box not in self._demands:
            _, every = self.needs(box)
            supplied = self.supplied(box)
            self._demands[box] = frozenset(k for k in self.keys if k in every and k not in supplied
                                           and not self.makes(k))
        return self._demands[box]

    def lane(self, box):
        """The lane of a box, by its name, or None for a box in no lane."""
        return self._lane.get(box)

    def columns(self, name):
        """The columns a read returns: the variables before its WHERE."""
        return set(re.findall(r'\?(\w+)', self.text(name).split('WHERE')[0]))

    def supplied(self, box, rows=False):
        """The values the box's own domain reads return (its fan-out and its
        rows reads, or its rows reads alone): they come from the domain, not
        from the item."""
        st = self.settings(box)
        out = set()
        reads = [] if rows else [st.get('fanout')]
        for name in reads + list((st.get('rows') or {}).values()):
            if name:
                out |= self.columns(name)
        return out

    def namespace(self, name):
        """The namespace a run of this name gets by default."""
        return str(self.domain['namespace']).replace('{run}', name)

    def scheme(self, name):
        """How the identifier `name` is made: 'label', a class prefix, or None
        for a value that is no identifier."""
        return (self.domain.get('identifiers') or {}).get(name)

    def kinds(self):
        """The domain kinds, each with its class in the vocabulary."""
        return self.domain.get('classes') or {}

    def selection(self):
        """The ids of the OntoGSN rules a run applies, in order."""
        return list((self.data.get('rules') or {}).get('select') or [])

    def engine(self):
        """The engine a new run applies its rules with unless told otherwise."""
        return (self.data.get('rules') or {}).get('engine') or 'sparql'

    def rules(self, engine):
        """The selected rules under an engine, read once per engine."""
        from ac import rules
        if engine not in self._rules:
            try:
                self._rules[engine] = rules.select(self.selection(), engine)
            except rules.RuleError as exc:
                raise RunError(str(exc))
        return self._rules[engine]


# --------------------------------------------------------------------- the run

class Run:
    """One audit cycle in assurance/runs/<run>/. Every change goes through
    enter(), do(), choose() or close(), and is saved at once, unless a play
    saves it at each snapshot instead (saving_at_snapshots()).

    `folder` keeps the run somewhere else than under assurance/runs/, with
    the same name: a recording makes the new run there, and moves it under
    runs/ when it is done.

    The graph of the run and its domain are the parts `case` and `facts` of
    the run's store. `graph` and `domain` give them as rdflib graphs, for a
    reader outside the runner. A run whose state names no store is in
    rdflib."""

    def __init__(self, root, name, flow=None, folder=None):
        import rdflib
        self.rdflib = rdflib
        self._store = None
        # The sessions of the reasoners, for a run under the SWRL twins: each
        # opens at its first pass (tools/ac/rules.py, Reasoners).
        self._reasoning = None
        # The inferred triples of a run under the SWRL twins, read from the
        # run's file at the first rules (tools/ac/rules.py, Layer).
        self._layer = None
        # The triples that the box under way stated, also those that the
        # graph held already: they are asserted. None between boxes, and
        # under the SPARQL twins.
        self._stated = None
        # What the INSERT template of each write query names, read once.
        self._templates = {}
        #: True: the store compares the graph after each write of a box and
        #: after each rule, so the log says what each query and each rule
        #: added and removed. False, for a play that is measured: no
        #: comparison after a write of a box, and one per round of the rules
        #: (tools/ac/rules.py, `apply`). The graph of the run is the same.
        self.counts = True
        #: The heap limit of each Java reasoner under the engine `swrl`, for
        #: example '8g' (`memory` of `Reasoners`, tools/ac/rules.py). None:
        #: the default of Java.
        self.memory = None
        #: The time of an action that names none.
        self.now = _moment
        self.root = os.path.abspath(root or config.ROOT)
        self.name = name
        self.dir = folder or run_dir(self.root, name)
        # True while a play saves the run at its snapshots only.
        self._held = False
        self._unsaved = False
        # The log entry that the last write followed, and the time of the
        # write of the log itself, which that write could not hold.
        self._wrote = None
        # The queries of the action under way, {file: stats}, while it is
        # timed (_timed()); None between actions.
        self._timing = None
        # The template argument and the lanes of the run, read once: no
        # action changes them.
        self._argument = None
        self._lanes = None
        self.flow = flow or default_flow()
        self.state = {'run': name, 'spec': self.flow.spec.name, 'log': [], 'tasks': [], 'items': {},
                      'counters': {}}

    # ------------------------------------------------------------ the store

    @property
    def store(self):
        """The store of the run, opened when the run first needs it."""
        if self._store is None:
            try:
                self._store = stores.get(self.state.get('database'))
            except stores.StoreError as exc:
                raise RunError(str(exc))
        return self._store

    @property
    def case(self):
        """The graph of the run, as a part of its store."""
        return self.store.part(RUN_PART, main=True)

    @property
    def facts(self):
        """The domain of the run, as a part of its store. The graph of
        the run is the main part, so the store opens it first."""
        self.store.part(RUN_PART, main=True)
        return self.store.part(DOMAIN_PART)

    @property
    def graph(self):
        """The graph of the run as an rdflib graph, to read."""
        return self.case.rdf()

    @property
    def domain(self):
        """The domain of the run as an rdflib graph, to read."""
        return self.facts.rdf()

    def release(self):
        """Close the store of the run: a GraphDB store deletes its
        repository. Close the reasoners of the run too. The run's files stay."""
        if self._reasoning is not None:
            self._reasoning.close()
            self._reasoning = None
        if self._store is not None:
            self._store.close()
            self._store = None

    # ------------------------------------------------------------ files

    @classmethod
    def create(cls, root, name=None, flow=None, namespace=None, rules=None, folder=None, store=None):
        from ac import rules as _rules
        name = (name or '').strip() or default_name(root)
        if not CODE.match(name):
            raise RunError('a run is named by its cycle: letters, digits and dots')
        run = cls(root, name, flow, folder=folder)
        if os.path.exists(os.path.join(run.dir, 'steps.json')):
            raise RunError('the run %s exists already' % name)
        namespace = (namespace or '').strip() or run.flow.namespace(name)
        if not IRI.match(namespace):
            raise RunError('a namespace is an http or https IRI that ends with # or /')
        engine = (rules or '').strip().lower() or run.flow.engine()
        if engine not in _rules.ENGINES:
            raise RunError('the rules run as %s, not %r' % (' or '.join(_rules.ENGINES), rules))
        selected = run.flow.rules(engine)
        if engine == 'swrl':
            # The reasoners must be there before the run exists, and each
            # rule must have one: a run does not start under an engine that
            # cannot run.
            try:
                _rules.Reasoners(selected, guarded=run.flow.guarded()).check()
            except _rules.RuleError as exc:
                raise RunError(str(exc))
        named = (store or '').strip()
        try:
            kind, options = stores.spec_of(named or default_store())
        except stores.StoreError as exc:
            raise RunError(str(exc))
        run.state['database'] = '+'.join((kind,) + options)
        for part in run.flow.runner['graphs']:
            run.case.load(process_file(run.root, part))
        run.state['namespace'] = namespace
        run.state['rules'] = engine
        run._declare()
        run.state['created'] = _now()
        run.state['machine'] = dict(machine(), store=run.store.describe())
        # The first task: the start box, for the run itself.
        run._task('box', run.flow.first, {run.flow.binds[RUN]: name})
        run.save()
        return run

    def _declare(self):
        """The run's domain ontology: its own IRI, in its namespace, using the
        vocabulary of the simulated domain."""
        rdflib = self.rdflib
        dom = self.flow.domain
        onto = rdflib.URIRef(self.namespace.rstrip('#/'))
        if dom.get('prefix'):
            self.facts.bind(str(dom['prefix']), str(dom['terms']))
        self.facts.bind('run', self.namespace)
        declared = [(onto, rdflib.RDF.type, rdflib.OWL.Ontology),
                    (onto, rdflib.OWL.imports, rdflib.URIRef(str(dom['terms']).rstrip('#')))]
        if dom.get('label'):
            declared.append((onto, rdflib.RDFS.label, rdflib.Literal(str(dom['label']).replace('{run}', self.name))))
        self.facts.add(declared)

    @classmethod
    def load(cls, root, name, flow=None, folder=None):
        run = cls(root, name, flow, folder=folder)
        try:
            with open(os.path.join(run.dir, 'steps.json'), encoding='utf-8') as fh:
                run.state = json.load(fh)
        except (OSError, ValueError):
            raise RunError('no run %s under %s' % (name, paths.RUNS))
        run.state.setdefault('run', name)
        run.state.setdefault('counters', {})
        # The items are kept under their keys in the spec's order: a run
        # saved under another order of the keys is named again.
        run.state['items'] = {run._item_name(e['keys']): e for e in (run.state.get('items') or {}).values()}
        try:
            run.case.load(os.path.join(run.dir, 'run.ttl'))
            if os.path.exists(os.path.join(run.dir, 'domain.ttl')):
                run.facts.load(os.path.join(run.dir, 'domain.ttl'))
        except stores.StoreError as exc:
            raise RunError(str(exc))
        return run

    def save(self):
        """Write the run's files, unless a play holds the saves until its
        next snapshot."""
        if self._held:
            self._unsaved = True
            return
        self._write()

    @contextlib.contextmanager
    def saving_at_snapshots(self):
        """While entered, a change does not write the run's files: a
        snapshot does, and so does the end of the block. If the block fails,
        nothing more is written, so the files keep the run as it stood at
        the last snapshot (a failed action can leave the graph half done)."""
        held = self._held
        self._held = True
        try:
            yield self
        finally:
            self._held = held
        if self._unsaved and not held:
            self._write()

    def _write(self):
        """Write the run's files, and note the time of the write on the log
        entry that it follows, as `write_ms`. The log cannot hold the time
        of its own write: that part goes on the same entry at the next
        write of this run, if the process makes one."""
        if self._wrote is not None:
            entry, ms = self._wrote
            entry['write_ms'] = round(entry.get('write_ms', 0.0) + ms, 1)
            self._wrote = None
        log = self.state['log']
        t0 = perf_counter()
        self._write_graphs()
        if log:
            log[-1]['write_ms'] = round(log[-1].get('write_ms', 0.0) + (perf_counter() - t0) * 1000, 1)
        t0 = perf_counter()
        self._write_state()
        if log:
            self._wrote = (log[-1], (perf_counter() - t0) * 1000)

    def _write_graphs(self):
        from app import hublib
        self._unsaved = False
        os.makedirs(self.dir, exist_ok=True)
        hublib.write_atomic(os.path.join(self.dir, 'run.ttl'), self.case.turtle())
        hublib.write_atomic(os.path.join(self.dir, 'domain.ttl'), self.facts.turtle())
        if self._layer is not None:
            layer = self.rdflib.Graph()
            for triple in self._layer.triples:
                layer.add(triple)
            lines = sorted(line for line in layer.serialize(format='nt').splitlines() if line.strip())
            hublib.write_atomic(os.path.join(self.dir, INFERRED), ''.join(line + '\n' for line in lines))

    def _write_state(self):
        from app import hublib
        os.makedirs(self.dir, exist_ok=True)
        hublib.write_atomic(os.path.join(self.dir, 'steps.json'),
                            json.dumps(self.state, indent=1, ensure_ascii=False) + '\n')

    # ----------------------------------------------------------- timing

    @contextlib.contextmanager
    def _timed(self, entry_of):
        """Time one action: every query it runs (_note()) and the action as a
        whole. `entry_of` gives the log entry of the action once it is
        logged (None when the action failed or logged nothing), and the entry
        gets `queries` and `ms`. An action inside another adds to the outer."""
        if self._timing is not None:
            yield
            return
        self._timing = {}
        t0 = perf_counter()
        try:
            yield
            entry = entry_of()
            if entry is not None:
                if self._timing:
                    for s in self._timing.values():
                        s['ms'] = round(s['ms'], 2)
                    entry['queries'] = self._timing
                entry['ms'] = round((perf_counter() - t0) * 1000, 1)
        finally:
            self._timing = None

    def _note(self, kind, name, t0, rows=0, added=0, removed=0, ms=None):
        """One query of the action under way, which started when the clock
        of the store stood at `t0`: its file, its kind (box, arrow,
        instantiation, fanout, domain, entry, stated), the rows it returned,
        and the triples it added and removed. Its time is the time that the
        store's engine worked, or `ms` when the caller measured it. `added`
        is None for a write that the store did not compare: then the entry
        of the file has no `added` and no `removed`."""
        if self._timing is None:
            return
        if ms is None:
            ms = self.store.clock() - t0
        s = self._timing.setdefault(name, {'kind': kind, 'runs': 0, 'rows': 0, 'added': 0, 'removed': 0,
                                           'ms': 0.0})
        s['runs'] += 1
        s['rows'] += rows
        if added is None:
            s.pop('added', None)
            s.pop('removed', None)
        elif 'added' in s:
            s['added'] += added
            s['removed'] += removed
        s['ms'] += ms

    def _last(self, since):
        """The log entry an action wrote, if it wrote one after `since`."""
        log = self.state['log']
        return log[-1] if len(log) > since else None

    def _update(self, name, bindings, kind='box'):
        """A write query of the process over the case, timed. The store
        says what the write states (`Part.write_stated`): under the SWRL
        twins those triples count as asserted after the box. A store with
        the option `stage` learns them from the write itself, under both
        engines. Another store reads them before the write, under the SWRL
        twins and for a write that can state an inferred triple. The read or
        the move is a query of its own in the log, of the kind `stated`."""
        text = self.flow.text(name)
        store = self.store
        swrl = self._stated is not None
        t0, s0 = store.clock(), store.stated_clock()
        found, added, removed = self.case.write_stated(text, bindings, read=swrl and self._can_state(name, text),
                                                       counts=self.counts)
        stated_ms = store.stated_clock() - s0
        if found is not None:
            if swrl:
                self._stated |= found
            self._note('stated', name + STATED, t0, rows=len(found), ms=stated_ms)
        ms = store.clock() - t0 - stated_ms
        if added is None:
            # A measured play: the write alone, with no read of what it changed.
            self._note(kind, name, t0, added=None, ms=ms)
        else:
            self._note(kind, name, t0, added=len(added), removed=len(removed), ms=ms)

    def _can_state(self, name, text):
        """True when a write can state a triple that is inferred now: its
        INSERT template names a property or a class of the inferred layer,
        or has a variable in the place of one."""
        if name not in self._templates:
            self._templates[name] = stores.insert_terms(text)
        found = self._templates[name]
        if found is None:
            return False
        terms, any_term = found
        layer = self._inferred()
        return bool(layer.triples) and (any_term or layer.names(terms))

    def _inferred(self):
        """The inferred layer of the run, read from its file at the first call."""
        from ac import rules
        if self._layer is None:
            found = self.rdflib.Graph()
            if os.path.exists(os.path.join(self.dir, INFERRED)):
                found.parse(os.path.join(self.dir, INFERRED), format='nt')
            self._layer = rules.Layer(found)
        return self._layer

    @property
    def namespace(self):
        return self.state.get('namespace') or self.flow.namespace(self.name)

    # ---------------------------------------------------------- queries

    def _term(self, name, value):
        """A value as the term a query takes, by the type the spec gives the
        variable: a boolean, an IRI (a plain word is a term of the variable's
        namespace, when the spec names one), a lane (the role of the lane of
        that name), a time, or plain text."""
        rdflib = self.rdflib
        if isinstance(value, rdflib.term.Node):
            return value
        kind = self.flow.kind_of(name)
        text = str(value)
        if kind == BOOLEAN:
            return rdflib.Literal(text.lower() in ('true', '1', 'yes'))
        if kind == LANE and not text.startswith('http'):
            role = self.role(text)
            if role is None:
                raise RunError('no lane is named %r' % value)
            return role
        if kind in (IRI_TYPE, LANE):
            space = (self.flow.variables.get(name) or {}).get('in')
            return rdflib.URIRef(str(space) + text if space and ':' not in text else text)
        if kind == DATETIME:
            return rdflib.Literal(text, datatype=rdflib.URIRef(XSD + 'dateTime'))
        return rdflib.Literal(text)

    def _own(self):
        """What the runner itself knows of the run, as values: the template
        argument, the name of the run, its namespace, and the values the run
        keeps. A query builds the IRI of a domain entry from the namespace,
        as the data entry does."""
        out = {self.flow.binds[TEMPLATE]: self.argument(), self.flow.binds[RUN]: self.name}
        if self.flow.binds.get(NAMESPACE):
            out[self.flow.binds[NAMESPACE]] = self.rdflib.Literal(self.namespace)
        for name in self.flow.keeps:
            if self.state.get(name):
                out[name] = self.state[name]
        return out

    def _bind(self, values):
        # Only a plain value is bound. A list or a dict is no value of a
        # query: bound as text, it would fill a variable of the same name.
        out = {k: self._term(k, v) for k, v in values.items()
               if v not in (None, '') and not isinstance(v, (dict, list, tuple))}
        out.update({k: self._term(k, v) for k, v in self._own().items()})
        return out

    def argument(self):
        """The template argument of the run: among the rows of the template
        read (an argument, then its identifier), the one the spec names."""
        if self._argument is None:
            want = str(self.flow.spec.template_id)
            for row in self._rows(self.case, self.flow.runner['template'], {}, kind='runner'):
                cells = list(row.values())
                if len(cells) > 1 and str(cells[1]) == want:
                    self._argument = self.rdflib.URIRef(cells[0])
                    break
            else:
                raise RunError('the run holds no template argument %s' % want)
        return self._argument

    def lanes(self):
        """The lanes of the run, as {name: role}, in the order of the lanes
        read (a role, then its name)."""
        if self._lanes is None:
            lanes = {}
            for row in self._rows(self.case, self.flow.runner['lanes'], {}, kind='runner'):
                cells = list(row.values())
                if len(cells) > 1:
                    lanes.setdefault(str(cells[1]), self.rdflib.URIRef(cells[0]))
            self._lanes = lanes
        return self._lanes

    def role(self, name):
        return self.lanes().get(str(name))

    def options(self, name):
        """The fixed choices of a variable, for the forms: the ones the spec
        lists, or the lanes for a variable that names a lane."""
        if self.flow.kind_of(name) == LANE:
            return list(self.lanes())
        return (self.flow.variables.get(name) or {}).get('options')

    def _rows(self, source, name, values, kind='domain'):
        """A read over a part of the store, or over several (_both()), as
        rows of {column: value}. It takes the values that it tests with
        BOUND(), and no other."""
        inputs = self.flow.inputs(name)
        b = {k: self._term(k, v) for k, v in values.items() if k in inputs and v not in (None, '')}
        text = self.flow.text(name)
        t0 = self.store.clock()
        try:
            names, found = source.select(text, b)
        except stores.StoreError as exc:
            raise RunError('%s: %s' % (name, exc))
        rows = [{v: self._plain(r[i]) for i, v in enumerate(names) if r[i] is not None} for r in found]
        self._note(kind, name, t0, rows=len(rows))
        return rows

    @staticmethod
    def _plain(term):
        return term.toPython() if hasattr(term, 'datatype') and term.datatype is not None else str(term)

    def read(self, name, item=None, kind='arrow'):
        """A read of the process over the run, as rows of {column: value}.
        Its input is the item at hand, and what the runner knows of the run."""
        return self._rows(self.case, name, dict(item or {}, **self._own()), kind=kind)

    # ------------------------------------------------------ identifiers

    def _known(self, kind, entries=None):
        """The entries of a domain kind, as {identifier: label}."""
        cls = self.flow.term(self.flow.kinds().get(kind, ''))
        rows = self.entries() if entries is None else entries
        return {r['code']: r.get('label', '') for r in rows if r.get('class') == cls and r.get('code')}

    def _resolve(self, kind, value, entries=None):
        """The identifier of the entry of a kind that a value names, by its
        identifier or its label; None when no entry does."""
        known = self._known(kind, entries)
        value = str(value).strip()
        if value in known:
            return value
        hits = [i for i, words in known.items() if words == value]
        if len(hits) == 1:
            return hits[0]
        if self.flow.scheme(kind) == 'label' and identifier_of(value) in known:
            return identifier_of(value)
        return None

    def _identify(self, kind, label, known, counters):
        """The identifier for the words of an entry: the one an entry of the
        same words has, else one made from the words or the next number
        after the class prefix."""
        for ident, words in known.items():
            if words == label:
                return ident
        scheme = self.flow.scheme(kind)
        if scheme == 'label':
            ident = identifier_of(label)
            if not ident:
                raise RunError('%r makes no identifier: a label needs a letter or a digit' % label)
            return ident
        return self._next(scheme, counters)

    @staticmethod
    def _next(prefix, counters):
        counters[prefix] = counters.get(prefix, 0) + 1
        return '%s%d' % (prefix, counters[prefix])

    @staticmethod
    def _count(prefix, ident, counters):
        """An identifier given as it is (the CLI, a replay): the counter of its
        prefix moves past it, so the next one made is new."""
        m = re.match(re.escape(prefix or '') + r'(\d+)$', str(ident)) if prefix and prefix != 'label' else None
        if m:
            counters[prefix] = max(counters.get(prefix, 0), int(m.group(1)))

    # ------------------------------------------------------ data entry

    def entries(self):
        name = self.flow.domain.get('list')
        return self._rows(self.facts, name, {}) if name else []

    def entry(self, kind):
        for e in self.flow.domain.get('entries') or []:
            if e['what'] == kind:
                return e
        raise RunError('no data entry %r' % kind)

    def needed(self, entry):
        """The values an entry's query cannot do without: the BOUND tests of
        its first FILTER, which gates the whole update. They are the entry's
        mandatory fields."""
        m = re.search(r'FILTER\((.*?)\)\s*\n\s*BIND', self.flow.text(entry['query']), re.S)
        return set(BOUND.findall(m.group(1) if m else '')) - {self.flow.domain['space']}

    @staticmethod
    def _file_name(name):
        return re.sub(r'[^A-Za-z0-9._-]+', '_', os.path.basename(str(name))).strip('._')

    def _keep(self, upload):
        """Write an uploaded file ({name, data}, data in base64 or a data URL)
        into the run's files/ folder."""
        name = self._file_name(upload.get('name') or '')
        data = str(upload.get('data') or '')
        if data.startswith('data:'):
            data = data.split(',', 1)[-1]
        try:
            raw = base64.b64decode(data, validate=True)
        except ValueError:
            raise RunError('the file %s did not arrive whole' % name)
        folder = os.path.join(self.dir, 'files')
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, name), 'wb') as fh:
            fh.write(raw)

    def enter(self, what, values, files=None):
        """Simulated data entry: the entry's query over the run's domain, once
        for each label entered. The identifiers are the runner's to make; a
        field that names another entry takes its identifier or its label. An
        entry can take uploaded files ({name, data}) in one field (`upload`)
        and a link in another: each label that is the name of a file uploaded
        is located at files/<name> in the run, the others at the link. A
        field that gives the place says which variable gets it (`place`)."""
        since = len(self.state['log'])
        with self._timed(lambda: self._last(since)):
            rows = self._enter(what, values, files)
        self.save()
        return rows

    def _enter(self, what, values, files):
        entry = self.entry(what)
        kind = entry.get('kind') or what
        label = entry.get('label')
        # What the spec fixes for an entry is not the actor's to change.
        values = dict({k: v for k, v in (values or {}).items() if v not in (None, '')}, **(entry.get('fixed') or {}))
        counters = dict(self.state.get('counters') or {})
        entries = self.entries()
        fields = entry.get('fields') or []
        places = [f for f in fields if f.get('place')]
        upload = next((f for f in places if f.get('upload')), None)
        uploads = labels_of(values.get(upload['name'])) if upload else []
        located = {n: 'files/' + self._file_name(n) for n in uploads if self._file_name(n)}
        if uploads and not values.get(label):
            values[label] = '\n'.join(uploads)
        base = {k: v for k, v in values.items() if k not in (kind, label) and k not in [f['name'] for f in places]}
        needed = self.needed(entry)
        listed = {}
        for f in fields:
            name = f['name']
            if not base.get(name):
                if name in needed:
                    raise RunError('%s needs its %s' % (what, f.get('label') or name))
                continue
            if not f.get('refers'):
                continue
            if f.get('list'):
                found = []
                for words in labels_of(base[name], lines=True):
                    one = self._resolve(f['refers'], words, entries)
                    if one is None:
                        raise RunError('no %s %r: enter it first' % (f['refers'], words))
                    found.append(one)
                listed[name] = found
                base[name] = found[0]
                continue
            words = str(base[name]).strip()
            found = self._resolve(f['refers'], words, entries)
            if found is None and f.get('new'):
                found = self._identify(f['refers'], words, {}, counters)
                base[f['words']] = words
            elif found is not None and f.get('words'):
                base[f['words']] = self._known(f['refers'], entries)[found]
            if found is None:
                raise RunError('no %s %r: enter it first' % (f['refers'], words))
            base[name] = found
        if label:
            labels = labels_of(values.get(label), lines=entry.get('split') == 'lines')
            if not labels:
                raise RunError('%s needs at least one label' % what)
            if values.get(kind) and len(labels) > 1:
                raise RunError('one identifier, %s, for %d labels' % (values[kind], len(labels)))
            known = self._known(kind, entries)
            rows, seen = [], {}
            for words in labels:
                if values.get(kind):
                    ident = str(values[kind])
                    self._count(self.flow.scheme(kind), ident, counters)
                else:
                    ident = self._identify(kind, words, known, counters)
                if ident in seen:
                    raise RunError('%r and %r make the same identifier, %s' % (seen[ident], words, ident))
                seen[ident] = words
                row = dict(base, **{kind: ident, label: words})
                if located.get(words):
                    row[upload['place']] = located[words]
                else:
                    for f in places:
                        if f is not upload and values.get(f['name']):
                            row[f['place']] = str(values[f['name']]).strip()
                            break
                rows.append(row)
        else:
            rows = [base]
        # A field that lists names makes one row per name (`each`: the
        # variable that gets the name), with the field's own name in the
        # variable that `under` names.
        each = [f for f in fields if f.get('each')]
        rows = [dict(row, **dict({f['under']: f['name']} if f.get('under') else {}, **{f['each']: v}))
                for row in rows for f in each for v in labels_of(base.get(f['name']))] or rows
        for name, found in listed.items():
            rows = [dict(row, **{name: v}) for row in rows for v in found]
        for row in rows:
            for k in self.flow.kinds():
                if k in row and not CODE.match(str(row[k])):
                    raise RunError('%s is an identifier: letters, digits and dots' % k)
        text = self.flow.text(entry['query'])
        before = len(self.facts)
        entered = set()
        space = self.flow.domain['space']
        namespace = self.rdflib.Literal(self.namespace)
        for row in rows:
            # A data entry takes identifiers and words, never IRIs: the query
            # builds them in the run's namespace.
            terms = {k: self.rdflib.Literal(str(v)) for k, v in row.items()}
            terms[space] = namespace
            t0 = self.store.clock()
            try:
                added, removed = self.facts.update(text, terms)
            except stores.StoreError as exc:
                raise RunError('%s: %s' % (entry['query'], exc))
            entered ^= added | removed
            self._note('entry', entry['query'], t0, added=len(added), removed=len(removed))
        if not entered:
            need = sorted(set(BOUND.findall(text)) - set(rows[0]) - {space})
            raise RunError('nothing entered: %s needs %s, or holds these values already'
                           % (kind, ', '.join(need) or 'other values'))
        self.state['counters'] = counters
        for upload in files or []:
            if str(upload.get('name')) in located:
                self._keep(upload)
        self._log({'do': 'enter', 'what': what, 'values': values,
                   'made': list(dict.fromkeys(r[kind] for r in rows if r.get(kind))), 'added': len(self.facts) - before})
        return rows

    # ------------------------------------------------------ the agenda

    def _log(self, entry):
        entry = dict(n=len(self.state['log']) + 1, ts=_now(), **entry)
        self.state['log'].append(entry)
        return entry['n']

    def _task(self, kind, step, item, options=None, source=None):
        keys = {k: item[k] for k in self.flow.keys if k in item}
        for t in self.state['tasks']:
            if t['state'] == 'open' and t['kind'] == kind and t['step'] == step and t['keys'] == keys:
                return t
        task = {'id': 't%d' % (len(self.state['tasks']) + 1), 'kind': kind, 'step': step, 'keys': keys,
                'item': item, 'state': 'open', 'since': len(self.state['log'])}
        if options is not None:
            task['options'] = options
        if source:
            task['from'] = source
        self.state['tasks'].append(task)
        return task

    def task(self, tid):
        for t in self.state['tasks']:
            if t['id'] == tid:
                return t
        raise RunError('no task %s' % tid)

    def open_tasks(self):
        return [t for t in self.state['tasks'] if t['state'] == 'open']

    def find(self, step, keys, kind=None):
        """The one open task at a box for the item of these keys: how a data
        source names a task without the runner's task ids. The keys that
        the runner itself knows (the name of the run, and what the run
        keeps) can be left out. No such task, or several, is refused."""
        own = set(self._own())
        want = {k: str(v) for k, v in (keys or {}).items() if k not in own}
        found = [t for t in self.open_tasks() if t['step'] == step and kind in (None, t['kind'])
                 and {k: str(v) for k, v in t['keys'].items() if k not in own} == want]
        if len(found) != 1:
            raise RunError('%d open tasks at %s for %s, not one'
                           % (len(found), step, ', '.join('%s=%s' % kv for kv in sorted(want.items())) or 'the run'))
        return found[0]

    def _item_name(self, keys):
        """The name an item is kept under: its keys, in the spec's order."""
        return '/'.join('%s=%s' % (k, keys[k]) for k in self.flow.keys if k in keys)

    def _register(self, item, step, n):
        keys = {k: item[k] for k in self.flow.keys if k in item}
        self.state['items'][self._item_name(keys)] = {'keys': keys, 'item': item, 'at': step, 'n': n}

    def _latest(self):
        """The registered items, the latest first."""
        entries = list(self.state['items'].values())
        return sorted(reversed(entries), key=lambda e: -e['n'])

    def _values(self, keys, latest):
        """The values that go with the keys of an item (the spec's
        `keys.values`). The values of a key come from the latest registered
        item that has the key and differs in no key from the item."""
        out = {}
        for key in keys:
            for entry in latest:
                known = entry['keys']
                if key in known and all(str(known[k]) == str(keys[k]) for k in known if k in keys):
                    out.update({name: value for name, value in entry['item'].items()
                                if self.flow.carry.get(name) == key})
                    break
        return out

    def _item(self, row, arrow, latest):
        """The item a row of an arrow's read names. A column that is a key is
        a key of the item. A column that the arrow hands over is a value of
        the next box (`with`). The runner drops every other column. A row
        that names no item, or lacks a key the next box needs, is refused."""
        hand = self.flow.hand(arrow)
        keys = {k: str(row[k]) for k in self.flow.keys if k in row and k not in hand}
        if not keys:
            raise RunError('the read %s of the arrow %s returned a row without a key' % (arrow['query'], arrow['step']))
        lacking = sorted(self.flow.demands(arrow['to']) - set(keys))
        if lacking:
            raise RunError('the read %s of the arrow %s returned a row without %s, which %s needs'
                           % (arrow['query'], arrow['step'], ', '.join(lacking), arrow['to']))
        item = dict(keys, **self._values(keys, latest))
        given = {name: row[name] for name in hand if name in row}
        if given:
            item['with'] = given
        return item

    def _arrows(self, box, item):
        """The arrows out of the box that are open for the item, each with the
        items it carries on. An arrow without a read passes the item on. A
        read gets the item as its input, and each of its rows is one item,
        in row order, each item once. A read without rows closes its arrow."""
        opened = []
        latest = None
        for arrow in self.flow.out.get(box, []):
            if not arrow.get('query'):
                opened.append((arrow, [dict(item)]))
                continue
            rows = self.read(arrow['query'], item)
            if not rows:
                continue
            latest = self._latest() if latest is None else latest
            items = []
            for row in rows:
                made = self._item(row, arrow, latest)
                if made not in items:
                    items.append(made)
            opened.append((arrow, items))
        return opened

    def _advance(self, box, item):
        """After a box: one open arrow makes the next tasks, one per item.
        Several open arrows make one choice, which the actor settles."""
        made = self._arrows(box, item)
        if len(made) == 1:
            arrow, items = made[0]
            for m in items:
                self._task('box', arrow['to'], m, source=arrow['step'])
        elif made:
            options = [{'arrow': a['step'], 'to': a['to'], 'path': a.get('path'), 'guard': a.get('guard', ''),
                        'items': items} for a, items in made]
            self._task('choice', box, item, options=options)

    # --------------------------------------------------------- actions

    def _default(self, value):
        """A default of the spec: {namespace} and {run} are the run's, and the
        name of a domain kind in braces is the first entry of that kind under
        Data entry, by its identifier."""
        value = str(value).replace('{namespace}', self.namespace).replace('{run}', self.name)
        for kind in re.findall(r'\{(\w+)\}', value):
            if kind in self.flow.kinds():
                known = sorted(self._known(kind))
                value = value.replace('{%s}' % kind, known[0] if known else '')
        return value

    def form(self, task):
        """What a box task asks for: one field per value its queries test that
        the item, the runner and the domain do not supply. An identifier the
        process makes is shown, not asked for: it is made when the box runs,
        with its words, or, without words, when the box needs it or the actor
        ticks it."""
        if task['kind'] != 'box':
            return []
        box = task['step']
        flow = self.flow
        some, every = flow.needs(box)
        st = flow.settings(box)
        supplied = set(task['item']) | set(task['item'].get('with') or {}) | flow.system()
        supplied |= {name for name in flow.keeps if self.state.get(name)}
        supplied |= flow.supplied(box)
        if st.get('register'):
            supplied |= set((flow.runner.get('register') or {}).values())
        # A value that names a domain entry brings the entry's words.
        supplied |= {flow.words(k) for k in flow.kinds() if k in some and k not in supplied}
        names = sorted(some - supplied, key=lambda n: (n not in flow.keys, n))
        # What the box offers to pick from the domain (run.suggest) is asked
        # for too: a mechanism's words, which its queries take when given.
        names += [n for n in (st.get('suggest') or {}) if n not in names and n not in supplied]
        # A key the process makes, optional, with no words in this form, is
        # no new item here: the form leaves it out.
        autos = [n for n in names if flow.makes(n) and (n in every or flow.words(n) in names or n not in flow.keys)]
        names = [n for n in names if not flow.makes(n) or n in autos]
        # Each identifier right after its words.
        for n in autos:
            if flow.words(n) in names:
                names.remove(n)
                names.insert(names.index(flow.words(n)) + 1, n)
        counters = dict(self.state.get('counters') or {})
        entries = None
        fields = []
        for name in names:
            field = {'name': name, 'key': name in flow.keys, 'required': name in every}
            if name in autos:
                field['label'] = 'identifier' if len(autos) == 1 else name.replace('_', ' ') + ' identifier'
                field['auto'] = True
                field['value'] = self._next(flow.scheme(name), counters)
                if name not in every:
                    if flow.words(name) in names:
                        field['when'] = flow.words(name)
                    else:
                        field['toggle'] = True
            else:
                field['label'] = (flow.worded(name) or name).replace('_', ' ')
            options = self.options(name)
            if options:
                field['options'] = options
            if name in (st.get('choices') or {}):
                rows = self._rows(self.facts, st['choices'][name], {})
                field['options'] = [r.get(name) for r in rows]
                field['labels'] = [r.get(flow.words(name)) or r.get(name) for r in rows]
            if name in (st.get('defaults') or {}):
                field['default'] = self._default(st['defaults'][name])
            if name in flow.kinds() and 'options' not in field:
                entries = self.entries() if entries is None else entries
                field['suggest'] = [{'value': w or i, 'id': i} for i, w in self._known(name, entries).items()]
            # A value that names an earlier item by one of its keys: the form
            # suggests the values that key has in the run.
            earlier = (flow.variables.get(name) or {}).get('suggest')
            if earlier:
                field['suggest'] = [{'value': v, 'id': v} for v in self._key_values(earlier)]
            if name in (st.get('suggest') or {}):
                field['suggest'] = [{'value': r[name], 'id': self._hint(r, name)}
                                    for r in self._picks(st['suggest'][name], task['item']) if r.get(name)]
            fields.append(field)
        return fields

    def _picks(self, read, item):
        """The rows a box offers to pick from: a domain read, narrowed by the
        values of the item that the read takes."""
        return self._rows(self.facts, read, item)

    @staticmethod
    def _hint(row, name):
        for k, v in row.items():
            if k != name and v not in (None, '') and str(v) != str(row.get(name)):
                return str(v)[:60]
        return ''


    def _key_values(self, key):
        return sorted({e['keys'][key] for e in self.state['items'].values() if key in e['keys']})

    def do(self, tid, values=None, time=None):
        """Run the box of an open task with the values entered for it.

        When the rules after the box do not finish, the box did not run:
        the task stays open, and the graph on disk stays as it was. The log
        gets an entry `failed` with the passes of the rules up to there, the
        status of the pass that did not finish, and the error. That entry
        is written at once, unless a play holds the saves. A replay skips
        it."""
        since = len(self.state['log'])
        t0 = perf_counter()
        try:
            with self._timed(lambda: self._last(since)):
                results = self._do(tid, values, time)
        except stores.StoreError as exc:
            raise RunError(str(exc))
        except RunError as exc:
            if exc.rules:
                self._log({'do': 'failed', 'task': tid, 'step': self.task(tid)['step'], 'rules': exc.rules,
                           'error': str(exc), 'ms': round((perf_counter() - t0) * 1000, 1)})
                if not self._held:
                    self._write_state()
            raise
        finally:
            self._stated = None
        self.save()
        return results

    def _do(self, tid, values, time):
        task = self.task(tid)
        if task['state'] != 'open' or task['kind'] != 'box':
            raise RunError('%s is not an open box task' % tid)
        box = task['step']
        st = self.flow.settings(box)
        values = {k: v for k, v in (values or {}).items() if v not in (None, '')}
        counters = dict(self.state.get('counters') or {})
        # The form is read once: nothing the box changes is in it yet.
        form = self.form(task)
        for f in form:
            if not f.get('auto'):
                continue
            name, prefix = f['name'], self.flow.scheme(f['name'])
            given = str(values.get(name) or '')
            if f.get('toggle') and given.lower() in ('true', '1', 'yes', 'on'):
                values[name] = self._next(prefix, counters)
            elif f.get('toggle') and given.lower() in ('false', '0', 'no', 'off'):
                values.pop(name)
            elif given:
                self._count(prefix, given, counters)
            elif f['required'] or values.get(f.get('when')):
                values[name] = self._next(prefix, counters)
        for k, v in (st.get('defaults') or {}).items():
            values.setdefault(k, self._default(v))
        values = {k: v for k, v in values.items() if v not in (None, '')}
        # A value picked from the domain brings the rest of its row. New
        # words drop what the item carries of the row it had: words typed
        # with no row picked are no longer the row picked before.
        dropped = set()
        for name, read in (st.get('suggest') or {}).items():
            if values.get(name):
                hit = next((r for r in self._picks(read, task['item']) if str(r.get(name)) == str(values[name])), None)
                for k, v in (hit or {}).items():
                    values.setdefault(k, v)
                if str(task['item'].get(name)) != str(values[name]):
                    dropped |= self.flow.columns(read) - set(values)
        # A value that names a domain entry takes its label or its identifier,
        # and brings the entry's words. A value that the run keeps takes the
        # words as the entry has them; another keeps words given with it.
        # A value picked from a list of choices (as its IRI) needs none.
        kinds = [f for f in form if f['name'] in self.flow.kinds()
                 and not f.get('auto') and 'options' not in f]
        for f in kinds:
            name = f['name']
            if name not in values:
                if f['required']:
                    raise RunError('%s needs %s: enter one under Data entry' % (box, name))
                continue
            found = self._resolve(name, values[name])
            if found is None:
                raise RunError('no %s %r: enter it under Data entry' % (name, values[name]))
            values[name] = found
            if name in self.flow.keeps:
                values[self.flow.words(name)] = self._known(name)[found]
            else:
                values.setdefault(self.flow.words(name), self._known(name)[found])
        identifiers = self.flow.identifiers()
        for k, v in values.items():
            if k in identifiers and not CODE.match(str(v)):
                raise RunError('%s is an identifier: letters, digits and dots' % k)
        item = {k: v for k, v in task['item'].items() if k != 'with' and k not in dropped}
        merged = dict(task['item'].get('with') or {}, **dict(item, **values))
        # A value every query of the box tests: without it the box would write
        # nothing, so it is refused instead.
        missing = [f['label'] for f in form
                   if f['required'] and not f.get('auto') and merged.get(f['name']) in (None, '')]
        if missing:
            raise RunError('%s needs %s' % (box, ', '.join(missing)))
        time = time or self.now()
        lane = self.flow.lane(box)
        # A value the run keeps: the first box that has it sets it.
        for name in self.flow.keeps:
            if not self.state.get(name) and merged.get(name):
                self.state[name] = str(merged[name])
        # From here the box writes. Under the SWRL twins, the run notes what
        # the box states, for the inferred layer.
        self._stated = set() if self.engine == 'swrl' else None
        # The variable this box instantiates, through the registered
        # mechanism: before it fans out, so that the fan-out reads see the
        # elements the cycle now holds.
        self._construct(box, merged, lane, time)
        if st.get('fanout'):
            rows = self._rows(self._both(), st['fanout'], dict(merged, **self._own()), kind='fanout')
            if not rows:
                raise RunError('%s fans out over %s, which returns nothing yet: enter the domain facts first'
                               % (box, st['fanout']))
        else:
            rows = [{}]
        self.state['counters'] = counters
        results = []
        for row in rows:
            b = dict(merged, **row)
            self._execute(box, b, lane, time)
            # What an arrow handed over as a value stays out of the item's keys.
            handed = set(task['item'].get('with') or {})
            result = {k: v for k, v in b.items()
                      if (k in self.flow.keys or k in self.flow.carry) and k not in handed}
            result[self.flow.binds[RUN]] = self.name
            # A value that takes the place of a key (`variables.<name>.replaces`).
            for name, key in self.flow.replaced().items():
                if b.get(name):
                    result[key] = b[name]
            results.append(result)
        if st.get('register'):
            self._register_instantiation(st['register'], dict(merged, **{self.flow.binds[TIME]: time}))
        fired = self._rules()
        entry = {'do': 'run', 'task': tid, 'step': box, 'values': values, 'time': time, 'items': results}
        if fired:
            entry['rules'] = fired
            if fired.rounds:
                # The rounds of the SPARQL twins, and what they changed as a whole.
                entry['derived'] = {'rounds': fired.rounds, 'added': fired.added, 'removed': fired.removed}
            if self._layer is not None and self._layer.last:
                entry['inferred'] = self._layer.last
        n = self._log(entry)
        if not st.get('repeat'):
            task['state'] = 'done'
            task['done'] = n
        for r in results:
            self._register(r, box, n)
        for r in results:
            self._advance(box, r)
        return results

    def _rules(self):
        """The OntoGSN rules the spec selects (`rules.select`), under the run's
        engine: the SPARQL twins (our improved copies in process/ontogsn/
        replace their vendored files) or the SWRL twins. They run after
        every box, whatever the box wrote, and all of them run, until a
        round changes nothing. The SWRL twins run in the
        reasoners, in sessions that the run keeps until release().
        Returns the entry of each rule, for the log
        (`rules.Stats`). Under the SWRL twins that is one entry per
        reasoner, under its name."""
        from ac import rules
        selected = self.flow.rules(self.engine)
        layer = None
        if self.engine == 'swrl':
            if self._reasoning is None:
                self._reasoning = rules.Reasoners(selected, guarded=self.flow.guarded(), memory=self.memory)
            layer = self._inferred()
            layer.last = None
            layer.state(self._stated or ())
        try:
            return rules.apply(self.case, selected, session=self._reasoning, layer=layer, counts=self.counts)
        except rules.RuleError as exc:
            error = RunError(str(exc))
            error.rules = exc.stats
            raise error

    @property
    def engine(self):
        """The engine the run applies its rules with, chosen when it starts."""
        return self.state.get('rules') or self.flow.engine()

    def _both(self):
        """The case and the domain read as one graph, for what reads across
        them."""
        return self.case.with_(self.facts)

    def _is_construct(self, name):
        return re.search(r'^\s*CONSTRUCT\b', self.flow.text(name), re.M) is not None

    def _construct(self, box, values, lane, time):
        """Run a box's CONSTRUCT queries, its instantiation mechanism, once over
        the case and the domain together, with the variable it instantiates,
        and add what they build to the case."""
        st = self.flow.settings(box)
        names = [q for q in self.flow.queries(box) if self._is_construct(q)]
        if not names:
            return
        binds = self.flow.binds
        # What the mechanism takes from the runner (the spec's
        # `runner.instantiate`): the variable it instantiates, and the row.
        takes = self.flow.runner.get('instantiate') or {}
        base = dict(values, **{binds[TIME]: time})
        if lane:
            base[binds[LANE_OF_BOX]] = lane
        if st.get('instantiates'):
            base[takes['variable']] = st['instantiates']
        # The selection of the variable decides which elements the cycle
        # covers: the mechanism runs once per element it returns. Both reads
        # return the element in their first column.
        spec = (self.flow.data.get('instantiation') or {}).get(st.get('instantiates')) or {}
        rows = [{}]
        if spec.get('select'):
            def first(read_rows):
                return [cell for r in read_rows for cell in list(r.values())[:1]]
            done = set()
            if st.get('instantiated'):
                done = set(first(self._rows(self.case, st['instantiated'], self._own(), kind='instantiation')))
            rows = [{takes['row']: cell}
                    for cell in first(self._rows(self.facts, spec['select'], {}, kind='instantiation'))
                    if cell not in done]
        both = self._both()
        for q in names:
            text = self.flow.text(q)
            for row in rows:
                bindings = self._bind(dict(base, **row))
                t0 = self.store.clock()
                made = both.construct(text, bindings)
                new = self.case.add(made)
                if self._stated is not None:
                    self._stated |= set(made)
                self._note('instantiation', q, t0, rows=len(made), added=len(new))

    def _register_instantiation(self, register, values):
        """After the box that registers: for each variable that the domain
        read `register.over` returns, the data reference and the mechanism
        that the spec's `instantiation` names: the template element, the
        domain class it reads, and the text of the query."""
        mapping = self.flow.data.get('instantiation') or {}
        # What the registration takes (the spec's `runner.register`): the
        # variable to bind for each part of an instantiation.
        takes = self.flow.runner.get('register') or {}
        for row in self._rows(self.facts, register['over'], self._own()):
            variable = next(iter(row.values()), None)
            spec = mapping.get(variable)
            if not spec:
                continue
            b = dict(values)
            b[takes['variable']] = variable
            b[takes['target']] = spec['target']
            b[takes['mechanism']] = spec['mechanism']
            b[takes['script']] = self.flow.text(spec['mechanism'])
            b[takes['class']] = self.flow.term(spec['class'])
            if spec.get('select'):
                b[takes['select']] = spec['select']
                b[takes['selection']] = self.flow.text(spec['select'])
            self._update(register['query'], self._bind(b))

    def _execute(self, box, values, lane, time):
        st = self.flow.settings(box)
        rows_of = st.get('rows') or {}
        binds = self.flow.binds
        base = dict(values, **{binds[TIME]: time})
        if lane:
            base[binds[LANE_OF_BOX]] = lane
        # The instantiation mechanism ran before the fan-out; the registration
        # runs after the box.
        skip = {(st.get('register') or {}).get('query')}
        for q in self.flow.queries(box):
            if q in skip or self._is_construct(q):
                continue
            if q in rows_of:
                for row in self._rows(self.facts, rows_of[q], values):
                    self._update(q, self._bind(dict(base, **row)))
            else:
                self._update(q, self._bind(base))

    def choose(self, tid, arrow):
        """Settle a choice: the arrow taken, by its step id, by its target box,
        or by the name of a path of the drawing. A path means its arrow
        without a guard, else its first arrow."""
        since = len(self.state['log'])
        with self._timed(lambda: self._last(since)):
            option = self._choose(tid, arrow)
        self.save()
        return option

    def _choose(self, tid, arrow):
        task = self.task(tid)
        if task['state'] != 'open' or task['kind'] != 'choice':
            raise RunError('%s is not an open choice' % tid)
        options = task['options']
        pick = [o for o in options if arrow in (o['arrow'], o['to'])] or \
               [o for o in options if o['path'] == arrow and not o['guard']] or \
               [o for o in options if o['path'] == arrow]
        if len(pick) < 1:
            raise RunError('%s offers %s' % (tid, ', '.join(o['to'] for o in options)))
        option = pick[0]
        n = self._log({'do': 'choose', 'task': tid, 'arrow': option['arrow']})
        task['state'] = 'done'
        task['done'] = n
        task['chose'] = option['arrow']
        for m in option['items']:
            self._task('box', option['to'], m, source=option['arrow'])
        return option

    def snapshot(self, label):
        """Keep the case as it stands now, as snapshots/<label>.ttl: one
        state of the run, after a phase. It is logged, so a replay keeps it
        again. Its `ms` is the time of the writes: the snapshot, and the
        run's graphs, which a play writes only here."""
        name = re.sub(r'[^A-Za-z0-9._-]+', '-', str(label)).strip('-')
        if not name:
            raise RunError('a snapshot needs a label')
        from app import hublib
        t0 = perf_counter()
        folder = os.path.join(self.dir, 'snapshots')
        os.makedirs(folder, exist_ok=True)
        hublib.write_atomic(os.path.join(folder, name + '.ttl'), self.case.turtle())
        # A snapshot always writes the run, also while a play holds the saves.
        self._write_graphs()
        n = self._log({'do': 'snapshot', 'label': name, 'ms': round((perf_counter() - t0) * 1000, 1)})
        shots = [s for s in self.state.setdefault('snapshots', []) if s['label'] != name]
        shots.append({'label': name, 'n': n, 'triples': len(self.case)})
        self.state['snapshots'] = shots
        self._write_state()
        return name

    def close(self, tid):
        """Close an open task that is not to be run (again)."""
        since = len(self.state['log'])
        with self._timed(lambda: self._last(since)):
            task = self.task(tid)
            if task['state'] != 'open':
                raise RunError('%s is not open' % tid)
            n = self._log({'do': 'close', 'task': tid})
            task['state'] = 'closed'
            task['done'] = n
        self.save()

    # ----------------------------------------------------------- views

    def describe(self, task):
        t = dict(task)
        t['box'] = self.flow.boxes[task['step']]['activity']
        if task['kind'] == 'box' and task['state'] == 'open':
            t['form'] = self.form(task)
            t['repeat'] = bool(self.flow.settings(task['step']).get('repeat'))
        if task['kind'] == 'choice':
            t['options'] = [dict(o, box=self.flow.boxes[o['to']]['activity']) for o in task['options']]
        return t

    def status(self):
        """Everything the page and the CLI show of the run."""
        return {'name': self.name, 'namespace': self.namespace,
                # The values the run keeps, each under its own name.
                **{name: self.state.get(name) for name in self.flow.keeps},
                'spec': self.state.get('spec'), 'created': self.state.get('created'),
                'rules': {'engine': self.engine, 'select': self.flow.selection()},
                'database': self.store.spec(),
                'tasks': [self.describe(t) for t in self.open_tasks()],
                'done': [self.describe(t) for t in self.state['tasks'] if t['state'] != 'open'],
                'items': list(self.state['items'].values()),
                # The times per query file stay in steps.json: the page reads
                # their sums (`timing`).
                'log': [{k: v for k, v in e.items() if k != 'queries'} for e in self.state['log']],
                'timing': self.timing(),
                'entries': self.entries(),
                'snapshots': self.state.get('snapshots') or [],
                'entry_forms': self.entry_forms(), 'triples': len(self.case)}

    def timing(self, log=None, engine=None, machine=None):
        """What the queries of the run (or of another log of it, such as a
        replay's) cost: tools/ac/timing.py, report()."""
        from ac import timing
        return timing.report(self.state['log'] if log is None else log, self.flow,
                             engine or self.engine, machine or self.state.get('machine'))

    def entry_forms(self):
        """The data-entry forms, from the spec. An entry with words takes one
        label or several; its identifiers are shown, made as the labels are
        typed (`scheme` and `next` say how, `known` keeps the identifiers of
        the words entered before). A field that names another entry suggests
        the entries of that kind."""
        counters = self.state.get('counters') or {}
        entries = self.entries()
        forms = []
        for entry in self.flow.domain.get('entries') or []:
            what, label = entry['what'], entry.get('label')
            kind = entry.get('kind') or what
            fixed = entry.get('fixed') or {}
            needed = self.needed(entry)
            fields = []
            if label:
                scheme = self.flow.scheme(kind)
                known = self._known(kind, entries)
                lines = entry.get('split') == 'lines'
                fields.append({'name': label, 'label': what, 'required': True, 'list': True, 'lines': lines})
                fields.append({'name': kind, 'label': 'identifier', 'auto': True, 'from': label, 'scheme': scheme,
                               'lines': lines,
                               'next': None if scheme == 'label' else counters.get(scheme, 0) + 1,
                               'known': [{'id': i, 'label': w} for i, w in known.items()]})
                if label in fixed:
                    # Prefilled: the identifiers are shown at once.
                    ahead = dict(counters)
                    fields[1]['value'] = '\n'.join(self._identify(kind, w, known, ahead)
                                                   for w in labels_of(fixed[label], lines))
            for f in entry.get('fields') or []:
                field = {'name': f['name'], 'label': f.get('label') or f['name'], 'required': f['name'] in needed}
                options = self.options(f['name'])
                if options:
                    field['options'] = options
                for flag in ('options', 'upload', 'text'):
                    if f.get(flag):
                        field[flag] = f[flag]
                if f.get('refers'):
                    field['suggest'] = [{'value': w or i, 'id': i}
                                        for i, w in self._known(f['refers'], entries).items()]
                    field['new'] = bool(f.get('new'))
                fields.append(field)
            for field in fields:
                if field['name'] in fixed:
                    field.update(value=fixed[field['name']], fixed=True)
            forms.append({'what': what, 'fields': fields})
        return forms


# ------------------------------------------------ new runs, timings and replay

def defaults(root=None, flow=None):
    """What a new run gets when nothing is given: its name, its namespace,
    the engine of its rules, with the engines it can choose from, and its
    store, with the stores it can choose from."""
    from ac import rules
    flow = flow or default_flow()
    name = default_name(root)
    return {'next': name, 'namespace': flow.domain['namespace'],
            'rules': {'engine': flow.engine(), 'engines': list(rules.ENGINES), 'select': flow.selection()},
            'database': {'name': default_store(), 'names': list(stores.NAMES)}}


def machine():
    """Where the times of a run are taken: the system, the processor, Python
    and rdflib. The record holds no host name."""
    import platform
    import rdflib
    return {'system': platform.platform(), 'processor': platform.processor(),
            'python': platform.python_version(), 'rdflib': rdflib.__version__}


#: The fields of a log entry that a file of times keeps.
TIMED = ('n', 'do', 'task', 'step', 'what', 'label', 'arrow', 'ms', 'write_ms', 'queries', 'rules', 'derived',
         'inferred')


def save_timings(run, replayed):
    """Keep the times of a replay of `run` as <run>/timings/replay-<when>-<engine>.json:
    one file per replay, so that one recorded run is measured several times
    and its own log keeps the times it was recorded with."""
    from app import hublib
    when = datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    folder = os.path.join(run.dir, 'timings')
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, 'replay-%s-%s.json' % (when, replayed.engine))
    data = {'run': run.name, 'replayed': _now(), 'rules': replayed.engine,
            'database': replayed.store.spec(),
            'machine': replayed.state.get('machine') or machine(),
            'log': [{k: e[k] for k in TIMED if k in e} for e in replayed.state['log']]}
    hublib.write_atomic(path, json.dumps(data, indent=1, ensure_ascii=False) + '\n')
    return path


def list_timings(run):
    """The files of times that replays of the run kept, oldest first."""
    folder = os.path.join(run.dir, 'timings')
    return sorted(os.path.join(folder, f) for f in os.listdir(folder) if f.endswith('.json')) \
        if os.path.isdir(folder) else []


def replay(root, name, log, flow=None, namespace=None, rules=None, folder=None, store=None, counts=True):
    """A fresh run under `root` from a log of actions: the same entries, box
    runs, choices and closes, with the same values and times, and the rules
    under the same engine. `store` names the store of the fresh run. The
    fresh run has a log of its own, with the
    times of its own queries; the log replayed keeps its times. `folder`
    keeps the fresh run outside `root`'s runs/, so that a run of a root
    replays with the pattern of that root. `counts` is `Run.counts` of the
    fresh run: False replays as a play that is measured.

    The log is the input format of a run (process/README.md, "The input of
    a run"), so any data source can write one. An entry names its task by
    the runner's id (`task`), as the runner's own log does, or by its box
    and the keys of its item (`step`, `keys`)."""
    run = Run.create(root, name, flow, namespace=namespace, rules=rules, folder=folder, store=store)
    run.counts = counts

    def task(entry, kind=None):
        return entry.get('task') or run.find(entry.get('step'), entry.get('keys'), kind)['id']
    # As in a play, the run is written at its snapshots and at the end, not
    # after each action.
    with run.saving_at_snapshots():
        for entry in log:
            if entry['do'] == 'enter':
                run.enter(entry['what'], entry.get('values') or {})
            elif entry['do'] == 'run':
                run.do(task(entry, 'box'), entry.get('values') or {}, time=entry.get('time'))
            elif entry['do'] == 'choose':
                run.choose(task(entry, 'choice'), entry['arrow'])
            elif entry['do'] == 'close':
                run.close(task(entry))
            elif entry['do'] == 'snapshot':
                run.snapshot(entry['label'])
    return run
