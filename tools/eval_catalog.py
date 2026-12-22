#!/usr/bin/env python3
"""
eval_catalog.py -- the catalog of OntoGSN over the worlds: the proof of
Qual1, and the times of its reads and its writes for Quant1.

    python tools/eval_catalog.py proof             play n10, write docs/cq-gsn-proof.json and docs/CQ-GSN.md
    python tools/eval_catalog.py proof --check     exit 1 if docs/CQ-GSN.md is not current
    python tools/eval_catalog.py proof --expected  exit 1 if docs/cq-gsn-expected.csv does not fit the catalog
    python tools/eval_catalog.py proof --addendum  exit 1 if docs/cq-gsn-addendum.ttl lacks an example of a read
    python tools/eval_catalog.py run               measure the reads and the writes, and write a result folder
    python tools/eval_catalog.py run --worlds n1   a brief trial
    python tools/eval_catalog.py report <folder>   print the table of a result folder

`docs/EVALS.md` holds the design. The catalog is the queries of the two
vendored registries (`vendor/ontogsn/*/queries/registry.csv`): the reads
(`RQ-`), the writes (`WQ-`), and the rules that have both twins (`RL-`).

A query with parameters holds example values in a `VALUES` block. The tool
writes other values into that block, from
`evaluation/reasoners/catalog-values.json`. A parameter takes its value from
a pick, which is a read over the graph of the world, or it takes a fixed
term. So each world gets values that its graph holds.

A read runs over the graph of the world together with the triples of
OntoGSN-Main and OntoGSN-Augmentation that hold no blank node, because some
reads walk the classes. A write and a
pick run over the graph of the world alone.

| Verb | What it does |
| --- | --- |
| `proof` | Plays the world `n10` under `sparql`, and records the answer of each query |
| `run` | Takes the graph at the end of the play of each world from the newest result folder of `tools/eval_audit.py`, and measures each read and each write |

The proof records these answers:

| Kind | The answer |
| --- | --- |
| Read | Its rows at each state of the play that the tool samples, and at the end, and its answer against the expected answer. A read that is expected to give no row runs again over the graph at the end with the addendum |
| Write | The triples that it adds and removes, over a copy of the graph at the end |
| Rule | Whether its SPARQL twin derives the expected triples from its own data (`tools/reasoners/witness.py`), what it added in the play if the audit selects it, and what it adds alone over the graph at the end |

`docs/cq-gsn-expected.csv` states the answer that each read must give over
the world of the proof, with its reason: `rows` at one sampled state or
more, or `empty` at each sampled state. A person writes the file before the
play. The proof does not start without an answer for each read, and its
record holds the hash of the file. So the document gives the share of the
reads that give the expected answer. The file also holds the question of
each read, as the registry states it.

`docs/cq-gsn-addendum.ttl` is the addendum of the proof: a graph with one
example for each read that is expected to give no row, for example a module
or a support cycle. The audit of a world uses no such part of GSN. The proof
adds the addendum to a copy of the graph at the end of the play, and runs
these reads again. A parameter of such a read takes its value from the
addendum. No world holds the addendum, and `run` does not read it.

`run` measures in the database that `hub.json` names. A cell is one query
over one world. The first passes of a cell do not count, and the time of a
cell is the median of the passes that count. A read runs its passes over one
store. A write starts each pass from a new store with the same graph, and
the time is that of the write alone. The time is the time that the engine
of the store worked (`engine_ms`), and the time on the clock of Python is
there too (`wall_ms`).
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (ROOT, HERE):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import eval_audit as A  # noqa: E402
import eval_databases as D  # noqa: E402
from ac import loader, play, rules as R, runner, stores  # noqa: E402
from reasoners import records  # noqa: E402

ONTOGSN = os.path.join(ROOT, 'vendor', 'ontogsn')
#: The components of the catalog: (the name, the folder of the registry).
COMPONENTS = (('OntoGSN-Main', 'ontology'), ('OntoGSN-Augmentation', 'augmentation'))
ONTOLOGY = (os.path.join(ONTOGSN, 'ontology', 'ontogsn-main.ttl'),
            os.path.join(ONTOGSN, 'augmentation', 'ontogsn-augmentation.ttl'))
#: The part of a store that holds the two ontologies.
ONTOLOGY_PART = 'ontology'
KINDS = {'RQ': 'read', 'WQ': 'write', 'RL': 'rule'}
VALUES = os.path.join(ROOT, 'evaluation', 'reasoners', 'catalog-values.json')
OUT = os.path.join(ROOT, 'docs', 'CQ-GSN.md')
PROOF = os.path.join(ROOT, 'docs', 'cq-gsn-proof.json')
#: The answer that each read must give over the world of the proof, by hand.
EXPECTED = os.path.join(ROOT, 'docs', 'cq-gsn-expected.csv')
#: One example for each read that is expected to give no row over a world, by hand.
#: Only the proof reads it.
ADDENDUM = os.path.join(ROOT, 'docs', 'cq-gsn-addendum.ttl')
#: The two answers of a read: rows at one sampled state or more, or no row
#: at each sampled state.
ROWS, EMPTY = 'rows', 'empty'
SPEC = os.path.join(ROOT, 'process', 'rsc-audit.json')
#: The world of the proof, and the actions between two states that the proof samples.
PROOF_WORLD = 'n10'
EVERY = 25
#: Where the result folders are. Git tracks them.
RESULTS = os.path.join(ROOT, 'evaluation', 'reasoners')
WORLDS = ('n1', 'n5', 'n10', 'n20', 'worst')
#: The passes of a cell: the ones that do not count, and the ones that do.
K, N = 2, 5
RECORDS = 'records.jsonl'
TABLE = 'catalog.csv'
FIELDS = ('world', 'triples', 'id', 'kind', 'status', 'rows', 'added', 'removed', 'passes', 'engine_ms_median',
          'engine_ms_min', 'engine_ms_max', 'wall_ms_median')
_BLOCK = re.compile(r'VALUES\s*(\?\w+|\(\s*(?:\?\w+\s*)+\))\s*\{')
_VARIABLE = re.compile(r'\?(\w+)')


class CatalogError(Exception):
    """The values file and the catalog do not fit."""


def log(text):
    print(text, flush=True)


# ---------------------------------------------------------------- the catalog

def catalog():
    """The queries of the catalog, in the order of the registries: a dict
    for each, with `id`, `kind`, `component`, `text` (the question, the
    operation or the name), `parameters` (the names) and `path`."""
    twins = [i for i in R.sparql_rules() if i in R.swrl_rules()]
    out = []
    for component, folder in COMPONENTS:
        with open(os.path.join(ONTOGSN, folder, 'queries', 'registry.csv'), encoding='utf-8', newline='') as fh:
            for row in csv.DictReader(fh):
                kind = KINDS.get(row['id'][:2])
                if kind is None or (kind == 'rule' and row['id'] not in twins):
                    continue
                out.append({'id': row['id'], 'kind': kind, 'component': component, 'text': row['text'].strip(),
                            'parameters': _VARIABLE.findall(row['parameters']),
                            'path': os.path.join(ONTOGSN, row['file'])})
    return out


def of_kind(queries, kind):
    return [q for q in queries if q['kind'] == kind]


def text_of(query):
    with open(query['path'], encoding='utf-8') as fh:
        return fh.read()


def values():
    with open(VALUES, encoding='utf-8') as fh:
        return json.load(fh)


def _close(text, start):
    """The index after the brace that closes the block that starts at
    `start`. A brace in a string does not count."""
    quote = None
    i = start
    while i < len(text):
        c = text[i]
        if quote:
            if c == '\\':
                i += 1
            elif c == quote:
                quote = None
        elif c in '"\'':
            quote = c
        elif c == '}':
            return i + 1
        i += 1
    raise CatalogError('a VALUES block does not end')


def blocks(text, parameters):
    """The VALUES blocks of a query that hold only parameters: a list of
    (the start, the end, the names of the block)."""
    out = []
    for m in _BLOCK.finditer(text):
        names = _VARIABLE.findall(m.group(1))
        if all(n in parameters for n in names):
            out.append((m.start(), _close(text, m.end()), names))
    return out


def with_values(query, text, found):
    """The text of a query with its values: each VALUES block of its
    parameters holds one row, the values of `found`."""
    if not query['parameters']:
        return text
    out, at = [], 0
    for start, end, names in blocks(text, query['parameters']):
        row = ' '.join(found[n] for n in names)
        one = 'VALUES ?%s { %s }' % (names[0], row) if len(names) == 1 else 'VALUES (%s) { (%s) }' % (
            ' '.join('?' + n for n in names), row)
        out += [text[at:start], one]
        at = end
    return ''.join(out) + text[at:]


def check_values(queries, spec):
    """The faults of the values file against the catalog: a parameter
    without a value, a value without a parameter, a pick that is not there,
    and a parameter that no VALUES block of its query holds."""
    faults = []
    known = {q['id']: q for q in queries}
    for i in spec['queries']:
        if i not in known:
            faults.append('%s: the values file names a query that the catalog does not hold' % i)
    for q in queries:
        given = spec['queries'].get(q['id'], {})
        if q['kind'] == 'rule':
            continue
        for name in q['parameters']:
            if name not in given:
                faults.append('%s: the parameter ?%s has no value' % (q['id'], name))
            elif 'pick' in given[name] and given[name]['pick'] not in spec['picks']:
                faults.append('%s: the pick %s of ?%s is not there' % (q['id'], given[name]['pick'], name))
            elif 'pick' not in given[name] and 'value' not in given[name]:
                faults.append('%s: the parameter ?%s has no pick and no value' % (q['id'], name))
        for name in given:
            if name not in q['parameters']:
                faults.append('%s: the values file names ?%s, which is no parameter' % (q['id'], name))
        if q['parameters']:
            held = [n for _s, _e, names in blocks(text_of(q), q['parameters']) for n in names]
            for name in q['parameters']:
                if held.count(name) != 1:
                    faults.append('%s: %d VALUES blocks hold the parameter ?%s' % (q['id'], held.count(name), name))
    return faults


def expected():
    """The rows of the file of the expected answers: a list of dicts with
    `id`, `question`, `expected` and `reason`. No file gives no row."""
    if not os.path.isfile(EXPECTED):
        return []
    with open(EXPECTED, encoding='utf-8', newline='') as fh:
        return [{key: (row.get(key) or '').strip() for key in ('id', 'question', 'expected', 'reason')}
                for row in csv.DictReader(fh)]


def expected_hash():
    """The SHA-256 of the file of the expected answers, or None."""
    return file_hash(EXPECTED)


def check_expected(queries, rows):
    """The faults of the file of the expected answers against the catalog:
    a read without an answer, an answer without a read, an id twice, a
    question that is not the one of the registry, an answer that is not one
    of the two words, and an answer without a reason."""
    name = os.path.relpath(EXPECTED, ROOT).replace(os.sep, '/')
    reads = {q['id']: q['text'] for q in of_kind(queries, 'read')}
    seen, faults = [], []
    for row in rows:
        if row['id'] in seen:
            faults.append('%s: %s holds the read twice' % (row['id'], name))
        seen.append(row['id'])
        if row['id'] not in reads:
            faults.append('%s: %s names a query that is no read of the catalog' % (row['id'], name))
        elif row['question'] != reads[row['id']]:
            faults.append('%s: the question is not the one of the registry: %r' % (row['id'], reads[row['id']]))
        if row['expected'] not in (ROWS, EMPTY):
            faults.append('%s: the expected answer is %s or %s, not %r' % (row['id'], ROWS, EMPTY, row['expected']))
        if not row['reason']:
            faults.append('%s: the expected answer has no reason' % row['id'])
    for i in reads:
        if i not in seen:
            faults.append('%s: %s holds no expected answer of the read' % (i, name))
    return faults


def answer_of(entry):
    """The answer of a read from its record: rows at one sampled state or
    more, or no row at each."""
    return ROWS if entry.get('with_rows') else EMPTY


def file_hash(path):
    """The SHA-256 of a text file, with the line ends of Unix, or None."""
    if not os.path.isfile(path):
        return None
    with open(path, 'rb') as fh:
        return hashlib.sha256(fh.read().replace(b'\r\n', b'\n')).hexdigest()


def addendum():
    """The triples of the addendum. No file gives no triple."""
    if not os.path.isfile(ADDENDUM):
        return set()
    import rdflib
    graph = rdflib.Graph()
    graph.parse(ADDENDUM, format='turtle')
    return set(graph)


class Picker:
    """The values of the queries over one graph. A pick runs once."""

    def __init__(self, view, spec):
        self.view = view
        self.spec = spec
        self.header = ''.join('PREFIX %s: <%s>\n' % item for item in sorted(spec['prefixes'].items()))
        self.rows = {}

    def pick(self, name):
        """{the column: the term} of the first row of a pick, or None when
        the graph gives no row."""
        if name not in self.rows:
            columns, rows = self.view.select(self.header + self.spec['picks'][name])
            self.rows[name] = dict(zip([str(c) for c in columns], rows[0])) if rows else None
        return self.rows[name]

    def of(self, query):
        """({the parameter: its value in the form of SPARQL}, the picks that
        gave no row) for a query."""
        found, lacking = {}, []
        for name in query['parameters']:
            how = self.spec['queries'][query['id']][name]
            if 'pick' not in how:
                found[name] = how['value']
                continue
            row = self.pick(how['pick'])
            if row is None:
                lacking.append(how['pick'])
                continue
            term = row[how.get('column') or next(iter(row))]
            found[name] = stores.nt(term)
        return found, sorted(set(lacking))


_ONTOLOGY = None


def ontology():
    """The triples of OntoGSN-Main and of OntoGSN-Augmentation that hold no
    blank node: the classes, the properties and their trees. A read that
    walks the classes needs them. A store keeps no blank node, and a blank
    node of an ontology holds a restriction or a part of a SWRL rule, which
    no read asks for."""
    global _ONTOLOGY
    if _ONTOLOGY is None:
        import rdflib
        graph = rdflib.Graph()
        for path in ONTOLOGY:
            graph.parse(path, format='turtle')
        _ONTOLOGY = {t for t in graph if not any(isinstance(x, rdflib.BNode) for x in t)}
    return _ONTOLOGY


def fill(triples):
    """A new store with some triples in its main part: (the store, the part)."""
    store = stores.get(A.database())
    part = store.part('run', main=True)
    part.add(triples)
    return store, part


def with_ontology(store, view):
    """The view of a graph together with the two ontologies, which go into
    a part of their own."""
    part = store.part(ONTOLOGY_PART)
    part.add(ontology())
    return view.with_(part)


def _shown(found):
    """The values of a query for a record: the hexadecimal names of a play
    are masked, since each play makes its own."""
    return {name: D.UUID.sub('UUID', value) for name, value in sorted(found.items())}


# ------------------------------------------------------------------ the proof

def play_proof(world, queries, spec, verbose=False, kept=None):
    """Play the world of the proof under `sparql`, with the counts of the
    rules, and sample the reads. Returns (the triples of the graph at the
    end with its domain, the record of each read, what each rule did in the
    play, the number of actions). `kept` is a list that takes the entries
    of the log of the play."""
    reads = of_kind(queries, 'read')
    texts = {q['id']: text_of(q) for q in reads}
    found = {q['id']: {'states': 0, 'with_rows': 0, 'max_rows': 0, 'first': None, 'end_rows': None,
                       'without_values': 0, 'values': {}} for q in reads}
    folder = tempfile.mkdtemp(prefix='catalogeval-')
    run = None
    t0 = time.perf_counter()
    at = [0]

    def sample(n):
        graph = run.case.with_(run.facts)
        picker = Picker(graph, spec)
        view = with_ontology(run.store, graph) if n == 0 else graph.with_(run.store.part(ONTOLOGY_PART))
        for q in reads:
            entry = found[q['id']]
            entry['states'] += 1
            given, lacking = picker.of(q)
            if lacking:
                entry['without_values'] += 1
                entry['end_rows'], entry['values'] = None, {}
                continue
            _columns, rows = view.select(with_values(q, texts[q['id']], given))
            entry['with_rows'] += 1 if rows else 0
            entry['max_rows'] = max(entry['max_rows'], len(rows))
            entry['end_rows'], entry['values'] = len(rows), _shown(given)
            if rows and entry['first'] is None:
                entry['first'] = n

    def step(n, _task):
        if n % EVERY == 0:
            sample(n)
            at[0] = n
            if verbose:
                log('    %d actions, %.0f s' % (n, time.perf_counter() - t0))

    try:
        run = runner.Run.create(world['root'], world['run'], namespace=world['namespace'], rules=A.VERSIONS[0],
                                folder=os.path.join(folder, world['run']), store=A.database())
        run.now = D.Clock()
        run.counts = True
        loader.load(run)
        sample(0)
        play.Play(run).play(snapshots=False, progress=step)
        entries = [dict(e) for e in run.state['log']]
        if kept is not None:
            kept.extend(entries)
        actions = A.timing.report(entries, run.flow, run.engine)['totals']['actions']
        if at[0] != actions:
            sample(actions)
        in_play = A._details(entries, run)['rules']
        return set(run.case.triples()) | set(run.facts.triples()), found, in_play, actions
    finally:
        if run is not None:
            run.release()
        shutil.rmtree(folder, ignore_errors=True)


def prove_addendum(queries, spec, stated, triples):
    """The answer of each read that is expected to give no row, over some
    triples together with the addendum: {the id: its rows and its values}.
    A parameter takes its value from the addendum alone, so that the read
    asks for a thing that the addendum holds."""
    extra = addendum()
    reads = [q for q in of_kind(queries, 'read') if stated.get(q['id']) == EMPTY]
    out = {}
    alone, alone_part = fill(extra)
    store, part = fill(set(triples) | extra)
    try:
        picker = Picker(alone_part, spec)
        view = with_ontology(store, part)
        for q in reads:
            given, lacking = picker.of(q)
            if lacking:
                out[q['id']] = {'rows': None, 'picks': lacking}
                continue
            _columns, rows = view.select(with_values(q, text_of(q), given))
            out[q['id']] = {'rows': len(rows), 'values': _shown(given)}
    finally:
        store.close()
        alone.close()
    return out


def check_addendum():
    """Run each read that is expected to give no row over the addendum
    alone, with no play. Exit code 1 if a read gives no row."""
    queries, spec = catalog(), values()
    stated = expected()
    faults = check_values(queries, spec) + check_expected(queries, stated)
    name = os.path.relpath(ADDENDUM, ROOT).replace(os.sep, '/')
    if not os.path.isfile(ADDENDUM):
        faults.append('%s is not there' % name)
    if faults:
        log('\n'.join(faults))
        return 2
    found = prove_addendum(queries, spec, {row['id']: row['expected'] for row in stated}, set())
    for i, entry in found.items():
        log('%-52s %s' % (i, 'no value' if entry['rows'] is None else '%d rows' % entry['rows']))
    without = sorted(i for i, entry in found.items() if not entry['rows'])
    log('%s: %d triples. %d of %d reads that are expected to give no row over a world give rows over it%s' % (
        name, len(addendum()), len(found) - len(without), len(found),
        '' if not without else '. No row: ' + ', '.join(without)))
    return 1 if without else 0


def prove_writes(queries, spec, triples):
    """What each write adds and removes over a copy of the graph."""
    out = {}
    for q in of_kind(queries, 'write'):
        store, part = fill(triples)
        try:
            given, lacking = Picker(part, spec).of(q)
            if lacking:
                out[q['id']] = {'status': 'no value', 'picks': lacking}
                continue
            added, removed = part.update(with_values(q, text_of(q), given))
            out[q['id']] = {'status': 'ok', 'added': len(added), 'removed': len(removed), 'values': _shown(given)}
        finally:
            store.close()
    return out


def prove_rules(queries, triples, in_play):
    """The answer of each rule: over its own data, in the play, and alone
    over the graph at the end."""
    import eval_reasoners as E
    from reasoners import prepare as prep, witness
    out = {}
    for q in of_kind(queries, 'rule'):
        rid = q['id']
        twin = R.select([rid], 'sparql')
        plan = E.rule_plan(rid)
        data, want = set(witness.data(plan, rid, 1)), witness.expected(plan, rid, 1)
        store, part = fill(data)
        try:
            before = set(part.triples())
            R.apply(part, twin)
            new = set(part.triples()) - before
        finally:
            store.close()
        nodes = {t[0] for t in data} | {t[2] for t in data}
        got = set(prep.rule_triples(new, E.head_terms([rid])))
        entry = {'expected': len(want), 'missing': len(witness.missing(want, got, nodes.__contains__))}
        store, part = fill(triples)
        try:
            before = set(part.triples())
            R.apply(part, twin)
            after = part.triples()
            entry.update(added=len(after - before), removed=len(before - after))
        finally:
            store.close()
        played = in_play.get(rid)
        if played:
            entry['play'] = {'runs': played['runs'], 'added': played.get('added', 0),
                             'removed': played.get('removed', 0)}
        out[rid] = entry
    return out


def prove(verbose=False):
    """Play the world of the proof, and write the record of the proof."""
    queries, spec = catalog(), values()
    stated = expected()
    faults = check_values(queries, spec) + check_expected(queries, stated)
    if faults:
        log('\n'.join(faults))
        return 2
    # The expected answers, as the file states them before the play.
    stated, stated_hash = {row['id']: row['expected'] for row in stated}, expected_hash()
    worlds = A.worlds_of([PROOF_WORLD])
    if worlds is None:
        return 2
    world = worlds[0]
    log('%s  the play of %s under %s' % (time.strftime('%H:%M:%S'), PROOF_WORLD, A.VERSIONS[0]))
    triples, reads, in_play, actions = play_proof(world, queries, spec, verbose)
    for i, entry in reads.items():
        entry.update(expected=stated[i], answer=answer_of(entry))
    other = sorted(i for i, entry in reads.items() if entry['answer'] != entry['expected'])
    log('%s  %d of %d reads give the expected answer%s' % (
        time.strftime('%H:%M:%S'), len(reads) - len(other), len(reads),
        '' if not other else '. Another answer: ' + ', '.join(other)))
    log('%s  the reads that are expected to give no row, with the addendum' % time.strftime('%H:%M:%S'))
    extra = prove_addendum(queries, spec, stated, triples)
    without = sorted(i for i, entry in extra.items() if not entry['rows'])
    log('%s  %d of %d give rows with the addendum%s' % (
        time.strftime('%H:%M:%S'), len(extra) - len(without), len(extra),
        '' if not without else '. No row: ' + ', '.join(without)))
    log('%s  the writes' % time.strftime('%H:%M:%S'))
    writes = prove_writes(queries, spec, triples)
    log('%s  the rules' % time.strftime('%H:%M:%S'))
    found = {'world': PROOF_WORLD, 'call': world.get('call'), 'sha256': world.get('sha256'),
             'version': A.VERSIONS[0], 'database': A.database(), 'actions': actions, 'triples': len(triples),
             'every': EVERY, 'reads': reads, 'writes': writes, 'rules': prove_rules(queries, triples, in_play),
             'expected': {'file': os.path.relpath(EXPECTED, ROOT).replace(os.sep, '/'), 'sha256': stated_hash},
             'addendum': {'file': os.path.relpath(ADDENDUM, ROOT).replace(os.sep, '/'),
                          'sha256': file_hash(ADDENDUM), 'triples': len(addendum()), 'reads': extra}}
    with open(PROOF, 'w', encoding='utf-8', newline='\n') as fh:
        json.dump(found, fh, indent=1, sort_keys=True)
        fh.write('\n')
    log('%s  wrote %s' % (time.strftime('%H:%M:%S'), os.path.relpath(PROOF, ROOT).replace(os.sep, '/')))
    return 0


# --------------------------------------------------------------- the document

def _cell(text):
    return str(text).replace('|', '\\|').replace('\n', ' ')


def _values(found):
    return ', '.join('`?%s` = `%s`' % (n, v) for n, v in sorted(found.items())) if found else ''


def _number(value):
    return '{:,}'.format(value)


def shared(queries):
    """The ids of the catalog that the audit process names: its reads, its
    writes and its rules."""
    with open(SPEC, encoding='utf-8') as fh:
        text = fh.read()
    return [q['id'] for q in queries if re.search(r'(?<![\w-])%s(?![\w-])' % re.escape(q['id']), text)]


def document():
    """The text of docs/CQ-GSN.md, from the registries and the record of
    the proof."""
    queries = catalog()
    proof = {}
    if os.path.isfile(PROOF):
        with open(PROOF, encoding='utf-8') as fh:
            proof = json.load(fh)
    reads, writes, rules = (of_kind(queries, k) for k in ('read', 'write', 'rule'))
    got_r, got_w, got_p = proof.get('reads', {}), proof.get('writes', {}), proof.get('rules', {})
    stated = {row['id']: row for row in expected()}
    expected_name = os.path.relpath(EXPECTED, ROOT).replace(os.sep, '/')
    addendum_name = os.path.relpath(ADDENDUM, ROOT).replace(os.sep, '/')
    got_a = proof.get('addendum', {}).get('reads', {})
    lines = [
        '# The competency questions of the GSN operations (Qual1)', '',
        'Generated by `python tools/eval_catalog.py proof` from the two vendored registries',
        '(`vendor/ontogsn/*/queries/registry.csv`), from `evaluation/reasoners/catalog-values.json`, from the',
        'expected answers (`%s`), from the addendum (`%s`) and from the record of the proof'
        % (expected_name, addendum_name),
        '(`docs/cq-gsn-proof.json`).',
        'Do not edit this file.', '',
        'The catalog of OntoGSN holds %d reads, %d writes and %d rules. A read is a competency question. A write'
        % (len(reads), len(writes), len(rules)),
        'is an operation on an assurance case. A rule derives a state of an element. This document gives each of',
        'them with its answer over the world `%s`.' % (proof.get('world') or PROOF_WORLD), '',
        '| Component | Reads | Writes | Rules |', '| --- | ---: | ---: | ---: |']
    for component, _folder in COMPONENTS:
        lines.append('| %s | %d | %d | %d |' % ((component,) + tuple(
            sum(1 for q in group if q['component'] == component) for group in (reads, writes, rules))))
    lines += ['']
    if not proof:
        lines += ['No record of the proof is there. `python tools/eval_catalog.py proof` makes it.', '']
    else:
        with_rows = [q['id'] for q in reads if got_r.get(q['id'], {}).get('with_rows')]
        judged = [q['id'] for q in reads if got_r.get(q['id'], {}).get('expected')]
        as_expected = [i for i in judged if got_r[i]['answer'] == got_r[i]['expected']]
        changed = [q['id'] for q in writes if got_w.get(q['id'], {}).get('added') or got_w.get(q['id'], {}).get(
            'removed')]
        derived = [q['id'] for q in rules if q['id'] in got_p and not got_p[q['id']]['missing']]
        in_play = [q['id'] for q in rules if got_p.get(q['id'], {}).get('play')]
        states = max([r['states'] for r in got_r.values()] or [0])
        lines += [
            '## The proof', '',
            'The tool played the world `%s` under `%s` in the database `%s`: %s actions, and %s triples at the end,'
            % (proof['world'], proof['version'], proof['database'], _number(proof['actions']),
               _number(proof['triples'])),
            'with the domain. It ran each read at %d states of the play: at the start, after each %d actions, and at'
            % (states, proof['every']),
            'the end. A read ran over the graph together with the triples of OntoGSN-Main and of',
            'OntoGSN-Augmentation that hold no blank node, because some reads walk the classes. It ran each write',
            'over a copy of the graph at the end. It ran the SPARQL twin of each rule over the data of that rule',
            '(`tools/reasoners/witness.py`) and alone over the graph at the end.', '',
            '| Kind | Result |', '| --- | --- |',
            '| Reads | %d of %d give rows at a state of the play%s |'
            % (len(with_rows), len(reads),
               '' if len(with_rows) == len(reads) else '. Each other read runs and gives no row'),
            '| Expected answers | %d of %d reads give the expected answer |' % (len(as_expected), len(judged)),
            '| Addendum | %d of %d reads that are expected to give no row give rows with the addendum |'
            % (sum(1 for entry in got_a.values() if entry['rows']), len(got_a)),
            '| Writes | %d of %d change the graph%s |'
            % (len(changed), len(writes),
               '' if len(changed) == len(writes) else '. Each other write runs and changes nothing'),
            '| Rules | %d of %d derive each expected triple from their own data. The audit selects %d, and they ran in the play |'
            % (len(derived), len(rules), len(in_play)), '',
            '`%s` states the answer that each read must give, before the play: `%s` at one' % (expected_name, ROWS),
            'sampled state or more, or `%s` at each sampled state. A read is expected to give no row when it asks'
            % EMPTY,
            'for a part of GSN that the audit of the world does not use, for example a module. The record of the',
            'proof holds the hash of the file.', '']
        other = [i for i in judged if i not in as_expected]
        if other:
            lines += ['These reads give another answer than the expected one:', '']
            lines += ['- `%s`: expected `%s`, the answer is `%s`' % (i, got_r[i]['expected'], got_r[i]['answer'])
                      for i in other]
            lines += ['']
    lines += ['## Part 1: the reads', '',
              'The column "States with rows" counts the sampled states at which the read gives a row. The column',
              '"Rows" gives the rows at the end of the play, and the largest number at a state. The column',
              '"Expected" gives the answer that the read must give, and the column "Answer" the answer of the',
              'proof: `%s` at one sampled state or more, or `%s` at each.' % (ROWS, EMPTY), '',
              '| ID | Question | Values | States with rows | Rows | Expected | Answer |',
              '| --- | --- | --- | ---: | ---: | --- | --- |']
    for q in reads:
        p = got_r.get(q['id'])
        want = (p or {}).get('expected') or stated.get(q['id'], {}).get('expected', '')
        if p is None:
            state, rows, answer = '', '', ''
        else:
            state = '%d of %d' % (p['with_rows'], p['states'])
            rows = 'no value' if p['end_rows'] is None else '%s (%s)' % (_number(p['end_rows']),
                                                                         _number(p['max_rows']))
            answer = p.get('answer', '')
        lines.append('| `%s` | %s | %s | %s | %s | %s | %s |' % (
            q['id'], _cell(q['text']), _values((p or {}).get('values')), state, rows,
            '`%s`' % want if want else '', '`%s`' % answer if answer else ''))
    lines += ['', '### The reasons of the expected answers', '',
              '| ID | Expected | Reason |', '| --- | --- | --- |']
    for q in reads:
        row = stated.get(q['id'])
        if row:
            lines.append('| `%s` | `%s` | %s |' % (q['id'], row['expected'], _cell(row['reason'])))
    lines += ['', '### The addendum', '',
              'A read that is expected to give no row asks for a part of GSN that the audit of the world does not',
              'use, or for a defect that the case does not have. `%s` holds one example for each such' % addendum_name,
              'read. The proof adds the addendum to a copy of the graph at the end of the play, and runs these reads',
              'again. A parameter takes its value from the addendum. No world holds the triples of the addendum,',
              'and no quantitative evaluation reads them.', '',
              '| ID | Values | Rows with the addendum |', '| --- | --- | ---: |']
    for q in reads:
        p = got_a.get(q['id'])
        if p is not None:
            lines.append('| `%s` | %s | %s |' % (q['id'], _values(p.get('values')),
                                                'no value' if p['rows'] is None else _number(p['rows'])))
    lines += ['', '## Part 2: the writes', '',
              'Each write ran over a copy of the graph at the end of the play.', '',
              '| ID | Operation | Values | Added | Removed |', '| --- | --- | --- | ---: | ---: |']
    for q in writes:
        p = got_w.get(q['id'], {})
        if p.get('status') == 'ok':
            added, removed = _number(p['added']), _number(p['removed'])
        else:
            added = removed = 'no value' if p else ''
        lines.append('| `%s` | %s | %s | %s | %s |' % (q['id'], _cell(q['text']), _values(p.get('values')), added,
                                                      removed))
    lines += ['', '## Part 3: the rules', '',
              'The column "Own data" gives the expected triples that the SPARQL twin derives from the data of the',
              'rule, of those that the head of the rule gives. The column "In the play" gives the executions of a',
              'rule that the audit selects, and the triples that it added and removed. The column "At the end" gives the',
              'triples that the rule adds and removes when it runs alone over the graph at the end. A rule adds',
              'nothing when the graph holds its triples already.', '',
              '| ID | Name | Own data | In the play | At the end |', '| --- | --- | ---: | --- | --- |']
    for q in rules:
        p = got_p.get(q['id'])
        if p is None:
            lines.append('| `%s` | %s | | | |' % (q['id'], _cell(q['text'])))
            continue
        played = p.get('play')
        lines.append('| `%s` | %s | %d of %d | %s | %s |' % (
            q['id'], _cell(q['text']), p['expected'] - p['missing'], p['expected'],
            '%s executions, +%s, -%s' % (_number(played['runs']), _number(played['added']),
                                         _number(played['removed']))
            if played else '', '+%s, -%s' % (_number(p['added']), _number(p['removed']))))
    both = shared(queries)
    lines += ['', '## Part 4: the questions that the audit shares', '',
              'The audit process (`process/rsc-audit.json`) names %d queries of the catalog. A question that Qual1'
              % len(both),
              'and Qual2 share belongs to Qual1. `docs/CQ-AUDIT.md` holds the competency questions of the audit.',
              '']
    lines += ['- `%s`' % i for i in both]
    return '\n'.join(lines) + '\n'


def write_document(check=False):
    text = document()
    current = None
    if os.path.isfile(OUT):
        with open(OUT, encoding='utf-8') as fh:
            current = fh.read()
    name = os.path.relpath(OUT, ROOT).replace(os.sep, '/')
    if check:
        queries = catalog()
        faults = check_values(queries, values()) + check_expected(queries, expected())
        if os.path.isfile(PROOF):
            with open(PROOF, encoding='utf-8') as fh:
                held = json.load(fh)
            for key, path in (('expected', EXPECTED), ('addendum', ADDENDUM)):
                if held.get(key, {}).get('sha256') != file_hash(path):
                    faults.append('%s differs from the file of the proof: run python tools/eval_catalog.py proof'
                                  % os.path.relpath(path, ROOT).replace(os.sep, '/'))
        if faults:
            log('\n'.join(faults))
        if current != text:
            log('%s is not current: run python tools/eval_catalog.py proof' % name)
        if faults or current != text:
            return 1
        log('%s is current' % name)
        return 0
    with open(OUT, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(text)
    log('wrote %s' % name)
    return 0


# ------------------------------------------------------------- the measurement

def _passes(part, view, text, write, triples, k, n):
    """The passes of one cell: (what the query gave, the engine time of
    each pass that counts, the wall time of each)."""
    engine, wall, gave = [], [], {}
    for p in range(k + n):
        store = None
        if write:
            store, part = fill(triples)
        try:
            at, t0 = part.store.clock(), time.perf_counter()
            if write:
                part.write(text)
            else:
                _columns, rows = view.select(text)
            t1, done = time.perf_counter(), part.store.clock()
            if p == 0:
                if write:
                    gave = {'triples_after': len(part.triples())}
                else:
                    gave = {'rows': len(rows)}
            if p >= k:
                engine.append(round(done - at, 3))
                wall.append(round((t1 - t0) * 1000, 3))
        finally:
            if store is not None:
                store.close()
    return gave, engine, wall


def measure_world(name, triples, queries, spec, k, n, folder):
    """Measure each read and each write over the graph of one world, and
    append the records. Returns the number of cells that did not run."""
    bad = 0
    store, part = fill(triples)
    size = len(part.triples())
    picker = Picker(part, spec)
    view = with_ontology(store, part)
    try:
        for q in queries:
            record = {'world': name, 'triples': size, 'id': q['id'], 'kind': q['kind'], 'passes': n,
                      'warmup_passes': k}
            given, lacking = picker.of(q)
            if lacking:
                record.update(status='no value', picks=lacking)
            else:
                text = with_values(q, text_of(q), given)
                record['values'] = _shown(given)
                try:
                    if q['kind'] == 'write':
                        # What the write changes: one more store, outside the passes.
                        other, copy = fill(triples)
                        try:
                            added, removed = copy.update(text)
                            record.update(added=len(added), removed=len(removed))
                        finally:
                            other.close()
                    gave, engine, wall = _passes(part, view, text, q['kind'] == 'write', triples, k, n)
                    record.update(status='ok', engine_ms=engine, wall_ms=wall,
                                  engine_ms_median=D._median(engine), engine_ms_min=min(engine),
                                  engine_ms_max=max(engine), wall_ms_median=D._median(wall))
                    if 'rows' in gave:
                        record['rows'] = gave['rows']
                except stores.StoreError as exc:
                    record.update(status='error', error=str(exc)[:600])
            bad += record['status'] != 'ok'
            with open(os.path.join(folder, RECORDS), 'a', encoding='utf-8', newline='\n') as fh:
                fh.write(json.dumps(record, ensure_ascii=False) + '\n')
            D._append(os.path.join(folder, TABLE), FIELDS, [{f: record.get(f, '') for f in FIELDS}])
    finally:
        store.close()
    return bad


def run(names, k=K, n=N, out=None):
    queries, spec = catalog(), values()
    faults = check_values(queries, spec)
    if faults:
        log('\n'.join(faults))
        return 2
    queries = of_kind(queries, 'read') + of_kind(queries, 'write')
    folder = out or os.path.join(RESULTS, time.strftime('%Y%m%dT%H%M%SZ', time.gmtime()) + '-catalog')
    os.makedirs(folder, exist_ok=True)
    env = records.describe(verb='run', worlds=list(names), database=A.database(), passes=n, warmup_passes=k,
                           reads=len(of_kind(queries, 'read')), writes=len(of_kind(queries, 'write')),
                           values=os.path.relpath(VALUES, ROOT).replace(os.sep, '/'))
    records.write_environment(folder, env)
    shutil.copyfile(VALUES, os.path.join(folder, os.path.basename(VALUES)))
    log('the result folder: %s' % D.relative(folder))
    inputs, bad = [], 0
    for name in names:
        found = A.end_of(name)
        if not found:
            log('%s  %s: no folder of the audit evaluation holds its graph, so it has no cell. Play it with: '
                'python tools/eval_audit.py run' % (time.strftime('%H:%M:%S'), name))
            inputs.append({'world': name, 'audit': None})
            continue
        source, case, facts, record = found
        triples = case | facts
        log('%s  %s: %d triples, from %s' % (time.strftime('%H:%M:%S'), name, len(triples), source))
        inputs.append({'world': name, 'audit': source, 'triples': len(triples), 'actions': record.get('actions'),
                       'sha256_names_masked': D._sha(D.canonical(triples))})
        bad += measure_world(name, triples, queries, spec, k, n, folder)
    D._dump(os.path.join(folder, 'inputs.json'), {'inputs': inputs})
    log('')
    report(folder)
    return 1 if bad or not any(i['audit'] for i in inputs) else 0


def _records(folder):
    path = os.path.join(folder, RECORDS)
    if not os.path.isfile(path):
        return []
    with open(path, encoding='utf-8') as fh:
        return [json.loads(line) for line in fh if line.strip()]


def report(folder):
    """Print the tables of a result folder, from its files alone."""
    recs = _records(folder)
    if not recs:
        log('no record in %s' % D.relative(folder))
        return 1
    worlds = list(dict.fromkeys(r['world'] for r in recs))
    for kind in ('read', 'write'):
        ids = list(dict.fromkeys(r['id'] for r in recs if r['kind'] == kind))
        by = {(r['world'], r['id']): r for r in recs}
        rows = [['the %ss, median engine ms' % kind] + worlds]
        for i in ids:
            rows.append([i] + ['%.2f' % by[(w, i)]['engine_ms_median'] if by.get((w, i), {}).get(
                'status') == 'ok' else by.get((w, i), {}).get('status', '') for w in worlds])
        total = ['all %d' % len(ids)]
        for w in worlds:
            done = [by[(w, i)]['engine_ms_median'] for i in ids if by.get((w, i), {}).get('status') == 'ok']
            total.append('%.2f' % sum(done) if done else '')
        rows.append(total)
        log(D._table(rows))
        log('')
    other = [r for r in recs if r['status'] != 'ok']
    for r in other:
        log('%s over %s: %s %s' % (r['id'], r['world'], r['status'], r.get('error') or ', '.join(r.get('picks', []))))
    return 0


def _list(text):
    return [x for x in text.split(',') if x]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    sub = ap.add_subparsers(dest='verb', required=True)
    p = sub.add_parser('proof', help='play n10, and write the record of the proof and docs/CQ-GSN.md')
    p.add_argument('--check', action='store_true', help='exit 1 if docs/CQ-GSN.md is not current')
    p.add_argument('--document', action='store_true', help='write the document from the record, with no play')
    p.add_argument('--expected', action='store_true',
                   help='exit 1 if the file of the expected answers does not fit the catalog. No play')
    p.add_argument('--addendum', action='store_true',
                   help='exit 1 if a read that is expected to give no row gives no row over the addendum. No play')
    p.add_argument('--verbose', action='store_true')
    p = sub.add_parser('run', help='measure each read and each write over the worlds')
    p.add_argument('--worlds', type=_list, default=list(WORLDS))
    p.add_argument('-k', type=int, default=K, help='the passes that do not count')
    p.add_argument('-n', type=int, default=N, help='the passes that count')
    p.add_argument('--out', help='the result folder')
    p = sub.add_parser('report', help='print the tables of a result folder')
    p.add_argument('folder')
    args = ap.parse_args(argv)
    if args.verb == 'proof':
        if args.expected:
            faults = check_expected(catalog(), expected())
            log('\n'.join(faults) if faults else '%s fits the catalog' % os.path.relpath(EXPECTED, ROOT).replace(
                os.sep, '/'))
            return 1 if faults else 0
        if args.addendum:
            return check_addendum()
        if args.check:
            return write_document(check=True)
        if not args.document:
            code = prove(args.verbose)
            if code:
                return code
        return write_document()
    if args.verb == 'run':
        return run(args.worlds, args.k, args.n, args.out)
    return report(args.folder)


if __name__ == '__main__':
    sys.exit(main())
