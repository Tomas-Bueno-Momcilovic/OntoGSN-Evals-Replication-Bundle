"""The stores of a run: rdflib, Oxigraph or GraphDB behind one interface.

A run of the auditing process (tools/ac/runner.py) keeps two graphs: the
graph of the run and its domain. A store holds both, each as one part, and
the runner reaches them only through this module:

    store = stores.get('oxigraph')
    case = store.part('run', main=True)
    facts = store.part('domain')
    case.load(path)                          a Turtle file into the part
    names, rows = case.select(text, values)  a SELECT, as rdflib terms
    triples = case.with_(facts).construct(text, values)
    added, removed = case.update(text, values)
    new = case.add(triples)
    text = case.turtle()                     the part as Turtle, to write

A store is named by a setting: `rdflib`, `oxigraph` or `graphdb`, and after
a `+` the options that change the form of its queries (`rdflib+plain`,
`graphdb+split`, `oxigraph+stage`). describe() reports the form that a store
runs, and a run keeps it in its state.

What differs between the stores, and what does not:

* The values of a query. The runner gives a query its values from outside
  the text, and a process query tests them with `BOUND(?x)`. rdflib takes
  them as `initBindings`. GraphDB takes them as bindings of its protocol.
  Oxigraph has no such input for an update, and for a query it takes only a
  variable of the SELECT clause. So for Oxigraph substitute() writes the
  values into the text.
* The join order. rdflib runs under the greedy order of ac/sparql_order.py,
  a hook of its evaluation, unless the option `plain` is given. The hook
  rewrites no text, so no other store can get that order. Oxigraph and
  GraphDB get each query as written and plan it themselves.
* The writes. With `native`, a write runs as the SPARQL Update that the file
  holds. With `split`, a write of one operation runs as two CONSTRUCT reads
  (its DELETE template and its INSERT template over the WHERE clause) and
  one change of the data. Both read the graph before the change, as SPARQL
  Update does. With `stage`, which only Oxigraph has, a write of a box with
  an INSERT template runs as one SPARQL Update with that template in a
  staging graph, and the store moves the staged triples into the part
  (write_stated()). Oxigraph keeps each removed triple in its lists, so a
  later query that walks a list with staged copies takes longer. The option
  changes only the writes of the boxes: a rule runs as written. Every store
  runs a write as written by default. rdflib needs version 7.3.0 or newer
  for that: an older rdflib writes while it still evaluates the WHERE
  clause, and gives another graph. `rdflib+split` is right on every
  version. A write of several operations (an OntoGSN rule) is native in
  every store.
* What a write states. write_stated() runs a write of a box and returns the
  triples that its INSERT template gives over the part before the write,
  also those that the part held already. Under the SWRL twins the runner
  needs them: a triple that a box states stays when the premise of its
  inferred copy goes (tools/ac/runner.py, `_update`). With `stage` the store
  takes them from the staging graph of the write, under both engines. Every
  other store reads them before the write with a CONSTRUCT of the INSERT
  template (stated()), and only when the caller asks for them.
* What an update changed. update() returns the exact triples that a write
  added and removed: the log of the runner counts those of a box, and
  those of a rule. A split write knows them. After a native write
  the store reads its graph again and compares it with the copy that it
  keeps in Python. No query reads that copy. turtle() makes sure that the
  copy and the store agree.
* A write without that read. write() runs a write and does not say what it
  changed, so it costs the time of the engine alone. The rules of a round
  run so (tools/ac/rules.py, `apply`), and the writes of a box in a play
  that is measured (`Run.counts` of tools/ac/runner.py). triples() gives
  the graph after them: the store reads its graph once, when the copy is
  behind.
* The clock. clock() counts only the time that the engine works: the query,
  the decoding of its result, and the change of the data. It leaves out the
  comparison after a native write, so the times of two stores compare.
  stated_clock() is a second clock: the part of clock() that told a caller
  what its writes state, the read before a write or the move of a staged
  write. The runner logs that part apart, as the kind `stated`.

The run's graph holds no blank node, and a store other than rdflib refuses
one: Oxigraph and GraphDB do not keep the label of a blank node that a
template makes.

Oxigraph (0.5.9 and 0.5.13) reads `$1_` in the replacement text of REPLACE as a group
with the name `1_`, and returns nothing for it. The standard reads group 1
and an underscore, as rdflib and GraphDB do. So for Oxigraph braces() writes
each such group as `${1}`, in the text of the file only, never in a value.
describe() lists this under `adaptations`.

A store can keep a literal in another form than it was given. Oxigraph keeps
every integer type as xsd:integer, so `"1"^^xsd:nonNegativeInteger` comes
back as `"1"^^xsd:integer`. The store asks its engine for the form that it
keeps (_kept), counts the triples under that form, and lists each literal
that changed in `rewrites`.
"""

from __future__ import annotations

import atexit
import contextlib
import http.client
import json
import re
import urllib.parse
import uuid
from time import perf_counter

NAMES = ('rdflib', 'oxigraph', 'graphdb')
DEFAULT = 'rdflib'
#: The options after the name of a store. `split`, `native` and `stage`
#: choose the form of a write. `plain` leaves rdflib its own join order.
SPLIT, NATIVE, PLAIN, STAGE = 'split', 'native', 'plain', 'stage'
OPTIONS = (SPLIT, NATIVE, PLAIN, STAGE)
#: The form of a write of a box, in words, for describe().
WRITES = {SPLIT: 'two CONSTRUCT reads and one change of the data',
          NATIVE: 'the SPARQL Update as written',
          STAGE: 'the SPARQL Update with its INSERT template in a staging graph, then a move of the staged '
                 'triples into the part'}
XSD_STRING = 'http://www.w3.org/2001/XMLSchema#string'
#: The start of the IRI of the named graph of a part.
GRAPH = 'urn:fincomp-ac:'
#: The address of GraphDB when the hub's configuration names none.
GRAPHDB_URL = 'http://127.0.0.1:7200'
#: The label of every repository that this module creates. The module
#: deletes a repository only when it carries this label.
MARK = 'Owned by tools/ac/stores.py: one run of the auditing process. Safe to delete.'

#: One write operation: its prologue, the DELETE and INSERT templates (no
#: nested braces), and the WHERE clause.
MODIFY = re.compile(r'^(?P<prologue>(?:\s*(?:PREFIX|BASE)\b[^\n]*\n)*)\s*'
                    r'(?:DELETE\s*\{(?P<delete>[^{}]*)\}\s*)?(?:INSERT\s*\{(?P<insert>[^{}]*)\}\s*)?'
                    r'WHERE\s*(?P<where>\{.*\})\s*$', re.S)


def _one(text):
    """The match of MODIFY for a write of one operation, or None. The
    greedy WHERE group of MODIFY also takes in the operations after the
    first: so its braces must close only at its end. The scan skips the
    braces in a string or an IRI."""
    m = MODIFY.match(text)
    if not m:
        return None
    where, depth, quote, i = m.group('where'), 0, None, 0
    while i < len(where):
        c = where[i]
        if quote:
            if c == '\\':
                i += 1
            elif c == quote:
                quote = None
        elif c in '"\'':
            quote = c
        elif c == '<' and re.match(r'<[^\s<>"{}]*>', where[i:]):
            i += re.match(r'<[^\s<>"{}]*>', where[i:]).end() - 1
        elif c == '#':
            j = where.find('\n', i)
            i = len(where) if j < 0 else j
        elif c == '{':
            depth += 1
        elif c == '}':
            depth -= 1
            if depth == 0 and where[i + 1:].strip():
                return None
        i += 1
    return m

CONFIG = '''@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#>.
@prefix rep: <http://www.openrdf.org/config/repository#>.
@prefix sr: <http://www.openrdf.org/config/repository/sail#>.
@prefix sail: <http://www.openrdf.org/config/sail#>.
@prefix graphdb: <http://www.ontotext.com/config/graphdb#>.

[] a rep:Repository ;
    rep:repositoryID "%s" ;
    rdfs:label "%s" ;
    rep:repositoryImpl [
        rep:repositoryType "graphdb:SailRepository" ;
        sr:sailImpl [
            sail:sailType "graphdb:Sail" ;
            graphdb:ruleset "empty" ;
            graphdb:disable-sameAs "true" ;
            graphdb:check-for-inconsistencies "false" ;
            graphdb:repository-type "file-repository" ;
            graphdb:storage-folder "storage" ;
        ]
    ].
'''


class StoreError(Exception):
    """A store that cannot be used, or a query that it cannot run. The
    message says why."""


def spec_of(spec):
    """(name, options) of a setting such as `graphdb+split`."""
    name, *options = [p.strip() for p in str(spec or DEFAULT).lower().split('+')]
    if name not in NAMES:
        raise StoreError('the store is one of %s, not %r' % (', '.join(NAMES), spec))
    unknown = [o for o in options if o not in OPTIONS]
    if unknown:
        raise StoreError('the store %s takes the options %s, not %s' % (name, ', '.join(OPTIONS), ', '.join(unknown)))
    forms = sorted({o for o in options if o in (SPLIT, NATIVE, STAGE)})
    if len(forms) > 1:
        raise StoreError('a store writes in one form, not %s' % ' and '.join(forms))
    if PLAIN in options and name != 'rdflib':
        raise StoreError('only rdflib has the option plain: %s plans its joins itself' % name)
    if STAGE in options and name != 'oxigraph':
        raise StoreError('only oxigraph has the option stage: %s reads what a write states before the write' % name)
    return name, tuple(options)


def get(spec=None, **settings):
    """A new, empty store for a setting."""
    name, options = spec_of(spec)
    return {'rdflib': Rdflib, 'oxigraph': Oxigraph, 'graphdb': GraphDB}[name](options, **settings)


RDF_TYPE = 'http://www.w3.org/1999/02/22-rdf-syntax-ns#type'
_PREFIX = re.compile(r'(?im)^\s*PREFIX\s+(\w*):\s*<([^>]*)>')
_NAME = re.compile(r'(?<![\w?$<:])(\w*):([A-Za-z_][\w-]*)')
_IRI = re.compile(r'<([^<>\s]+)>')
#: Two variables in a row: a variable in the place of a property. And a
#: variable after `a` or `rdf:type`: a variable in the place of a class.
_OPEN = re.compile(r'[?$]\w+\s+[?$]\w+|(?<![\w:?$])a\s+[?$]\w+|\btype>?\s+[?$]\w+')


def insert_terms(text):
    """(the IRIs that the INSERT template of a write names, True when a
    variable stands for a property or a class), or None for a write without
    such a template. A write can add only triples with these properties and
    classes, unless a variable stands for one."""
    m = MODIFY.match(text)
    if not m or m.group('insert') is None:
        return None
    template = re.sub(r'"(?:[^"\\]|\\.)*"', '""', m.group('insert'))
    prefixes = dict(_PREFIX.findall(m.group('prologue')))
    terms = {prefixes[p] + local for p, local in _NAME.findall(template) if p in prefixes}
    terms |= set(_IRI.findall(template))
    return frozenset(terms), bool(_OPEN.search(template))


def part_of(graph):
    """The part that stands for `graph`: a part itself, or an rdflib graph,
    which gets an rdflib store around it."""
    if isinstance(graph, View):
        return graph
    store = Rdflib(())
    store.graphs['graph'] = graph
    return store.part('graph', main=True)


# ------------------------------------------------------------------- terms

def canon(term):
    """A term as every store returns it: a literal of the type xsd:string is
    a plain literal."""
    datatype = getattr(term, 'datatype', None)
    if datatype is not None and str(datatype) == XSD_STRING:
        from rdflib import Literal
        return Literal(str(term))
    return term


_ESCAPES = {'\\': '\\\\', '"': '\\"', '\n': '\\n', '\r': '\\r', '\t': '\\t'}


def nt(term):
    """A term in the syntax of N-Triples, which is also a term of SPARQL."""
    from rdflib import BNode, Literal, URIRef
    if isinstance(term, URIRef):
        return '<%s>' % term
    if isinstance(term, Literal):
        text = '"%s"' % re.sub(r'[\\"\n\r\t]', lambda m: _ESCAPES[m.group()], str(term))
        if term.language:
            return text + '@' + term.language
        if term.datatype is not None and str(term.datatype) != XSD_STRING:
            return text + '^^<%s>' % term.datatype
        return text
    if isinstance(term, BNode):
        raise StoreError('a blank node, which only the store rdflib keeps')
    raise StoreError('%r is no term' % (term,))


def nt_lines(triples):
    return ''.join('%s %s %s .\n' % (nt(s), nt(p), nt(o)) for s, p, o in triples)


_TOKENS = re.compile(r'''
    (?P<string>"""(?:[^"\\]|\\.|"(?!""))*"""|\'\'\'(?:[^'\\]|\\.|'(?!''))*\'\'\'
               |"(?:[^"\\\n]|\\.)*"|'(?:[^'\\\n]|\\.)*')
  | (?P<iri><[^<>"{}|^`\\\s]*>)
  | (?P<comment>\#[^\n]*)
  | (?P<var>[?$](?P<name>[A-Za-z0-9_]+))
  | (?P<word>[A-Za-z_][A-Za-z0-9_]*)
  | (?P<space>\s+)
  | (?P<sign>.)
''', re.X | re.S)


def substitute(text, bindings):
    """The text of a query with its values written in, for a store that
    takes no values from outside: each variable that has a value becomes
    that value, and `BOUND(?x)` of such a variable becomes `true`. In a
    SELECT clause the variable stays a column, `(value AS ?x)`. In ORDER BY
    and GROUP BY the value stands in brackets, as the grammar asks.

    A query that assigns to a variable that has a value (`AS ?x`) is
    refused: no text says what rdflib does there."""
    if not bindings:
        return text
    values = {str(k): nt(v) for k, v in bindings.items()}
    tokens = list(_TOKENS.finditer(text))

    def ahead(i):
        """The index of the next token that is no space and no comment."""
        i += 1
        while i < len(tokens) and tokens[i].lastgroup in ('space', 'comment'):
            i += 1
        return i

    out = []
    mode, level, depth, last = None, 0, 0, ''
    i = 0
    while i < len(tokens):
        m = tokens[i]
        kind, raw = m.lastgroup, m.group()
        if kind == 'word':
            # A local name (gsn:order) or a prefix (order:x) is no keyword.
            named = (i > 0 and tokens[i - 1].group() == ':') or (i + 1 < len(tokens) and tokens[i + 1].group() == ':')
            word = '' if named else raw.upper()
            if word == 'SELECT':
                mode, level = 'select', depth
            elif word in ('WHERE', 'FROM') and mode == 'select':
                mode = None
            elif word == 'BY' and last in ('ORDER', 'GROUP'):
                mode, level = 'by', depth
            elif word in ('LIMIT', 'OFFSET', 'HAVING', 'VALUES', 'ORDER', 'GROUP') and mode == 'by':
                mode = None
            elif word == 'BOUND':
                a = ahead(i)
                b = ahead(a)
                c = ahead(b)
                if c < len(tokens) and tokens[a].group() == '(' and tokens[b].lastgroup == 'var' \
                        and tokens[c].group() == ')' and tokens[b].group('name') in values:
                    out.append('true')
                    i = c + 1
                    last = word
                    continue
            elif word == 'AS':
                a = ahead(i)
                if a < len(tokens) and tokens[a].lastgroup == 'var' and tokens[a].group('name') in values:
                    raise StoreError('the query assigns to ?%s, which has a value already'
                                     % tokens[a].group('name'))
            if word:
                last = word
            out.append(raw)
        elif kind == 'var' and m.group('name') in values:
            value = values[m.group('name')]
            if mode == 'select' and depth == level:
                out.append('(%s AS ?%s)' % (value, m.group('name')))
            elif mode == 'by' and depth == level:
                out.append('(%s)' % value)
            else:
                out.append(value)
        else:
            if kind == 'sign':
                if raw == '(':
                    depth += 1
                elif raw == ')':
                    depth -= 1
                elif raw in '{}':
                    mode = None
            out.append(raw)
        i += 1
    return ''.join(out)


_GROUP = re.compile(r'\$(\d+)(?=[A-Za-z0-9_])')


def braces(text):
    """The text of a query with each group of a replacement text in braces
    where a letter, a digit or an underscore follows it: `$1_` becomes
    `${1}_`. Only the strings of the text change."""
    return ''.join(_GROUP.sub(r'${\1}', m.group()) if m.lastgroup == 'string' else m.group()
                   for m in _TOKENS.finditer(text))


# ------------------------------------------------------------------- parts

class View:
    """One part of a store, or several read together. A view only reads."""

    def __init__(self, store, names):
        self.store = store
        self.names = tuple(names)

    def __bool__(self):
        # A part has a length, and an empty part is still a part.
        return True

    def with_(self, other):
        """This view and another, read as one graph."""
        return View(self.store, self.names + tuple(n for n in other.names if n not in self.names))

    def select(self, text, bindings=None):
        """(the columns, the rows) of a SELECT. A row is a tuple of rdflib
        terms, with None for a column without a value."""
        return self.store.select(text, bindings or {}, self.names)

    def construct(self, text, bindings=None):
        """The triples of a CONSTRUCT, as a set of rdflib terms."""
        return self.store.construct(text, bindings or {}, self.names)


class Part(View):
    """One graph of a store: it reads and writes."""

    def __init__(self, store, name):
        super().__init__(store, (name,))
        self.name = name

    def load(self, path):
        """Add a Turtle file. rdflib parses it for every store, so every
        store starts from the same terms."""
        self.store.load(self.name, path)

    def bind(self, prefix, namespace):
        """A prefix for the Turtle that turtle() writes."""
        self.store.bind(self.name, prefix, namespace)

    def update(self, text, bindings=None):
        """A write. Returns (the triples added, the triples removed)."""
        return self.store.update(self.name, text, bindings or {})

    def write(self, text, bindings=None):
        """A write that does not say what it changed. It costs the time of
        the engine alone: the store reads its graph only when triples() or
        another method needs it."""
        self.store.write(self.name, text, bindings or {})

    def add(self, triples):
        """Add triples. Returns the ones that were not there."""
        return self.store.add(self.name, triples)

    def stated(self, text, bindings=None):
        """The triples that the INSERT template of a write gives over the
        part as it is now, also those that the part holds already. None
        for a write without such a template. A caller that must know what a
        write states, and not only what it adds, asks before the write."""
        return self.store.stated(self.name, text, bindings or {})

    def write_stated(self, text, bindings=None, read=True, counts=False):
        """A write of a box that also says what it states: the triples of
        stated(). Returns (those triples, the triples added, the triples
        removed). The first is None when the store learned nothing: the
        write has no INSERT template, or the store reads and `read` is
        false. A store with the option `stage` learns them from the write
        itself. Another store reads them before the write, as stated()
        does, when `read` is true. With `counts`, the write says what it
        added and removed, as update(). Without it, both are None, as
        write() has them. stated_clock() of the store holds the time of
        the read or of the move."""
        return self.store.write_stated(self.name, text, bindings or {}, read, counts)

    def change(self, added, removed):
        """Remove triples and add triples, in one write. A triple in both
        stays. Returns (the triples that were not there and are now, the
        triples that were there and are gone)."""
        return self.store.change(self.name, added, removed)

    def triples(self):
        return self.store.triples(self.name)

    def __len__(self):
        return self.store.size(self.name)

    def rdf(self):
        """The part as an rdflib graph, for a reader outside the runner.
        Only the store rdflib returns the graph that it works on."""
        return self.store.rdf(self.name)

    def turtle(self):
        return self.store.turtle(self.name)


# ------------------------------------------------------------------ stores

class Store:
    """What every store does the same way. A subclass gives the engine:
    _select, _construct, _modify, _change, _dump and version."""

    name = None
    #: How a query gets its values.
    values = None
    #: The form of a write when the setting names none.
    writes = NATIVE
    joins = 'the planner of the store'
    #: What the store changes in the text of a query, in words.
    adaptations = ()

    def __init__(self, options=()):
        self.options = tuple(options)
        if SPLIT in options:
            self.writes = SPLIT
        elif NATIVE in options:
            self.writes = NATIVE
        elif STAGE in options:
            self.writes = STAGE
        self.seconds = 0.0
        #: The part of `seconds` that told a caller what its writes state.
        self.stated_seconds = 0.0
        self.main = None
        self._parts = {}
        self._prefixes = {}
        #: The copy of each part in Python, as a set of triples.
        self._copy = {}
        #: The parts whose copy is behind the store, after a write().
        self._behind = set()
        self._graphs = {}
        self._timing = False
        #: The literals that the store keeps in another form: {given: kept},
        #: both in the syntax of N-Triples.
        self.rewrites = {}

    # -- the clock

    def clock(self):
        """The milliseconds that the engine worked so far."""
        return self.seconds * 1000

    def stated_clock(self):
        """The milliseconds of clock() that told a caller what its writes
        state (write_stated()): the read before a write, or the move of a
        staged write."""
        return self.stated_seconds * 1000

    @contextlib.contextmanager
    def _engine(self):
        if self._timing:
            yield
            return
        self._timing = True
        t0 = perf_counter()
        try:
            yield
        finally:
            self.seconds += perf_counter() - t0
            self._timing = False

    # -- the parts

    def part(self, name, main=False):
        """The part of a name. The main part is the one that an update
        without a graph writes: the graph of the run."""
        if name not in self._parts:
            if main:
                if self.main is not None:
                    raise StoreError('the store has a main part already: %s' % self.main)
                self.main = name
            self._open(name)
            self._parts[name] = Part(self, name)
        return self._parts[name]

    def _open(self, name):
        self._copy[name] = set()

    def spec(self):
        return '+'.join((self.name,) + self.options)

    def describe(self):
        """The store and the form of its queries, for the record of a run."""
        return {'store': self.name, 'setting': self.spec(), 'version': self.version(), 'joins': self.joins,
                'writes': WRITES[self.writes],
                'stated': ('the triples of the staging graph of the write' if self.writes == STAGE
                           else 'a CONSTRUCT read of the INSERT template before the write'),
                'rules': 'the SPARQL Update as written', 'values': self.values,
                'adaptations': list(self.adaptations)}

    def version(self):
        return ''

    def close(self):
        """Give back what the store holds outside Python."""

    # -- reading

    def select(self, text, bindings, parts):
        with self._engine():
            return self._select(text, bindings, parts)

    def construct(self, text, bindings, parts):
        with self._engine():
            return set(self._construct(text, bindings, parts))

    def _current(self, part):
        """The copy of a part, read again from the store when a write()
        left it behind. The read is outside the clock of the engine."""
        if part in self._behind:
            self._copy[part] = self._dump(part)
            self._graphs.pop(part, None)
            self._behind.discard(part)
        return self._copy[part]

    def triples(self, part):
        """The triples of a part. The caller does not change the set."""
        return self._current(part)

    def size(self, part):
        return len(self._current(part))

    def _has(self, part):
        return self._current(part).__contains__

    def bind(self, part, prefix, namespace):
        self._prefixes.setdefault(part, {})[str(prefix)] = str(namespace)
        self._graphs.pop(part, None)

    def rdf(self, part):
        current = self._current(part)
        if part not in self._graphs:
            import rdflib
            graph = rdflib.Graph()
            for prefix, namespace in self._prefixes.get(part, {}).items():
                graph.bind(prefix, rdflib.Namespace(namespace))
            for triple in current:
                graph.add(triple)
            self._graphs[part] = graph
        return self._graphs[part]

    def turtle(self, part):
        """The part as Turtle, read from the store itself. The copy in
        Python must agree with it."""
        copy = self._current(part)
        found = self._dump(part)
        if found != copy:
            lost, extra = copy - found, found - copy
            raise StoreError('the store %s holds other triples of %s than the runner counts: %d lack, %d more, '
                             'such as %s' % (self.name, part, len(lost), len(extra),
                                             ' '.join(nt(x) for x in next(iter(lost or extra)))))
        return self.rdf(part).serialize(format='turtle')

    # -- writing

    def load(self, part, path):
        import rdflib
        graph = rdflib.Graph()
        graph.parse(path)
        for prefix, namespace in graph.namespaces():
            self._prefixes.setdefault(part, {}).setdefault(str(prefix), str(namespace))
        self.add(part, set(graph))

    def _kept(self, term):
        """A term in the form that the store keeps it in."""
        return canon(term)

    def _keep(self, triples):
        kept = self._kept
        return {(kept(s), kept(p), kept(o)) for s, p, o in triples}

    def add(self, part, triples):
        has = self._has(part)
        given = self._keep(triples)
        with self._engine():
            new = {t for t in given if not has(t)}
            self._change(part, new, ())
        self._moved(part, new, ())
        return new

    def stated(self, part, text, bindings):
        m = MODIFY.match(text)
        if not m or m.group('insert') is None:
            return None
        query = m.group('prologue') + 'CONSTRUCT {' + m.group('insert') + '}\nWHERE ' + m.group('where')
        return self._keep(self.construct(query, bindings, (part,)))

    def write_stated(self, part, text, bindings, read=True, counts=False):
        """The form of a store without `stage`: the read of stated(), when
        `read` asks for it, then the write."""
        found = None
        if read:
            t0 = self.seconds
            found = self.stated(part, text, bindings)
            self.stated_seconds += self.seconds - t0
        if counts:
            added, removed = self.update(part, text, bindings)
            return found, added, removed
        self.write(part, text, bindings)
        return found, None, None

    def change(self, part, added, removed):
        has = self._has(part)
        plus, minus = self._keep(added), self._keep(removed)
        with self._engine():
            gone = {t for t in minus if t not in plus and has(t)}
            new = {t for t in plus if not has(t)}
            self._change(part, new, gone)
        self._moved(part, new, gone)
        return new, gone

    def update(self, part, text, bindings):
        m = MODIFY.match(text)
        if self.writes == SPLIT and m and (m.group('delete') is not None or m.group('insert') is not None):
            return self._split(part, m, bindings)
        before = self.triples(part)
        with self._engine():
            self._modify(part, text, bindings)
        after = self._dump(part)
        self._copy[part] = after
        self._graphs.pop(part, None)
        self._behind.discard(part)
        return after - before, before - after

    def write(self, part, text, bindings):
        """A write without the read of what it changed. The copy of the
        part is behind until something reads it (`_current`). A split
        write knows its changes, so it keeps the copy in step."""
        m = MODIFY.match(text)
        if self.writes == SPLIT and m and (m.group('delete') is not None or m.group('insert') is not None):
            self._split(part, m, bindings)
            return
        with self._engine():
            self._modify(part, text, bindings)
        self._behind.add(part)

    def _split(self, part, m, bindings):
        """A write of one operation as two reads and one change. Both reads
        see the graph before the change. A triple that both templates match
        stays: it is neither removed nor added."""
        found = {}
        for which in ('delete', 'insert'):
            if m.group(which) is not None:
                query = m.group('prologue') + 'CONSTRUCT {' + m.group(which) + '}\nWHERE ' + m.group('where')
                found[which] = self._keep(self.construct(query, bindings, (part,)))
        insert = found.get('insert', set())
        has = self._has(part)
        with self._engine():
            removed = {t for t in found.get('delete', ()) if t not in insert and has(t)}
            added = {t for t in insert if not has(t)}
            self._change(part, added, removed)
        self._moved(part, added, removed)
        return added, removed

    def _moved(self, part, added, removed):
        """Keep the copy in step with a change that the store made."""
        if added or removed:
            copy = self._current(part)
            copy.difference_update(removed)
            copy.update(added)
            self._graphs.pop(part, None)

    def _graph(self, part):
        return GRAPH + part


class Rdflib(Store):
    """rdflib: one graph per part, in memory. The store works on the graphs
    themselves and keeps no copy."""

    name = 'rdflib'
    values = 'initBindings of rdflib'
    #: The first version of rdflib that collects all solutions of a WHERE
    #: clause before it writes, as the standard says.
    NATIVE_FROM = (7, 3)

    def __init__(self, options=()):
        super().__init__(options)
        if self.writes == NATIVE:
            import rdflib
            found = tuple(int(n) for n in rdflib.__version__.split('.')[:2] if n.isdigit())
            if found < self.NATIVE_FROM:
                raise StoreError('rdflib %s writes while it still evaluates the WHERE clause of an update: '
                                 'install rdflib %d.%d or newer, or name the store rdflib+split'
                                 % ((rdflib.__version__,) + self.NATIVE_FROM))
        self.graphs = {}
        self.plain = PLAIN in options
        self.joins = 'the order of rdflib' if self.plain else 'the greedy order of tools/ac/sparql_order.py'

    def version(self):
        import rdflib
        return rdflib.__version__

    def _open(self, name):
        if name not in self.graphs:
            import rdflib
            self.graphs[name] = rdflib.Graph()

    def _order(self):
        if self.plain:
            return contextlib.nullcontext()
        from ac.sparql_order import greedy_order
        return greedy_order()

    def _source(self, parts):
        graph = self.graphs[parts[0]]
        for other in parts[1:]:
            graph = graph + self.graphs[other]
        return graph

    def select(self, text, bindings, parts):
        # The union of two parts is made before the clock starts.
        source = self._source(parts)
        with self._engine(), self._order():
            res = source.query(text, initBindings=bindings)
            return [str(v) for v in res.vars or ()], [tuple(row) for row in res]

    def construct(self, text, bindings, parts):
        source = self._source(parts)
        with self._engine(), self._order():
            return set(source.query(text, initBindings=bindings))

    def _modify(self, part, text, bindings):
        with self._order():
            self.graphs[part].update(text, initBindings=bindings)

    def _change(self, part, added, removed):
        graph = self.graphs[part]
        for triple in removed:
            graph.remove(triple)
        for triple in added:
            graph.add(triple)

    def _moved(self, part, added, removed):
        pass

    def _keep(self, triples):
        return triples

    def _dump(self, part):
        return set(self.graphs[part])

    def triples(self, part):
        return set(self.graphs[part])

    def size(self, part):
        return len(self.graphs[part])

    def _has(self, part):
        return self.graphs[part].__contains__

    def load(self, part, path):
        self.graphs[part].parse(path)

    def add(self, part, triples):
        graph = self.graphs[part]
        with self._engine():
            new = {t for t in triples if t not in graph}
            for triple in new:
                graph.add(triple)
        return new

    def update(self, part, text, bindings):
        m = MODIFY.match(text)
        if self.writes == SPLIT and m and (m.group('delete') is not None or m.group('insert') is not None):
            return self._split(part, m, bindings)
        before = set(self.graphs[part])
        with self._engine():
            self._modify(part, text, bindings)
        after = set(self.graphs[part])
        return after - before, before - after

    def write(self, part, text, bindings):
        m = MODIFY.match(text)
        if self.writes == SPLIT and m and (m.group('delete') is not None or m.group('insert') is not None):
            self._split(part, m, bindings)
            return
        with self._engine():
            self._modify(part, text, bindings)

    def bind(self, part, prefix, namespace):
        import rdflib
        self.graphs[part].bind(prefix, rdflib.Namespace(str(namespace)))

    def rdf(self, part):
        return self.graphs[part]

    def turtle(self, part):
        return self.graphs[part].serialize(format='turtle')


class Oxigraph(Store):
    """Oxigraph, in memory, through pyoxigraph. The main part is the default
    graph, so that a rule, which names no graph, writes it. Every other part
    is a named graph. With the option `stage`, a write of a box puts its
    INSERT template into a staging graph, and the store moves the staged
    triples into the part (write_stated()). No part takes the name of a
    graph that the store uses itself (OWN)."""

    name = 'oxigraph'
    values = 'written into the text (substitute)'
    adaptations = ('a group in the replacement text of REPLACE is written ${1}: Oxigraph reads $1_ as a '
                   'group with the name 1_',)
    #: The names of the graphs that the store uses itself: `probe`, in which
    #: _kept() probes a literal, and `stage-1`, `stage-2` and so on, the
    #: staging graphs of write_stated().
    OWN = re.compile(r'(probe|%s(-\d+)?)$' % STAGE)
    #: The variable of the staging graph in the staged text of a write.
    STAGED = 'fincomp_ac_stage'

    def __init__(self, options=()):
        super().__init__(options)
        try:
            import pyoxigraph
        except ImportError:
            raise StoreError('the store oxigraph needs pyoxigraph: pip install pyoxigraph')
        self.ox = pyoxigraph
        self.db = pyoxigraph.Store()
        self._in_cache, self._out_cache, self._kept_cache = {}, {}, {}
        self._braced = {}
        #: The staged form of each write text, made once.
        self._staged = {}
        #: The staged writes so far: each one gets a staging graph of its own.
        self._stages = 0

    def version(self):
        return self.ox.__version__

    def part(self, name, main=False):
        if self.OWN.match(name):
            raise StoreError('a part of oxigraph cannot be named %s: the store uses a graph of that name itself'
                             % name)
        return super().part(name, main)

    def _node(self, part):
        return self.ox.DefaultGraph() if part == self.main else self.ox.NamedNode(self._graph(part))

    def _in(self, term):
        found = self._in_cache.get(term)
        if found is None:
            from rdflib import Literal, URIRef
            ox = self.ox
            if isinstance(term, URIRef):
                found = ox.NamedNode(str(term))
            elif isinstance(term, Literal):
                if term.language:
                    found = ox.Literal(str(term), language=term.language)
                elif term.datatype is not None and str(term.datatype) != XSD_STRING:
                    found = ox.Literal(str(term), datatype=ox.NamedNode(str(term.datatype)))
                else:
                    found = ox.Literal(str(term))
            else:
                raise StoreError('a blank node, which only the store rdflib keeps')
            self._in_cache[term] = found
        return found

    def _out(self, term):
        if term is None:
            return None
        found = self._out_cache.get(term)
        if found is None:
            from rdflib import Literal, URIRef
            ox = self.ox
            if isinstance(term, ox.NamedNode):
                found = URIRef(term.value)
            elif isinstance(term, ox.Literal):
                if term.language:
                    found = Literal(term.value, lang=term.language)
                elif term.datatype.value != XSD_STRING:
                    found = Literal(term.value, datatype=URIRef(term.datatype.value))
                else:
                    found = Literal(term.value)
            else:
                raise StoreError('the store oxigraph returned %s: a blank node, which only rdflib keeps' % term)
            self._out_cache[term] = found
        return found

    def _kept(self, term):
        """Oxigraph keeps a typed literal as its value, so the type or the
        text can change. The store writes such a literal into a graph of
        its own and reads it back, once per literal."""
        term = canon(term)
        if getattr(term, 'datatype', None) is None:
            return term
        found = self._kept_cache.get(term)
        if found is None:
            ox = self.ox
            probe = ox.NamedNode(GRAPH + 'probe')
            self.db.add(ox.Quad(probe, probe, self._in(term), probe))
            found = self._out(next(iter(self.db.quads_for_pattern(None, None, None, probe))).object)
            self.db.remove_graph(probe)
            self._kept_cache[term] = found
            if found != term:
                self.rewrites[nt(term)] = nt(found)
        return found

    def _text(self, text, bindings):
        """The text that Oxigraph gets: the groups in braces, then the
        values written in."""
        braced = self._braced.get(text)
        if braced is None:
            braced = self._braced[text] = braces(text)
        return substitute(braced, bindings)

    def _run(self, text, bindings, parts):
        try:
            return self.db.query(self._text(text, bindings), default_graph=[self._node(p) for p in parts])
        except (SyntaxError, RuntimeError, OSError) as exc:
            raise StoreError('oxigraph refused a query: %s' % exc)

    def _select(self, text, bindings, parts):
        res = self._run(text, bindings, parts)
        names = [v.value for v in res.variables]
        width = range(len(names))
        out = self._out
        return names, [tuple(out(row[i]) for i in width) for row in res]

    def _construct(self, text, bindings, parts):
        out = self._out
        return [(out(t.subject), out(t.predicate), out(t.object)) for t in self._run(text, bindings, parts)]

    def _modify(self, part, text, bindings):
        text = self._text(text, bindings)
        if part != self.main:
            # An update writes the default graph. One operation gets the
            # graph of its part with WITH. More than one has no such form.
            m = _one(text)
            if not m:
                raise StoreError('an update of several operations writes only the main part of oxigraph')
            text = text[:m.end('prologue')] + '\nWITH <%s>\n' % self._graph(part) + text[m.end('prologue'):]
        try:
            self.db.update(text)
        except (SyntaxError, RuntimeError, OSError) as exc:
            raise StoreError('oxigraph refused an update: %s' % exc)

    def write_stated(self, part, text, bindings, read=True, counts=False):
        """The staged form, under the option `stage`, for a write of one
        operation with an INSERT template on the main part: one SPARQL
        Update with its INSERT template in a staging graph, then the move
        of the staged triples into the part. stated_clock() counts the
        move. Any other write takes the form of Store.

        Oxigraph keeps a removed triple in the lists of its graph and of
        its terms. So each write gets a staging graph of its own: in one
        graph for all writes, the move would take longer with each write.
        The staged copies still make the lists of their terms longer."""
        m = _one(text) if self.writes == STAGE and part == self.main else None
        if not m or m.group('insert') is None:
            return super().write_stated(part, text, bindings, read, counts)
        staged = self._staged.get(text)
        if staged is None:
            staged = self._staged[text] = (
                m.group('prologue') + ('DELETE {%s}\n' % m.group('delete') if m.group('delete') is not None else '')
                + 'INSERT { GRAPH ?%s {%s} }\nWHERE %s' % (self.STAGED, m.group('insert'), m.group('where')))
        from rdflib import URIRef
        self._stages += 1
        graph = self._graph('%s-%d' % (STAGE, self._stages))
        before = self.triples(part) if counts else None
        ox, out = self.ox, self._out
        stage, node = ox.NamedNode(graph), self._node(part)
        with self._engine():
            try:
                self._modify(part, staged, dict(bindings, **{self.STAGED: URIRef(graph)}))
                t0 = perf_counter()
                quads = list(self.db.quads_for_pattern(None, None, None, stage))
                # Decode first: a term that _out refuses stops the write before the move.
                found = {(out(q.subject), out(q.predicate), out(q.object)) for q in quads}
                if quads:
                    self.db.extend([ox.Quad(q.subject, q.predicate, q.object, node) for q in quads])
            finally:
                # No staging graph stays, also after a write that failed.
                self.db.remove_graph(stage)
            self.stated_seconds += perf_counter() - t0
        if not counts:
            self._behind.add(part)
            return found, None, None
        after = self._dump(part)
        self._copy[part] = after
        self._graphs.pop(part, None)
        self._behind.discard(part)
        return found, after - before, before - after

    def _quad(self, part, triple):
        s, p, o = triple
        return self.ox.Quad(self._in(s), self._in(p), self._in(o), self._node(part))

    def _change(self, part, added, removed):
        for triple in removed:
            self.db.remove(self._quad(part, triple))
        if added:
            self.db.extend([self._quad(part, triple) for triple in added])

    def _dump(self, part):
        out = self._out
        return {(out(q.subject), out(q.predicate), out(q.object))
                for q in self.db.quads_for_pattern(None, None, None, self._node(part))}


class GraphDB(Store):
    """GraphDB over HTTP, in a repository of its own, without a rule set.
    Each part is a named graph, and each request names the graphs that it
    reads and writes. The module creates the repository when the store
    opens and deletes it when the store closes."""

    name = 'graphdb'
    values = 'bindings of the protocol ($name)'

    def __init__(self, options=(), url=None):
        super().__init__(options)
        self.url = (url or _graphdb_url()).rstrip('/')
        parsed = urllib.parse.urlsplit(self.url)
        self._host, self._port = parsed.hostname, parsed.port or 80
        self._conn = None
        self._cache = {}
        self.repository = None
        self._version = None
        self.version()
        self.repository = 'fincomp-ac-run-' + uuid.uuid4().hex[:10]
        edge = '----stores' + uuid.uuid4().hex
        body = ('--%s\r\nContent-Disposition: form-data; name="config"; filename="config.ttl"\r\n'
                'Content-Type: text/turtle\r\n\r\n%s\r\n--%s--\r\n'
                % (edge, CONFIG % (self.repository, MARK), edge)).encode()
        self._http('POST', '/rest/repositories', body, {'Content-Type': 'multipart/form-data; boundary=' + edge})
        atexit.register(self.close)

    # -- HTTP

    def _http(self, method, path, body=None, headers=None):
        """The body of the answer, over one connection that stays open."""
        for attempt in (1, 2):
            if self._conn is None:
                self._conn = http.client.HTTPConnection(self._host, self._port, timeout=600)
            try:
                self._conn.request(method, path, body=body, headers=dict(headers or {}))
                answer = self._conn.getresponse()
                data = answer.read()
                break
            except (http.client.HTTPException, OSError) as exc:
                self._conn.close()
                self._conn = None
                if attempt == 2:
                    raise StoreError('GraphDB does not answer at %s (%s). Start GraphDB, or name its address in '
                                     'hub.json (stores.graphdb).' % (self.url, exc))
        if answer.status >= 400:
            raise StoreError('GraphDB answered %d to %s %s: %s'
                             % (answer.status, method, path.split('?')[0], data.decode('utf-8', 'replace')[:800]))
        return data

    def _post(self, path, fields, accept=None):
        headers = {'Content-Type': 'application/x-www-form-urlencoded; charset=utf-8'}
        if accept:
            headers['Accept'] = accept
        return self._http('POST', path, urllib.parse.urlencode(fields).encode('utf-8'), headers)

    def version(self):
        if self._version is None:
            info = json.loads(self._http('GET', '/rest/info/version', headers={'Accept': 'application/json'}))
            self._version = str(info.get('productVersion', ''))
        return self._version

    def close(self):
        if self.repository:
            rid, self.repository = self.repository, None
            try:
                self._http('DELETE', '/rest/repositories/' + rid)
            except StoreError:
                pass
        if self._conn is not None:
            self._conn.close()
            self._conn = None

    @classmethod
    def sweep(cls, url=None):
        """Delete the repositories that this module created and that a
        stopped process left behind. Returns their ids."""
        probe = cls.__new__(cls)
        Store.__init__(probe)
        probe.url = (url or _graphdb_url()).rstrip('/')
        parsed = urllib.parse.urlsplit(probe.url)
        probe._host, probe._port, probe._conn, probe.repository = parsed.hostname, parsed.port or 80, None, None
        found = json.loads(probe._http('GET', '/rest/repositories', headers={'Accept': 'application/json'}))
        gone = [r['id'] for r in found if r.get('title') == MARK]
        for rid in gone:
            probe._http('DELETE', '/rest/repositories/' + rid)
        probe.close()
        return gone

    # -- terms

    def _term(self, cell):
        key = (cell['type'], cell['value'], cell.get('datatype'), cell.get('xml:lang'))
        found = self._cache.get(key)
        if found is None:
            from rdflib import Literal, URIRef
            kind, value, datatype, lang = key
            if kind == 'uri':
                found = URIRef(value)
            elif kind in ('literal', 'typed-literal'):
                if lang:
                    found = Literal(value, lang=lang)
                elif datatype and datatype != XSD_STRING:
                    found = Literal(value, datatype=URIRef(datatype))
                else:
                    found = Literal(value)
            else:
                raise StoreError('GraphDB returned a blank node, which only the store rdflib keeps')
            self._cache[key] = found
        return found

    def _fields(self, text, bindings, parts):
        return [('query', text)] + [('default-graph-uri', self._graph(p)) for p in parts] \
            + [('$' + str(k), nt(v)) for k, v in bindings.items()]

    def _repo(self):
        if not self.repository:
            raise StoreError('the store graphdb is closed')
        return '/repositories/' + self.repository

    def _select(self, text, bindings, parts):
        data = json.loads(self._post(self._repo(), self._fields(text, bindings, parts),
                                     'application/sparql-results+json'))
        names = data['head'].get('vars', [])
        term = self._term
        return names, [tuple(term(row[n]) if n in row else None for n in names)
                       for row in data['results']['bindings']]

    def _construct(self, text, bindings, parts):
        data = json.loads(self._post(self._repo(), self._fields(text, bindings, parts), 'application/rdf+json'))
        from rdflib import URIRef
        term = self._term
        return [(URIRef(s), URIRef(p), term(o)) for s, about in data.items() for p, objects in about.items()
                for o in objects]

    def _modify(self, part, text, bindings):
        graph = self._graph(part)
        fields = [('update', text), ('using-graph-uri', graph), ('insert-graph-uri', graph),
                  ('remove-graph-uri', graph)] + [('$' + str(k), nt(v)) for k, v in bindings.items()]
        self._post(self._repo() + '/statements', fields)

    def _change(self, part, added, removed):
        graph = self._graph(part)
        blocks = ['%s DATA { GRAPH <%s> {\n%s} }' % (verb, graph, nt_lines(triples))
                  for verb, triples in (('DELETE', removed), ('INSERT', added)) if triples]
        if blocks:
            self._post(self._repo() + '/statements', [('update', ' ;\n'.join(blocks))])

    def _dump(self, part):
        names, rows = self._select('SELECT ?s ?p ?o WHERE { ?s ?p ?o }', {}, (part,))
        return set(rows)


def _graphdb_url():
    """The address of GraphDB: the hub's configuration (hub.json,
    `stores.graphdb`), or this machine."""
    from app import paths
    try:
        return str((paths.config().get('stores') or {}).get('graphdb') or GRAPHDB_URL)
    except paths.ConfigError:
        return GRAPHDB_URL
