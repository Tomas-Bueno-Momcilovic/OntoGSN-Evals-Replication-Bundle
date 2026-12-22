#!/usr/bin/env python3
"""Selftest for the software auditing process: its queries, as files.

Makes sure that the queries under process/ are the ones
tools/gen_process_queries.py writes, that every step of the spec rates its
OntoGSN coverage, and that every query parses (all but process/impact/,
apart from the question of each scenario of the change impact analysis).
The reads also run over the pattern. The updates only
parse: rdflib runs SPARQL Update slowly, and tools/selftest_runner.py runs
every update for real, through the runner, and tests what it writes. It
also runs rule group truth_from_report on a small graph, and makes sure that every
improved copy is listed, that no query holds a comment, and that the
registries (registry.csv, world/registry.csv) list each query once,
by its ID. Nothing on disk changes.

    python tools/selftest_process.py
"""

from __future__ import annotations

import csv
import json
import os
import re
import sys
import time

import rdflib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import gen_process_queries  # noqa: E402
import gen_impact_rules  # noqa: E402
import gen_cq_audit  # noqa: E402
from ac.rules import rule_paths  # noqa: E402
from ac.sparql_order import greedy_order  # noqa: E402

GSN = rdflib.Namespace('https://w3id.org/OntoGSN/ontology#')
PROCESS = os.path.join(ROOT, 'process')
VENDOR = os.path.join(ROOT, 'vendor', 'ontogsn')
LOCAL = os.path.join(PROCESS, 'ontogsn')
PASS = FAIL = 0


def ok(cond, label):
    global PASS, FAIL
    if cond:
        PASS += 1
        print('  ok    %s' % label)
    else:
        FAIL += 1
        print('  FAIL  %s' % label)


def read(path):
    with open(path, encoding='utf-8') as fh:
        return fh.read()


print('The queries and the spec')
stale = [n for n, text in gen_process_queries.files.items()
         if not os.path.exists(os.path.join(PROCESS, n)) or read(os.path.join(PROCESS, n)) != text]
ok(not stale, 'process/ holds the queries tools/gen_process_queries.py writes' + (': %s differ' % ', '.join(stale) if stale else ''))
stale = [n for n, text in gen_impact_rules.files().items()
         if not os.path.exists(os.path.join(gen_impact_rules.OUT, n))
         or read(os.path.join(gen_impact_rules.OUT, n)) != text]
ok(not stale, 'process/impact/cia/ holds the rules tools/gen_impact_rules.py writes, each as SPARQL and as SWRL'
   + (': %s differ' % ', '.join(stale) if stale else ''))
with open(gen_cq_audit.OUT, encoding='utf-8') as fh:
    ok(fh.read() == gen_cq_audit.Audit().document(), 'docs/CQ-AUDIT.md is what tools/gen_cq_audit.py writes')
SPEC = json.loads(read(os.path.join(PROCESS, 'rsc-audit.json')))['steps']
unrated = [s['step'] for s in SPEC if s.get('ontogsn') not in ('covered', 'partial', 'needs-augmentation')
           or (s['ontogsn'] != 'covered') != bool(s.get('missing'))]
ok(not unrated, 'every step says how far OntoGSN covers it, and what is missing where it does not'
   + (': %s' % ', '.join(unrated) if unrated else ''))
named = {q for s in SPEC for q in (s.get('queries') or ([s['query']] if s.get('query') else [])) + (s.get('augmentation') or [])}
missing = sorted(q for q in named if not os.path.isfile(os.path.join(PROCESS, q)))
ok(not missing, 'every query a step names is a file under process/' + (': %s' % ', '.join(missing) if missing else ''))

print('\nEvery query parses, and the reads run over the pattern')
from rdflib.plugins.sparql import prepareQuery, prepareUpdate  # noqa: E402

pattern = rdflib.Graph()
pattern.parse(os.path.join(PROCESS, 'audit-pattern.ttl'))
pattern.parse(os.path.join(PROCESS, 'audit-roles.ttl'))
# process/impact/ is left out: nothing runs the reads at its top, and they
# name no prefixes of their own. The questions of the scenarios of the
# change impact analysis are in: each scenario of process/impact/cia/cia.json
# names one read, which tools/eval_cia.py check runs before the change and
# after the analysis.
IMPACT = os.path.join(PROCESS, 'impact')
files = {os.path.normpath(os.path.join(folder, n)) for folder, _, names in os.walk(PROCESS)
         for n in names if n.endswith('.rq') and not folder.startswith(IMPACT)}
files |= {os.path.normpath(os.path.join(PROCESS, q)) for q in named if q not in missing}
CIA = os.path.join(IMPACT, 'cia')
asked = {s['id']: s.get('question') for s in json.loads(read(os.path.join(CIA, 'cia.json')))['scenarios']}
unasked = sorted(i for i, q in asked.items() if not q or not q.startswith('RQ-CM-')
                 or not os.path.isfile(os.path.join(CIA, q)))
ok(not unasked, 'each scenario of process/impact/cia/cia.json names its question, a read RQ-CM- of the folder'
   + (': %s' % ', '.join(unasked) if unasked else ''))
files |= {os.path.normpath(os.path.join(CIA, q)) for i, q in asked.items() if i not in unasked}
broken, slow, count = [], [], 0
for path in sorted(files):
    rel = os.path.relpath(path, ROOT).replace(os.sep, '/')
    text = read(path)
    is_update = re.search(r'^\s*(INSERT|DELETE|WITH)\b', re.sub(r'(?im)^\s*(PREFIX|BASE)\s.*$', '', text),
                          re.I | re.M) is not None
    count += 1
    t = time.time()
    try:
        if is_update:
            prepareUpdate(text)
        else:
            with greedy_order():
                list(pattern.query(prepareQuery(text)))
    except Exception as exc:  # noqa: BLE001
        broken.append('%s: %s' % (rel, (str(exc).splitlines() or [type(exc).__name__])[0][:120]))
    slow.append((time.time() - t, rel))
ok(count > 150 and not broken, 'all %d queries parse, and the reads run over the pattern' % count + (': %s' % '; '.join(broken) if broken else ''))
print('     slowest: ' + ', '.join('%s %.2fs' % (n, d) for d, n in sorted(slow, reverse=True)[:3]))

print('\nRule group truth_from_report on a small graph')


def rules(graph, paths):
    """The rules in order, until a round adds nothing, as the builder of the OntoGSN Workbench runs them."""
    texts = [read(p) for p in paths]
    for _round in range(10):
        size = len(graph)
        for t in texts:
            with greedy_order():
                graph.update(t)
        if len(graph) == size:
            return


# Two cases:
# - A solution that names a part relies on that part alone (RL-AUG-conforming_report_confirms_solution,
#   RL-AUG-conforming_part_report_confirms_solution, RL-AUG-failing_part_report_refutes_solution).
#   One artefact with two parts and one check mechanism, which decides truth;
#   the report over P1 conforms, the one over P2 fails. S1 names P1, S2 names
#   P2, S3 names no part.
# - The newest unstruck report over an artefact decides. S4: failed, then
#   conforms. S5: conformed, then fails. S6: conformed, then a failing report
#   that was struck.
T = rdflib.Namespace('urn:test:')
PARTS_TTL = '''
@prefix gsn: <https://w3id.org/OntoGSN/ontology#> .
@prefix gsnaug: <https://w3id.org/OntoGSN/augmentation#> .
@prefix prov: <http://www.w3.org/ns/prov#> .
@prefix sh: <http://www.w3.org/ns/shacl#> .
@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .
@prefix t: <urn:test:> .
t:A a gsn:Artefact ; gsnaug:checkableWith t:M .
t:M a gsnaug:Mechanism ; gsnaug:decides "truth" .
t:P1 a gsn:Artefact , gsnaug:ArtefactPart ; gsnaug:partOf t:A .
t:P2 a gsn:Artefact , gsnaug:ArtefactPart ; gsnaug:partOf t:A .
t:S1 a gsn:Solution ; gsn:refersTo t:A , t:P1 .
t:S2 a gsn:Solution ; gsn:refersTo t:A , t:P2 .
t:S3 a gsn:Solution ; gsn:refersTo t:A .
t:R1 a sh:ValidationReport ; prov:wasGeneratedBy t:M ; prov:used t:P1 ; sh:conforms true ;
  prov:generatedAtTime "2024-03-01T09:00:00"^^xsd:dateTime .
t:R2 a sh:ValidationReport ; prov:wasGeneratedBy t:M ; prov:used t:P2 ; sh:conforms false ;
  prov:generatedAtTime "2024-03-01T09:00:00"^^xsd:dateTime .
t:B a gsn:Artefact ; gsnaug:checkableWith t:M .
t:C a gsn:Artefact ; gsnaug:checkableWith t:M .
t:D a gsn:Artefact ; gsnaug:checkableWith t:M .
t:S4 a gsn:Solution ; gsn:refersTo t:B .
t:S5 a gsn:Solution ; gsn:refersTo t:C .
t:S6 a gsn:Solution ; gsn:refersTo t:D .
t:R3 a sh:ValidationReport ; prov:wasGeneratedBy t:M ; prov:used t:B ; sh:conforms false ;
  prov:generatedAtTime "2024-03-01T09:00:00"^^xsd:dateTime .
t:R4 a sh:ValidationReport ; prov:wasGeneratedBy t:M ; prov:used t:B ; sh:conforms true ;
  prov:generatedAtTime "2024-03-02T09:00:00"^^xsd:dateTime .
t:R5 a sh:ValidationReport ; prov:wasGeneratedBy t:M ; prov:used t:C ; sh:conforms true ;
  prov:generatedAtTime "2024-03-01T09:00:00"^^xsd:dateTime .
t:R6 a sh:ValidationReport ; prov:wasGeneratedBy t:M ; prov:used t:C ; sh:conforms false ;
  prov:generatedAtTime "2024-03-02T09:00:00"^^xsd:dateTime .
t:R7 a sh:ValidationReport ; prov:wasGeneratedBy t:M ; prov:used t:D ; sh:conforms true ;
  prov:generatedAtTime "2024-03-01T09:00:00"^^xsd:dateTime .
t:R8 a sh:ValidationReport ; prov:wasGeneratedBy t:M ; prov:used t:D ; sh:conforms false ;
  prov:generatedAtTime "2024-03-02T09:00:00"^^xsd:dateTime ;
  prov:invalidatedAtTime "2024-03-03T09:00:00"^^xsd:dateTime .
'''
parts = rdflib.Graph().parse(data=PARTS_TTL, format='turtle')
rules(parts, rule_paths())


def truth(graph):
    return {s: [v.toPython() for v in graph.objects(T[s], GSN.true)] for s in ('S1', 'S2', 'S3', 'S4', 'S5', 'S6')}


ok(truth(parts) == {'S1': [True], 'S2': [False], 'S3': [False], 'S4': [True], 'S5': [False], 'S6': [True]},
   'truth_from_report: a solution counts only the parts it names, one that names none counts every part, and the newest '
   'unstruck report decides: %s' % truth(parts))

print('\nThe improved copies and the comments')
TRACKED = read(os.path.join(LOCAL, 'README.md'))
untracked = []
for folder, _, names in os.walk(LOCAL):
    for name in names:
        if name.endswith(('.rq', '.ttl')):
            rel = os.path.relpath(os.path.join(folder, name), LOCAL).replace(os.sep, '/')
            if not os.path.exists(os.path.join(VENDOR, rel)) or ('`%s`' % rel) not in TRACKED:
                untracked.append(rel)
ok(not untracked, 'each copy in process/ontogsn/ replaces a vendored file, and its README lists it'
   + (': %s' % ', '.join(untracked) if untracked else ''))

commented = []
for top in ('process', 'vendor', 'world'):
    for folder, _, names in os.walk(os.path.join(ROOT, top)):
        for name in names:
            if name.endswith('.rq'):
                path = os.path.join(folder, name)
                with open(path, encoding='utf-8') as fh:
                    if any(line.lstrip().startswith('#') and not re.match(r'#\s+(name|expect):\s', line)
                           for line in fh):
                        commented.append(os.path.relpath(path, ROOT).replace(os.sep, '/'))
ok(not commented, 'no query holds a comment but the # name: and # expect: lines of OntoGSN '
   '(docs/QUERY-COMMENTS.md keeps them)'
   + (': %s' % ', '.join(commented[:5]) if commented else ''))

print('\nThe terms outside OntoGSN')
# process/INTERFACES.md, "The terms outside OntoGSN": a query of process/ uses a
# term outside gsn: and gsnaug: only where that table allows it. The test
# reads the text of each query once and runs none. A term ending in `:` in the
# table stands for its namespace, and "every query" for every folder.
ALLOWED = []
in_terms = False
for line in read(os.path.join(PROCESS, 'INTERFACES.md')).splitlines():
    if line.startswith('## '):
        in_terms = line.strip() == '## The terms outside OntoGSN'
        continue
    cells = [c.strip() for c in line.strip().strip('|').split('|')]
    if not in_terms or len(cells) < 3 or not cells[0].startswith('`'):
        continue
    terms = re.findall(r'`([A-Za-z][\w-]*:[\w-]*)`', cells[0])
    where = [] if cells[2] == 'every query' else re.findall(r'`([^`]+)`', cells[2])
    ALLOWED.append((terms, where))


def allowed(term, rel):
    space = term.split(':', 1)[0] + ':'
    return any((term in terms or space in terms) and (not where or any(rel == w or rel.startswith(w) for w in where))
               for terms, where in ALLOWED)


TERM = re.compile(r'(?<![\w?$<"#:])([A-Za-z][\w-]*):([A-Za-z_][\w-]*)?')
foreign = []
for folder, _, names in os.walk(PROCESS):
    for name in sorted(names):
        if not name.endswith('.rq'):
            continue
        path = os.path.join(folder, name)
        rel = os.path.relpath(path, PROCESS).replace(os.sep, '/')
        text = '\n'.join(line for line in read(path).splitlines()
                         if not line.lstrip().upper().startswith(('PREFIX', '#')))
        text = re.sub(r'"(?:[^"\\]|\\.)*"|<[^<>\s]*>', ' ', text)
        for m in TERM.finditer(text):
            term = '%s:%s' % (m.group(1), m.group(2) or '')
            if m.group(1) not in ('gsn', 'gsnaug') and not allowed(term, rel):
                foreign.append('%s in %s' % (term, rel))
ok(ALLOWED and not foreign, 'every term outside gsn: and gsnaug: that a query of process/ uses is in process/INTERFACES.md (%d rows)'
   % len(ALLOWED) + (': %s' % ', '.join(sorted(set(foreign))[:8]) if foreign else ''))

print('\nThe registries')
# The section "Query IDs" of CLAUDE.md: the file name of a query is its ID, and
# each registry has one row per query of its folders. Outside vendor/ and
# process/ontogsn/ the scope is RSC or CM.
HUB_ID = re.compile(r'^(RQ|WQ|RL)-(RSC|CM)-[a-z0-9]+(?:_[a-z0-9]+)*$')
COLUMNS = ['id', 'file', 'text', 'parameters', 'role', 'origin', 'group', 'order', 'replaces']
# The folder of each registry, and the folders under the hub root whose queries it lists.
# The queries of the connections and of the instantiation are in the OntoGSN Workbench.
REGISTRIES = (('', ('process',)),
              ('world', (os.path.join('world', 'process'),)))
for home, tops in REGISTRIES:
    registry = (home + '/' if home else '') + 'registry.csv'
    with open(os.path.join(ROOT, registry), encoding='utf-8', newline='') as fh:
        reader = csv.DictReader(fh)
        header, rows = reader.fieldnames, list(reader)
    queries = set()
    for top in tops:
        for folder, dirs, names in os.walk(os.path.join(ROOT, top)):
            dirs[:] = [d for d in dirs if os.path.join(folder, d) != LOCAL]
            queries |= {os.path.relpath(os.path.join(folder, n), ROOT).replace(os.sep, '/')
                        for n in names if n.endswith('.rq')}
    ids = [r['id'] for r in rows]
    listed = {r['file'] for r in rows}
    problems = (['the columns are not %s' % ', '.join(COLUMNS)] if header != COLUMNS else []) + \
        ['%s twice' % i for i in sorted({i for i in ids if ids.count(i) > 1})] + \
        ['malformed %s' % i for i in ids if not HUB_ID.match(i)] + \
        ['%s is not the name of %s' % (r['id'], r['file']) for r in rows
         if r['file'].endswith('.rq') and os.path.splitext(os.path.basename(r['file']))[0] != r['id']] + \
        ['no row: %s' % q for q in sorted(queries - listed)] + \
        ['no file: %s' % f for f in sorted(listed) if not os.path.isfile(os.path.join(ROOT, f))] + \
        ['no text: %s' % r['id'] for r in rows if not r['text'].strip()]
    ok(not problems, '%s lists each query once, by its ID, with the scope RSC or CM'
       % registry + (': %s' % '; '.join(problems[:5]) if problems else ''))

print('\n%d passed, %d failed' % (PASS, FAIL))
raise SystemExit(1 if FAIL else 0)
