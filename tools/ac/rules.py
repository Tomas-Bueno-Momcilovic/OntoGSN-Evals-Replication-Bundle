"""The OntoGSN rules a run of the auditing process applies, as SPARQL or as SWRL.

Every rule of OntoGSN exists twice upstream: as a SWRL rule in the ontology
(`swrl:Imp` in vendor/ontogsn/ontology/ontogsn-main.ttl, and in the
augmentation's vocabulary) and as a SPARQL update (vendor/ontogsn/ontology/queries/rules/
for the core, vendor/ontogsn/augmentation/queries/rules/ for the augmentation). The two
are twins: one id (RL-GSN-solution_propagation_true, RL-AUG-conforming_report_confirms_solution), one name. A copy under process/ontogsn/ at the
vendored path replaces the SPARQL file, as it does everywhere else. For the
SWRL rules, a file `process/ontogsn/ontology/ontogsn-main.ttl` or
`process/ontogsn/augmentation/ontogsn-augmentation.ttl` holds improved
forms, and each replaces the vendored rule with its label (`swrl_sources`).
The hub holds no such copy of a rule.

A run picks one engine and keeps it:

* `sparql` runs the SPARQL twins. They replace a flag rather than add a second
  one (DELETE, then INSERT) and carry guards the SWRL cannot state (RL-GSN-solution_propagation_true: no
  other solution of the claim fails).
* `swrl` hands the SWRL twins to the reasoners of tools/reasoners/ that
  `REASONERS` names: Openllet, and then the SWRLAPI with its Drools
  engine. Each selected rule goes to the first of them that
  runs it, and the reasoner package says which that is (`assign`). A
  reasoner without a rule does not start. A reasoner gets the whole graph
  of the run and all its rules in one pass, and the pass runs the rules
  until nothing changes. The runner adds the rule triples of the pass to
  the graph. With two reasoners, a result of one can be the input of the
  other: a reasoner runs again when the other added a triple after its
  last pass (`Reasoners.run`). A rule with `swrlx:makeOWLThing` makes a
  node, and only the SWRLAPI runs it. That reasoner names the node from a
  random number, and makes it again in each pass. So the engine gives the
  node the name that the SPARQL twin gives it (`name_nodes`): a later pass
  finds the node and adds nothing, and both engines hold one node under
  one name. A reasoner removes nothing and negates nothing. So a run keeps the rule triples apart from the triples of its
  boxes (`Layer`): after a box, the reasoners derive them again from the
  triples of the boxes alone, and a rule triple whose premise is gone
  goes too. Under the profile `rules` (`PROFILE`) a reasoner gets the
  declarations of the ontology and its rules only, so a class atom matches
  a stated type. The reasoners need a JDK 11 or newer. Without one, the
  engine stops with a message that says what to install.

The process spec names the rules a run applies (`rules.select`, in order) and
the default engine (`rules.engine`), and the selected rules that are guarded
under `swrl` (`rules.guarded`, see `Reasoners`). Each selected id must have both twins, so
that a run under either engine applies the same rules.

The rules run after every box, and all of them run, under both engines
(`apply`). Under `sparql`, a round runs every selected rule once, in the
order of the selection, and the rounds repeat until one changes nothing.
Under `swrl`, the reasoners get all rules in a pass, and a pass runs them
until nothing changes. So no engine leaves a rule out, no test in Python
decides whether a rule runs, and the times of the two engines compare.

Under `sparql`, the store compares the graph once per round, to learn
whether the round changed it. That read is outside the clock of the engine.
With `counts`, the store compares the graph after each rule: then the result
says what each rule added and removed. That form is for a diagnosis and for
the log of the hub, and not for a measurement.
"""

from __future__ import annotations

import atexit
import os
import re
import time

from ac import config
from app import paths

ENGINES = ('sparql', 'swrl')
#: The reasoners of tools/reasoners/ behind the engine `swrl`, in their
#: order: a rule goes to the first that runs it, and the first has the first
#: pass (`docs/EVALS.md`).
REASONERS = ('openllet', 'swrlapi')
#: The reasoner of a `Reasoning` that names none: the one that runs every
#: rule. `tools/eval_reasoners.py` strips its inputs with it.
REASONER = 'swrlapi'
#: The profile under which a reasoner gets the ontology.
PROFILE = 'rules'
#: The most passes of the reasoners after one box.
PASSES = 20
#: Seconds for one pass of a reasoner, and for its start: the timeout of the
#: evaluations (`docs/EVALS.md`, "Constants").
TIMEOUT = 600
#: The heap limit of each Java reasoner in an evaluation (`docs/EVALS.md`,
#: "Constants"). A run names its heap (`Run.memory` of tools/ac/runner.py):
#: a run of the hub names none, and Java takes its default.
HEAP = '8g'
#: The end of the name of the log entry of the guarded rules of a reasoner.
GUARDED = ' (guarded)'

#: The vendored SPARQL rules, core then augmentation, and our copies of them.
CORE_DIR = os.path.join(config.ONTOGSN, 'ontology', 'queries', 'rules')
LOCAL_CORE_DIR = paths.at(paths.ONTOGSN_LOCAL + '/ontology/queries/rules', config.ROOT)
AUGMENTATION_DIR = os.path.join(config.ONTOGSN, 'augmentation')
RULES_DIR = os.path.join(AUGMENTATION_DIR, 'queries', 'rules')
# Our improved copies of vendored rules, one per vendored file name.
LOCAL_RULES_DIR = paths.at(paths.ONTOGSN_LOCAL + '/augmentation/queries/rules', config.ROOT)
#: The files whose `swrl:Imp` rules are the SWRL twins.
SWRL_SOURCES = (os.path.join(config.ONTOGSN, 'ontology', 'ontogsn-main.ttl'),
                os.path.join(config.ONTOGSN, 'augmentation', 'ontogsn-augmentation.ttl'))

#: Our improved SWRL forms, at the vendored path of the core ontology. The
#: file holds only the rules that differ. Each replaces the vendored rule
#: with the same `rdfs:label`.
LOCAL_SWRL = paths.at(paths.ONTOGSN_LOCAL + '/ontology/ontogsn-main.ttl', config.ROOT)
#: The same for the augmentation.
LOCAL_SWRL_AUGMENTATION = paths.at(paths.ONTOGSN_LOCAL + '/augmentation/ontogsn-augmentation.ttl', config.ROOT)
#: The local file of each file of `SWRL_SOURCES`, in the same order.
LOCAL_SWRLS = (LOCAL_SWRL, LOCAL_SWRL_AUGMENTATION)

HEADER = re.compile(r'(?m)^#\s+(name):\s+(.*?)\s*$')


class RuleError(Exception):
    """A selection that names a rule one engine lacks, an unknown engine, or
    rules that did not finish. For rules that did not finish under `swrl`,
    `stats` holds what `Reasoners.run` gives, up to the pass that failed:
    the entry of its reasoner has a `status`, 'timeout' or 'error'."""

    stats = None
    status = None


class Rule:
    """One rule under one engine: its id, its name, and what runs it (an
    update text, or a body and a head of atoms)."""

    def __init__(self, rid, name, engine, text=None, body=None, head=None, source=None):
        self.id, self.name, self.engine = rid, name, engine
        self.text, self.body, self.head, self.source = text, body, head, source
        #: For a SWRL rule outside OntoGSN: the text of its SPARQL twin
        #: (`made_name` reads the name of a new node from it).
        self.twin = None

    def __repr__(self):
        return '<%s %s>' % (self.engine, self.id)


# ------------------------------------------------------------------ SPARQL

def rule_order(registry):
    """{file name: place} from the column 'order' of a vendored registry. The
    rules do not all reach the same result in every order, so they run in the
    order that upstream gives them."""
    import csv
    with open(registry, encoding='utf-8', newline='') as fh:
        return {os.path.basename(row['file']): int(row['order'])
                for row in csv.DictReader(fh) if row['order']}


def in_order(names, registry):
    """The values of {file name: path}, in the order of the registry. A name
    that the registry does not list comes last."""
    order = rule_order(registry)
    return [names[n] for n in sorted(names, key=lambda n: (order.get(n, 10 ** 9), n))]


def rule_paths():
    """The rule files of the augmentation in the order they run: the vendored
    ones, each replaced by its copy under process/ontogsn/ when there is one."""
    names = {}
    for folder in (RULES_DIR, LOCAL_RULES_DIR):
        if os.path.isdir(folder):
            for name in os.listdir(folder):
                if name.endswith('.rq'):
                    names[name] = os.path.join(folder, name)
    return in_order(names, os.path.join(AUGMENTATION_DIR, 'queries', 'registry.csv'))


def sparql_paths():
    """The SPARQL rule files in the order they run: the core's, then the
    augmentation's, each replaced by its copy under process/ontogsn/ when there
    is one. The order is the one of the vendored registries."""
    names = {}
    for folder in (CORE_DIR, LOCAL_CORE_DIR):
        if os.path.isdir(folder):
            for name in os.listdir(folder):
                if name.endswith('.rq'):
                    names[name] = os.path.join(folder, name)
    return (in_order(names, os.path.join(config.ONTOGSN, 'ontology', 'queries', 'registry.csv'))
            + rule_paths())


_SPARQL = None


def sparql_rules():
    """Every SPARQL rule, as {id: Rule}."""
    global _SPARQL
    if _SPARQL is None:
        out = {}
        for path in sparql_paths():
            with open(path, encoding='utf-8') as fh:
                text = fh.read()
            head = dict(HEADER.findall(text))
            rid = os.path.splitext(os.path.basename(path))[0]
            out[rid] = Rule(rid, head.get('name', ''), 'sparql', text=text, source=path)
        _SPARQL = out
    return _SPARQL


# -------------------------------------------------------------------- SWRL

_SWRL = None
_SOURCES = None


def swrl_sources():
    """What a reasoner gets as the ontology: the files of `SWRL_SOURCES`.
    When a file of `LOCAL_SWRLS` is there, its ontology is a graph in which
    each improved rule stands in the place of the vendored rule with its
    label. Every other triple of the local file is added: the declaration
    of a property that an improved rule reads."""
    global _SOURCES
    if _SOURCES is None:
        out = []
        for source, improved in zip(SWRL_SOURCES, LOCAL_SWRLS):
            if not os.path.isfile(improved):
                out.append(source)
                continue
            import rdflib
            from rdflib.namespace import RDF, RDFS
            from reasoners import prepare
            graph, local = rdflib.Graph(), rdflib.Graph()
            graph.parse(source)
            local.parse(improved)
            vendored = {r.label: r for r in prepare.rules(graph)}
            ours = [str(local.value(imp, RDFS.label) or '') for imp in local.subjects(RDF.type, prepare.SWRL.Imp)]
            unknown = sorted(label for label in ours if label not in vendored)
            if unknown:
                raise RuleError('an improved SWRL rule replaces no vendored rule: %s' % ', '.join(unknown))
            for label in ours:
                for t in vendored[label].triples:
                    graph.remove(t)
            for t in local:
                graph.add(t)
            out.append(graph)
        _SOURCES = out
    return _SOURCES


def add_swrl_sources(paths):
    """Give the reasoners more files beside those of `SWRL_SOURCES`: the
    `swrl:Imp` rules of a tool that runs rules of its own with those of
    OntoGSN, and the declarations of the terms that they read
    (tools/eval_cia.py). `swrl_rules` does not read these files: the tool
    makes its own `Rule` objects."""
    global _SOURCES
    known = swrl_sources()
    _SOURCES = known + [p for p in paths if p not in known]
    _ASSIGNED.clear()


def swrl_rules():
    """Every enabled SWRL rule, as {id: Rule}. A SWRL rule gets the id of the
    SPARQL rule of the same name: its twin. The atoms are those of
    tools/reasoners/prepare.py."""
    global _SWRL
    if _SWRL is None:
        import rdflib
        from reasoners import prepare
        ids = {r.name: rid for rid, r in sparql_rules().items()}
        out = {}
        for path, source in zip(SWRL_SOURCES, swrl_sources()):
            g = source
            if not isinstance(g, rdflib.Graph):
                g = rdflib.Graph()
                g.parse(path)
            for found in prepare.rules(g):
                if not found.enabled:
                    continue
                rid = ids.get(found.label) or str(found.node).split('#')[-1]
                out[rid] = Rule(rid, found.label, 'swrl', body=found.body, head=found.head, source=path)
        _SWRL = out
    return _SWRL


class Reasoning:
    """One reasoner for some SWRL rules: one session of tools/reasoners/,
    opened at the first pass. Close it after the last pass. It also closes
    when Python ends. `memory` is the heap limit of a Java reasoner, for
    example '8g'. Without it, Java takes its own default."""

    def __init__(self, rules, reasoner=None, profile=None, memory=None):
        self.rules = list(rules)
        self.name = reasoner or REASONER
        self.profile = profile or PROFILE
        self.memory = memory
        self._session = None
        #: The warm-up of a session in milliseconds, until `warmup` hands it out.
        self._warmup = None

    def _reasoner(self):
        from reasoners import ReasonerError, get
        try:
            found = get(self.name, memory=self.memory) if self.memory else get(self.name)
            # The data changes little from one pass to the next, also from
            # one box to the next. A bridge that can keep the data does so.
            if hasattr(found, 'keep_data'):
                found.keep_data = True
            found.check()
        except ReasonerError as exc:
            raise RuleError('the engine swrl cannot run with the reasoner %s: %s' % (self.name, exc))
        return found

    def check(self):
        """Raise a RuleError when the reasoner cannot run on this machine."""
        self._reasoner()

    def open(self):
        """The open session. The first call starts the reasoner: the warm-up."""
        if self._session is None:
            from reasoners import ReasonerError
            try:
                # A rule with a DifferentIndividualsAtom matches under OWL
                # only when the data states that its individuals differ.
                session = self._reasoner().open(
                    swrl_sources(), [r.name for r in self.rules], profile=self.profile, timeout=TIMEOUT,
                    unique_names=any(kind == 'different' for r in self.rules for kind, _pred, _args in r.body))
            except ReasonerError as exc:
                raise RuleError('the engine swrl cannot run with the reasoner %s: %s' % (self.name, exc))
            if session.skipped:
                session.close()
                raise RuleError('the reasoner %s does not run a selected rule: %s'
                                % (self.name, '. '.join('%s: %s' % pair for pair in session.skipped)))
            self._session = session
            self._warmup = session.warmup_ms
            # The session itself, not this object: an object that nothing
            # holds any more must still close (__del__).
            atexit.register(session.close)
        return self._session

    def derive(self, graph):
        """One pass over an rdflib graph, or over the prepared data of
        several passes (`prepare.Data` of tools/reasoners/), as a result of
        tools/reasoners/. `result.rule_triples` holds what the rules add."""
        from reasoners import ReasonerError, ReasonerTimeout
        try:
            return self.open().reason(graph, timeout=TIMEOUT)
        except ReasonerError as exc:
            error = RuleError('the reasoner %s did not finish a pass: %s' % (self.name, exc))
            error.status = 'timeout' if isinstance(exc, ReasonerTimeout) else 'error'
            raise error

    def warmup(self):
        """The warm-up of the session in milliseconds, once: the first call
        after the session opened gives it, and every later call None."""
        found, self._warmup = self._warmup, None
        return found

    def close(self):
        session, self._session = self._session, None
        if session is not None:
            atexit.unregister(session.close)
            session.close()

    def __del__(self):
        try:
            self.close()
        except Exception:  # noqa: BLE001
            pass


_ASSIGNED = {}


def assign(rules, reasoners=None):
    """[(the name of a reasoner, its rules)] for some SWRL rules: each rule
    goes to the first reasoner of `reasoners` (default `REASONERS`) that
    runs it. The reasoner package says which rules an engine runs: its
    built-ins, and what it refuses next to the other rules. A reasoner
    without a rule is not in the result. A rule that no reasoner runs is a
    RuleError."""
    from reasoners import ReasonerError, get, prepare
    names = tuple(reasoners or REASONERS)
    key = (names, tuple(r.id for r in rules))
    if key not in _ASSIGNED:
        left, out, why = list(rules), [], []
        for name in names:
            if not left:
                break
            try:
                engine = get(name)
                found = prepare.static(swrl_sources(), [r.name for r in left], builtin=engine.builtin,
                                       refuse=engine.refuses, profile=PROFILE)
            except ReasonerError as exc:
                raise RuleError('the engine swrl cannot run with the reasoner %s: %s' % (name, exc))
            kept = {r.label for r in found.rules}
            why += ['%s: %s' % (name, reason) for _label, reason in found.skipped]
            if kept:
                out.append((name, [r for r in left if r.name in kept]))
            left = [r for r in left if r.name not in kept]
        if left:
            raise RuleError('no reasoner of %s runs a selected rule: %s. %s'
                            % (', '.join(names), ', '.join(r.id for r in left), '. '.join(sorted(set(why)))))
        _ASSIGNED[key] = out
    return [(name, list(mine)) for name, mine in _ASSIGNED[key]]


# --------------------------------------------------------------- new nodes

class Maker:
    """How one SWRL rule makes a node: `swrlx:makeOWLThing(?N, ?A, ...)` in
    its body gives one node per combination of the arguments after `?N`.

    A reasoner keeps that only inside one pass, and gives the node a name
    from a random number. So the fields say how to find the arguments again
    in the rule triples of a pass:

    * `classes` and `values`: the classes and the fixed values that the head
      states about the node.
    * `finders`: per argument, a property of the head that links the node
      and the argument, with its direction ('out': node to argument).
    * `proofs`: the atoms of the body that read only the arguments. Two
      rules with the same head differ in them.

    `finders` is None when the head does not link the node to each
    argument. Then no node of the rule gets a name."""

    def __init__(self, rule, atom):
        from rdflib.namespace import RDF
        self.rule = rule
        self.node = atom[2][0][1]
        self.given = [name for kind, name in atom[2][1:] if kind == 'var']
        self.classes, self.values, finders = set(), set(), {}
        for kind, pred, args in rule.head:
            if kind == 'class' and args[0] == ('var', self.node):
                self.classes.add((RDF.type, pred))
            elif kind == 'prop' and args[0] == ('var', self.node):
                if args[1][0] == 'const':
                    self.values.add((pred, args[1][1]))
                elif args[1][1] in self.given:
                    finders.setdefault(args[1][1], ('out', pred))
            elif kind == 'prop' and args[1] == ('var', self.node) and args[0][0] == 'var' \
                    and args[0][1] in self.given:
                finders.setdefault(args[0][1], ('in', pred))
        self.finders = finders if all(name in finders for name in self.given) else None
        self.proofs = [(kind, pred, args) for kind, pred, args in rule.body
                       if kind in ('class', 'prop')
                       and all(k == 'const' or name in self.given for k, name in args)]
        #: How exact the head is: of two rules that fit a node, the one with
        #: the larger head made it.
        self.size = len(self.classes) + len(self.values)

    def fits(self, node, out, into, has):
        """The arguments of the node as {name: term}, when this rule can
        have made it. Or None. `out` and `into` hold the rule triples of
        the pass about the node, and `has` tests a triple against the graph
        and the pass."""
        if self.finders is None or not (self.classes | self.values) <= out:
            return None
        found = {}
        for name, (way, pred) in self.finders.items():
            terms = {o for p, o in out if p == pred} if way == 'out' else {s for s, p in into if p == pred}
            if len(terms) != 1:
                return None
            found[name] = terms.pop()
        from rdflib.namespace import RDF
        for kind, pred, args in self.proofs:
            terms = [found[name] if k == 'var' else name for k, name in args]
            if not has((terms[0], RDF.type, pred) if kind == 'class' else (terms[0], pred, terms[1])):
                return None
        return found

    def known(self, found, graph):
        """The nodes of the graph that stand for these arguments already:
        each has the classes of the head, and the links to the arguments.
        A node with an `rdf:predicate` counts only when a body atom over
        the arguments has that property: a support link is no context
        link. The SPARQL twin tests the same before it makes a node ("no
        node for this link yet"), and SWRL cannot state that."""
        from rdflib.namespace import RDF
        nodes = None
        for name, (way, pred) in self.finders.items():
            some = set(graph.subjects(pred, found[name]) if way == 'out' else graph.objects(found[name], pred))
            nodes = some if nodes is None else nodes & some
        links = {pred for kind, pred, _args in self.proofs if kind == 'prop'}
        out = set()
        for node in nodes or ():
            if any((node, p, o) not in graph for p, o in self.classes):
                continue
            stated = set(graph.objects(node, RDF.predicate))
            if stated and links and not stated & links:
                continue
            out.add(node)
        return out


def makers(rules):
    """The `Maker` of each rule that makes a node, in the order of the rules."""
    from reasoners import prepare
    return [Maker(rule, atom) for rule in rules for atom in rule.body
            if atom[0] == 'builtin' and str(atom[1]) == prepare.MAKE_THING and atom[2] and atom[2][0][0] == 'var']


_NAMINGS = {}
_NAMES = {}


def _naming(maker):
    """The query that gives the name of the node of a rule: the two `BIND`
    lines with which its SPARQL twin makes the IRI (`?iriKey`, then
    `IRI(...)`). Or None, when the twin has no such lines, or reads a
    variable there that is no argument of `swrlx:makeOWLThing`."""
    rid = maker.rule.id
    if rid not in _NAMINGS:
        query = None
        twin = maker.rule.twin
        if twin is None and rid in sparql_rules():
            twin = sparql_rules()[rid].text
        local = [re.split('[#/]', name)[-1] for name in maker.given]
        if twin is not None:
            key = re.search(r'(?m)^\s*BIND\((.*)\s+AS\s+\?iriKey\s*\)\s*$', twin)
            iri = re.search(r'BIND\(\s*IRI\((.*?)\)\s*AS\s+\?\w+\s*\)', twin, re.S)
            if key and iri and set(re.findall(r'\?(\w+)', key.group(1) + iri.group(1))) - {'iriKey'} <= set(local):
                from rdflib.plugins.sparql import prepareQuery
                query = prepareQuery('SELECT ?madeNode WHERE { BIND(%s AS ?iriKey) BIND(IRI(%s) AS ?madeNode) }'
                                     % (key.group(1), iri.group(1)))
        _NAMINGS[rid] = (query, local)
    return _NAMINGS[rid]


def made_name(maker, found):
    """The name of the node that a rule makes for some arguments: the IRI
    that its SPARQL twin gives it. So a node has one name under both
    engines, and in every pass. Without a naming of the twin, the name is a
    hash of the rule and the arguments, in the namespace of the first
    argument."""
    import hashlib
    import rdflib
    terms = tuple(found[name] for name in maker.given)
    key = (maker.rule.id, terms)
    if key not in _NAMES:
        query, local = _naming(maker)
        name = None
        if query is not None:
            rows = list(rdflib.Graph().query(query, initBindings=dict(zip(local, terms))))
            if rows and isinstance(rows[0][0], rdflib.URIRef):
                name = rows[0][0]
        if name is None:
            space = re.sub(r'[^#/]*$', '', str(terms[0])) if terms else 'urn:made:'
            name = rdflib.URIRef(space + 'N-' + hashlib.sha1(
                '\n'.join([maker.rule.id] + [str(t) for t in terms]).encode('utf-8')).hexdigest()[:16])
        _NAMES[key] = name
    return _NAMES[key]


def name_nodes(triples, graph, found):
    """The rule triples of one pass, with each new node under its stable
    name (`made_name`). A new node is a subject or an object of the pass
    that the graph does not hold. `found` is the result of `makers`.

    When the graph already holds a node for the same arguments under
    another name, the new node is that node (`Maker.known`): a link of the
    pattern has a relationship node from its file. A node whose argument
    is another new node gets its name after that one. A new node that fits
    no rule keeps the name of the reasoner."""
    import rdflib
    triples = list(triples)
    if not found:
        return triples
    out, into = {}, {}
    for s, p, o in triples:
        out.setdefault(s, set()).add((p, o))
        if not isinstance(o, rdflib.Literal):
            into.setdefault(o, set()).add((s, p))
    new = {x for x in set(out) | set(into)
           if (x, None, None) not in graph and (None, None, x) not in graph}
    # Only a node about which a head states a class or a value can be made.
    left = {x for x in new if any((m.classes | m.values) <= out.get(x, set()) for m in found)}
    if not left:
        return triples
    pool = set(triples)

    def has(triple):
        return triple in pool or triple in graph

    names = {}
    while left:
        ready = {}
        for x in left:
            fits = [(m, args) for m in found for args in [m.fits(x, out.get(x, set()), into.get(x, set()), has)]
                    if args is not None]
            # Wait for the name of an argument that is a new node itself.
            fits = [(m, args) for m, args in fits if not any(t in left for t in args.values())]
            if fits:
                ready[x] = max(fits, key=lambda fit: fit[0].size)
        if not ready:
            break
        for x, (maker, args) in ready.items():
            args = {name: names.get(t, t) for name, t in args.items()}
            name = made_name(maker, args)
            # A node that the graph holds for these arguments under another
            # name is the node: the rule makes no second one.
            there = maker.known(args, graph)
            names[x] = name if name in there or not there else min(there)
            left.discard(x)
    return [(names.get(s, s), p, names.get(o, o)) for s, p, o in triples]


class Layer:
    """The inferred triples of a graph: the rule triples that the reasoners
    added, apart from the asserted triples that something else wrote. The
    graph of the store is the union of the two. With a layer, the reasoners
    derive from the asserted triples alone, and the layer becomes what they
    derive: a triple that no longer follows leaves the graph.

    A triple in both layers is asserted. A write that states a triple
    which is already inferred changes nothing in the store, so the writer
    must say what it stated (`state`). Limit: a blank node of the layer
    does not come back from its file as the same node."""

    def __init__(self, triples=()):
        #: The inferred triples, in the form in which the store keeps them.
        self.triples = set(triples)
        #: What the last rebuild did: {'triples', 'added', 'removed', 'ms',
        #: 'asserted', 'read'}, with the size of the layer, the time of the
        #: write to the store, the asserted triples of the graph, and those
        #: of them that the reasoners got.
        self.last = None

    def state(self, triples):
        """Count some triples as asserted from now on: a write stated them."""
        from ac import stores
        canon = stores.canon
        self.triples.difference_update({(canon(s), canon(p), canon(o)) for s, p, o in triples})

    def names(self, terms):
        """True when the layer holds a triple with one of these IRIs as its
        property, or as its class in a type triple. A write whose INSERT
        template names none of them cannot state a triple of the layer."""
        from ac import stores
        for _s, p, o in self.triples:
            if (str(o) if str(p) == stores.RDF_TYPE else str(p)) in terms:
                return True
        return False


class Reasoners:
    """The reasoners behind the engine `swrl`, for the rules of a selection:
    one `Reasoning` per reasoner that gets a rule (`assign`), in the order
    of `REASONERS`. A session opens at the first pass of its reasoner. Close
    them after the last pass.

    `guarded` names the rules of the selection that need the test "no other
    value", which SWRL cannot state: a value only where nothing fails, or a
    value only where the element has none. These rules get sessions of
    their own, which run after the other rules. A property triple of theirs
    enters the graph only where its subject has no value of that property
    yet (`run`). A type triple of theirs enters as it is.

    `memory` gives a reasoner a heap limit: one limit for each reasoner, for
    example '8g', or {the name of a reasoner: its limit}. A reasoner that a
    dict does not name gets the default of Java."""

    def __init__(self, rules, reasoners=None, profile=None, guarded=(), memory=None):
        self.rules = list(rules)
        self.profile = profile or PROFILE
        if not isinstance(memory, dict):
            memory = dict.fromkeys(reasoners or REASONERS, memory)
        held = set(guarded)
        unknown = sorted(held - {r.id for r in self.rules})
        if unknown:
            raise RuleError('a guarded rule is not selected: %s' % ', '.join(unknown))
        self.parts = [Reasoning(mine, name, profile, memory.get(name))
                      for name, mine in assign([r for r in self.rules if r.id not in held], reasoners)]
        #: The sessions of the guarded rules.
        self.guards = [Reasoning(mine, name, profile, memory.get(name))
                       for name, mine in assign([r for r in self.rules if r.id in held], reasoners)]
        #: The rules that make a node: a new node of a pass gets a stable
        #: name (`name_nodes`), so a later pass makes no second copy of it.
        self.makers = makers(self.rules)

    def check(self):
        """Raise a RuleError when a reasoner cannot run on this machine."""
        for part in self.parts + self.guards:
            part.check()

    def named(self):
        """(the properties, the classes) that an atom of the rules names, in
        a body or a head, as sets of IRI strings. Or None, when the reasoners
        need the whole graph.

        Under the profile `rules` a reasoner gets the declarations and the
        rules, and no other axiom. So a triple takes part in a match only
        when a rule names its property, or its class in a type triple. The
        other triples of a graph only cost the time of their transfer. A
        rule with an atom of another kind (the same or different
        individuals, a data range) can read more, and so can the other
        axioms of the profile `full`: then the answer is None."""
        if self.profile != 'rules':
            return None
        props, classes = set(), set()
        for rule in self.rules:
            for kind, pred, _args in rule.body + rule.head:
                if kind == 'prop':
                    props.add(str(pred))
                elif kind == 'class':
                    classes.add(str(pred))
                elif kind != 'builtin':
                    return None
        return props, classes

    def run(self, graph):
        """Run the reasoners over an rdflib graph until none has more to
        add, and put their rule triples into the graph. Each reasoner has one
        pass, in the order of `REASONERS`. A reasoner then has another pass
        only when another reasoner added a triple after its last one. So one
        reasoner has one pass, and two reasoners without a common chain have
        one pass each.

        Then the guarded rules have a pass. A property triple of theirs
        enters only where its subject has no value of that property in the
        graph at that moment: not a stated one, and not one that another
        rule gave. All values of one pass for one subject enter together.
        When a triple entered, the other rules run again. When they add a
        triple, the guarded rules have one more pass, and so on.

        Returns {the name of a reasoner: {'runs', 'added', 'removed', 'ms',
        'engine_ms'}} for the log, with `warmup_ms` in the entry of a
        reasoner whose session opened here. The time `ms` is without the
        warm-up. It holds the passes, the one copy of the graph that
        prepares the data for all passes of the call (`prepare.Data`), and
        the preparation of the triples that a pass added (`Data.add`). The
        guarded rules have an entry under the name of their reasoner with
        `GUARDED` at its end. Its `kept_out` counts the
        triples that the guard did not let in. Its `overtaken` counts the
        subjects and properties where a value entered and another rule
        gave a second value after it: the guard cannot take the first one
        back in the same call.

        A new node of a pass gets its stable name before its triples enter
        (`name_nodes`), so a rule that makes a node adds nothing in a later
        pass. More than `PASSES` passes are a RuleError: then a new node
        fits no rule and keeps the random name of its reasoner, or a chain
        of rules has no end. A RuleError of this call holds the
        entries up to there as `stats`, and the entry of a reasoner whose
        pass did not finish has its `status`."""
        from rdflib.namespace import RDF
        from reasoners import prepare
        stats = {}
        passes = [0]
        # The passes of a call read almost the same data. So the data is
        # prepared once: this copy, and then `data.add` for the triples that
        # a pass added. The time of the copy counts in the first pass, and
        # the time of an add in the pass that derived its triples.
        t0 = time.perf_counter()
        data = prepare.Data(graph)
        copied = [(time.perf_counter() - t0) * 1000]

        def entry(name):
            return stats.setdefault(name, {'runs': 0, 'added': 0, 'removed': 0, 'ms': 0.0, 'engine_ms': 0.0})

        def failed(error):
            for s in stats.values():
                s['ms'], s['engine_ms'] = round(s['ms'], 1), round(s['engine_ms'], 1)
            error.stats = stats
            return error

        def one_pass(one, name):
            """The new rule triples of one pass of a reasoner, and its entry."""
            if passes[0] >= PASSES:
                raise failed(RuleError(
                    'the reasoners %s did not end after %d passes: each pass of one adds a triple that the '
                    'other reads. A new node without a stable name is made again in each pass'
                    % (', '.join(o.name for o in self.parts + self.guards), passes[0])))
            passes[0] += 1
            t0 = time.perf_counter()
            try:
                result = one.derive(data)
            except RuleError as exc:
                s = entry(name)
                s['runs'] += 1
                s['ms'] += (time.perf_counter() - t0) * 1000
                s['status'] = exc.status or 'error'
                raise failed(exc)
            s = entry(name)
            s['runs'] += 1
            s['ms'] += result.ms['pass'] + (copied.pop() if copied else 0.0)
            s['engine_ms'] += result.engine_ms or 0.0
            warmup = one.warmup()
            if warmup is not None:
                s['warmup_ms'] = warmup
            return [t for t in name_nodes(result.rule_triples, graph, self.makers) if t not in graph], s

        let_in = set()
        again = False
        while True:
            grew = False
            due = [one.name for one in self.parts]
            while due:
                for one in self.parts:
                    if one.name not in due:
                        continue
                    added, s = one_pass(one, one.name)
                    for t in added:
                        graph.add(t)
                    t0 = time.perf_counter()
                    data.add(added)
                    s['ms'] += (time.perf_counter() - t0) * 1000
                    s['added'] += len(added)
                    due.remove(one.name)
                    if added:
                        grew = True
                        due += [other.name for other in self.parts if other is not one and other.name not in due]
            # The guarded rules read what the other rules gave. Without a new
            # triple of those, a second pass of the guarded rules finds nothing.
            if again and not grew:
                break
            again = True
            entered, prepared = [], []
            for one in self.guards:
                found, s = one_pass(one, one.name + GUARDED)
                # The graph does not change between the passes of the guards,
                # so all values of one pass for one subject enter together.
                free = [t for t in found if t[1] == RDF.type or (t[0], t[1], None) not in graph]
                s['added'] += len(free)
                s['kept_out'] = s.get('kept_out', 0) + len(found) - len(free)
                entered += free
                prepared.append((s, free))
            for t in entered:
                graph.add(t)
            # The data takes the values after all passes of the guards, as the graph does.
            for s, free in prepared:
                t0 = time.perf_counter()
                data.add(free)
                s['ms'] += (time.perf_counter() - t0) * 1000
            let_in.update(entered)
            if not entered:
                break
        if self.guards:
            # A value that entered, with a second value that a rule gave after it.
            first = {}
            for s, p, o in let_in:
                if p != RDF.type:
                    first.setdefault((s, p), set()).add(o)
            late = sum(1 for (s, p), values in first.items() if set(graph.objects(s, p)) - values)
            if late:
                entry(self.guards[0].name + GUARDED)['overtaken'] = late
        for s in stats.values():
            s['ms'], s['engine_ms'] = round(s['ms'], 1), round(s['engine_ms'], 1)
        return stats

    def close(self):
        for part in self.parts + self.guards:
            part.close()


# --------------------------------------------------------------- selection

def select(ids, engine):
    """The rules of a selection under an engine, in the selection's order.
    Each id must have both twins."""
    if engine not in ENGINES:
        raise RuleError('the engine is one of %s, not %r' % (', '.join(ENGINES), engine))
    sparql, swrl = sparql_rules(), swrl_rules()
    lacking = [i for i in ids if i not in sparql or i not in swrl]
    if lacking:
        raise RuleError('a selected rule needs both twins, SPARQL and SWRL: %s' % ', '.join(lacking))
    return [(sparql if engine == 'sparql' else swrl)[i] for i in ids]


class Stats(dict):
    """What `apply` returns: {the id of a rule, or the name of a reasoner:
    its entry}. Under `sparql` it also says what the call did as a whole:
    `rounds`, and the triples that the rounds `added` and `removed`. A
    triple that one rule of a round adds and another removes counts in
    neither."""

    rounds = 0
    added = 0
    removed = 0


def apply(graph, rules, rounds=10, session=None, layer=None, counts=False):
    """Apply the rules to the graph until nothing changes. All of them run,
    whatever the graph holds. Returns {id: {'runs', 'ms'}} for every rule
    (`Stats`), and with `counts` also 'added' and 'removed' per rule.

    `graph` is a part of a store (tools/ac/stores.py), or an rdflib graph.
    A SPARQL rule runs in the store, as the update that its file holds, and
    its time is the time that the store's engine worked. A round runs every
    rule once, in the order of `rules`, and the rounds repeat until one
    leaves the graph as it was, or `rounds` are done. So the last round of
    a call derives nothing: it shows that the rules are at their end. The
    store compares the graph once per round, outside the clock of its
    engine. With `counts`, it compares after each rule (`Part.update`): the
    graph at the end is the same, and it costs one read of the graph per
    rule. The store rdflib runs a rule under the join order the build uses
    too: rdflib's own makes a cross product of the typed patterns of rule
    group truth_from_report (ac.sparql_order).

    The SWRL rules run in the reasoners of `REASONERS` (`Reasoners`). A
    reasoner reports per pass and not per rule. So the reasoners run all
    rules until nothing changes, and the result holds one entry under the
    name of each reasoner: its passes, the rule triples that it added, its
    time without the warm-up, and the warm-up when its session opened in
    this call. `session` is the open `Reasoners` of the caller. Without it,
    the call opens one and closes it.

    `layer` is the `Layer` of the graph, for the SWRL rules. With it, the
    reasoners derive from the asserted triples alone, and the layer and the
    graph lose every rule triple that no longer follows. `added` of an
    entry is then what the reasoner derived, and not what is new in the
    graph: `layer.last` says what changed. Without a layer, the reasoners
    read the whole graph and only add. The SPARQL rules take no layer:
    their `DELETE` forms remove what no longer holds."""
    from ac import stores
    part = stores.part_of(graph)
    stats = Stats()
    if not rules:
        return stats
    if rules[0].engine == 'swrl':
        stats.update(_reason(part, rules, session, layer))
        return stats
    clock = part.store.clock
    before = None if counts else set(part.triples())
    for _round in range(rounds):
        stats.rounds += 1
        plus, minus = set(), set()
        for rule in rules:
            s = stats.setdefault(rule.id, {'runs': 0, 'added': 0, 'removed': 0, 'ms': 0.0} if counts
                                 else {'runs': 0, 'ms': 0.0})
            t0 = clock()
            try:
                if counts:
                    added, gone = part.update(rule.text)
                else:
                    part.write(rule.text)
            except stores.StoreError as exc:
                raise RuleError('%s: %s' % (rule.id, exc))
            s['ms'] += clock() - t0
            s['runs'] += 1
            if counts:
                s['added'] += len(added)
                s['removed'] += len(gone)
                # A triple that one rule adds and another removes is no change.
                plus, minus = (plus | added) - gone, (minus | gone) - added
        if not counts:
            after = set(part.triples())
            plus, minus = after - before, before - after
            before = after
        if not plus and not minus:
            break
        stats.added += len(plus)
        stats.removed += len(minus)
    for s in stats.values():
        s['ms'] = round(s['ms'], 1)
    return stats


def _reason(part, rules, session=None, layer=None):
    """The passes of the reasoners over a part. The rule triples of the
    passes go into the part. With a layer,
    the reasoners get the asserted triples alone, and the part loses the
    inferred triples that they do not derive again. Of these triples, the
    reasoners get only those that a rule names (`Reasoners.named`), so a
    pass takes less time. `layer.last` holds the number of the asserted
    triples as `asserted`, and the number of those that the reasoners get
    as `read`."""
    import rdflib
    from ac import stores
    current = part.triples()
    if layer is None:
        asserted = set(current)
    else:
        # A triple that a box removed is inferred no more.
        layer.triples &= current
        asserted = current - layer.triples
    own = session is None
    if own:
        session = Reasoners(rules)
    # The reasoners get the triples that a rule names, and not the others.
    named = session.named()
    work = rdflib.Graph()
    if named is None:
        for t in asserted:
            work.add(t)
    else:
        props, classes = named
        for t in asserted:
            p = str(t[1])
            if p in props or (p == stores.RDF_TYPE and str(t[2]) in classes):
                work.add(t)
    read = len(work)
    try:
        stats = session.run(work)
    finally:
        if own:
            session.close()
    canon = stores.canon
    derived = {(canon(s), canon(p), canon(o)) for s, p, o in work} - asserted
    t0 = time.perf_counter()
    try:
        if layer is None:
            part.add(derived)
        else:
            added, removed = part.change(derived - layer.triples, layer.triples - derived)
            layer.triples = (layer.triples & derived) | added
            layer.last = {'triples': len(layer.triples), 'added': len(added), 'removed': len(removed),
                          'ms': round((time.perf_counter() - t0) * 1000, 1),
                          'asserted': len(asserted), 'read': read}
    except stores.StoreError as exc:
        error = RuleError('the store does not take a rule triple of the reasoners: %s' % exc)
        error.stats = stats
        raise error
    return stats
