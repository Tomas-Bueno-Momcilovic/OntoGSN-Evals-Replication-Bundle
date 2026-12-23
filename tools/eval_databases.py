#!/usr/bin/env python3
"""
eval_databases.py -- the pre-check of the databases: the same plays of the
auditing process on rdflib, Oxigraph and GraphDB, with the times of the
queries.

    python tools/eval_databases.py worlds                 make the dataset: the worlds
    python tools/eval_databases.py check                  one small play per store: the same graph?
    python tools/eval_databases.py run                    measure, and write a result folder
    python tools/eval_databases.py report <folder>        print the tables of a result folder
    python tools/eval_databases.py clean                  delete GraphDB repositories that a stopped evaluation run left

The dataset is a set of synthetic worlds of tools/gen_world.py, from small
to large (WORLDS). Each world is the scope of one domain ontology under the
criteria of the world. `worlds` writes the domain ontology and each world
once, under evaluation/databases/worlds/, tests each world (`gen_world.py
--check`) and writes the manifest `worlds.json`: the generator call, the
counts, the number of files and a hash of the files. The same seed gives the
same domain ontology and the same worlds, so git does not track them. Every
store plays the same folders. The world `worst` is in the dataset for the
audit evaluation: `check` and `run` do not play it unless a call names it.

A cell is one play of one world on one store. The tool starts an audit run
of the runner in a temporary folder with that store (tools/ac/stores.py),
loads the domain facts of the world (tools/ac/loader.py) and plays the cycle
to its end (tools/ac/play.py), without snapshots. The loader and the play
read the ontologies of the world with rdflib in every cell: they are the
actor, not the database. The store holds the graph of the audit run and its
domain, and it runs every query of the process: the writes of the boxes, the
reads on the arrows, the fan-out and domain reads, the data entry, the
instantiation and the OntoGSN rules after each box, as SPARQL.

What a cell measures:

* The time of each query file per action, as the runner logs it. It is the
  time that the engine of the store worked: the query, the decoding of the
  result, and the change of the data. For GraphDB that includes the HTTP
  request. It leaves out the bookkeeping of the runner.
* The time of each rule, the same way.
* The time of each action as a whole, and the time of the load and the play.

What makes two cells comparable:

* The clock of the actions is fixed (Clock): each action that writes a time
  gets the next minute after a fixed start. So two plays of one world write
  the same times.
* The graphs at the end are compared: the graph of the audit run and its
  domain, as sorted N-Triples. The process makes some names from random
  numbers (`STRUUID()`), so a UUID in a term counts as the word UUID. The
  first store of `--stores` is the reference. A cell records whether its
  graphs are the same as the reference's. A graph that differs is written
  to `graphs/`, with the reference's.
* The form of the queries is recorded per cell (`form`): the join order, how
  a write runs, and how a query gets its values. evaluation/databases/README.md
  names the form of each store.
* Every store runs a write of a box in the same form: as written. The
  option `stage` of Oxigraph stages a write (tools/ac/stores.py), and
  rdflib and GraphDB have no such form. So the stores of the pre-check do
  not take the option `stage`.

A result folder, `evaluation/databases/<UTC time>-run/`, holds:

    environment.json   the machine, the versions, the arguments
    worlds.json        the manifest rows of the worlds that the evaluation run used
    cells.jsonl        one record per cell, written when the cell ends
    queries.csv        per cell and query file: kind, runs, rows, triples, total, median, maximum (ms)
    rules.csv          per cell and rule: runs, triples, total, median, maximum (ms)
    timings/           per cell, the times of every action (the form of <run>/timings/)
    graphs/            only when a graph differs from the reference

A play is measured (`Run.counts` of tools/ac/runner.py is false): the store
does not read what a write of a box or a rule changed. So the columns of the
triples are empty for a box update and for a rule.

`report` reads these files and starts no store.

Before an evaluation run: start GraphDB (it must answer at the address of
hub.json, `stores.graphdb`, or at http://127.0.0.1:7200), close other heavy
programs, and do not edit the code under tools/ while the evaluation run
goes.
"""

from __future__ import annotations

import argparse
import csv
import datetime
import hashlib
import json
import os
import platform
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)

import gen_world  # noqa: E402
from ac import loader, play, runner, stores, timing  # noqa: E402
from reasoners import records  # noqa: E402

#: Where the result folders and the worlds are. Git tracks the results.
RESULTS = os.path.join(ROOT, 'evaluation', 'databases')
WORLD_DIR = os.path.join(RESULTS, 'worlds')
MANIFEST = 'worlds.json'
#: The seed of the domain ontology of the dataset.
SEED = '1'
#: The dataset: the id of a world, and the call of tools/gen_world.py. The
#: generator holds the sizes of the criteria of each world (`WORLDS` there).
#: `worst` has the size of the biggest recorded RSC audit (docs/FINDINGS.md).
#: Only the audit evaluation plays it, and only when a call names it: no
#: default of a verb takes it, apart from `worlds`.
WORLDS = {name: ['--world', name, '--seed', SEED] for name in gen_world.WORLDS}
#: The folder of the domain ontology under WORLD_DIR, and its call.
DOMAIN = 'domain'
DOMAIN_CALL = ['--seed', SEED]
#: The worlds of an evaluation run when none is named, from small to large.
#: n20 is for the store that the pre-check picks, or for a long evaluation
#: run.
RUN_WORLDS = ('n1', 'n5', 'n10')
#: The world of `check`.
CHECK_WORLD = 'n1'
#: The stores of an evaluation run when none is named. The first is the
#: reference.
STORES = ('rdflib', 'oxigraph', 'graphdb')
#: The start of the fixed clock, and the seconds between two actions.
CLOCK_START, CLOCK_STEP = '2025-06-01T08:00:00+00:00', 60
#: Minutes for one cell.
LIMIT = 120
UUID = re.compile(r'(?<=Artefact_)[0-9a-f]{8}(?![0-9a-f])|[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}')
#: The type at the end of a line of N-Triples.
TYPE = re.compile(r'"\^\^<[^>]*> \.$')


def log(text):
    print(text, flush=True)


def relative(path):
    return os.path.relpath(path, ROOT).replace(os.sep, '/')


def _dump(path, data):
    with open(path, 'w', encoding='utf-8', newline='\n') as fh:
        json.dump(data, fh, indent=1, ensure_ascii=False)
        fh.write('\n')


# ------------------------------------------------------------------ the worlds

def world_folder(name):
    return os.path.join(WORLD_DIR, name)


def _hash_folder(folder):
    """(number of files, a hash of their paths and contents)."""
    digest, count = hashlib.sha256(), 0
    for base, dirs, files in os.walk(folder):
        dirs.sort()
        for name in sorted(files):
            path = os.path.join(base, name)
            digest.update(os.path.relpath(path, folder).replace(os.sep, '/').encode('utf-8'))
            with open(path, 'rb') as fh:
                digest.update(fh.read().replace(b'\r\n', b'\n'))
            count += 1
    return count, digest.hexdigest()


def manifest():
    path = os.path.join(WORLD_DIR, MANIFEST)
    if not os.path.isfile(path):
        return {'worlds': []}
    with open(path, encoding='utf-8') as fh:
        return json.load(fh)


def _generate(arguments):
    return subprocess.run([sys.executable, os.path.join(HERE, 'gen_world.py')] + arguments,
                          capture_output=True, text=True, encoding='utf-8', errors='replace',
                          env=dict(os.environ, PYTHONIOENCODING='utf-8'))


def make_domain(entry, check_only=False):
    """Write the domain ontology of the dataset when it is not there, or is
    not the one of the manifest. Returns (its manifest row, the faults)."""
    folder = world_folder(DOMAIN)
    if (entry is not None and entry['call'] == DOMAIN_CALL and os.path.isdir(folder)
            and list(_hash_folder(folder)) == [entry['files'], entry['sha256']]):
        log('%-10s is there: %d files, %s' % (DOMAIN, entry['files'], entry['counts']))
        return entry, []
    if check_only:
        return entry, ['the domain ontology is not there, or is not the one of %s: run the verb worlds' % MANIFEST]
    if os.path.isdir(folder):
        shutil.rmtree(folder)
    os.makedirs(WORLD_DIR, exist_ok=True)
    proc = _generate(['--domain', folder] + DOMAIN_CALL)
    if proc.returncode != 0:
        return entry, ['gen_world.py refused the domain ontology:\n%s%s' % (proc.stdout[-2000:], proc.stderr[-2000:])]
    files, digest = _hash_folder(folder)
    first = proc.stdout.splitlines()[0] if proc.stdout else ''
    entry = {'call': DOMAIN_CALL, 'counts': first.split(': ', 1)[-1], 'files': files, 'sha256': digest}
    log('%-10s written: %d files, %s' % (DOMAIN, files, entry['counts']))
    return entry, []


def make_worlds(names, check_only=False):
    """Write each world that is not there, or that is not the one of the
    manifest, and the manifest. With `check_only`, write nothing and report
    what differs. Returns the faults."""
    before = manifest()
    known = {w['id']: w for w in before['worlds']}
    domain, faults = make_domain(before.get('domain'), check_only)
    for name in names:
        if name not in WORLDS:
            faults.append('no world %s: the dataset has %s' % (name, ', '.join(WORLDS)))
            continue
        folder = world_folder(name)
        entry = known.get(name)
        current = (entry is not None and entry['call'] == WORLDS[name] and os.path.isdir(folder)
                   and list(_hash_folder(folder)) == [entry['files'], entry['sha256']])
        if current:
            log('%-10s is there: %d files, %s' % (name, entry['files'], entry['counts']))
            continue
        if check_only:
            faults.append('the world %s is not there, or is not the one of %s: run the verb worlds'
                          % (name, MANIFEST))
            continue
        if os.path.isdir(folder):
            shutil.rmtree(folder)
        os.makedirs(WORLD_DIR, exist_ok=True)
        proc = _generate(['--out', folder, '--check'] + WORLDS[name])
        if proc.returncode != 0:
            faults.append('gen_world.py refused %s:\n%s%s' % (name, proc.stdout[-2000:], proc.stderr[-2000:]))
            continue
        with open(os.path.join(folder, 'process', 'play.json'), encoding='utf-8') as fh:
            spec = json.load(fh)
        files, digest = _hash_folder(folder)
        first = proc.stdout.splitlines()[0] if proc.stdout else ''
        known[name] = {'id': name, 'call': WORLDS[name], 'size': gen_world.WORLDS[name]['products'],
                       'run': spec['run'], 'namespace': spec['namespace'],
                       'counts': first.split(': ', 1)[-1], 'files': files, 'sha256': digest,
                       'check': [line.strip() for line in proc.stdout.split('check of the reads:')[-1].splitlines()
                                 if line.strip()]}
        log('%-10s written: %d files, %s' % (name, files, known[name]['counts']))
    if not check_only:
        os.makedirs(WORLD_DIR, exist_ok=True)
        _dump(os.path.join(WORLD_DIR, MANIFEST),
              {'made_with': 'tools/eval_databases.py worlds', 'domain': domain,
               'worlds': [known[n] for n in WORLDS if n in known]})
    return faults


# -------------------------------------------------------------------- one cell

class Clock:
    """The time of the actions of a play: a fixed start, and one step per
    action. Two plays of one world write the same times."""

    def __init__(self):
        self.at = datetime.datetime.fromisoformat(CLOCK_START)

    def __call__(self):
        self.at += datetime.timedelta(seconds=CLOCK_STEP)
        return self.at.isoformat()


class Late(Exception):
    """A cell that took longer than its limit."""


def canonical(triples):
    """The triples as sorted lines of N-Triples, with every UUID as the word
    UUID: the process makes some names from random numbers."""
    return sorted(UUID.sub('UUID', '%s %s %s .' % tuple(stores.nt(stores.canon(x)) for x in triple))
                  for triple in triples)


def plain(triples):
    """The triples as sorted lines of N-Triples, with each name as the play
    made it."""
    return sorted('%s %s %s .' % tuple(stores.nt(stores.canon(x)) for x in triple) for triple in triples)


def untyped(lines):
    """The lines without the type of a literal: a store can keep a literal
    under another type than it was given (xsd:integer for every integer)."""
    return sorted(TYPE.sub('" .', line) for line in lines)


def _sha(lines):
    return hashlib.sha256('\n'.join(lines).encode('utf-8')).hexdigest()


def play_cell(world, spec, limit=LIMIT, progress=None):
    """One play of a world on a store. Returns (the record of the cell, the
    log of the audit run, the lines of the audit run's graph, the lines of
    its domain)."""
    folder = tempfile.mkdtemp(prefix='dbeval-')
    record = {'world': world['id'], 'store': spec, 'status': 'failed', 'error': ''}
    run, lines, facts = None, [], []
    t0 = time.perf_counter()
    deadline = t0 + limit * 60

    def step(n, task):
        if time.perf_counter() > deadline:
            raise Late('no end after %d minutes and %d actions' % (limit, n))
        if progress:
            progress(n, task)

    try:
        run = runner.Run.create(world_folder(world['id']), world['run'], namespace=world['namespace'],
                                folder=os.path.join(folder, world['run']), store=spec)
        run.now = Clock()
        # A measured play: one comparison of the graph per round of the rules,
        # and none after a write of a box.
        run.counts = False
        record['form'] = run.store.describe()
        record['rules'] = run.engine
        record['triples_start'] = len(run.case)
        t1 = time.perf_counter()
        record['entries'] = len(loader.load(run))
        record['load_s'] = round(time.perf_counter() - t1, 1)
        record['triples_loaded'] = len(run.case) + len(run.facts)
        t1 = time.perf_counter()
        try:
            play.Play(run).play(snapshots=False, progress=step)
            record['status'] = 'ok'
        finally:
            record['play_s'] = round(time.perf_counter() - t1, 1)
    except Late as exc:
        record.update(status='timeout', error=str(exc))
    except (runner.RunError, stores.StoreError, OSError) as exc:
        record['error'] = '%s: %s' % (type(exc).__name__, str(exc)[:600])
    entries = []
    try:
        if run is not None:
            entries = run.state['log']
            if record['status'] == 'ok':
                lines, facts = canonical(run.case.triples()), canonical(run.facts.triples())
                record.update(triples=len(lines), domain_triples=len(facts), graph_sha256=_sha(lines),
                              domain_sha256=_sha(facts))
            if run._store is not None and run.store.rewrites:
                record['literals_changed'] = {'count': len(run.store.rewrites),
                                              'such_as': dict(sorted(run.store.rewrites.items())[:8])}
            rep = timing.report(entries, run.flow, run.engine)
            totals = rep['totals']
            record.update(actions=totals['actions'], queries_ms=totals['queries'], rules_ms=totals['rules'],
                          actions_ms=totals['action'], runner_ms=totals['overhead'], writes_ms=totals['writes'],
                          kinds={k['name']: {x: k[x] for x in ('count', 'total', 'median', 'max')}
                                 for k in rep['kinds']})
            record['_report'] = rep
    finally:
        if run is not None:
            run.release()
        shutil.rmtree(folder, ignore_errors=True)
    record['wall_s'] = round(time.perf_counter() - t0, 1)
    return record, entries, lines, facts


def _show(record):
    if record['status'] != 'ok':
        return '%-18s %-8s %s' % (record['store'], record['status'], record['error'])
    same = {True: 'the same graph', False: 'ANOTHER GRAPH', None: 'the reference'}[record.get('same_graph')]
    if record.get('same_graph') is False and record.get('same_values'):
        same = 'the same graph apart from the types of %d literals' % record['differs']['only_here']
    return ('%-18s ok  %4d actions, %6d triples, queries %9.1f ms, rules %9.1f ms, runner %9.1f ms, '
            'play %6.1f s  %s' % (record['store'], record['actions'], record['triples'], record['queries_ms'],
                                  record['rules_ms'], record['runner_ms'], record['play_s'], same))


def _compare(record, lines, facts, reference):
    """Set `same_graph` on a record: None for the reference itself."""
    if record['status'] != 'ok':
        return
    if reference is None or reference['record'] is record:
        record['same_graph'] = None
        return
    record['same_graph'] = (lines == reference['lines'] and facts == reference['facts'])
    if not record['same_graph']:
        record['same_values'] = (untyped(lines) == untyped(reference['lines'])
                                 and untyped(facts) == untyped(reference['facts']))
        ours, theirs = set(lines) | set(facts), set(reference['lines']) | set(reference['facts'])
        record['differs'] = {'only_here': len(ours - theirs), 'only_reference': len(theirs - ours),
                             'such_as': sorted(ours ^ theirs)[:6]}


# ------------------------------------------------------------- check and run

def _worlds(names):
    faults = make_worlds(names, check_only=True)
    if faults:
        for fault in faults:
            log('FAULT: ' + fault)
        return None
    known = {w['id']: w for w in manifest()['worlds']}
    return [known[n] for n in names]


def check(specs, world):
    """One play of a small world per store, and whether every store ends
    with the same graph. It writes no result."""
    worlds = _worlds([world])
    if worlds is None:
        return 2
    reference, bad = None, 0
    for spec in specs:
        record, _entries, lines, facts = play_cell(worlds[0], spec)
        if reference is None and record['status'] == 'ok':
            reference = {'record': record, 'lines': lines, 'facts': facts}
        _compare(record, lines, facts, reference)
        log(_show(record))
        if record.get('differs') and not record.get('same_values'):
            for line in record['differs']['such_as']:
                log('    ' + line[:240])
        bad += record['status'] != 'ok' or (record.get('same_graph') is False and not record.get('same_values'))
    return 1 if bad else 0


def environment(folder, **more):
    import rdflib
    info = dict(runner.machine(), started=runner._now(), **more)
    info['rdflib'] = rdflib.__version__
    try:
        import pyoxigraph
        info['pyoxigraph'] = pyoxigraph.__version__
    except ImportError:
        info['pyoxigraph'] = None
    info['cores'] = os.cpu_count()
    info['platform'] = platform.platform()
    code = records.git_state(ROOT)
    info['commit'] = code['commit']
    # Without git, `dirty` is None.
    info['dirty'] = None if code['changed_files'] is None else bool(code['changed_files'])
    _dump(os.path.join(folder, 'environment.json'), info)
    return info


QUERY_FIELDS = ('world', 'store', 'repeat', 'kind', 'file', 'count', 'runs', 'rows', 'added', 'removed', 'total_ms',
                'median_ms', 'max_ms')
RULE_FIELDS = ('world', 'store', 'repeat', 'rule', 'count', 'runs', 'added', 'removed', 'total_ms', 'median_ms',
               'max_ms')


def _append(path, fields, rows):
    new = not os.path.isfile(path)
    with open(path, 'a', encoding='utf-8', newline='') as fh:
        writer = csv.DictWriter(fh, fieldnames=fields, lineterminator='\n')
        if new:
            writer.writeheader()
        writer.writerows(rows)


def run(specs, names, repeat=1, limit=LIMIT, out=None, verbose=False):
    worlds = _worlds(names)
    if worlds is None:
        return 2
    folder = out or os.path.join(RESULTS, time.strftime('%Y%m%dT%H%M%SZ', time.gmtime()) + '-run')
    os.makedirs(os.path.join(folder, 'timings'), exist_ok=True)
    info = environment(folder, verb='run', stores=list(specs), worlds=list(names), repeat=repeat,
                       limit_minutes=limit, clock={'start': CLOCK_START, 'step_seconds': CLOCK_STEP})
    _dump(os.path.join(folder, MANIFEST), {'worlds': worlds})
    log('the result folder: %s' % relative(folder))
    bad = 0
    for world in worlds:
        reference = None
        for k in range(1, repeat + 1):
            # The reference store plays first, once. After that the stores
            # take turns at the start, so that no store is always first.
            order = list(specs) if k == 1 else list(specs[(k - 1) % len(specs):]) + list(specs[:(k - 1) % len(specs)])
            for spec in order:
                log('%s  %s on %s, play %d of %d' % (time.strftime('%H:%M:%S'), world['id'], spec, k, repeat))
                record, entries, lines, facts = play_cell(
                    world, spec, limit,
                    (lambda n, t: n % 50 == 0 and log('    %d actions' % n)) if verbose else None)
                record['repeat'] = k
                if reference is None and record['status'] == 'ok' and spec == specs[0]:
                    reference = {'record': record, 'lines': lines, 'facts': facts}
                _compare(record, lines, facts, reference)
                rep = record.pop('_report', None)
                cell = '%s-%s-r%d' % (world['id'], spec.replace('+', '_'), k)
                if rep:
                    _append(os.path.join(folder, 'queries.csv'), QUERY_FIELDS,
                            [dict(world=world['id'], store=spec, repeat=k, kind=f['kind'], file=f['name'],
                                  count=f['count'], runs=f['runs'], rows=f['rows'], added=f['added'],
                                  removed=f['removed'], total_ms=f['total'], median_ms=f['median'], max_ms=f['max'])
                             for f in rep['files']])
                    _append(os.path.join(folder, 'rules.csv'), RULE_FIELDS,
                            [dict(world=world['id'], store=spec, repeat=k, rule=r['name'], count=r['count'],
                                  runs=r['runs'], added=r['added'], removed=r['removed'], total_ms=r['total'],
                                  median_ms=r['median'], max_ms=r['max']) for r in rep['rules']])
                    _dump(os.path.join(folder, 'timings', cell + '.json'),
                          {'world': world['id'], 'store': spec, 'repeat': k, 'rules': record.get('rules'),
                           'form': record.get('form'),
                           'log': [{f: e[f] for f in runner.TIMED if f in e} for e in entries]})
                if record.get('same_graph') is False:
                    os.makedirs(os.path.join(folder, 'graphs'), exist_ok=True)
                    for name, text in ((cell, lines + facts),
                                       ('%s-reference' % world['id'], reference['lines'] + reference['facts'])):
                        with open(os.path.join(folder, 'graphs', name + '.nt'), 'w', encoding='utf-8',
                                  newline='\n') as fh:
                            fh.write('\n'.join(text) + '\n')
                with open(os.path.join(folder, 'cells.jsonl'), 'a', encoding='utf-8', newline='\n') as fh:
                    fh.write(json.dumps(record, ensure_ascii=False) + '\n')
                log('    ' + _show(record))
                bad += record['status'] != 'ok' or (record.get('same_graph') is False
                                                    and not record.get('same_values'))
    info['finished'] = runner._now()
    _dump(os.path.join(folder, 'environment.json'), info)
    log('')
    report(folder)
    return 1 if bad else 0


# ------------------------------------------------------------------ the report

def _table(rows):
    if not rows:
        return ''
    widths = [max(len(str(r[i])) for r in rows) for i in range(len(rows[0]))]
    out = []
    for n, row in enumerate(rows):
        out.append('  '.join(str(c).ljust(w) if i == 0 else str(c).rjust(w) for i, (c, w) in enumerate(zip(row, widths))))
        if n == 0:
            out.append('  '.join('-' * w for w in widths))
    return '\n'.join(out)


def _ms(value):
    return '' if value is None else '{:,.0f}'.format(value)


def _median(values):
    values = [v for v in values if v is not None]
    return statistics.median(values) if values else None


def report(folder, top=12):
    """Print the tables of a result folder, from its files alone."""
    with open(os.path.join(folder, 'cells.jsonl'), encoding='utf-8') as fh:
        cells = [json.loads(line) for line in fh if line.strip()]
    queries = []
    path = os.path.join(folder, 'queries.csv')
    if os.path.isfile(path):
        with open(path, encoding='utf-8', newline='') as fh:
            queries = list(csv.DictReader(fh))
    worlds = list(dict.fromkeys(c['world'] for c in cells))
    specs = list(dict.fromkeys(c['store'] for c in cells))
    log('The result folder %s: %d cells. Times in milliseconds, the median of the plays of a cell.'
        % (relative(folder), len(cells)))
    log('')
    log('The form of the queries per store:')
    forms = {}
    for c in cells:
        if c.get('form'):
            forms.setdefault(c['store'], c['form'])
    log(_table([('Store', 'Version', 'Join order', 'A write of a box', 'A rule', 'The values of a query')]
               + [(s, f['version'], f['joins'], f['writes'], f['rules'], f['values']) for s, f in forms.items()]))
    for world in worlds:
        log('')
        mine = [c for c in cells if c['world'] == world]
        log('World %s' % world)
        rows = [('Store', 'Plays', 'Not ok', 'Same graph', 'Actions', 'Triples', 'Queries', 'Rules', 'Runner',
                 'Play (s)')]
        base = None
        for spec in specs:
            ok = [c for c in mine if c['store'] == spec and c['status'] == 'ok']
            failed = [c for c in mine if c['store'] == spec and c['status'] != 'ok']
            if not ok:
                rows.append((spec, 0, len(failed), '', '', '', '', '', '', ''))
                continue
            same = [c.get('same_graph') for c in ok]
            verdict = 'reference' if None in same else 'yes'
            if False in same:
                verdict = 'yes, but literal types' if all(c.get('same_values') for c in ok
                                                          if c.get('same_graph') is False) else 'NO'
            q = _median([c['queries_ms'] for c in ok])
            base = q if base is None else base
            rows.append((spec, len(ok), len(failed), verdict, ok[0]['actions'], ok[0]['triples'], _ms(q),
                         _ms(_median([c['rules_ms'] for c in ok])), _ms(_median([c['runner_ms'] for c in ok])),
                         '%.1f' % _median([c['play_s'] for c in ok])))
        log(_table(rows))
        for c in mine:
            if c['status'] != 'ok':
                log('  %s, play %s: %s. %s' % (c['store'], c.get('repeat'), c['status'], c['error']))
        kinds = list(dict.fromkeys(k for c in mine for k in (c.get('kinds') or {})))
        if kinds:
            log('')
            log('Per kind of query: the total, and the median per action in brackets.')
            rows = [('Kind', 'Count') + tuple(specs)]
            for kind in kinds:
                cellsof = {s: [c['kinds'][kind] for c in mine if c['store'] == s and c['status'] == 'ok'
                               and kind in (c.get('kinds') or {})] for s in specs}
                count = next((v[0]['count'] for v in cellsof.values() if v), '')
                rows.append((kind, count) + tuple(
                    '%s (%s)' % (_ms(_median([k['total'] for k in v])), _ms(_median([k['median'] for k in v])))
                    if v else '' for v in cellsof.values()))
            log(_table(rows))
        mineq = [q for q in queries if q['world'] == world]
        if mineq:
            log('')
            log('The %d query files with the largest total on %s: the total per store.' % (top, specs[0]))
            total = {}
            for q in mineq:
                total.setdefault(q['file'], {}).setdefault(q['store'], []).append(float(q['total_ms']))
            kind = {q['file']: q['kind'] for q in mineq}
            order = sorted(total, key=lambda f: -(_median(total[f].get(specs[0], [])) or 0))[:top]
            rows = [('File', 'Kind') + tuple(specs)]
            for f in order:
                rows.append((f, kind[f]) + tuple(_ms(_median(total[f].get(s, []))) for s in specs))
            log(_table(rows))
    return 0


# ---------------------------------------------------------------------- main

def _list(text):
    return [w.strip() for w in str(text).split(',') if w.strip()]


def main(argv=None):
    ap = argparse.ArgumentParser(description='The pre-check of the databases: the same plays on each store.')
    verbs = ap.add_subparsers(dest='verb', required=True)
    p = verbs.add_parser('worlds', help='make the dataset: the worlds and their manifest')
    p.add_argument('--worlds', default=','.join(WORLDS), help='the ids of the worlds (default: %(default)s)')
    p.add_argument('--check', action='store_true', help='check the worlds that are there, and write nothing')
    p = verbs.add_parser('check', help='one small play per store: does every store end with the same graph?')
    p.add_argument('--stores', default=','.join(STORES),
                   help='the stores, with a comma between them, the reference first. A store takes options '
                        'after a +: rdflib+plain, rdflib+split, oxigraph+split, graphdb+split '
                        '(default: %(default)s)')
    p.add_argument('--world', default=CHECK_WORLD, help='the world (default: %(default)s)')
    p = verbs.add_parser('run', help='measure, and write a result folder')
    p.add_argument('--stores', default=','.join(STORES), help='the stores, as for check (default: %(default)s)')
    p.add_argument('--worlds', default=','.join(RUN_WORLDS), help='the ids of the worlds (default: %(default)s)')
    p.add_argument('--repeat', type=int, default=1, help='the plays of each cell (default: %(default)s)')
    p.add_argument('--limit', type=float, default=LIMIT, help='minutes for one play (default: %(default)s)')
    p.add_argument('--out', help='the result folder. An existing folder gets more cells')
    p.add_argument('--verbose', action='store_true', help='print a line every 50 actions')
    p = verbs.add_parser('report', help='print the tables of a result folder, from its files alone')
    p.add_argument('folder')
    p.add_argument('--top', type=int, default=12, help='the query files per world (default: %(default)s)')
    verbs.add_parser('clean', help='delete the GraphDB repositories that a stopped evaluation run left behind')
    args = ap.parse_args(argv)
    try:
        if args.verb == 'worlds':
            faults = make_worlds(_list(args.worlds), check_only=args.check)
            for fault in faults:
                log('FAULT: ' + fault)
            return 1 if faults else 0
        if args.verb == 'report':
            return report(args.folder, args.top)
        if args.verb == 'clean':
            gone = stores.GraphDB.sweep()
            log('deleted %d repositories%s' % (len(gone), ': ' + ', '.join(gone) if gone else ''))
            return 0
        specs = _list(args.stores)
        for spec in specs:
            stores.spec_of(spec)
        if args.verb == 'check':
            return check(specs, args.world)
        return run(specs, _list(args.worlds), args.repeat, args.limit, args.out, args.verbose)
    except stores.StoreError as exc:
        log('refused: %s' % exc)
        return 2


if __name__ == '__main__':
    sys.exit(main())
