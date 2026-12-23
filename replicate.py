#!/usr/bin/env python3
"""
replicate.py -- check the bundle, run a reduced evaluation, and compare it with the shipped results.

    python replicate.py all                 install, then level 1, level 2 and level 3, one after the other
    python replicate.py all --level 2       install, then level 1 and level 2
    python replicate.py all --to 10c        level 3 up to the call 10c: all but the change impact analysis
    python replicate.py install             the Python packages, and a JDK when the machine has none
    python replicate.py unpack              unpack the three archives of the inputs
    python replicate.py check               the self-tests, the checks of the documents and of the inputs, and each report
    python replicate.py n1                  a reduced evaluation over the world n1, into replicated/, and the comparison
    python replicate.py n1 --only audit     only some parts: worlds, qual, rules, sizes, catalog, audit, cia, databases
    python replicate.py compare             compare the folders of replicated/ with the shipped results again

This tool measures nothing itself. It starts the verbs of the evaluation
tools, as `docs/EVALS.md`, section 3, names them, and it reads their records.

`all` needs Python, git and a network, and nobody at the machine. It writes
each line also into `replicated/all.log`. A level that passed does not run
again, unless `--again` says so. After a break, the same command goes on.

* `install` makes a virtual environment in `.venv/`, unless one is active,
  and installs the packages of `requirements-lock.txt` there. If the exact
  versions do not install on this Python, it takes `requirements.txt` and
  says so. If the machine has no JDK 11 or newer, it gets the JDK 18 of
  Eclipse Temurin into `.jdk/` and compares its checksum. Each verb of this
  tool then finds that JDK.
* Level 3 is `python tools/eval_all.py run`, in a new run of its own beside
  the shipped one. It is for a clone of the bundle: the tool records the
  commit, and it makes two commits there. Without options, it leaves out
  three parts: the lines of GraphDB, the play of the world `worst` and the
  two calls of HermiT. `--graphdb`, `--worst` and `--hermit` add them.
  `--to` names the last call or step. After level 3, `compare` also reads
  the result folders of that run.

`check` needs Python and the packages of `requirements-lock.txt`. It writes
nothing but the unpacked inputs. With a JDK on the machine, the self-test of
the runner also tests the rules under SWRL, and the reasoner modules get
their Java libraries at the first use.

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
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import time
import urllib.request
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

#: Where `install` puts the packages and a JDK. The `.gitignore` of the bundle names both.
VENV = os.path.join(ROOT, '.venv')
JDK = os.path.join(ROOT, '.jdk')
#: The oldest Java that the reasoner modules take, and the Java of the evaluation runs.
MIN_JAVA, JAVA = 11, 18
#: The list of the JDK packages of Eclipse Temurin: the Java version, the processor, the system.
TEMURIN = ('https://api.adoptium.net/v3/assets/latest/%d/hotspot?architecture=%s&image_type=jdk&os=%s'
           '&vendor=eclipse')
#: The record of `all`: the levels that passed.
DONE = os.path.join(OUT, 'all.json')
#: The statuses of a call of level 3 that ended.
ENDED = ('ok', 'bad', 'skipped')
#: The file that `log` also writes, while `all` runs.
_LOG = []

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
    try:
        print(text, flush=True)
    except UnicodeEncodeError:
        print(text.encode('ascii', 'replace').decode('ascii'), flush=True)
    for file in _LOG:
        file.write(text + '\n')
        file.flush()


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


def _package():
    with open(os.path.join(ROOT, 'PACKAGE.json'), encoding='utf-8') as f:
        return json.load(f)


def _own(area='*'):
    """The result folders that the bundle did not ship: those of level 3 on
    this machine."""
    shipped = set(_package()['result_folders'])
    found = []
    for folder in sorted(glob.glob(os.path.join(ROOT, 'evaluation', area, '*' + os.sep))):
        name = os.path.relpath(folder, ROOT).replace(os.sep, '/').rstrip('/')
        if name not in shipped and os.path.basename(name)[:8].isdigit():
            found.append(name)
    return found


def _own_parts():
    """Each result folder of level 3 that holds records, with their kind."""
    parts = []
    for folder in _own():
        area, name = folder.split('/')[1:3]
        kind = 'catalog' if name.endswith('-catalog') else area
        if kind in KINDS:
            parts.append((folder, kind, os.path.join(ROOT, *folder.split('/'), KINDS[kind]['file'])))
    return parts


_SHIPPED = {}


def _shipped(kind):
    """The shipped cells of a kind: for each key, the exact values of each
    record, with its folder. `PACKAGE.json` names the shipped folders."""
    if kind in _SHIPPED:
        return _SHIPPED[kind]
    cells, shipped = {}, set(_package()['result_folders'])
    for path in sorted(glob.glob(os.path.join(ROOT, *KINDS[kind]['shipped'].split('/')))):
        folder = os.path.relpath(os.path.dirname(path), ROOT).replace(os.sep, '/')
        if folder not in shipped or (kind == 'reasoners' and folder.endswith('-catalog')):
            continue
        for record in _records(path):
            cells.setdefault(_key(record, kind), []).append((folder, _exact(record, kind)))
    _SHIPPED[kind] = cells
    return cells


def compare():
    total, good = {'same': 0, 'differs': 0, 'new': 0}, True
    reduced = [(name, kind, os.path.join(OUT, name, KINDS[kind]['file'])) for name, kind, _call in PARTS]
    for name, kind, path in reduced + _own_parts():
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
        # A folder of level 3 can hold only cells that the bundle does not ship, such as those of HermiT.
        lacks = not counts['same'] and (name, kind, path) in reduced
        for field, cells in sorted(free.items()):
            log('    %s is not compared in %d cells: it differs between the shipped records of the cell too'
                % (field, cells))
        for note in notes[:25]:
            log('    ' + note)
        if len(notes) > 25:
            log('    and %d more lines' % (len(notes) - 25))
        if counts['differs'] or lacks:
            good = False
        for word in total:
            total[word] += counts[word]
    if not any(total.values()):
        log('no record of a reduced evaluation and none of level 3: run python replicate.py n1')
        return 1
    log('in all: %d cells the same, %d differ, %d without a shipped cell'
        % (total['same'], total['differs'], total['new']))
    return 0 if good else 1

# ------------------------------------------------------------------ install

def _tool(name):
    """The path of `java` or `javac`, as the reasoner modules look for it:
    JAVA_HOME first, then the PATH."""
    exe = name + ('.exe' if os.name == 'nt' else '')
    home = os.environ.get('JAVA_HOME')
    if home and os.path.isfile(os.path.join(home, 'bin', exe)):
        return os.path.join(home, 'bin', exe)
    return shutil.which(name)


def _java_version():
    """The Java version of the JDK that the tools find, or 0."""
    java, javac = _tool('java'), _tool('javac')
    if not java or not javac:
        return 0
    # Java writes in the encoding of the system, so the default decoder is right.
    # errors='replace': a byte outside that encoding must not stop the run.
    out = subprocess.run([java, '-version'], capture_output=True, text=True, errors='replace')
    found = re.search(r'version "(\d+)(?:\.(\d+))?', out.stderr + out.stdout)
    major = int(found.group(1)) if found else 0
    return int(found.group(2)) if major == 1 and found.group(2) else major


def _jdk_home(folder):
    """The folder under `folder` that holds `bin/java` and `bin/javac`, or None."""
    exe = '.exe' if os.name == 'nt' else ''
    for here, _folders, files in os.walk(folder):
        if os.path.basename(here) == 'bin' and 'java' + exe in files and 'javac' + exe in files:
            return os.path.dirname(here)
    return None


def _use_jdk():
    """Make the tools find a JDK. When the machine has none that is new
    enough, JAVA_HOME names the one of `.jdk/`. Returns the Java version, or 0."""
    version = _java_version()
    if version >= MIN_JAVA:
        return version
    home = _jdk_home(JDK) if os.path.isdir(JDK) else None
    if home:
        os.environ['JAVA_HOME'] = home
        return _java_version()
    return 0


def _fetch_jdk():
    """Get the JDK of Eclipse Temurin into `.jdk/`, and compare its checksum."""
    system = {'win32': 'windows', 'linux': 'linux', 'darwin': 'mac'}.get(sys.platform)
    machine = {'amd64': 'x64', 'x86_64': 'x64', 'arm64': 'aarch64', 'aarch64': 'aarch64'}.get(
        platform.machine().lower())
    if not system or not machine:
        log('FAILED         no JDK of Eclipse Temurin for %s on %s' % (sys.platform, platform.machine()))
        return False
    def ask(address):
        # The service refuses the client name of urllib.
        return urllib.request.urlopen(urllib.request.Request(address, headers={'User-Agent': 'replicate.py'}),
                                      timeout=60)

    try:
        with ask(TEMURIN % (JAVA, machine, system)) as reply:
            package = json.load(reply)[0]['binary']['package']
        os.makedirs(JDK, exist_ok=True)
        path, digest, got = os.path.join(JDK, package['name']), hashlib.sha256(), 0
        log('               a JDK %d: %s, %d MB' % (JAVA, package['name'], package['size'] // 1000000))
        with ask(package['link']) as reply, open(path, 'wb') as file:
            while True:
                block = reply.read(1 << 20)
                if not block:
                    break
                file.write(block)
                digest.update(block)
                if got // 50000000 != (got + len(block)) // 50000000:
                    log('               %d MB' % ((got + len(block)) // 1000000))
                got += len(block)
    except (OSError, ValueError, LookupError) as error:
        log('FAILED         the JDK did not arrive: %s' % error)
        return False
    if digest.hexdigest() != package['checksum']:
        os.remove(path)
        log('FAILED         the checksum of %s is not the one that Eclipse Temurin names' % package['name'])
        return False
    if path.endswith('.zip'):
        with zipfile.ZipFile(path) as archive:
            archive.extractall(JDK)
    else:
        with tarfile.open(path) as archive:
            try:
                archive.extractall(JDK, filter='tar')
            except TypeError:  # a Python before the filters
                archive.extractall(JDK)
    os.remove(path)
    return True


def _python():
    """The Python that runs the tools: this one inside a virtual environment,
    and the one of `.venv/` otherwise."""
    if sys.prefix != sys.base_prefix:
        return sys.executable
    python = os.path.join(VENV, 'Scripts', 'python.exe') if os.name == 'nt' else os.path.join(VENV, 'bin', 'python')
    if not os.path.isfile(python):
        made = subprocess.run([sys.executable, '-m', 'venv', VENV])
        if made.returncode or not os.path.isfile(python):
            log('NOTE           python -m venv failed, so the packages go to this Python')
            return sys.executable
    return python


def install():
    """Install the packages and make sure of a JDK. Returns the Python that
    runs the tools, or None when a part is missing."""
    if sys.version_info[:2] != (3, 12):
        log('NOTE           this is Python %d.%d, and the evaluation runs used Python 3.12' % sys.version_info[:2])
    python, good = _python(), False
    for name in ('requirements-lock.txt', 'requirements.txt'):
        done = subprocess.run([python, '-m', 'pip', 'install', '--disable-pip-version-check', '-q', '-r',
                               os.path.join(ROOT, name)], cwd=ROOT)
        if done.returncode == 0:
            good = True
            log('ok             the packages of %s, in %s' % (name, os.path.dirname(os.path.dirname(python))))
            if name == 'requirements.txt':
                log('NOTE           the exact versions of requirements-lock.txt do not install on this Python, so '
                    'the versions differ from those of the evaluation runs')
            break
    if not good:
        log('FAILED         pip installs neither requirements-lock.txt nor requirements.txt')
    version = _use_jdk()
    if not version and _fetch_jdk():
        version = _use_jdk()
    if version:
        log('ok             a JDK %d: %s' % (version, _tool('java')))
    else:
        log('FAILED         no JDK %d or newer. Install one, for example from https://adoptium.net, and put it on '
            'the PATH or set JAVA_HOME' % MIN_JAVA)
    return python if good and version else None


# ---------------------------------------------------------------------- all

def _stream(arguments, env):
    """Start a tool, and pass each line of its output on. Returns its exit code."""
    process = subprocess.Popen([sys.executable, os.path.join(TOOLS, arguments[0])] + arguments[1:], cwd=ROOT,
                               stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env,
                               text=True, encoding='utf-8', errors='replace', bufsize=1)
    for line in process.stdout:
        log(line.rstrip('\n'))
    return process.wait()


def _run_state():
    """The folder of the run of level 3 on this machine and the state of its calls, or (None, {})."""
    runs = _own('all')
    if not runs:
        return None, {}
    try:
        with open(os.path.join(ROOT, *runs[-1].split('/'), 'state.json'), encoding='utf-8') as f:
            return runs[-1], json.load(f).get('calls', {})
    except (OSError, ValueError):
        return runs[-1], {}


def full(args):
    """Level 3: each evaluation, in a run of its own beside the shipped one."""
    if not os.path.exists(os.path.join(ROOT, '.git')):
        log('FAILED         level 3 needs a clone of the bundle: its tool records the commit, and it makes two commits')
        return 1
    folder, calls = _run_state()
    if '10e' in calls and all(call.get('status') in ENDED for call in calls.values()):
        log('ok             level 3 ended before, in %s' % folder)
        return 0
    # Without --new, the tool goes on in the newest run, and the newest run of a new clone is the shipped one.
    arguments = ['eval_all.py', 'run'] + ([] if folder else ['--new'])
    arguments += ([] if args.graphdb else ['--no-graphdb']) + ([] if args.worst else ['--no-worst'])
    arguments += ([] if args.hermit else ['--skip', 'hermit']) + (['--to', args.to] if args.to else [])
    env = dict(os.environ, PYTHONUNBUFFERED='1', PYTHONIOENCODING='utf-8')
    # Git writes the name in UTF-8. The default decoder of Windows fails on a name outside its code page.
    named = subprocess.run(['git', '-C', ROOT, 'config', 'user.name'], capture_output=True, text=True,
                           encoding='utf-8', errors='replace')
    if not named.stdout.strip():
        # The two commits of the tool stay in this clone, and they need a name.
        env.update(GIT_AUTHOR_NAME='replication', GIT_AUTHOR_EMAIL='replication@localhost',
                   GIT_COMMITTER_NAME='replication', GIT_COMMITTER_EMAIL='replication@localhost')
    log('python tools/%s' % ' '.join(arguments))
    code = _stream(arguments, env)
    folder, calls = _run_state()
    bad = sorted(id for id, call in calls.items() if call.get('status') == 'bad')
    log('level 3 ended with the exit code %d, in %s%s' % (code, folder, '. Calls with a bad outcome: %s'
                                                         % ', '.join(bad) if bad else ''))
    return code


def _awake(on):
    """Keep Windows from sleep while `all` runs."""
    if os.name == 'nt':
        import ctypes
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | (0x00000001 if on else 0))


def everything(args):
    if not args.no_install:
        python = install()
        if python is None:
            return 1
        if os.path.normcase(os.path.realpath(python)) != os.path.normcase(os.path.realpath(sys.executable)):
            # The packages are in the virtual environment, so its Python runs the levels.
            return subprocess.call([python, os.path.abspath(__file__)] + sys.argv[1:] + ['--no-install'], cwd=ROOT)
    os.makedirs(OUT, exist_ok=True)
    done = {}
    if os.path.isfile(DONE) and not args.again:
        with open(DONE, encoding='utf-8') as f:
            done = json.load(f)
    stages = [('1', 'level 1: the shipped results, checked', check),
              ('2', 'level 2: the reduced evaluation, compared', lambda: n1([], args.lines)),
              ('3', 'level 3: each evaluation', lambda: full(args))][:args.level]
    outcome = []
    _awake(True)
    try:
        with open(os.path.join(OUT, 'all.log'), 'a', encoding='utf-8', newline='\n') as file:
            _LOG.append(file)
            log('')
            log('# %s  python replicate.py %s' % (time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
                                                 ' '.join(sys.argv[1:])))
            for key, what, stage in stages:
                if done.get(key):
                    outcome.append(('ok before', what))
                    continue
                log('')
                log('--- %s' % what)
                code = stage()
                outcome.append(('ok' if code == 0 else 'exit %d' % code, what))
                if key != '3':
                    done[key] = code == 0
                    with open(DONE, 'w', encoding='utf-8', newline='\n') as f:
                        json.dump(done, f)
            if args.level == 3:
                log('')
                log('--- the exact values of level 2 and of level 3, compared with the shipped results')
                outcome.append(('ok' if compare() == 0 else 'differs', 'the comparison'))
            log('')
            for word, what in outcome:
                log('%-10s %s' % (word, what))
            log('the log: replicated/all.log')
            _LOG.clear()
    except KeyboardInterrupt:
        _LOG.clear()
        log('')
        log('a break. The same command goes on.')
        return 130
    finally:
        _awake(False)
    return 0 if all(word.startswith('ok') for word, _what in outcome) else 1


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    verbs = ap.add_subparsers(dest='verb', required=True)
    p = verbs.add_parser('all', help='install, then level 1, level 2 and level 3, one after the other')
    p.add_argument('--level', type=int, choices=(1, 2, 3), default=3, help='the last level (default: %(default)s)')
    p.add_argument('--to', help='level 3: the last call or step, as python tools/eval_all.py run --to takes it')
    p.add_argument('--graphdb', action='store_true', help='level 3: also the lines of GraphDB, which must answer')
    p.add_argument('--worst', action='store_true', help='level 3: also the play of the world worst')
    p.add_argument('--hermit', action='store_true', help='level 3: also the two calls of HermiT')
    p.add_argument('--lines', default=LINES, help='level 2: the lines of the reasoners (default: %(default)s)')
    p.add_argument('--again', action='store_true', help='run a level again that passed before')
    p.add_argument('--no-install', action='store_true', help='leave the installation out')
    verbs.add_parser('install', help='the Python packages, and a JDK when the machine has none')
    verbs.add_parser('unpack', help='unpack the three archives of the inputs')
    verbs.add_parser('check', help='the self-tests, the checks of the documents and of the inputs, and each report')
    p = verbs.add_parser('n1', help='a reduced evaluation over the world n1, and the comparison')
    p.add_argument('--only', default='', help='only these parts, with a comma between them')
    p.add_argument('--lines', default=LINES, help='the lines of the reasoners (default: %(default)s)')
    verbs.add_parser('compare', help='compare the folders of replicated/ with the shipped results')
    args = ap.parse_args(argv)
    if args.verb == 'install':
        return 0 if install() else 1
    _use_jdk()
    if args.verb == 'all':
        return everything(args)
    if args.verb == 'unpack':
        return unpack()
    if args.verb == 'check':
        return check()
    if args.verb == 'n1':
        return n1([x for x in args.only.split(',') if x], args.lines)
    return compare()


if __name__ == '__main__':
    sys.exit(main())
