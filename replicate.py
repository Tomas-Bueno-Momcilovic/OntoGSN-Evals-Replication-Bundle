#!/usr/bin/env python3
"""
replicate.py -- check the bundle, run a reduced evaluation, and compare it with the shipped results.

    python replicate.py unpack              unpack the three archives of the inputs
    python replicate.py check               the self-tests, the checks of the documents and of the inputs, and each report
    python replicate.py n1                  a reduced evaluation over the world n1, into replicated/, and the comparison
    python replicate.py n1 --only audit     only some parts: worlds, qual, rules, sizes, catalog, audit, cia, databases
    python replicate.py compare             compare the folders of replicated/ with the shipped results again

This tool measures nothing itself. It starts the verbs of the evaluation
tools, as `docs/EVALS.md`, section 3, names them, and it reads their records.

`check` needs Python and the packages of `requirements-lock.txt`. It writes
nothing but the unpacked inputs.

`n1` also needs a JDK 11 or newer, and a network for the first use of a
reasoner. It runs each evaluation in a small form: each rule alone over its
data with one match, and the rules of the audit, the reads and the writes,
the two versions of the audit, the change impact analysis and the play on
two stores over the world `n1`. Each part has one pass, so a time of
`replicated/` is no measurement. The part `qual` runs the proofs of the
three qualitative evaluations again, which play the world `n10`: each
document and each record of a proof keeps its bytes. `--lines` names the lines of the reasoners
(default: sparql, openllet, swrlapi, hermit). GraphDB is not among them.

`compare` reads the values of a record that do not depend on the machine: the
rules that a reasoner runs and skips, the counts and the hashes of the
triples, the answers of the reads, and whether two graphs are the same. For
each cell of `replicated/`, it looks for the cell with the same key in the
shipped result folders under `evaluation/`. It ends with the exit code 1
when a value differs, or when no cell of a part is the same. A value that
differs between the shipped records of a cell depends on the pass, and the
tool does not compare it: the SWRLAPI gives a node that a rule makes a random
name in each pass, so the hash of the rule triples of such a rule is no exact
value. A cell without a shipped cell is printed, and it ends no run.
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import shutil
import subprocess
import sys
import time
import zipfile

ROOT = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.join(ROOT, 'tools')
OUT = os.path.join(ROOT, 'replicated')
WORLDS = os.path.join(ROOT, 'evaluation', 'databases', 'worlds')

#: Each archive, and one file that is there when the archive is unpacked.
ARCHIVES = {
    'archives/inputs-reasoners.zip': 'tools/reasoners/.cache/inputs/inputs.json',
    'archives/inputs-cia.zip': 'evaluation/cia/inputs/n1.nt',
    'archives/worlds.zip': 'evaluation/databases/worlds/n1/process/play.json',
}

LINES = 'sparql,openllet,swrlapi,hermit'

#: The proofs of the qualitative evaluations: the call, and the files that it writes again.
PROOFS = (
    ('Qual1', ['eval_catalog.py', 'proof'], ('docs/CQ-GSN.md', 'docs/cq-gsn-proof.json')),
    ('Qual2', ['gen_cq_audit.py', '--proof'], ('docs/CQ-AUDIT.md', 'docs/cq-audit-proof.json')),
    ('Qual3', ['gen_cq_cia.py', '--proof'], ('docs/CQ-CIA.md', 'docs/cq-cia-proof.json')),
)

#: The kinds of record. `file` is the record file of a result folder, `key`
#: names a cell, and `exact` lists the values that do not depend on the
#: machine. A dot leads into a value that is an object.
KINDS = {
    'reasoners': {
        'file': 'records.jsonl', 'shipped': 'evaluation/reasoners/*/records.jsonl',
        'key': ('reasoner', 'profile', 'rule_set', 'input'),
        'exact': ('status', 'rules_run', 'rules_skipped', 'rules_hash', 'ontology_hash', 'input_hash', 'triples_in',
                  'individuals', 'entailed', 'rule_triples', 'new_triples', 'removed_triples', 'rule_triples_hash',
                  'expected', 'expected_missing', 'consistent'),
    },
    'catalog': {
        'file': 'records.jsonl', 'shipped': 'evaluation/reasoners/*-catalog/records.jsonl',
        'key': ('world', 'id'),
        'exact': ('kind', 'status', 'triples', 'values', 'rows', 'added', 'removed'),
    },
    'audit': {
        'file': 'cells.jsonl', 'shipped': 'evaluation/audit/*/cells.jsonl',
        'key': ('world', 'version', 'repeat'),
        'exact': ('status', 'triples_start', 'entries', 'triples_loaded', 'triples', 'domain_triples', 'actions',
                  'rule_runs', 'boxes_with_rules', 'failed_entries', 'rounds', 'stated.runs', 'guarded',
                  'same_graph', 'differs.only_here', 'differs.only_reference'),
    },
    'cia': {
        'file': 'cells.jsonl', 'shipped': 'evaluation/cia/*/cells.jsonl',
        'key': ('world', 'scenario', 'changes', 'version', 'setting', 'counts', 'repeat'),
        'exact': ('status', 'triples_input', 'rules', 'rules_left_out', 'rules_guarded', 'triples_start',
                  'case_elements', 'targets', 'changes_made', 'target_seed', 'chosen', 'by_change', 'change.added',
                  'change.removed', 'baseline.added', 'baseline.removed', 'analysis.added', 'analysis.removed',
                  'impact', 'next_cycle', 'expected', 'impact_sha256', 'triples', 'same_impact'),
    },
    'databases': {
        'file': 'cells.jsonl', 'shipped': 'evaluation/databases/*/cells.jsonl',
        'key': ('world', 'store', 'repeat'),
        'exact': ('status', 'rules', 'triples_start', 'entries', 'triples_loaded', 'triples', 'domain_triples',
                  'graph_sha256', 'domain_sha256', 'actions', 'same_graph', 'same_values', 'differs.only_here',
                  'differs.only_reference'),
    },
}

#: The parts of the reduced evaluation: the name, the kind of its records,
#: and the call. `{out}` is the result folder, and `{lines}` the lines.
PARTS = (
    ('rules', 'reasoners', ['eval_reasoners.py', 'run', '--mode', 'rules', '--rule-inputs', 'own-k1', '--profiles',
                            'rules', '--k', '0', '--n', '1', '--lines', '{lines}', '--out', '{out}']),
    ('sizes', 'reasoners', ['eval_reasoners.py', 'run', '--mode', 'warm', '--profiles', 'rules', '--rule-sets', 'A,B',
                            '--inputs', 'world-n1', '--k', '0', '--n', '1', '--lines', '{lines}', '--out', '{out}']),
    ('catalog', 'catalog', ['eval_catalog.py', 'run', '--worlds', 'n1', '--out', '{out}']),
    ('audit', 'audit', ['eval_audit.py', 'run', '--worlds', 'n1', '--repeat', '1', '--out', '{out}']),
    ('cia', 'cia', ['eval_cia.py', 'run', '--worlds', 'n1', '--repeat', '1', '--out', '{out}']),
    ('databases', 'databases', ['eval_databases.py', 'run', '--worlds', 'n1', '--stores', 'rdflib,oxigraph',
                                '--repeat', '1', '--out', '{out}']),
)


def log(text=''):
    print(text, flush=True)


def _call(arguments, quiet=True):
    """Start a tool from the root of the bundle. Returns its exit code, its
    seconds and the end of its output."""
    start = time.time()
    done = subprocess.run([sys.executable, os.path.join(TOOLS, arguments[0])] + arguments[1:], cwd=ROOT,
                          stdout=subprocess.PIPE if quiet else None, stderr=subprocess.STDOUT if quiet else None,
                          text=True, encoding='utf-8', errors='replace')
    return done.returncode, time.time() - start, (done.stdout or '')[-1500:]


def _step(what, arguments, quiet=True):
    code, seconds, tail = _call(arguments, quiet)
    log('%-6s %5.0f s  %s' % ('ok' if code == 0 else 'FAILED', seconds, what))
    if code != 0:
        log('       python tools/%s' % ' '.join(arguments))
        for line in tail.rstrip().split('\n')[-12:]:
            log('       ' + line)
    return code == 0


# ------------------------------------------------------------------- unpack

def unpack():
    for archive, sign in ARCHIVES.items():
        if os.path.isfile(os.path.join(ROOT, *sign.split('/'))):
            log('%s is unpacked' % archive)
            continue
        with zipfile.ZipFile(os.path.join(ROOT, *archive.split('/'))) as z:
            z.extractall(ROOT)
            log('%s: %d files' % (archive, len(z.namelist())))
    return 0


# -------------------------------------------------------------------- check

def _shipped_folders():
    """Each shipped result folder with the tool that reports it."""
    found = []
    for folder in sorted(glob.glob(os.path.join(ROOT, 'evaluation', '*', '*' + os.sep))):
        area, name = folder.rstrip(os.sep).split(os.sep)[-2:]
        tool = {'audit': 'eval_audit.py', 'cia': 'eval_cia.py', 'databases': 'eval_databases.py',
                'reasoners': 'eval_catalog.py' if name.endswith('-catalog') else 'eval_reasoners.py'}.get(area)
        if tool and name[:8].isdigit():
            found.append((tool, 'evaluation/%s/%s' % (area, name)))
    return found


def check():
    unpack()
    steps = [
        ('the self-test of the process', ['selftest_process.py']),
        ('the self-test of the runner', ['selftest_runner.py']),
        ('the self-test of the run of all evaluations', ['eval_all.py', 'selftest']),
        ('Qual1: docs/CQ-GSN.md agrees with its proof', ['eval_catalog.py', 'proof', '--check']),
        ('Qual2: docs/CQ-AUDIT.md agrees with its proof', ['gen_cq_audit.py', '--check']),
        ('Qual3: docs/CQ-CIA.md agrees with its proof', ['gen_cq_cia.py', '--check']),
        ('the generator of the worlds', ['gen_world.py', '--check']),
        ('the worlds agree with their manifest', ['eval_databases.py', 'worlds', '--check']),
        ('the inputs of the reasoners agree with their manifest', ['eval_reasoners.py', 'inputs', '--check']),
    ]
    steps += [('the report of %s' % folder, [tool, 'report', folder]) for tool, folder in _shipped_folders()]
    good = [_step(what, arguments) for what, arguments in steps]
    log('%d of %d calls passed' % (sum(good), len(good)))
    return 0 if all(good) else 1


# ----------------------------------------------------------------------- n1

def _worlds_again():
    """Make the domain ontology and the world n1 a second time. The manifest
    keeps its bytes when the generator gives the same files."""
    manifest = os.path.join(WORLDS, 'worlds.json')
    with open(manifest, 'rb') as f:
        before = f.read()
    for name in ('domain', 'n1'):
        shutil.rmtree(os.path.join(WORLDS, name), ignore_errors=True)
    good = _step('the domain ontology and the world n1, made again', ['eval_databases.py', 'worlds', '--worlds', 'n1'])
    with open(manifest, 'rb') as f:
        after = f.read()
    if after != before:
        with open(manifest, 'wb') as f:
            f.write(before)
        log('FAILED         the generator gives another world than the manifest names. The manifest keeps its bytes, '
            'and python replicate.py unpack gives the shipped world back after you delete evaluation/databases/'
            'worlds/n1')
        return False
    if good:
        log('ok             the manifest of the worlds keeps its bytes: the same seed gives the same world')
    return good


def _proofs_again():
    """Run each proof again. A proof writes its document and its record, and
    both keep their bytes when the play gives the same answers."""
    good = True
    for name, call, paths in PROOFS:
        before = {}
        for path in paths:
            with open(os.path.join(ROOT, *path.split('/')), 'rb') as f:
                before[path] = f.read()
        ran = _step('%s: python tools/%s' % (name, ' '.join(call)), call)
        changed = []
        for path in paths:
            full = os.path.join(ROOT, *path.split('/'))
            with open(full, 'rb') as f:
                after = f.read()
            if after != before[path]:
                changed.append(path)
                with open(full, 'wb') as f:
                    f.write(before[path])
        if changed:
            log('FAILED         %s: the proof writes other bytes into %s. The files have their shipped bytes again'
                % (name, ' and '.join(changed)))
        elif ran:
            log('ok             %s: %s keep their bytes' % (name, ' and '.join(paths)))
        good = good and ran and not changed
    return good


def n1(only, lines):
    names = [name for name, _kind, _call in PARTS]
    first = ['worlds', 'qual']
    wanted = only or first + names
    unknown = [name for name in wanted if name not in first + names]
    if unknown:
        log('no part %s: the parts are %s' % (', '.join(unknown), ', '.join(first + names)))
        return 2
    unpack()
    good = True
    if 'worlds' in wanted:
        good = _worlds_again() and good
    if 'qual' in wanted:
        good = _proofs_again() and good
    for name, kind, call in PARTS:
        if name not in wanted:
            continue
        out = os.path.join(OUT, name)
        shutil.rmtree(out, ignore_errors=True)
        part_lines = lines
        if name == 'sizes':
            # Only the lines that the shipped results hold over the world n1.
            there = {json.loads(key[0]) for key in _shipped(kind) if json.loads(key[3]) == 'world-n1'}
            part_lines = ','.join(line for line in lines.split(',') if line in there)
        arguments = [a.format(out=os.path.relpath(out, ROOT).replace(os.sep, '/'), lines=part_lines) for a in call]
        good = _step('%s: python tools/%s' % (name, ' '.join(arguments)), arguments) and good
    same = compare() == 0 if set(wanted) & set(names) else True
    return 0 if good and same else 1


# ------------------------------------------------------------------ compare

def _records(path):
    with open(path, encoding='utf-8') as f:
        return [json.loads(line) for line in f if line.strip()]


def _value(record, name):
    for part in name.split('.'):
        record = record.get(part) if isinstance(record, dict) else None
    return record


def _key(record, kind):
    return tuple(json.dumps(record.get(name), sort_keys=True) for name in KINDS[kind]['key'])


def _exact(record, kind):
    return {name: _value(record, name) for name in KINDS[kind]['exact']}


def _shipped(kind):
    """The shipped cells of a kind: for each key, the exact values of each
    record, with its folder."""
    cells = {}
    for path in sorted(glob.glob(os.path.join(ROOT, *KINDS[kind]['shipped'].split('/')))):
        folder = os.path.relpath(os.path.dirname(path), ROOT).replace(os.sep, '/')
        if kind == 'reasoners' and folder.endswith('-catalog'):
            continue
        for record in _records(path):
            cells.setdefault(_key(record, kind), []).append((folder, _exact(record, kind)))
    return cells


def compare():
    total, good = {'same': 0, 'differs': 0, 'new': 0}, True
    for name, kind, _call in PARTS:
        path = os.path.join(OUT, name, KINDS[kind]['file'])
        if not os.path.isfile(path):
            continue
        shipped, seen, counts, notes, free = _shipped(kind), set(), {'same': 0, 'differs': 0, 'new': 0}, [], {}
        for record in _records(path):
            key = _key(record, kind)
            if key in seen:
                continue
            seen.add(key)
            mine = _exact(record, kind)
            there = shipped.get(key)
            cell = ', '.join('%s %s' % (n, record.get(n)) for n in KINDS[kind]['key'])
            if not there:
                counts['new'] += 1
                notes.append('no shipped cell: %s' % cell)
                continue
            wrong = False
            for field in KINDS[kind]['exact']:
                values = {json.dumps(v[field], sort_keys=True) for _folder, v in there}
                if len(values) > 1:
                    # The shipped records of the cell do not agree, so the value depends on the pass.
                    free[field] = free.get(field, 0) + 1
                elif json.dumps(mine[field], sort_keys=True) not in values:
                    wrong = True
                    notes.append('%s: %s is %s here, and %s in %s' % (
                        cell, field, json.dumps(mine[field])[:120], json.dumps(there[0][1][field])[:120],
                        there[0][0]))
            counts['differs' if wrong else 'same'] += 1
        log('%-10s %4d cells: %d the same, %d differ, %d without a shipped cell'
            % (name, len(seen), counts['same'], counts['differs'], counts['new']))
        for field, cells in sorted(free.items()):
            log('    %s is not compared in %d cells: it differs between the shipped records of the cell too'
                % (field, cells))
        for note in notes[:25]:
            log('    ' + note)
        if len(notes) > 25:
            log('    and %d more lines' % (len(notes) - 25))
        if counts['differs'] or not counts['same']:
            good = False
        for word in total:
            total[word] += counts[word]
    if not any(total.values()):
        log('replicated/ holds no record: run python replicate.py n1')
        return 1
    log('in all: %d cells the same, %d differ, %d without a shipped cell'
        % (total['same'], total['differs'], total['new']))
    return 0 if good else 1


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    verbs = ap.add_subparsers(dest='verb', required=True)
    verbs.add_parser('unpack', help='unpack the three archives of the inputs')
    verbs.add_parser('check', help='the self-tests, the checks of the documents and of the inputs, and each report')
    p = verbs.add_parser('n1', help='a reduced evaluation over the world n1, and the comparison')
    p.add_argument('--only', default='', help='only these parts, with a comma between them')
    p.add_argument('--lines', default=LINES, help='the lines of the reasoners (default: %(default)s)')
    verbs.add_parser('compare', help='compare the folders of replicated/ with the shipped results')
    args = ap.parse_args(argv)
    if args.verb == 'unpack':
        return unpack()
    if args.verb == 'check':
        return check()
    if args.verb == 'n1':
        return n1([x for x in args.only.split(',') if x], args.lines)
    return compare()


if __name__ == '__main__':
    sys.exit(main())
