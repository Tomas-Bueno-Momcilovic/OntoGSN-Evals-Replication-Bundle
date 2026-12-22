"""A brief test of the reasoner modules.

    python tools/reasoners/smoke.py                 # the small case, all five
    python tools/reasoners/smoke.py hermit graphdb  # the small case, two of them
    python tools/reasoners/smoke.py --ontogsn       # also the vendored OntoGSN rules
    python tools/reasoners/smoke.py --session       # also three passes in one session, against one-shot passes
    python tools/reasoners/smoke.py --profile       # also the two ontology profiles, over a subclass, a range, an inverse
    python tools/reasoners/smoke.py --literal       # also how GraphDB matches a boolean that is written as "1"
    python tools/reasoners/smoke.py --out <folder>  # also write the record files, and read them back

The small case has its own vocabulary and three rules. Each rule tests one
thing that the engines differ in:

* "Solution lifts goal" sets a data value. Every engine must run it, also for
  a goal that is a blank node.
* "Peer goals" has a DifferentIndividualsAtom. Every engine must run it when
  the pass states that the individuals differ.
* "Relation creation" has `swrlx:makeOWLThing`. An engine must run it, or
  list it in `skipped`.

The case "one constant" has two rules. One rule sets `holds true`, and the
other rule tests `holds true`. Every engine must give the three results.
HermiT 1.4.5.519 loses one of them when it gets the rules as they are (see
`hermit.py`). So the case also runs HermiT once with `rewrite=False`. That
row must lose a result, and it does not count as a failure.

`--ontogsn` reads the two vendored OntoGSN files with all their rules and
applies them to four triples. It makes sure that each engine reads the real
rule files. It is not a test of the audit: it reads no run and no case.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import rdflib  # noqa: E402
from rdflib import BNode, Literal, URIRef  # noqa: E402
from rdflib.collection import Collection  # noqa: E402
from rdflib.namespace import OWL, RDF, RDFS  # noqa: E402

from reasoners import NAMES, ReasonerError, get, records  # noqa: E402
from reasoners.prepare import MAKE_THING, SWRL  # noqa: E402

EX = rdflib.Namespace('http://example.org/smoke#')
VAR = rdflib.Namespace('http://example.org/smoke/var#')
GSN = rdflib.Namespace('https://w3id.org/OntoGSN/ontology#')
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ONTOGSN = [os.path.join(ROOT, 'vendor', 'ontogsn', 'ontology', 'ontogsn-main.ttl'),
           os.path.join(ROOT, 'vendor', 'ontogsn', 'augmentation', 'ontogsn-augmentation.ttl')]
TRUE = Literal(True)


# ------------------------------------------------------------ the small case

def _rule(g, label, body, head):
    """Add a swrl:Imp. An atom is ('class', C, x), ('object', p, x, y),
    ('data', p, x, value), ('different', x, y) or ('builtin', iri, x, ...).
    A string argument is a variable."""
    def arg(a):
        if isinstance(a, str) and not isinstance(a, (URIRef, Literal)):
            g.add((VAR[a], RDF.type, SWRL.Variable))
            return VAR[a]
        return a

    def atoms(items):
        nodes = []
        for item in items:
            n = BNode()
            kind = item[0]
            if kind == 'class':
                g.add((n, RDF.type, SWRL.ClassAtom))
                g.add((n, SWRL.classPredicate, item[1]))
                g.add((n, SWRL.argument1, arg(item[2])))
            elif kind in ('object', 'data'):
                g.add((n, RDF.type, SWRL.IndividualPropertyAtom if kind == 'object' else SWRL.DatavaluedPropertyAtom))
                g.add((n, SWRL.propertyPredicate, item[1]))
                g.add((n, SWRL.argument1, arg(item[2])))
                g.add((n, SWRL.argument2, arg(item[3])))
            elif kind == 'different':
                g.add((n, RDF.type, SWRL.DifferentIndividualsAtom))
                g.add((n, SWRL.argument1, arg(item[1])))
                g.add((n, SWRL.argument2, arg(item[2])))
            else:
                g.add((n, RDF.type, SWRL.BuiltinAtom))
                g.add((n, SWRL.builtin, item[1]))
                Collection(g, lst := BNode(), [arg(a) for a in item[2:]])
                g.add((n, SWRL.arguments, lst))
            nodes.append(n)
        Collection(g, head_node := BNode(), nodes)
        node = head_node
        while node != RDF.nil:
            g.add((node, RDF.type, SWRL.AtomList))
            node = g.value(node, RDF.rest)
        return head_node

    imp = BNode()
    g.add((imp, RDF.type, SWRL.Imp))
    g.add((imp, RDFS.label, Literal(label)))
    g.add((imp, SWRL.body, atoms(body)))
    g.add((imp, SWRL.head, atoms(head)))


def small_case():
    onto = rdflib.Graph()
    for c in (EX.Goal, EX.Solution, EX.Relation):
        onto.add((c, RDF.type, OWL.Class))
    for p in (EX.supportedBy, EX.sharesSolution, EX.source, EX.target):
        onto.add((p, RDF.type, OWL.ObjectProperty))
    onto.add((EX.holds, RDF.type, OWL.DatatypeProperty))
    _rule(onto, 'Solution lifts goal',
          [('class', EX.Goal, 'g'), ('object', EX.supportedBy, 'g', 's'), ('data', EX.holds, 's', TRUE)],
          [('data', EX.holds, 'g', TRUE)])
    _rule(onto, 'Peer goals',
          [('class', EX.Goal, 'a'), ('class', EX.Goal, 'b'), ('different', 'a', 'b'),
           ('object', EX.supportedBy, 'a', 's'), ('object', EX.supportedBy, 'b', 's')],
          [('object', EX.sharesSolution, 'a', 'b')])
    _rule(onto, 'Relation creation',
          [('class', EX.Goal, 'g'), ('class', EX.Solution, 's'), ('object', EX.supportedBy, 'g', 's'),
           ('builtin', URIRef(MAKE_THING), 'r', 'g', 's')],
          [('class', EX.Relation, 'r'), ('object', EX.source, 'r', 'g'), ('object', EX.target, 'r', 's')])

    data = rdflib.Graph()
    anon = BNode()
    for goal in (EX.g1, EX.g2, anon):
        data.add((goal, RDF.type, EX.Goal))
    data.add((EX.s1, RDF.type, EX.Solution))
    data.add((EX.s1, EX.holds, TRUE))
    data.add((EX.g1, EX.supportedBy, EX.s1))
    data.add((EX.g2, EX.supportedBy, EX.s1))
    data.add((anon, EX.supportedBy, EX.s1))
    return onto, data, anon


def check_small(result, anon):
    """[(what, verdict)] for the small case. A verdict is 'yes', 'no', or
    'skipped' for a rule that the engine lists as not run."""
    inf = result.inferred
    skipped = {label for label, _reason in result.skipped}

    def verdict(label, ok):
        return 'skipped' if label in skipped and not ok else ('yes' if ok else 'NO')

    made = [r for r in inf.subjects(RDF.type, EX.Relation)
            if (r, EX.source, EX.g1) in inf and (r, EX.target, EX.s1) in inf]
    return [
        ('data value', verdict('Solution lifts goal', (EX.g1, EX.holds, TRUE) in inf and (EX.g2, EX.holds, TRUE) in inf)),
        ('blank node', verdict('Solution lifts goal', (anon, EX.holds, TRUE) in inf)),
        ('different', verdict('Peer goals', (EX.g1, EX.sharesSolution, EX.g2) in inf
                              and (EX.g1, EX.sharesSolution, EX.g1) not in inf)),
        ('new node', verdict('Relation creation', len(made) == 1)),
    ]


# ------------------------------------------------- one constant in two rules

def constant_case():
    """Two rules that share the data value `holds true`. "Set the value" sets
    it, and "Test the value" tests it. `a` gets the value from the first rule,
    and `b` has it stated."""
    onto = rdflib.Graph()
    for c in (EX.Marked, EX.Holding):
        onto.add((c, RDF.type, OWL.Class))
    onto.add((EX.holds, RDF.type, OWL.DatatypeProperty))
    _rule(onto, 'Set the value', [('class', EX.Marked, 'x')], [('data', EX.holds, 'x', TRUE)])
    _rule(onto, 'Test the value', [('data', EX.holds, 'x', TRUE)], [('class', EX.Holding, 'x')])
    data = rdflib.Graph()
    data.add((EX.a, RDF.type, EX.Marked))
    data.add((EX.b, EX.holds, TRUE))
    return onto, data


def check_constant(result):
    inf = result.inferred
    return [
        ('a holds true', 'yes' if (EX.a, EX.holds, TRUE) in inf else 'NO'),
        ('a holding', 'yes' if (EX.a, RDF.type, EX.Holding) in inf else 'NO'),
        ('b holding', 'yes' if (EX.b, RDF.type, EX.Holding) in inf else 'NO'),
    ]


def constant_test(names, verbose):
    """Every engine must give the three results of the case "one constant".
    HermiT also runs with the rules as they are. That row shows the defect
    that `hermit.py` avoids, and it is no failure."""
    from reasoners.hermit import Hermit
    print('\nOne constant: one rule sets `holds true`, and another rule tests it. 2 rules, 2 triples')
    onto, data = constant_case()
    rows = [('reasoner', 'form', 'a holds true', 'a holding', 'b holding', 'verdict')]
    failed, details = False, []
    runs = [(name, 'as prepared', lambda name=name: get(name)) for name in names]
    if 'hermit' in names:
        runs.append(('hermit', 'as stated', lambda: Hermit(rewrite=False)))
    for name, form, make in runs:
        try:
            result = make().reason(data, ontology=onto)
        except ReasonerError as e:
            failed = True
            rows.append((name, form, 'FAILED', '', '', ''))
            details.append('%s: %s' % (name, e))
            continue
        checks = [v for _w, v in check_constant(result)]
        lost = checks.count('NO')
        if form == 'as stated':
            verdict = {0: 'the defect is gone', 1: 'the defect, as expected'}.get(lost, 'unexpected')
        else:
            verdict = 'NO' if lost else 'yes'
            failed = failed or bool(lost)
        rows.append((name, form) + tuple(checks) + (verdict,))
        if verbose:
            details.extend('%s, %s: note: %s' % (name, form, n) for n in result.notes)
    _table(rows)
    for line in details:
        print(line)
    return failed


# --------------------------------------------------------- the OntoGSN rules

def ontogsn_case():
    data = rdflib.Graph()
    data.add((EX.G1, RDF.type, GSN.Goal))
    data.add((EX.Sn1, RDF.type, GSN.Solution))
    data.add((EX.G1, GSN.supportedBy, EX.Sn1))
    data.add((EX.Sn1, GSN['true'], TRUE))
    return data


def check_ontogsn(result):
    inf = result.inferred
    skipped = {label for label, _reason in result.skipped}
    made = [r for r in inf.subjects(RDF.type, GSN.Relationship)
            if (r, RDF.subject, EX.G1) in inf and (r, RDF.object, EX.Sn1) in inf]
    lifted = (EX.G1, GSN['true'], TRUE) in inf
    return [
        ('RL-GSN-solution_propagation_true: goal true', 'yes' if lifted else ('skipped' if 'Solution Propagation (True)' in skipped else 'NO')),
        ('RL-GSN-support_relation_creation: relationship', 'yes' if made else ('skipped' if 'Support Relation Creation' in skipped else 'NO')),
    ]


# ------------------------------------------------------------------ the run

def _table(rows):
    widths = [max(len(str(r[i])) for r in rows) for i in range(len(rows[0]))]
    for n, row in enumerate(rows):
        print('  '.join(str(c).ljust(w) for c, w in zip(row, widths)).rstrip())
        if n == 0:
            print('  '.join('-' * w for w in widths))


def run(names, title, call, check, verbose, out=None, case=''):
    """`out` is a records.Writer, or None. Each pass then gives one record,
    also a pass that failed."""
    print('\n' + title)
    rows, failed = [], False
    details = []
    for name in names:
        result, record = records.run_pass(name, lambda: call(get(name)), mode='cold', input=case)
        if out is not None:
            out.write(record)
        if result is None:
            failed = True
            if not rows:
                rows.append(('reasoner', 'result'))
            rows.append((name, 'FAILED') + ('',) * (len(rows[0]) - 2))
            details.append('%s: %s' % (name, record['error']))
            continue
        checks = check(result)
        if not rows:
            rows.append(('reasoner',) + tuple(what for what, _v in checks)
                        + ('rules', 'skipped', 'inferred', 'consistent', 'reason ms', 'total ms'))
        failed = failed or any(v == 'NO' for _w, v in checks)
        reason = result.ms.get('reason', result.ms.get('load_and_reason', ''))
        rows.append((name,) + tuple(v for _w, v in checks)
                    + (len(result.rules), len(result.skipped), len(result.inferred),
                       {None: '-', True: 'yes', False: 'NO'}[result.consistent], reason, result.ms['total']))
        if verbose:
            details.append('%s: ms %s' % (name, result.ms))
            details.extend('%s: note: %s' % (name, n) for n in result.notes)
            details.extend('%s: skipped %s: %s' % (name, label, why) for label, why in result.skipped[:12])
            if len(result.skipped) > 12:
                details.append('%s: and %d more skipped rules' % (name, len(result.skipped) - 12))
    _table(rows)
    for line in details:
        print(line)
    return failed


def second_case():
    """Another graph for the vocabulary of the small case: two goals on a
    solution that does not hold, and one goal on a solution that holds."""
    data = rdflib.Graph()
    for goal in (EX.g3, EX.g4, EX.g5):
        data.add((goal, RDF.type, EX.Goal))
    for solution in (EX.s2, EX.s3):
        data.add((solution, RDF.type, EX.Solution))
    data.add((EX.s3, EX.holds, TRUE))
    data.add((EX.g3, EX.supportedBy, EX.s2))
    data.add((EX.g4, EX.supportedBy, EX.s2))
    data.add((EX.g5, EX.supportedBy, EX.s3))
    return data


def _shape(inferred, data):
    """The inferred triples in a form that two passes share: a node that the
    data does not hold (a new individual) becomes a blank node."""
    from rdflib.compare import to_isomorphic
    known = {x for t in data for x in t}
    names = {}

    def node(x):
        if isinstance(x, Literal) or x in known or str(x).startswith(str(EX)):
            return x
        return names.setdefault(x, BNode())

    g = rdflib.Graph()
    for s, p, o in inferred:
        g.add((node(s), p, node(o)))
    return to_isomorphic(g)


def kept_data(reasoner, onto, graphs, cold):
    """'yes' when a session that keeps the data in its bridge (`keep_data`)
    gives the triples of the one-shot passes, and its bridge holds the axioms
    of the whole data in each pass. '' for a reasoner without that option."""
    if not hasattr(reasoner, 'keep_data'):
        return ''
    handle, log = tempfile.mkstemp(suffix='.tsv')
    os.close(handle)
    reasoner.keep_data, reasoner.compare = True, log
    try:
        with reasoner.open(ontology=onto, unique_names=True) as session:
            kept = [session.reason(d) for d in graphs]
        with open(log, encoding='utf-8') as fh:
            lines = [line.split('\t') for line in fh]
    finally:
        reasoner.keep_data, reasoner.compare = False, None
        os.remove(log)
    same = all(_shape(c.inferred, d) == _shape(k.inferred, d) for c, k, d in zip(cold, kept, graphs))
    exact = len(lines) == len(graphs) and all(line[5] == '0' and line[6] == '0' for line in lines)
    return 'yes' if same and exact else 'NO'


def session_test(names, verbose):
    """The passes A, B, A in one session must give the triples of three
    one-shot passes, and a warm pass must be faster than a one-shot pass.
    A session that keeps the data in its bridge must give them too."""
    print('\nSessions: the passes A, B, A in one session, against three one-shot passes')
    onto, a, _anon = small_case()
    b = second_case()
    rows = [('reasoner', 'same triples', 'A differs from B', 'warm is faster', 'with kept data', 'one-shot ms',
             'warm-up ms', 'pass 1 ms', 'pass 2 ms', 'pass 3 ms')]
    failed, details = False, []
    for name in names:
        try:
            reasoner = get(name)
            cold = [reasoner.reason(d, ontology=onto, unique_names=True) for d in (a, b, a)]
            with reasoner.open(ontology=onto, unique_names=True) as session:
                warm = [session.reason(d) for d in (a, b, a)]
                warmup = session.warmup_ms
            kept = kept_data(reasoner, onto, (a, b, a), cold)
        except ReasonerError as e:
            failed = True
            rows.append((name, 'FAILED') + ('',) * 8)
            details.append('%s: %s' % (name, e))
            continue
        shapes = [(_shape(c.inferred, d), _shape(w.inferred, d)) for c, w, d in zip(cold, warm, (a, b, a))]
        same = all(c == w for c, w in shapes)
        differs = shapes[0][1] != shapes[1][1]
        faster = warm[2].ms['pass'] < cold[2].ms['total']
        failed = failed or not same or not differs or (reasoner.stays and not faster) or kept == 'NO'
        rows.append((name, 'yes' if same else 'NO', 'yes' if differs else 'NO',
                     ('yes' if faster else 'NO') if reasoner.stays else 'no engine stays', kept,
                     cold[2].ms['total'], warmup) + tuple(w.ms['pass'] for w in warm))
        if verbose:
            details.extend('%s: pass %d: %s, %s' % (name, w.number, w.mode, w.ms) for w in warm)
    _table(rows)
    for line in details:
        print(line)
    return failed


def profile_case():
    """A vocabulary with a subclass, a range and an inverse property, and
    one rule that every engine runs. Four goals: one matches the rule as it
    is stated, and each of the others only through one axiom."""
    onto = rdflib.Graph()
    for c in (EX.Goal, EX.SubGoal, EX.Solution, EX.Supported):
        onto.add((c, RDF.type, OWL.Class))
    for p in (EX.supportedBy, EX.supports, EX.backs):
        onto.add((p, RDF.type, OWL.ObjectProperty))
    for p in (EX.holds, EX.lifted):
        onto.add((p, RDF.type, OWL.DatatypeProperty))
    onto.add((EX.SubGoal, RDFS.subClassOf, EX.Goal))
    onto.add((EX.supportedBy, RDFS.range, EX.Solution))
    onto.add((EX.supports, OWL.inverseOf, EX.supportedBy))
    _rule(onto, 'Lift',
          [('class', EX.Goal, 'g'), ('object', EX.supportedBy, 'g', 's'), ('class', EX.Solution, 's'),
           ('data', EX.holds, 's', TRUE)],
          [('data', EX.lifted, 'g', TRUE), ('object', EX.backs, 's', 'g'), ('class', EX.Supported, 'g')])
    data = rdflib.Graph()
    for n in '1234':
        data.add((EX['s' + n], EX.holds, TRUE))
    # Stated in full.
    data.add((EX.g1, RDF.type, EX.Goal))
    data.add((EX.s1, RDF.type, EX.Solution))
    data.add((EX.g1, EX.supportedBy, EX.s1))
    # A goal only through the subclass axiom.
    data.add((EX.g2, RDF.type, EX.SubGoal))
    data.add((EX.s2, RDF.type, EX.Solution))
    data.add((EX.g2, EX.supportedBy, EX.s2))
    # A solution only through the range axiom.
    data.add((EX.g3, RDF.type, EX.Goal))
    data.add((EX.g3, EX.supportedBy, EX.s3))
    # Supported only through the inverse property.
    data.add((EX.g4, RDF.type, EX.Goal))
    data.add((EX.s4, RDF.type, EX.Solution))
    data.add((EX.s4, EX.supports, EX.g4))
    stated = {(EX.g1, EX.lifted, TRUE), (EX.s1, EX.backs, EX.g1), (EX.g1, RDF.type, EX.Supported)}
    return onto, data, stated


def profile_test(names, verbose):
    """Under the profile `rules`, every engine must return the same rule
    triples: those of the goal that matches the rule as it is stated. Under
    `full`, an OWL reasoner also uses the axioms, and returns more."""
    print('\nProfiles: a subclass, a range and an inverse property. 1 rule, 14 triples')
    onto, data, stated = profile_case()
    rows = [('reasoner', 'rules: rule triples', 'only the stated match', 'sum', 'full: rule triples',
             'full: new triples')]
    failed, details, sums = False, [], set()
    for name in names:
        try:
            reasoner = get(name)
            lean = reasoner.reason(data, ontology=onto, profile='rules')
            full = reasoner.reason(data, ontology=onto, profile='full')
        except ReasonerError as e:
            failed = True
            rows.append((name, 'FAILED') + ('',) * 4)
            details.append('%s: %s' % (name, e))
            continue
        same = set(lean.rule_triples) == stated
        record = lean.record()
        sums.add(record['rule_triples_hash'])
        failed = failed or not same
        rows.append((name, len(lean.rule_triples), 'yes' if same else 'NO', record['rule_triples_hash'][:10],
                     len(full.rule_triples), len(full.inferred)))
        if verbose:
            details.extend('%s: full: %s' % (name, ' '.join(str(x).split('#')[-1] for x in t))
                           for t in sorted(full.inferred))
    _table(rows)
    if len(sums) > 1:
        failed = True
        print('The engines do NOT return the same rule triples under the profile `rules`.')
    for line in details:
        print(line)
    return failed


def literal_test():
    """How GraphDB matches a boolean that is written as "1". The triples go
    to GraphDB as raw N-Triples, because rdflib writes every true as "true".
    This prints what GraphDB derives. It is a fact for the README, not a
    check."""
    from reasoners.graphdb import DATA_GRAPH
    import urllib.parse
    print('\nGraphDB: a rule with the constant true, over the literal "1"^^xsd:boolean')
    onto, _data, _anon = small_case()
    boolean = '<http://www.w3.org/2001/XMLSchema#boolean>'
    raw = ('<{e}g8> <{t}> <{e}Goal> .\n<{e}g8> <{e}supportedBy> <{e}s8> .\n<{e}s8> <{e}holds> "true"^^{b} .\n'
           '<{e}g9> <{t}> <{e}Goal> .\n<{e}g9> <{e}supportedBy> <{e}s9> .\n<{e}s9> <{e}holds> "1"^^{b} .\n'
           ).format(e=str(EX), t=str(RDF.type), b=boolean)
    try:
        reasoner = get('graphdb')
        with reasoner.open(ontology=onto, rules=['Solution lifts goal']) as session:
            rid = session.state['rid']
            reasoner._http('POST', '/repositories/%s/statements?%s'
                           % (rid, urllib.parse.urlencode({'context': '<%s>' % DATA_GRAPH})),
                           raw.encode('utf-8'), {'Content-Type': 'application/n-triples'})
            inferred = reasoner.inferred(rid)
    except ReasonerError as e:
        print('FAILED: %s' % e)
        return True
    for goal, written in ((EX.g8, '"true"'), (EX.g9, '"1"')):
        found = [o.n3() for o in inferred.objects(goal, EX.holds)]
        print('the solution holds %s: the goal %s' % (written, 'gets ' + ', '.join(found) if found
                                                      else 'gets nothing: the rule does not match'))
    print('rdflib writes Literal("1", datatype=xsd:boolean) as %s'
          % Literal('1', datatype=rdflib.XSD.boolean).n3())
    return False


def check_files(folder, written):
    """Write the summary, the environment and the phases of a folder, read
    the files again, and compare them with what the passes gave. True when
    something differs."""
    rows = records.summarize(folder)
    records.environment(folder, test='smoke')
    records.phases(folder)
    again = records.read(folder)[-len(written):] if written else []
    bad = again != written
    print('\nThe files in %s' % folder)
    print('%s: %d records of this call, %s' % (records.RECORDS, len(written),
                                               'read back with other values' if bad else 'read back the same'))
    key = lambda row: tuple(str(row[k]) for k in records.GROUP)  # noqa: E731
    by_key = {key(row): row for row in records.read_summary(folder)}
    for row in rows:
        back = by_key.get(key(row), {})
        if any(back.get(k) != row[k] for k in ('passes', 'not_finished', 'pass_ms_median', 'new_triples')):
            bad = True
            print('%s: the row of %s differs from the records' % (records.SUMMARY, key(row)))
    print('%s: %d rows, %s' % (records.SUMMARY, len(rows), 'CHECK FAILED' if bad else 'the same numbers'))
    for name in (records.ENVIRONMENT, records.PHASES_FILE):
        with open(os.path.join(folder, name), encoding='utf-8') as fh:
            print('%s: %d keys' % (name, len(json.load(fh))))
    return bad


def main(argv):
    argv = list(argv)
    folder = None
    if '--out' in argv:
        at = argv.index('--out')
        if at + 1 >= len(argv):
            print('--out needs a folder')
            return 2
        folder = argv[at + 1]
        del argv[at:at + 2]
    flags = {a for a in argv if a.startswith('--')}
    names = [a for a in argv if not a.startswith('--')] or list(NAMES)
    verbose = '--verbose' in flags
    out = records.Writer(folder) if folder else None
    written = []
    if out is not None:
        write = out.write
        out.write = lambda record: (written.append(record), write(record))
    onto, data, anon = small_case()
    failed = run(names, 'The small case: 3 rules, 8 triples',
                 lambda r: r.reason(data, ontology=onto, unique_names=True),
                 lambda result: check_small(result, anon), verbose, out, 'small case')
    failed = constant_test(names, verbose) or failed
    if '--ontogsn' in flags:
        failed = run(names, 'The vendored OntoGSN files with all their rules, over 4 triples',
                     lambda r: r.reason(ontogsn_case(), ontology=ONTOGSN, unique_names=True),
                     check_ontogsn, verbose, out, 'ontogsn case') or failed
    if '--session' in flags:
        failed = session_test(names, verbose) or failed
    if '--profile' in flags:
        failed = profile_test(names, verbose) or failed
    if '--literal' in flags:
        failed = literal_test() or failed
    if out is not None:
        out.close()
        failed = check_files(folder, written) or failed
    print('\n' + ('A check FAILED.' if failed else 'All checks passed.'))
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
