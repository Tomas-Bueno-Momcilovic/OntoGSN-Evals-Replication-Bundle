"""The files of an evaluation: one record per pass, and what is derived
from the records.

    from reasoners import records

    with records.Writer(folder) as out:
        result, record = records.run_pass('openllet', lambda: session.reason(data), mode='warm')
        out.write(record)
    records.environment(folder, heap='8g')
    records.phases(folder)
    records.summarize(folder)

    records.read(folder)          # the records again, as a list of dictionaries

| File | What it holds |
| --- | --- |
| `records.jsonl` | One JSON line per pass, with the keys of `base.FIELDS` |
| `summary.csv` | One row per reasoner, profile, rule set, mode and input, with the passes of that cell |
| `environment.json` | The machine, the versions and the options of the run |
| `phases.json` | What each phase of each engine means |

`records.jsonl` is the truth. `summarize` reads it and writes `summary.csv`
again, so a report needs no reasoner.
"""

from __future__ import annotations

import csv
import datetime
import json
import os
import platform
import re
import statistics
import subprocess
import sys
import time

from .base import FIELDS, SCHEMA_VERSION, ReasonerError, ReasonerTimeout

RECORDS = 'records.jsonl'
SUMMARY = 'summary.csv'
ENVIRONMENT = 'environment.json'
PHASES_FILE = 'phases.json'

#: What each time of a record means. `phases` writes this as `phases.json`.
PHASES = {
    'all': {
        'warmup_ms': 'The wall time of `open`: all that depends only on the ontology and the rules. '
                     'It is in the first record of a session, and in the record of a pass that had to '
                     'start the engine again',
        'pass_ms': 'The wall time of one `session.reason(data)`, measured in Python. '
                   'The number that means the same for every engine',
        'engine_ms': 'The part of `pass_ms` that the pass waited for the engine: the answer of the Java '
                     'process, the HTTP calls, or the call of owlready2',
        'python_ms': '`pass_ms` less `engine_ms`: the preparation of the data, the files, the reading of '
                     'the answer and the comparison with the input',
        'ms_prepare': 'Python: the graph that the engine gets is built',
        'ms_diff': 'Python: the triples that the input already holds are taken out of the answer',
        'peak_heap_mb': 'The peak heap of the JVM in the pass: the sum of the peaks of its heap pools. '
                        'Empty for GraphDB, where the memory is that of the server, and for owlready2',
        'tests': 'The entailment tests that the bridge of HermiT made for data values',
        'reason_ms_median': 'A column of the summary, not a field of a record: the median of the reasoning '
                            'phase of the measured passes. `REASONING` names the phases of each engine, and '
                            'the entries below say what they are. The engines do not split a pass in the '
                            'same way, so the reasoning phases of two engines are not the same work',
        'reason_ms_noise': 'A column of the summary, for a reasoning phase that is the difference of two '
                           'cells (GraphDB): the larger range of the measured passes of the two cells, from '
                           'the shortest pass to the longest. A reasoning phase that is smaller is below '
                           'the noise, and the report marks it with a star',
    },
    'swrlapi': {
        'warmup_ms_prepare': 'Python: the ontology is read, and the rules are selected',
        'warmup_ms_write': 'Python: the ontology file for the bridge is written',
        'warmup_ms_process': 'The start of the Java process until it is ready: the start of the JVM and the '
                             'next three phases',
        'warmup_ms_load': 'Java: the parse of the ontology',
        'warmup_ms_engine': 'Java: the creation of a first rule engine, which loads the classes of Drools',
        'warmup_ms_first': 'Java: one import and one run of that engine, without data',
        'ms_write': 'Python: the data file for the bridge is written',
        'ms_parse': 'Java: the parse of the data file',
        'ms_add': 'Java: the axioms of the ontology are added to the data',
        'ms_engine': 'Java: the creation of the rule engine of the pass. The factory builds the Drools '
                     'knowledge base and imports the axioms once, with the OWL 2 RL rules on',
        'ms_import': 'Java: the second transfer of the asserted axioms into the engine, which turns the '
                     'OWL 2 RL rules off',
        'ms_reason': 'Java: the run of Drools. The reasoning time',
        'ms_read': 'Java: the inferred axioms are read and written to a file',
        'ms_read_file': 'Python: the file of the inferred triples is read',
    },
    'openllet': {
        'warmup_ms_prepare': 'Python: the ontology is read, and the rules are selected',
        'warmup_ms_write': 'Python: the ontology file and the questions file for the bridge are written',
        'warmup_ms_process': 'The start of the Java process until it is ready: the start of the JVM and the '
                             'next two phases',
        'warmup_ms_load': 'Java: the parse of the ontology',
        'warmup_ms_first': 'Java: one reasoner without data is created, tested for consistency and disposed',
        'ms_write': 'Python: the data file for the bridge is written',
        'ms_parse': 'Java: the parse of the data file',
        'ms_add': 'Java: the data axioms are added to the ontology',
        'ms_consistency': 'Java: the creation of the reasoner and the consistency test. Reasoning time',
        'ms_reason': 'Java: the precomputation of the assertions. Reasoning time',
        'ms_extract': 'Java: the questions for the classes and the property values. The reasoner can '
                      'reason here too',
        'ms_remove': 'Java: the answer is written, the reasoner is disposed, the data axioms are removed',
        'ms_read': 'Python: the file of the entailed triples is read',
    },
    'hermit': {
        'the other phases': 'As openllet',
        'ms_extract': 'Java: the questions, and one entailment test per individual, property and data value '
                      'that a rule head can set (the field `tests` counts them)',
    },
    'owlready': {
        'warmup_ms_prepare': 'Python: the ontology is read, and the rules are selected. No engine stays, so '
                             'this is the whole warm-up',
        'ms_load': 'Python: owlready2 reads the ontology, the rules and the data into its store',
        'ms_reason': 'The whole Pellet process: the start of the JVM, the parse, the reasoning, the answer',
        'ms_read': 'Python: the inferred triples are read from the store of owlready2',
    },
    'graphdb': {
        'warmup_ms_prepare': 'Python: the ontology is read, and the rules are selected',
        'warmup_ms_open': 'HTTP: the repository is looked up, or created',
        'warmup_ms_clear': 'HTTP: all triples of the repository are removed',
        'warmup_ms_rules': 'HTTP: the rule set becomes the default. Large only when GraphDB compiles it',
        'warmup_ms_load_ontology': 'HTTP: the ontology is loaded into its named graph',
        'ms_clear': 'HTTP: the data of the pass before is removed. The first pass of a session has none',
        'ms_load_and_reason': 'HTTP: the load of the data. GraphDB infers while it loads, and reports no '
                              'time apart',
        'ms_read': 'HTTP: the inferred triples are read',
    },
    'graphdb-load': {
        'what it is': 'GraphDB under its rule set `empty` (`get("graphdb", rules=False)`): the same phases '
                      'as graphdb, and no rule runs. A line of tools/eval_reasoners.py. The difference of '
                      'its `pass_ms` to that of graphdb is the reasoning',
    },
    'sparql': {
        'what it is': 'A baseline of tools/eval_reasoners.py: '
                      'the SPARQL twins of the rules in Oxigraph, '
                      'as the runner applies them, with at most ten rounds, '
                      'in a Python process of its own',
        'warmup_ms': 'The start of the Python process, with its imports and the read of the rules',
        'pass_ms': 'The load of the input into a new store, the rules, and the comparison with the input. '
                   'The process holds the triples of the input, so no file is read in a pass',
        'engine_ms': 'The time that Oxigraph worked: in the load and in the rule updates',
        'ms_load': 'A new store in memory, and the triples of the input go into it',
        'ms_reason': 'Oxigraph: the rule updates, as the clock of the store counts them. The reasoning time',
        'ms_changes': 'Once per round of the rules, the store reads its graph again and Python compares it '
                      'with its copy. '
                      'That is how the loop learns that a round changed nothing',
        'ms_diff': 'Python: the triples of the input are taken out of the graph after the rules',
        'removed_triples': 'The triples of the input that the rules removed: a twin replaces a value',
    },
    'the reasoning phase': {
        'swrlapi': '`ms_reason`: the run of Drools. The creation of the rule engine of the pass '
                   '(`ms_engine`) is not part of it',
        'openllet': '`ms_consistency` + `ms_reason` + `ms_extract`. The reasoner can reason while it '
                    'answers the questions, so the phase also holds the reading of the answers',
        'hermit': 'As openllet. HermiT derives a data value only in an entailment test of `ms_extract`',
        'graphdb': 'The median pass of `graphdb` less the median pass of `graphdb-load` over the same '
                   'input, in the same mode. GraphDB infers while it loads and reports no time apart. '
                   'The two medians come from two sessions, so a small difference can be below zero',
        'sparql': '`ms_reason`: the time of Oxigraph in the rule updates',
    },
}

#: The phases of a pass whose sum is the reasoning phase of an engine. GraphDB
#: has none: its reasoning is the pass less the load without rules (`LOAD_OF`).
REASONING = {
    'swrlapi': ('ms_reason',),
    'openllet': ('ms_consistency', 'ms_reason', 'ms_extract'),
    'hermit': ('ms_consistency', 'ms_reason', 'ms_extract'),
    'sparql': ('ms_reason',),
}
#: The line whose pass is the load alone, for an engine that reports no
#: reasoning time: the reasoning is the difference of the two medians.
LOAD_OF = {'graphdb': 'graphdb-load'}


def reasoning(record):
    """The reasoning phase of one record in milliseconds, or None when the
    engine reports none or the record lacks a phase."""
    phases = REASONING.get(record.get('reasoner'))
    if not phases:
        return None
    values = [record.get(phase) for phase in phases]
    if any(not isinstance(v, (int, float)) or isinstance(v, bool) for v in values):
        return None
    return round(sum(values), 1)


# ---------------------------------------------------------------- the records

class Writer:
    """Appends one JSON line per record to `records.jsonl` of a folder, and
    flushes after each, so that a run that stops keeps what it measured."""

    def __init__(self, folder):
        os.makedirs(folder, exist_ok=True)
        self.folder = folder
        self._fh = open(os.path.join(folder, RECORDS), 'a', encoding='utf-8', newline='\n')

    def write(self, record):
        self._fh.write(json.dumps(record, ensure_ascii=False) + '\n')
        self._fh.flush()

    def close(self):
        self._fh.close()

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        self.close()


def read(folder):
    """The records of a folder, in the order of the file."""
    path = os.path.join(folder, RECORDS)
    with open(path, encoding='utf-8') as fh:
        return [json.loads(line) for line in fh if line.strip()]


def brief(error, first=300, end=2000):
    """An error text of at most `first` + `end` characters: its first line and its end."""
    text = str(error)
    if len(text) <= first + end:
        return text
    return text.split('\n', 1)[0][:first] + '\n...\n' + text[-end:]


def failed(reasoner, status, error, **protocol):
    """The record of a pass that did not finish. `status` is 'timeout' or 'error'.
    A long error text keeps its first line, which names the exception, and its end."""
    rec = dict.fromkeys(FIELDS)
    rec.update(schema_version=SCHEMA_VERSION, reasoner=reasoner, status=status, error=brief(error))
    rec.update(protocol)
    return rec


def run_pass(reasoner, call, **protocol):
    """Run one pass and return (result, record). `call` returns a `Result`.
    A ReasonerError or a timeout gives (None, a record with the status and the
    error text), so that a pass that does not finish is a result too."""
    t0 = time.perf_counter()
    try:
        result = call()
    except ReasonerTimeout as e:
        return None, failed(reasoner, 'timeout', e, pass_ms=_since(t0), **protocol)
    except ReasonerError as e:
        return None, failed(reasoner, 'error', e, pass_ms=_since(t0), **protocol)
    return result, result.record(**protocol)


def _since(t0):
    return round((time.perf_counter() - t0) * 1000, 1)


# ---------------------------------------------------------------- the summary

GROUP = ('reasoner', 'profile', 'rule_set', 'mode', 'input')
COLUMNS = GROUP + ('triples_in', 'individuals', 'rules_run', 'rules_skipped', 'k', 'n', 'slow', 'passes', 'not_finished',
                   'statuses', 'pass_ms_median', 'pass_ms_min', 'pass_ms_max', 'reason_ms_median',
                   'reason_ms_noise', 'engine_ms_median', 'python_ms_median', 'warmup_ms_median', 'new_triples', 'rule_triples',
                   'rule_triples_hash', 'expected', 'expected_missing', 'peak_heap_mb_max')


def _numbers(recs, key):
    return [r[key] for r in recs if isinstance(r.get(key), (int, float)) and not isinstance(r.get(key), bool)]


def _median(values):
    return round(statistics.median(values), 1) if values else None


def _one(recs, key):
    """The value of a key when all records agree, else the values joined."""
    seen = []
    for r in recs:
        v = r.get(key)
        if isinstance(v, list):
            v = len(v)
        if v is not None and v not in seen:
            seen.append(v)
    return seen[0] if len(seen) == 1 else (' / '.join(str(v) for v in seen) if seen else None)


def summary(recs):
    """One row per reasoner, profile, rule set, mode and input, as a list of
    dictionaries with the keys of `COLUMNS`. The times are of the measured
    passes that finished, whatever their number: `passes` counts them. `k`,
    `n` and `slow` come from the records: the passes of the cell that do not
    count, its measured passes, and whether the evaluation gave the cell
    fewer passes because its first pass was slow. `slow` is empty for a
    record that does not hold it. `not_finished` counts the passes with a timeout or
    an error and the cells that were skipped, measured or not. The warm-up is
    the median over the sessions. `reason_ms_median` is the reasoning phase
    (`REASONING`). For an engine of `LOAD_OF` it is the median pass less the
    median pass of the load without rules, over the same input and mode.
    `reason_ms_noise` is then the larger range of the passes of the two
    cells (see `below_noise`)."""
    groups = {}
    for r in recs:
        groups.setdefault(tuple(r.get(k) for k in GROUP), []).append(r)
    rows = []
    for key, group in groups.items():
        measured = [r for r in group if r.get('measured') is not False]
        done = [r for r in measured if r.get('status') in ('ok', 'inconsistent')]
        times = _numbers(done, 'pass_ms')
        heap = _numbers(group, 'peak_heap_mb')
        row = dict(zip(GROUP, key))
        row.update(
            triples_in=_one(group, 'triples_in'), individuals=_one(group, 'individuals'),
            rules_run=_one(group, 'rules_run'), rules_skipped=_one(group, 'rules_skipped'),
            k=_one(group, 'k'), n=_one(group, 'n'), slow=_one(group, 'slow'),
            passes=len(done),
            not_finished=sum(1 for r in group if r.get('status') not in ('ok', 'inconsistent')),
            statuses=' / '.join(sorted({str(r.get('status')) for r in group})),
            pass_ms_median=_median(times), pass_ms_min=min(times) if times else None,
            pass_ms_max=max(times) if times else None,
            reason_ms_median=_median([ms for ms in map(reasoning, done) if ms is not None]),
            reason_ms_noise=None,
            engine_ms_median=_median(_numbers(done, 'engine_ms')),
            python_ms_median=_median(_numbers(done, 'python_ms')),
            warmup_ms_median=_median(_numbers(group, 'warmup_ms')),
            new_triples=_one(done, 'new_triples'), rule_triples=_one(done, 'rule_triples'),
            rule_triples_hash=_one(done, 'rule_triples_hash'),
            expected=_one(done, 'expected'), expected_missing=_one(done, 'expected_missing'),
            peak_heap_mb_max=max(heap) if heap else None)
        rows.append(row)
    loads = {(row['reasoner'], row['mode'], row['input']): row for row in rows
             if row['reasoner'] in LOAD_OF.values() and row['pass_ms_median'] is not None}
    for row in rows:
        load = loads.get((LOAD_OF.get(row['reasoner']), row['mode'], row['input']))
        if load is not None and row['pass_ms_median'] is not None:
            row['reason_ms_median'] = round(row['pass_ms_median'] - load['pass_ms_median'], 1)
            row['reason_ms_noise'] = round(max(row['pass_ms_max'] - row['pass_ms_min'],
                                               load['pass_ms_max'] - load['pass_ms_min']), 1)
    return rows


def below_noise(row):
    """True when the reasoning phase of a summary row is a difference of two
    cells that is smaller than the range of their passes."""
    value, noise = row.get('reason_ms_median'), row.get('reason_ms_noise')
    return value is not None and noise is not None and abs(value) < noise


def summarize(folder):
    """Read `records.jsonl` of a folder, write `summary.csv`, and return its rows."""
    rows = summary(read(folder))
    with open(os.path.join(folder, SUMMARY), 'w', encoding='utf-8', newline='') as fh:
        out = csv.DictWriter(fh, COLUMNS, lineterminator='\n')
        out.writeheader()
        for row in rows:
            out.writerow({k: ('' if v is None else v) for k, v in row.items()})
    return rows


def read_summary(folder):
    """The rows of `summary.csv`, with numbers as numbers and '' as None."""
    def value(text):
        if text == '':
            return None
        try:
            return int(text)
        except ValueError:
            try:
                return float(text)
            except ValueError:
                return text

    with open(os.path.join(folder, SUMMARY), encoding='utf-8', newline='') as fh:
        return [{k: value(v) for k, v in row.items()} for row in csv.DictReader(fh)]


# ------------------------------------------------------------ the environment

def _run(cmd):
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, errors='replace', timeout=30)
        return (out.stdout + out.stderr).strip()
    except (OSError, subprocess.SubprocessError):
        return ''


#: A path inside a result folder of an evaluation, from the root of the
#: repository: `evaluation/<kind>/<UTC time>-<word>/`.
RESULT_FOLDER = re.compile(r'evaluation/[^/]+/\d{8}T\d{6}Z-[^/]+/')


def _git(folder, *command):
    """The output of a git command in a folder, or None when git fails."""
    try:
        out = subprocess.run(('git', '-C', folder) + command, capture_output=True, encoding='utf-8',
                             errors='replace', timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout if out.returncode == 0 else None


def git_state(folder):
    """What a run records about the code, as the field `git` of `describe`:
    the commit of the repository that holds a folder, and the number of its
    changed files. A new file counts as one, unless git ignores it. A file
    inside a result folder of an evaluation does not count. When git fails,
    the commit is an empty text and the number is None."""
    commit = _git(folder, 'rev-parse', 'HEAD')
    status = _git(folder, 'status', '--porcelain', '-z', '--untracked-files=all')
    changed = None
    if status is not None:
        changed, entries = 0, iter(status.split('\0'))
        for entry in entries:
            if not entry:
                continue
            paths = [entry[3:]]
            if 'R' in entry[:2] or 'C' in entry[:2]:
                # The old path of a renamed or copied file follows its entry.
                paths.append(next(entries, ''))
            if not all(RESULT_FOLDER.match(path) for path in paths):
                changed += 1
    return {'commit': (commit or '').strip(), 'changed_files': changed}


def _memory_gb():
    try:
        if os.name == 'nt':
            import ctypes

            class Status(ctypes.Structure):
                _fields_ = [('length', ctypes.c_ulong), ('load', ctypes.c_ulong)] + [
                    (name, ctypes.c_ulonglong) for name in
                    ('total', 'free', 'total_page', 'free_page', 'total_virtual', 'free_virtual', 'extended')]

            status = Status()
            status.length = ctypes.sizeof(Status)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status))
            return round(status.total / 2 ** 30, 1)
        return round(os.sysconf('SC_PAGE_SIZE') * os.sysconf('SC_PHYS_PAGES') / 2 ** 30, 1)
    except (AttributeError, OSError, ValueError):
        return None


def _libraries():
    """The versions of the main jars of each Java reasoner, from the cache."""
    from . import javabridge
    wanted = re.compile(r'^(swrlapi|swrlapi-drools-engine|drools-core|openllet-owlapi|'
                        r'org\.semanticweb\.hermit|owlapi-distribution)-(\d.*)\.jar$')
    out = {}
    for name in ('swrlapi', 'openllet', 'hermit'):
        folder = os.path.join(javabridge.CACHE, 'lib', name)
        if os.path.isdir(folder):
            out[name] = {m.group(1): m.group(2) for m in map(wanted.match, sorted(os.listdir(folder))) if m}
    return out


def environment(folder, **options):
    """Write `environment.json`: the machine, the versions, the git commit
    and the options of the run. Returns the dictionary."""
    return write_environment(folder, describe(**options))


def write_environment(folder, env):
    """Write a dictionary of `describe` as `environment.json` of a folder."""
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, ENVIRONMENT), 'w', encoding='utf-8', newline='\n') as fh:
        json.dump(env, fh, indent=1, ensure_ascii=False)
        fh.write('\n')
    return env


def read_environment(folder):
    """`environment.json` of a folder, as a dictionary."""
    with open(os.path.join(folder, ENVIRONMENT), encoding='utf-8') as fh:
        return json.load(fh)


def describe(**options):
    """The machine, the versions, the git commit and the options of a run,
    as a dictionary. It writes nothing."""
    from . import javabridge
    here = os.path.dirname(os.path.abspath(__file__))
    env = {
        'schema_version': SCHEMA_VERSION,
        'utc': datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
        'machine': {'system': platform.platform(), 'processor': platform.processor(),
                    'logical_cpus': os.cpu_count(), 'memory_gb': _memory_gb()},
        'python': sys.version.split()[0],
        'packages': {},
        'java': '',
        'libraries': _libraries(),
        'graphdb': '',
        'git': git_state(here),
        'options': options,
    }
    for package in ('rdflib', 'pyoxigraph', 'owlready2'):
        try:
            from importlib import metadata
            env['packages'][package] = metadata.version(package)
        except Exception:  # noqa: BLE001
            env['packages'][package] = None
    try:
        java, _javac = javabridge.jdk()
        env['java'] = _run([java, '-version']).replace('\r', '')
    except ReasonerError:
        pass
    try:
        from .graphdb import GraphDB
        env['graphdb'] = GraphDB(**(options.get('graphdb') or {})).version()
    except ReasonerError:
        pass
    return env


def phases(folder):
    """Write `phases.json`: what each time of a record means, by engine."""
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, PHASES_FILE), 'w', encoding='utf-8', newline='\n') as fh:
        json.dump(PHASES, fh, indent=1, ensure_ascii=False)
        fh.write('\n')
    return PHASES
