#!/usr/bin/env python3
"""
eval_audit.py -- Quant2, the audit evaluation: the full audit under its
two versions, with the times per box and for the whole play.

    python tools/eval_audit.py run                       measure, and write a result folder
    python tools/eval_audit.py run --worlds n1 --repeat 1   a brief trial
    python tools/eval_audit.py run --out <folder>        go on in a result folder: the cells that it lacks
    python tools/eval_audit.py pause [<folder>]          end the play under way after its action, with a checkpoint
    python tools/eval_audit.py report <folder>           print the tables of a result folder
    python tools/eval_audit.py selftest                  test the pause and the resume over n1

`docs/EVALS.md` holds the design. The two versions of the
audit process are the two engines of the runner (`tools/ac/rules.py`):

| Version | What runs |
| --- | --- |
| `sparql` | The boxes, the arrows and the 18 rules of the audit as SPARQL |
| `swrl` | The boxes and the arrows as SPARQL, and the 18 rules as SWRL rules in the reasoners of the runner, with its guards: the inferred layer, the guarded rules and the pointer to the current report |

After every box, all 18 rules run under both versions: in rounds under
`sparql`, each rule once per round, and in the passes of the reasoners
under `swrl` (`tools/ac/rules.py`, `apply`). A play of this tool is
measured: the store compares the graph once per round of the rules, and not
after each rule or after a write of a box (`Run.counts` is false). So a
cell holds the executions and the time of each rule, and the rounds with
what they changed as a whole (`rounds`). It does not hold what each rule
derived or what each write of a box added.

The dataset is the worlds of `tools/eval_databases.py` (`worlds`, seed 1).
The database is the one that
`hub.json` names (`process.database`).

A cell is one play of one world under one version. The tool starts an
audit run of the runner in a temporary folder, loads the domain facts of
the world and plays the cycle to its end, without snapshots, as the
pre-check of the databases does. The clock of the actions is fixed, so two
plays of one world write the same times.

What a cell records:

* The time of each action as a whole, of its queries and of its rules, as
  the runner logs them, with the number of triples of the audit run's graph
  after the action (`timings/<cell>.json`). `boxes.csv` sums them per box.
* Under `swrl`: the passes of each reasoner and of its guarded rules, the
  warm-up of each session, the triples that the guard kept out, what the
  rebuilds of the inferred layer changed, and the share of the asserted
  triples that the reasoners got (`read %`).
* What told the runner what a write of a box states (`stated`): its
  executions and its time. The store of `hub.json` reads what a write
  states before the write, under `swrl` only. A store with the option
  `stage` (tools/ac/stores.py) puts the triples of the INSERT template of a
  write into a staging graph, and moves them into the graph of the audit
  run. Then both versions run each write so, and `stated` counts the moves.
* The graph at the end, compared with the first play of the world under
  the first version of `--versions`. The process makes some names from
  random numbers, so a UUID in a term counts as the word UUID. A graph
  that differs is written to `graphs/`, with the reference's.

The first play of a world under the first version also leaves its graph at
the end with its names, in `ends/`. Quant1 and Quant3 take the AC of a
world from there (`end_of`), so no other tool plays a world again.

A play that does not end is a result too: its cell has the status and the
error. A version that did not finish a world is skipped for the larger
worlds that follow. A reasoner pass has the timeout of
`tools/ac/rules.py` (`TIMEOUT`), and each Java reasoner has its heap limit
(`HEAP`).

A result folder, `evaluation/audit/<UTC time>-run/`, holds:

    environment.json   the machine, the versions of the software, the options of the first call, and in `calls`
                       each call with its worlds, versions, limit and checkpoint minutes
    worlds.json        the manifest rows of the worlds that the evaluation run used
    cells.jsonl        one record per cell, written when the cell ends
    boxes.csv          per cell and box: the actions, and the times of the action, its queries and its rules
    timings/           per cell, the times of every action and the size of the graph after it
    graphs/            only when a graph differs from the reference
    ends/              per world, the graph at the end of its first play under the first version, with its names

    partial/           per cell whose play did not end, its last checkpoint. Git ignores it

`report` reads these files and starts nothing. `--out` with a folder that
holds cells adds the cells that the folder lacks, so an evaluation run can
go on after a break.

A play can stop and go on later (`Keeper`). Between two actions, every 30
minutes of the play (`--checkpoint`), it writes a checkpoint: the files of
the audit run and the state of the play. `pause` writes the file STOP into
the result folder. Then the play writes a checkpoint after its action under
way, and `run` ends with the exit code 75 (`PAUSED`). A break with Ctrl+C
also ends the Java reasoners, so the play then loses what it did after its
last checkpoint. `run --out <folder>` goes on from the checkpoint of a cell.
Each start after a checkpoint is a new segment of the play. It opens new
sessions of the reasoners, each with its warm-up, and its first actions run
with a cold start of the engines. The record of the cell holds the segments,
the checkpoints and their time. The time of a checkpoint is in no action,
and not in `play_s` or in the limit of a cell. The checkpoint goes away when
the cell has its record.

Before an evaluation run: close other heavy programs, and do not edit the
code under tools/ while the evaluation run goes. No GraphDB is needed.
"""

from __future__ import annotations

import argparse
import csv
import datetime
import glob
import gzip
import json
import os
import shutil
import statistics
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (ROOT, HERE):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import eval_databases as D  # noqa: E402
from ac import loader, play, rules, runner, stores, timing  # noqa: E402
from app import hublib  # noqa: E402
from reasoners import records  # noqa: E402

#: Where the result folders are. Git tracks them.
RESULTS = os.path.join(ROOT, 'evaluation', 'audit')
#: The versions of the audit process: the engines of the runner. The first
#: is the reference of the graphs.
VERSIONS = ('sparql', 'swrl')
#: The worlds of an evaluation run when none is named, from small to large.
#: The world `worst` plays in an evaluation run of its own, with one play
#: of each version.
RUN_WORLDS = ('n1', 'n5', 'n10', 'n20')
#: The plays of each cell when none is named.
REPEAT = 3
#: Minutes for one cell.
LIMIT = 180
CELLS = 'cells.jsonl'
#: The folder of the graphs at the end of a play, in a result folder, and
#: the line between the graph of the audit run and its domain.
ENDS = 'ends'
DOMAIN_MARK = '# the domain'
BOX_FIELDS = ('world', 'version', 'repeat', 'box', 'actions', 'action_ms', 'action_ms_median', 'action_ms_max',
              'queries_ms', 'rules_ms', 'triples_median', 'triples_max')
#: Minutes of a play between two checkpoints (`Keeper`).
CHECKPOINT = 30
#: In a result folder: the folder of the checkpoints, one folder per cell,
#: and the file that asks the play under way to pause.
PARTIAL = 'partial'
STOP = 'STOP'
#: The state of the play in a checkpoint, beside the files of the audit run.
CHECKPOINT_FILE = 'checkpoint.json'
#: What a cell knows before its play, and a checkpoint keeps.
BEFORE = ('counts', 'store', 'triples_start', 'entries', 'load_s', 'triples_loaded')
#: The exit code of `run` after a pause. tools/eval_all.py has the same number.
PAUSED = 75


def log(text):
    print(text, flush=True)


def database():
    """The store of the evaluations: the one that hub.json names."""
    with open(os.path.join(ROOT, 'hub.json'), encoding='utf-8') as fh:
        return json.load(fh)['process']['database']


def write_end(folder, world, case, facts):
    """Write the graph at the end of a play of a world, with its names: the
    lines of the graph of the audit run, then those of its domain."""
    os.makedirs(os.path.join(folder, ENDS), exist_ok=True)
    text = '\n'.join(case + [DOMAIN_MARK] + facts) + '\n'
    with open(os.path.join(folder, ENDS, world + '.nt.gz'), 'wb') as fh:
        with gzip.GzipFile(filename='', mode='wb', fileobj=fh, mtime=0) as packed:
            packed.write(text.encode('utf-8'))


def _same_world(folder, world):
    """Whether a result folder played the world as it is on the disk now:
    the sum of its files in the manifest of the folder and in the manifest
    of the worlds."""
    try:
        with open(os.path.join(folder, 'worlds.json'), encoding='utf-8') as fh:
            played = {w['id']: w.get('sha256') for w in json.load(fh)['worlds']}
        now = {w['id']: w.get('sha256') for w in D.manifest()['worlds']}
    except (OSError, ValueError, KeyError):
        return False
    return played.get(world) is not None and played.get(world) == now.get(world)


def end_of(world, version=None):
    """The graph at the end of the play of a world, from the newest result
    folder that holds it: (the name of the folder, the triples of the graph
    of the audit run, the triples of its domain, the record of the play).
    None when no folder holds it. A folder that played another state of the
    world than the one on the disk does not count."""
    import rdflib
    version = version or VERSIONS[0]
    for folder in sorted(glob.glob(os.path.join(RESULTS, '*-run')), reverse=True):
        path = os.path.join(folder, ENDS, world + '.nt.gz')
        record = next((c for c in _cells(folder) if c['world'] == world and c['version'] == version
                       and c.get('repeat') == 1 and c['status'] == 'ok'), None)
        if record is None or not os.path.isfile(path) or not _same_world(folder, world):
            continue
        with gzip.open(path, 'rt', encoding='utf-8') as fh:
            case, _mark, facts = fh.read().partition(DOMAIN_MARK + '\n')
        parts = []
        for text in (case, facts):
            graph = rdflib.Graph()
            graph.parse(data=text, format='nt')
            parts.append(set(graph))
        return os.path.basename(folder), parts[0], parts[1], record
    return None


def worlds_of(names):
    """The manifest rows of some worlds, each with its root, or None when a
    world is not there."""
    if names and D.make_worlds(names, check_only=True):
        log('a world is missing or differs. Make the worlds with: python tools/eval_databases.py worlds')
        return None
    known = {w['id']: w for w in D.manifest()['worlds']} if names else {}
    return [dict(known[name], root=D.world_folder(name)) for name in names]


def _sum(entries, pick):
    return round(sum(pick(e) for e in entries), 1)


def utc():
    return time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())


class Paused(Exception):
    """A play that ended on request, after a checkpoint."""


def _write_run(run, folder):
    """Write the files of an audit run into a new folder as they stand, in
    the form in which `runner.Run` writes them and `Run.load` reads them:
    the graph, the domain, the inferred layer and the state. No log entry
    notes the time of this write. The write of the state that the runner
    notes at its next write (`_wrote`) is in the state already. The
    function reads the two private fields `_layer` and `_wrote` of the run,
    so that a checkpoint needs no change of the runner."""
    os.makedirs(folder)
    hublib.write_atomic(os.path.join(folder, 'run.ttl'), run.case.turtle())
    hublib.write_atomic(os.path.join(folder, 'domain.ttl'), run.facts.turtle())
    if run._layer is not None:
        import rdflib
        layer = rdflib.Graph()
        for triple in run._layer.triples:
            layer.add(triple)
        lines = sorted(line for line in layer.serialize(format='nt').splitlines() if line.strip())
        hublib.write_atomic(os.path.join(folder, runner.INFERRED), ''.join(line + '\n' for line in lines))
    entry, before = None, None
    if run._wrote is not None:
        entry, ms = run._wrote
        before = entry.get('write_ms')
        entry['write_ms'] = round((before or 0.0) + ms, 1)
    try:
        text = json.dumps(run.state, indent=1, ensure_ascii=False) + '\n'
    finally:
        if entry is not None:
            if before is None:
                entry.pop('write_ms', None)
            else:
                entry['write_ms'] = before
    hublib.write_atomic(os.path.join(folder, 'steps.json'), text)


class Keeper:
    """The checkpoints of the play of one cell, in `<result folder>/partial/<cell>/`.

    A checkpoint holds the files of the audit run (`_write_run`) and
    `checkpoint.json`: what the cell knew before the play, the clock, the
    size of the graph after each action, and the time so far. A checkpoint
    is written into a folder of its own (`.new`), with `checkpoint.json` as
    its last file, and that folder then takes the place of the last
    checkpoint. So a break during a write leaves a checkpoint that can be
    read. `asked` says whether a pause is asked: the file STOP of the result
    folder is there."""

    def __init__(self, folder, cell, every=CHECKPOINT * 60):
        self.path = os.path.join(folder, PARTIAL, cell)
        self.stop = os.path.join(folder, STOP)
        self.every = every

    def asked(self, tasks):
        return os.path.isfile(self.stop)

    def heard(self):
        """The pause takes effect: the request goes away."""
        try:
            os.remove(self.stop)
        except OSError:
            pass

    def read(self):
        """The newest checkpoint that can be read: (its folder, its data),
        or (None, None)."""
        found = []
        for path in (self.path, self.path + '.new', self.path + '.old'):
            try:
                with open(os.path.join(path, CHECKPOINT_FILE), encoding='utf-8') as fh:
                    found.append((path, json.load(fh)))
            except (OSError, ValueError):
                continue
        return max(found, key=lambda pair: pair[1].get('tasks', 0)) if found else (None, None)

    def write(self, run, data_of):
        """Write a checkpoint. `data_of(seconds)` gives the data of
        `checkpoint.json`, with the seconds that the files took."""
        new, old = self.path + '.new', self.path + '.old'
        t0 = time.perf_counter()
        shutil.rmtree(new, ignore_errors=True)
        _write_run(run, new)
        hublib.write_atomic(os.path.join(new, CHECKPOINT_FILE),
                            json.dumps(data_of(time.perf_counter() - t0), ensure_ascii=False) + '\n')
        shutil.rmtree(old, ignore_errors=True)
        if os.path.isdir(self.path):
            self._move(self.path, old)
        self._move(new, self.path)
        shutil.rmtree(old, ignore_errors=True)

    @staticmethod
    def _move(source, target):
        # On Windows a scanner that reads a new file holds the folder for a moment.
        for attempt in range(20):
            try:
                os.replace(source, target)
                return
            except PermissionError:
                if attempt == 19:
                    raise
                time.sleep(0.5)

    def drop(self):
        """Remove the checkpoints of the cell."""
        for path in (self.path, self.path + '.new', self.path + '.old'):
            shutil.rmtree(path, ignore_errors=True)
        try:
            os.rmdir(os.path.dirname(self.path))
        except OSError:
            pass


def _fits(data, world, version, counts):
    """Whether a checkpoint is one of this cell, over the world on the disk now."""
    return (data.get('world'), data.get('version'), data.get('sha256'), data.get('database'), data.get('counts')) \
        == (world['id'], version, world.get('sha256'), database(), counts)


def play_cell(world, version, limit=LIMIT, verbose=False, counts=False, keeper=None):
    """One play of a world under a version. Returns (the record of the cell,
    the log of the audit run with the size of the graph after each action,
    the lines of the audit run's graph, the lines of its domain, and both
    again with their names). With `counts`, the
    store compares the graph after each write of a box and after each rule,
    and the record says what each rule added and removed: a diagnosis, and
    no measurement.

    With a `keeper`, the play goes on from the checkpoint of the cell, if
    there is one, and writes a checkpoint every `keeper.every` seconds of
    the play and when a pause is asked. After a pause the record has the
    status `paused`, and the other parts are empty."""
    folder = tempfile.mkdtemp(prefix='auditeval-')
    record = {'world': world['id'], 'version': version, 'status': 'failed', 'error': ''}
    run, lines, facts, sizes, named = None, [], [], [], ([], [])
    t0 = time.perf_counter()
    # What the segments before this one took, from the checkpoint.
    kept = {'segments': 0, 'checkpoints': 0, 'checkpoint_s': 0.0, 'cell_s': 0.0, 'play_s': 0.0, 'wall_s': 0.0,
            'tasks': 0}
    # This segment: the start of its play, its last checkpoint, and the seconds of its checkpoints.
    now = {'play': None, 'last': None, 'written': 0.0, 'checkpoints': 0}
    path, data = keeper.read() if keeper else (None, None)
    if data and not _fits(data, world, version, counts):
        log('    the checkpoint in %s is not one of this cell, or the world changed: the play starts again'
            % D.relative(path))
        keeper.drop()
        data = None

    def data_of(tasks, at):
        def make(seconds):
            return dict(
                world=world['id'], version=version, sha256=world.get('sha256'), database=database(), counts=counts,
                utc=utc(), record={k: record[k] for k in BEFORE if k in record}, clock=run.now.at.isoformat(),
                tasks=tasks, actions=len(run.state['log']), segments=kept['segments'] + 1,
                checkpoints=kept['checkpoints'] + now['checkpoints'] + 1,
                checkpoint_s=round(kept['checkpoint_s'] + now['written'] + seconds, 3),
                play_s=round(kept['play_s'] + at - now['play'] - now['written'], 3),
                cell_s=round(kept['cell_s'] + at - t0 - now['written'], 3),
                wall_s=round(kept['wall_s'] + time.perf_counter() - t0, 3),
                sizes=sizes)
        return make

    def step(n, _task):
        sizes.append((len(run.state['log']), len(run.case)))
        at = time.perf_counter()
        tasks = kept['tasks'] + n
        if kept['cell_s'] + at - t0 - now['written'] > limit * 60:
            raise D.Late('no end after %d minutes and %d actions' % (limit, tasks))
        if verbose and tasks % 50 == 0:
            log('    %d actions, %d triples, %.0f s' % (tasks, len(run.case),
                                                       kept['play_s'] + at - now['play'] - now['written']))
        if keeper is None:
            return
        pause = keeper.asked(tasks)
        if not pause and at - now['last'] < keeper.every:
            return
        try:
            keeper.write(run, data_of(tasks, at))
        except OSError as exc:
            # A checkpoint that fails does not end the play.
            log('    %s  no checkpoint after %d actions: %s' % (time.strftime('%H:%M:%S'), tasks, exc))
            return
        finally:
            now['written'] += time.perf_counter() - at
            now['last'] = time.perf_counter()
        now['checkpoints'] += 1
        if pause:
            keeper.heard()
            raise Paused('a pause after %d actions' % tasks)
        if verbose:
            log('    %s  a checkpoint after %d actions' % (time.strftime('%H:%M:%S'), tasks))

    try:
        if data:
            there = os.path.join(folder, world['run'])
            shutil.copytree(path, there)
            run = runner.Run.load(world['root'], world['run'], folder=there)
            run.now = D.Clock()
            run.now.at = datetime.datetime.fromisoformat(data['clock'])
            run.counts = counts
            run.memory = rules.HEAP
            record.update(data['record'])
            sizes = [tuple(pair) for pair in data['sizes']]
            kept = {key: data[key] for key in kept}
            log('    goes on from the checkpoint of %s: %d actions, %.0f s of play'
                % (data['utc'], data['actions'], data['play_s']))
        else:
            run = runner.Run.create(world['root'], world['run'], namespace=world['namespace'], rules=version,
                                    folder=os.path.join(folder, world['run']), store=database())
            run.now = D.Clock()
            run.counts = counts
            run.memory = rules.HEAP
            record['counts'] = counts
            record['store'] = run.store.describe()
            record['triples_start'] = len(run.case)
            t1 = time.perf_counter()
            record['entries'] = len(loader.load(run))
            record['load_s'] = round(time.perf_counter() - t1, 1)
            record['triples_loaded'] = len(run.case) + len(run.facts)
        now['play'] = now['last'] = time.perf_counter()
        try:
            play.Play(run).play(limit=play.LIMIT - kept['tasks'], snapshots=False, progress=step)
            record['status'] = 'ok'
        finally:
            record['play_s'] = round(kept['play_s'] + time.perf_counter() - now['play'] - now['written'], 1)
    except Paused as exc:
        record.update(status='paused', error=str(exc))
    except D.Late as exc:
        record.update(status='timeout', error=str(exc))
    except (runner.RunError, stores.StoreError, OSError) as exc:
        record['error'] = '%s: %s' % (type(exc).__name__, str(exc)[:600])
    record.update(segments=kept['segments'] + 1, checkpoints=kept['checkpoints'] + now['checkpoints'],
                  checkpoint_s=round(kept['checkpoint_s'] + now['written'], 1))
    entries = []
    try:
        if record['status'] == 'paused':
            pass
        elif run is not None:
            entries = [dict(e) for e in run.state['log']]
            # The size of the graph after an action: that of the play step that logged it.
            at = 0
            for count, size in sizes:
                for e in entries[at:count]:
                    e['triples'] = size
                at = count
            if record['status'] == 'ok':
                lines, facts = D.canonical(run.case.triples()), D.canonical(run.facts.triples())
                named = (D.plain(run.case.triples()), D.plain(run.facts.triples()))
                record.update(triples=len(lines), domain_triples=len(facts))
            totals = timing.report(entries, run.flow, run.engine)['totals']
            record.update(actions=totals['actions'], queries_ms=totals['queries'], rules_ms=totals['rules'],
                          actions_ms=totals['action'], runner_ms=totals['overhead'], writes_ms=totals['writes'])
            record.update(_details(entries, run))
    finally:
        if run is not None:
            run.release()
        shutil.rmtree(folder, ignore_errors=True)
    record['wall_s'] = round(kept['wall_s'] + time.perf_counter() - t0, 1)
    return record, entries, lines, facts, named


def _details(entries, run):
    """What the log says about the rules of a play: per rule or reasoner
    its executions and its time, what told the runner what a write states,
    and under `swrl` the guard and the layer."""
    by = {}
    for e in entries:
        for name, s in (e.get('rules') or {}).items():
            a = by.setdefault(name, {'runs': 0, 'ms': 0.0})
            a['runs'] += s.get('runs') or 0
            a['ms'] += s.get('ms') or 0.0
            # A play that is measured has no count per rule (`counts`).
            for key in ('added', 'removed', 'engine_ms', 'warmup_ms', 'kept_out', 'overtaken'):
                if key in s:
                    a[key] = a.get(key, 0) + s[key]
            if s.get('status'):
                a['status'] = s['status']
    for a in by.values():
        for key in ('ms', 'engine_ms', 'warmup_ms'):
            if key in a:
                a[key] = round(a[key], 1)
    out = {'rules': by, 'rule_runs': sum(a['runs'] for a in by.values()),
           'boxes_with_rules': sum(1 for e in entries if e.get('rules')),
           'failed_entries': sum(1 for e in entries if e.get('do') == 'failed')}
    rounds = [e['derived'] for e in entries if e.get('derived')]
    if rounds:
        # The rounds of the SPARQL twins: each runs every rule once.
        out['rounds'] = {'total': sum(x['rounds'] for x in rounds), 'max': max(x['rounds'] for x in rounds),
                         'added': sum(x['added'] for x in rounds), 'removed': sum(x['removed'] for x in rounds)}
    # The moves of the staged writes, or the reads before the writes.
    stated = [s for e in entries for s in (e.get('queries') or {}).values() if s.get('kind') == 'stated']
    out['stated'] = {'runs': sum(s['runs'] for s in stated), 'ms': _sum(stated, lambda s: s['ms'])}
    if run.engine == 'swrl':
        layers = [e['inferred'] for e in entries if e.get('inferred')]
        out['layer'] = {'rebuilds': len(layers), 'added': sum(x['added'] for x in layers),
                        'removed': sum(x['removed'] for x in layers), 'ms': _sum(layers, lambda x: x['ms']),
                        'triples_end': layers[-1]['triples'] if layers else 0,
                        # The asserted triples at the rebuilds, and those that the reasoners got.
                        'asserted': sum(x.get('asserted', 0) for x in layers),
                        'read': sum(x.get('read', 0) for x in layers)}
        out['guarded'] = run.flow.guarded()
        out['warmup_ms'] = round(sum(a.get('warmup_ms', 0) for a in by.values()), 1)
    return out


def _boxes(world, version, k, entries):
    """The rows of boxes.csv for one cell."""
    by = {}
    for e in entries:
        if e.get('do') == 'run' and 'ms' in e:
            by.setdefault(e.get('step'), []).append(e)
    rows = []
    for box, found in by.items():
        times = [e['ms'] for e in found]
        sizes = [e['triples'] for e in found if 'triples' in e]
        rows.append(dict(
            world=world, version=version, repeat=k, box=box, actions=len(found),
            action_ms=round(sum(times), 1), action_ms_median=round(statistics.median(times), 1),
            action_ms_max=round(max(times), 1),
            queries_ms=_sum(found, lambda e: sum(s['ms'] for s in (e.get('queries') or {}).values())),
            rules_ms=_sum(found, lambda e: sum(s['ms'] for s in (e.get('rules') or {}).values())),
            triples_median=round(statistics.median(sizes)) if sizes else '',
            triples_max=max(sizes) if sizes else ''))
    return rows


def _compare(record, lines, facts, reference):
    """Set `same_graph` on a record: None for the reference itself."""
    if record['status'] != 'ok':
        return
    if reference is None or reference['record'] is record:
        record['same_graph'] = None
        return
    ours, theirs = lines + facts, reference['lines'] + reference['facts']
    record['same_graph'] = ours == theirs
    if not record['same_graph']:
        here, there = set(ours) - set(theirs), set(theirs) - set(ours)
        record['differs'] = {'only_here': len(here), 'only_reference': len(there),
                             'such_as': sorted(here)[:8] + sorted(there)[:8]}


def _show(record):
    if record['status'] != 'ok':
        return '%-7s %-8s %s' % (record['version'], record['status'], record['error'][:300])
    same = {True: 'the same graph', False: 'ANOTHER GRAPH', None: 'the reference'}[record.get('same_graph')]
    if record.get('same_graph') is False:
        same = 'the graph differs in %d and %d lines' % (record['differs']['only_here'],
                                                        record['differs']['only_reference'])
    return ('%-7s ok  %4d actions, %6d triples, queries %9.1f ms, rules %9.1f ms, runner %9.1f ms, play %7.1f s  %s'
            % (record['version'], record['actions'], record['triples'], record['queries_ms'], record['rules_ms'],
               record['runner_ms'], record['play_s'], same))


def _cells(folder):
    path = os.path.join(folder, CELLS)
    if not os.path.isfile(path):
        return []
    with open(path, encoding='utf-8') as fh:
        return [json.loads(line) for line in fh if line.strip()]


def run(names, versions, repeat=REPEAT, limit=LIMIT, out=None, verbose=False, checkpoint=CHECKPOINT):
    """Play the cells that the folder lacks. Returns 0, 1 when a cell did
    not end, or PAUSED after a pause. `checkpoint` is the minutes of a play
    between two checkpoints, and 0 writes a checkpoint only for a pause."""
    worlds = worlds_of(names)
    if worlds is None:
        return 2
    if 'swrl' in versions:
        try:
            flow = runner.default_flow()
            rules.Reasoners(rules.select(flow.selection(), 'swrl'), guarded=flow.guarded()).check()
        except (rules.RuleError, runner.RunError) as exc:
            log('the version swrl cannot run: %s' % exc)
            return 2
    folder = out or os.path.join(RESULTS, time.strftime('%Y%m%dT%H%M%SZ', time.gmtime()) + '-run')
    os.makedirs(os.path.join(folder, 'timings'), exist_ok=True)
    done = {(c['world'], c['version'], c['repeat']): c for c in _cells(folder)}
    env_path = os.path.join(folder, records.ENVIRONMENT)
    before = records.read_environment(folder) if os.path.isfile(env_path) else None
    flow = runner.default_flow()
    env = records.describe(verb='run', worlds=list(names), versions=list(versions), repeat=repeat,
                           limit_minutes=limit, database=database(),
                           clock={'start': D.CLOCK_START, 'step_seconds': D.CLOCK_STEP},
                           rules=flow.selection(), guarded=flow.guarded(), reasoners=list(rules.REASONERS),
                           profile=rules.PROFILE, pass_timeout_s=rules.TIMEOUT, heap=rules.HEAP,
                           passes_limit=rules.PASSES,
                           counts=False, checkpoint_minutes=checkpoint)
    call = {'utc': env['utc'], 'worlds': list(names), 'versions': list(versions), 'repeat': repeat,
            'limit_minutes': limit, 'checkpoint_minutes': checkpoint, 'git': env['git']}
    if before:
        env = before
    env['calls'] = (before or {}).get('calls', []) + [call]
    records.write_environment(folder, env)
    D._dump(os.path.join(folder, D.MANIFEST), {'worlds': [{k: v for k, v in w.items() if k != 'root'}
                                                          for w in worlds]})
    log('the result folder: %s' % D.relative(folder))
    if os.path.isfile(os.path.join(folder, STOP)):
        # A request from before this start, which no play heard.
        os.remove(os.path.join(folder, STOP))
        log('an old request to pause is removed')
    log('to pause: python tools/eval_audit.py pause %s' % D.relative(folder))
    every = checkpoint * 60 if checkpoint > 0 else float('inf')
    stopped, bad = set(), 0
    for world in worlds:
        reference = None
        for k in range(1, repeat + 1):
            # The reference version plays first, once. After that the versions take turns at the start.
            order = list(versions) if k == 1 else list(versions[(k - 1) % len(versions):]) + list(
                versions[:(k - 1) % len(versions)])
            for version in order:
                key = (world['id'], version, k)
                cell = '%s-%s-r%d' % key
                keeper = Keeper(folder, cell, every)
                if key in done and done[key]['status'] == 'ok':
                    keeper.drop()
                    log('%s  %s under %s, play %d of %d: in the folder already' % (
                        time.strftime('%H:%M:%S'), world['id'], version, k, repeat))
                    if reference is None and version == versions[0]:
                        reference = _reference(folder, cell, done[key])
                    continue
                if version in stopped:
                    record = {'world': world['id'], 'version': version, 'repeat': k, 'status': 'skipped',
                              'error': 'the version did not finish a smaller world'}
                else:
                    log('%s  %s under %s, play %d of %d' % (time.strftime('%H:%M:%S'), world['id'], version, k,
                                                             repeat))
                    record, entries, lines, facts, named = play_cell(world, version, limit, verbose, keeper=keeper)
                    if record['status'] == 'paused':
                        log('    %-7s paused: %s. The checkpoint is in %s. The same command goes on from it'
                            % (version, record['error'], D.relative(keeper.path)))
                        return PAUSED
                    # The cell ends here. Without its checkpoint, a break before its record plays it again.
                    keeper.drop()
                    record['repeat'] = k
                    if reference is None and record['status'] == 'ok' and version == versions[0]:
                        reference = {'record': record, 'lines': lines, 'facts': facts}
                        write_end(folder, world['id'], *named)
                    _compare(record, lines, facts, reference)
                    if entries:
                        D._append(os.path.join(folder, 'boxes.csv'), BOX_FIELDS,
                                  _boxes(world['id'], version, k, entries))
                        D._dump(os.path.join(folder, 'timings', cell + '.json'),
                                {'world': world['id'], 'version': version, 'repeat': k,
                                 'log': [{f: e[f] for f in runner.TIMED + ('triples', 'error') if f in e}
                                         for e in entries]})
                    if record['status'] == 'ok' and (record.get('same_graph') is False
                                                     or record.get('same_graph') is None):
                        # The reference of a world, and each graph that differs from it.
                        os.makedirs(os.path.join(folder, 'graphs'), exist_ok=True)
                        with open(os.path.join(folder, 'graphs', cell + '.nt'), 'w', encoding='utf-8',
                                  newline='\n') as fh:
                            fh.write('\n'.join(lines) + '\n# the domain\n' + '\n'.join(facts) + '\n')
                    if record['status'] != 'ok':
                        stopped.add(version)
                with open(os.path.join(folder, CELLS), 'a', encoding='utf-8', newline='\n') as fh:
                    fh.write(json.dumps(record, ensure_ascii=False) + '\n')
                log('    ' + (_show(record) if record['status'] != 'skipped' else '%-7s skipped: %s' % (
                    version, record['error'])))
                bad += record['status'] != 'ok'
    log('')
    report(folder)
    return 1 if bad else 0


def _reference(folder, cell, record):
    """The reference of a world from the files of the folder, for an
    evaluation run that goes on: the graph of its first play under the
    first version."""
    path = os.path.join(folder, 'graphs', cell + '.nt')
    if not os.path.isfile(path):
        return None
    with open(path, encoding='utf-8') as fh:
        lines, _mark, facts = fh.read().partition('\n# the domain\n')
    return {'record': record, 'lines': lines.split('\n'), 'facts': facts.rstrip('\n').split('\n')}


# ------------------------------------------------------------------ the report

def _table(rows):
    widths = [max(len(str(r[i])) for r in rows) for i in range(len(rows[0]))]
    for number, row in enumerate(rows):
        log('| ' + ' | '.join(str(c).ljust(w) for c, w in zip(row, widths)) + ' |')
        if number == 0:
            log('| ' + ' | '.join('-' * max(w, 3) for w in widths) + ' |')


def _mid(values, digits=1):
    values = [v for v in values if isinstance(v, (int, float))]
    if not values:
        return ''
    if len(values) == 1:
        return '%.*f' % (digits, values[0])
    return '%.*f (%.*f to %.*f)' % (digits, statistics.median(values), digits, min(values), digits, max(values))


def report(folder):
    """Print the tables of a result folder. It starts nothing."""
    cells = [c for c in _cells(folder)]
    if not cells:
        log('no cell in %s' % folder)
        return 1
    groups = {}
    for c in cells:
        groups.setdefault((c['world'], c['version']), []).append(c)
    log('The whole play. A time is the median of the plays that ended, with the shortest and the longest.')
    log('"runner" is the time of the actions that is neither a query nor a rule: the comparison of the graph,')
    log('once per round of the rules, the steps of the runner and the warm-up of the reasoners.')
    table = [['world', 'version', 'plays', 'not ended', 'actions', 'triples', 'play s', 'queries s', 'rules s',
              'runner s', 'graph against the reference']]
    for (world, version), found in groups.items():
        ok = [c for c in found if c['status'] == 'ok']
        same = [c.get('same_graph') for c in ok]
        graph = 'the reference' if None in same else 'the same' if same and all(same) else (
            'differs in %s lines' % _mid([c['differs']['only_here'] + c['differs']['only_reference']
                                          for c in ok if c.get('differs')], 0) if ok else '')
        table.append([world, version, len(ok), len(found) - len(ok), _mid([c['actions'] for c in ok], 0),
                      _mid([c['triples'] for c in ok], 0), _mid([c['play_s'] for c in ok]),
                      _mid([c['queries_ms'] / 1000 for c in ok]), _mid([c['rules_ms'] / 1000 for c in ok]),
                      _mid([c['runner_ms'] / 1000 for c in ok]), graph])
    _table(table)
    kept = [c for c in cells if c.get('checkpoints') or c.get('segments', 1) > 1]
    if kept:
        log('')
        log('The plays with checkpoints. A segment is the part of a play from one start to its pause or its end.')
        log('The time of the checkpoints is in no action, and not in the play time.')
        for c in kept:
            log('  %s under %s, play %s: %d segments, %d checkpoints, %.1f s of checkpoints'
                % (c['world'], c['version'], c.get('repeat'), c.get('segments', 1), c.get('checkpoints', 0),
                   c.get('checkpoint_s', 0.0)))
    swrl = {key: [c for c in found if c['status'] == 'ok'] for key, found in groups.items() if key[1] == 'swrl'}
    if any(swrl.values()):
        log('')
        log('The version swrl: the reasoners and the guards. Medians of the plays.')
        log('"outside the engine" is the part of the passes in which Python prepares the data and moves it.')
        log('"stated" counts what told the runner what a write states: the move of a staged write, or a read.')
        table = [['world', 'reasoner', 'passes', 'pass s', 'outside the engine s', 'warm-up s', 'kept out',
                  'overtaken', 'rebuilds',
                  'taken back', 'read %', 'stated', 'stated s']]
        for (world, _version), ok in swrl.items():
            names = sorted({name for c in ok for name in c['rules']})
            for i, name in enumerate(names):
                part = [c['rules'][name] for c in ok if name in c['rules']]
                table.append([world, name, _mid([p['runs'] for p in part], 0), _mid([p['ms'] / 1000 for p in part]),
                              _mid([(p['ms'] - p['engine_ms']) / 1000 for p in part if 'engine_ms' in p]),
                              _mid([p.get('warmup_ms', 0) / 1000 for p in part]),
                              _mid([p['kept_out'] for p in part if 'kept_out' in p], 0),
                              _mid([p.get('overtaken', 0) for p in part if 'kept_out' in p], 0)]
                             + ([_mid([c['layer']['rebuilds'] for c in ok], 0),
                                 _mid([c['layer']['removed'] for c in ok], 0),
                                 _mid([100.0 * c['layer'].get('read', 0) / c['layer']['asserted'] for c in ok
                                       if c['layer'].get('asserted')], 0),
                                 _mid([c['stated']['runs'] for c in ok], 0),
                                 _mid([c['stated']['ms'] / 1000 for c in ok])] if i == 0 else [''] * 5))
        _table(table)
    path = os.path.join(folder, 'boxes.csv')
    if os.path.isfile(path):
        with open(path, encoding='utf-8', newline='') as fh:
            rows = list(csv.DictReader(fh))
        worlds = list(dict.fromkeys(r['world'] for r in rows))
        versions = list(dict.fromkeys(r['version'] for r in rows))
        for world in worlds:
            by = {}
            for r in rows:
                if r['world'] == world:
                    by.setdefault(r['box'], {}).setdefault(r['version'], []).append(r)
            log('')
            log('Per box in the world %s: the median time of one action in ms, as the median of the plays.' % world)
            table = [['box', 'actions'] + ['%s ms' % v for v in versions] + ['triples']]
            order = sorted(by, key=lambda b: -max(statistics.median(float(r['action_ms']) for r in found)
                                                  for found in by[b].values()))
            for box in order:
                first = next(iter(by[box].values()))
                table.append([box, first[0]['actions']]
                             + [_mid([float(r['action_ms_median']) for r in by[box].get(v, [])]) for v in versions]
                             + [first[0]['triples_median']])
            _table(table)
    failed = [c for c in cells if c['status'] != 'ok']
    if failed:
        log('')
        log('The cells that did not end:')
        for c in failed:
            log('  %s under %s, play %s: %s. %s' % (c['world'], c['version'], c.get('repeat'), c['status'],
                                                    c.get('error', '')[:300]))
    return 0


def pause(folder=None):
    """Ask the play in a result folder to pause: the file STOP. The default
    is the newest result folder."""
    if folder is None:
        found = sorted(glob.glob(os.path.join(RESULTS, '*-run')))
        if not found:
            log('no result folder under %s' % D.relative(RESULTS))
            return 2
        folder = found[-1]
    if not os.path.isfile(os.path.join(folder, CELLS)) and not os.path.isfile(os.path.join(folder, D.MANIFEST)):
        log('no result folder of the audit evaluation: %s' % folder)
        return 2
    with open(os.path.join(folder, STOP), 'w', encoding='utf-8', newline='\n') as fh:
        fh.write('%s  a pause, asked by python tools/eval_audit.py pause\n' % utc())
    log('the play in %s writes a checkpoint after its action under way, and ends. The same command of run goes '
        'on from it. A play that does not run does not hear the request, and its next start removes it.'
        % D.relative(folder))
    return 0


def selftest():
    """Play n1 under each version: in one piece, and with a pause and a
    resume. Then test the order of the checkpoints. Returns the faults."""
    faults = []

    def expect(what, got, wanted):
        if got != wanted:
            faults.append('%s: %r, and not %r' % (what, got, wanted))

    worlds = worlds_of(['n1'])
    if worlds is None:
        return ['the world n1 is not there']
    world = worlds[0]

    class At(Keeper):
        """A pause after a given number of tasks, and no pause after that."""
        def __init__(self, folder, cell, at):
            super().__init__(folder, cell, every=float('inf'))
            self.at = at

        def asked(self, tasks):
            return tasks == self.at

    def form(entries):
        return [(e.get('do'), e.get('step'), e.get('task'), e.get('triples')) for e in entries]

    with tempfile.TemporaryDirectory() as temp:
        for version in VERSIONS:
            log('%s  n1 under %s, in one piece' % (time.strftime('%H:%M:%S'), version))
            whole, entries, lines, facts, _named = play_cell(world, version)
            expect('the play in one piece under %s' % version, whole['status'], 'ok')
            cell = 'n1-%s-r1' % version
            log('%s  n1 under %s, with a pause after 60 actions' % (time.strftime('%H:%M:%S'), version))
            first = play_cell(world, version, keeper=At(temp, cell, 60))[0]
            expect('the first segment under %s' % version, (first['status'], first['checkpoints']), ('paused', 1))
            path, data = Keeper(temp, cell).read()
            expect('the checkpoint under %s' % version, (path and os.path.basename(path), data and data['tasks']),
                   (cell, 60))
            log('%s  n1 under %s, from the checkpoint' % (time.strftime('%H:%M:%S'), version))
            second, entries2, lines2, facts2, _named2 = play_cell(world, version, keeper=At(temp, cell, -1))
            expect('the second segment under %s' % version, (second['status'], second['segments']), ('ok', 2))
            expect('the graph after a resume under %s' % version, lines2 + facts2 == lines + facts, True)
            expect('the log after a resume under %s' % version, form(entries2) == form(entries), True)
            expect('the actions after a resume under %s' % version, second['actions'], whole['actions'])
            expect('the domain entries after a resume under %s' % version, second['entries'], whole['entries'])
            Keeper(temp, cell).drop()
            expect('no checkpoint after the drop', os.path.isdir(os.path.join(temp, PARTIAL)), False)

        log('%s  n1 under sparql, with a checkpoint after each action' % time.strftime('%H:%M:%S'))
        keeper = Keeper(temp, 'n1-sparql-r1', every=0)
        often = play_cell(world, 'sparql', keeper=keeper)[0]
        expect('a checkpoint after each action', (often['status'], often['checkpoints'] > 50, often['segments']),
               ('ok', True, 1))
        expect('the checkpoints are not in the play time', often['play_s'] + often['checkpoint_s'] <= often['wall_s'],
               True)
        keeper.drop()

        # What run does with a pause and with an end, with a play that is not played.
        results = os.path.join(temp, 'results')
        os.makedirs(results)
        with open(os.path.join(results, STOP), 'w', encoding='utf-8') as fh:
            fh.write('old\n')
        ends = []

        def stand_in(world, version, limit, verbose, keeper=None):
            os.makedirs(keeper.path, exist_ok=True)
            status = ends.pop(0)
            return ({'world': world['id'], 'version': version, 'status': status, 'error': 'a stand-in'},
                    [], [], [], ([], []))
        real = globals()['play_cell']
        globals()['play_cell'] = stand_in
        try:
            ends[:] = ['paused']
            expect('run after a pause', run(['n1'], ['sparql'], repeat=1, out=results), PAUSED)
            expect('an old request to pause goes away', os.path.isfile(os.path.join(results, STOP)), False)
            expect('a pause keeps the checkpoint and writes no record',
                   (os.path.isdir(Keeper(results, 'n1-sparql-r1').path), _cells(results)), (True, []))
            ends[:] = ['failed']
            expect('run after a play that did not end', run(['n1'], ['sparql'], repeat=1, out=results), 1)
            expect('an end drops the checkpoint and writes the record',
                   (os.path.isdir(os.path.join(results, PARTIAL)), [c['status'] for c in _cells(results)]),
                   (False, ['failed']))
        finally:
            globals()['play_cell'] = real

        # A break during a write: the newest checkpoint that can be read wins.
        keeper = Keeper(temp, 'order')
        for suffix, tasks in (('', 10), ('.new', 20), ('.old', 5)):
            os.makedirs(keeper.path + suffix)
            with open(os.path.join(keeper.path + suffix, CHECKPOINT_FILE), 'w', encoding='utf-8') as fh:
                json.dump({'tasks': tasks}, fh)
        expect('the newest checkpoint', os.path.basename(keeper.read()[0]), 'order.new')
        with open(os.path.join(keeper.path + '.new', CHECKPOINT_FILE), 'w', encoding='utf-8') as fh:
            fh.write('{"tasks": 2')
        expect('a checkpoint that a break cut', os.path.basename(keeper.read()[0]), 'order')
        keeper.drop()
        expect('no checkpoint after the drop', keeper.read(), (None, None))
        expect('a pause is asked by the file STOP', (keeper.asked(1), pause(temp) == 2), (False, True))
    return faults


def _list(text):
    return [part.strip() for part in text.split(',') if part.strip()]


def main(argv=None):
    ap = argparse.ArgumentParser(description='Quant2: the full audit under its two versions.')
    verbs = ap.add_subparsers(dest='verb', required=True)
    p = verbs.add_parser('run', help='measure, and write a result folder')
    p.add_argument('--worlds', default=','.join(RUN_WORLDS),
                   help='the ids of the worlds of tools/eval_databases.py, from small to large '
                        '(default: %(default)s)')
    p.add_argument('--versions', default=','.join(VERSIONS),
                   help='the versions, the reference first (default: %(default)s)')
    p.add_argument('--repeat', type=int, default=REPEAT, help='the plays of each cell (default: %(default)s)')
    p.add_argument('--limit', type=float, default=LIMIT, help='minutes for one play (default: %(default)s)')
    p.add_argument('--out', help='the result folder. An existing folder gets the cells that it lacks')
    p.add_argument('--verbose', action='store_true', help='print a line every 50 actions, and each checkpoint')
    p.add_argument('--checkpoint', type=float, default=CHECKPOINT,
                   help='minutes of a play between two checkpoints. 0: a checkpoint only for a pause '
                        '(default: %(default)s)')
    p = verbs.add_parser('pause', help='end the play under way after its action, with a checkpoint')
    p.add_argument('folder', nargs='?', help='the result folder (default: the newest)')
    p = verbs.add_parser('report', help='print the tables of a result folder, from its files alone')
    p.add_argument('folder')
    verbs.add_parser('selftest', help='test the pause and the resume over n1, under each version')
    args = ap.parse_args(argv)
    if args.verb == 'report':
        return report(args.folder)
    if args.verb == 'pause':
        return pause(args.folder)
    if args.verb == 'selftest':
        faults = selftest()
        for fault in faults:
            log('FAULT: ' + fault)
        log('the self-test of eval_audit.py: %s' % ('%d faults' % len(faults) if faults else 'passed'))
        return 1 if faults else 0
    versions = _list(args.versions)
    unknown = [v for v in versions if v not in VERSIONS]
    if unknown:
        log('not a version: %s' % ', '.join(unknown))
        return 2
    try:
        return run(_list(args.worlds), versions, args.repeat, args.limit, args.out, args.verbose, args.checkpoint)
    except stores.StoreError as exc:
        log('refused: %s' % exc)
        return 2


if __name__ == '__main__':
    sys.exit(main())
