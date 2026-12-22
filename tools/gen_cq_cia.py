#!/usr/bin/env python3
"""Write docs/CQ-CIA.md, the competency questions of a change impact analysis (Qual3).

    python tools/gen_cq_cia.py --proof    # play the world n10, run each scenario once, write the proof and the document
    python tools/gen_cq_cia.py            # write docs/CQ-CIA.md from the record of the proof
    python tools/gen_cq_cia.py --check    # exit 1 if the document or the proof is not current

The document comes from these sources, and from nothing else:

| Part | Source |
| --- | --- |
| The question of a read, the operation of a write, the name of a rule | the `text` of its row in `registry.csv` |
| The scenarios, with the change, the groups of rules and the question of each | `process/impact/cia/cia.json` |
| The column "Catalog", and the notes | `docs/cq-cia-catalog.csv`, kept by hand |
| The column "Ontology" | the terms of each query file |
| The proof | `docs/cq-cia-proof.json`, which `--proof` writes |

`--proof` makes its own input, and reads no result folder of an evaluation.
It plays the world `n10` under `sparql`, closes its audit cycle, and takes
the domain data from the root of the world, as `inputs` of
tools/eval_cia.py does for a measured run. Then it runs each scenario once
with 1 change, and the mixed scenario with one change per software product,
under `sparql` and the rule setting `all`. A cell of the proof is a cell of
tools/eval_cia.py (`cell`): the question of the scenario before the change
and after the analysis, the rows that the change adds to the read of the
next cycle, and the answer against the expected items.

The names of a played graph come from random numbers. So the record of the
proof holds numbers, and the names of the targets, which the world gives.
It also holds the hash of each query file of process/impact/cia/, and
`--check` fails when a file changed after the proof.
"""
from __future__ import annotations

import argparse
import csv
import glob
import hashlib
import json
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import eval_audit as A  # noqa: E402
import eval_cia as C  # noqa: E402

OUT = os.path.join(ROOT, 'docs', 'CQ-CIA.md')
PROOF = os.path.join(ROOT, 'docs', 'cq-cia-proof.json')
CATALOG = os.path.join(ROOT, 'docs', 'cq-cia-catalog.csv')
REGISTRY = os.path.join(ROOT, 'registry.csv')
#: The world of the proof, as for Qual1 and Qual2.
WORLD = 'n10'
VERSION = C.VERSIONS[0]
#: The component or the domain ontology of a prefix in a query file.
ONTOLOGIES = (('gsn', 'OntoGSN-Main'), ('gsnaug', 'OntoGSN-Augmentation'), ('dom', 'the audit ontology'),
              ('nf', 'the organization ontology'), ('ado', 'the Azure DevOps ontology'))
_TERM = re.compile(r'(?<![\w<#/:])([A-Za-z][\w-]*):[A-Za-z_]')


def log(text):
    print(text, flush=True)


def name_of(path):
    return os.path.relpath(path, ROOT).replace(os.sep, '/')


def registry():
    """{the id of a query: the text of its row} of registry.csv."""
    with open(REGISTRY, encoding='utf-8', newline='') as fh:
        return {row['id']: row['text'] for row in csv.DictReader(fh)}


def catalog():
    """{the id of a read: its row} of the file that is kept by hand."""
    if not os.path.isfile(CATALOG):
        return {}
    with open(CATALOG, encoding='utf-8', newline='') as fh:
        return {row['id']: row for row in csv.DictReader(fh)}


def qid(name):
    return os.path.splitext(name)[0]


def ontologies(name):
    """The components and the domain ontologies whose terms a query file uses."""
    body = '\n'.join(line for line in C.read(name).split('\n') if not line.startswith('PREFIX'))
    used = set(_TERM.findall(body))
    return [label for prefix, label in ONTOLOGIES if prefix in used]


def sources():
    """{a query file of process/impact/cia/: the hash of its text}."""
    out = {}
    for path in sorted(glob.glob(os.path.join(C.IMPACT, '*.rq'))):
        with open(path, 'rb') as fh:
            out[os.path.basename(path)] = hashlib.sha256(fh.read().replace(b'\r\n', b'\n')).hexdigest()
    return out


def questions(design):
    """[(the scenario or None, the id of its read)]: the question of each
    scenario, and the read of the next cycle, which is the question over
    all scenarios."""
    return [(s, qid(s['question'])) for s in design['scenarios'] if s.get('question')] + \
           [(None, qid(design['next_cycle']['read']))]


# ------------------------------------------------------------------ the proof

def _cell(entry, triples, scenario, design, changes):
    record, _added, _gone = C.cell(entry, triples, scenario, VERSION, None, design, changes, counts=True,
                                   question=True)
    if record['status'] != 'ok':
        return {'id': scenario['id'], 'status': record['status'], 'error': record.get('error', '')}
    found = {'id': scenario['id'], 'status': 'ok', 'changes': record['changes'],
             'changes_made': record['changes_made'], 'targets': record['chosen'], 'seed': record['target_seed'],
             'rules': record['rules'], 'triples_start': record['triples_start'],
             'change_triples': record['change']['added'] + record['change']['removed'],
             'impact': {'added': record['analysis']['added'], 'removed': record['analysis']['removed'],
                        'subjects': record['impact']['subjects']},
             'derived': {rule: stats['added'] for rule, stats in sorted(record['by_rule'].items())
                         if stats.get('added')},
             'next_cycle': {'before': record['baseline']['open'], 'rows': record['next_cycle']['rows'],
                            'items': record['next_cycle']['items'], 'by': record['next_cycle']['by']},
             'expected': {key: record['expected'][key] for key in ('items', 'answer', 'extra', 'missing', 'made')}}
    asked = record.get('question')
    if asked:
        found['question'] = {'read': asked['read'], 'columns': asked['columns'], 'before': asked['before'],
                             'after': len(asked['after'])}
    return found


def prove(verbose=False):
    """Play the world of the proof, run each scenario once, and write the
    record of the proof."""
    design = C.spec()
    worlds = A.worlds_of([WORLD])
    if worlds is None:
        return 2
    world = worlds[0]
    log('%s  the play of %s under %s' % (time.strftime('%H:%M:%S'), WORLD, VERSION))
    case, facts, actions = C.play_world(world, verbose=verbose)
    triples, settled, rows = C.close_cycle(case | facts, design)
    if rows:
        log(C.open_rows(WORLD, rows))
        return 1
    entry = {'world': WORLD, 'size': world.get('size')}
    own, around, links = C.domain_data(world, triples, design)
    domain = own | around | links
    C.set_domain(WORLD, domain)
    targets = C.count_targets(entry, triples, design)
    found = {'world': WORLD, 'call': world.get('call'), 'sha256': world.get('sha256'), 'version': VERSION,
             'setting': C.ALL, 'database': A.database(), 'actions': actions, 'triples': len(triples),
             'domain_triples': len(domain),
             'close': {'settled': settled, 'open': len(rows),
                       'failed': len({o for _s, p, o in triples if str(p) == C.SETTLED})},
             'targets': targets, 'sources': sources(), 'scenarios': []}
    cells = [(s, 1) for s in design['scenarios']]
    mixed = C.mixed_scenario(design)
    if mixed and world.get('size'):
        cells.append((mixed, world['size']))
    bad = 0
    for scenario, changes in cells:
        log('%s  %s, %d changes' % (time.strftime('%H:%M:%S'), scenario['id'], changes))
        one = _cell(entry, triples, scenario, design, changes)
        if one['status'] != 'ok':
            log('    it did not end: %s' % one.get('error'))
            bad += 1
        found['scenarios'].append(one)
    with open(PROOF, 'w', encoding='utf-8', newline='\n') as fh:
        json.dump(found, fh, indent=1, sort_keys=True)
        fh.write('\n')
    log('%s  wrote %s' % (time.strftime('%H:%M:%S'), name_of(PROOF)))
    return 1 if bad else 0


def proof():
    if not os.path.isfile(PROOF):
        return {}
    with open(PROOF, encoding='utf-8') as fh:
        return json.load(fh)


def stale(found):
    """The query files that are not those of the record of the proof."""
    held, now = found.get('sources') or {}, sources()
    return sorted(name for name in set(held) | set(now) if held.get(name) != now.get(name))


# --------------------------------------------------------------- the document

def _local(name):
    """A name for a table: a name with a prefix as it is, and the local name
    of an IRI of the case, which is in the namespace of the run."""
    return name.rsplit('#', 1)[-1] if name.startswith('http') else name


def _text(value):
    return str(value).replace('|', '\\|').replace('\n', ' ')


def _number(value):
    return '{:,}'.format(value)


def _ids(text):
    return ', '.join('`%s`' % i for i in text.split()) if text else 'None'


def document():
    """The text of docs/CQ-CIA.md."""
    design, texts, by_hand, found = C.spec(), registry(), catalog(), proof()
    cells = {s['id']: s for s in found.get('scenarios', [])}
    mixed = (design.get('mixed') or {}).get('id')
    lines = [
        '# The competency questions of a change impact analysis (Qual3)', '',
        'Generated by `python tools/gen_cq_cia.py` from `registry.csv`, `process/impact/cia/cia.json`,',
        '`docs/cq-cia-catalog.csv` and `docs/cq-cia-proof.json`. Do not edit this file. Edit its sources, and run',
        'the tool again. `evaluation/cia/README.md` describes the analysis.', '',
        'A scenario is a pair: a change, which is a write, and a question, which is a read. The read',
        '`%s` is the question over all scenarios.' % qid(design['next_cycle']['read']), '',
        '## Part 1: the questions', '',
        '| Scenario | ID | Competency question |', '| --- | --- | --- |']
    for scenario, read in questions(design):
        lines.append('| %s | `%s` | %s |' % ('`%s`' % scenario['id'] if scenario else 'All', read,
                                             _text(texts.get(read, ''))))
    lines += ['', '## Part 2: the change and the rules', '',
              'The change of a scenario changes one item, its target. Then the rules of the groups of the',
              'scenario run with the %d rules of OntoGSN-Main and of the Augmentation.' % len(C.ontogsn_ids()), '',
              '| Scenario | Category | Change | Write | Groups of rules | Rules of the groups |',
              '| --- | --- | --- | --- | --- | --- |']
    for scenario in design['scenarios']:
        change = design['changes'][scenario['change']]
        write = qid(change['query'])
        rules = [rule for group in scenario['interfaces'] for rule in design['interfaces'][group]['rules']]
        lines.append('| `%s` | `%s` | %s | `%s` | %s | %s |' % (
            scenario['id'], scenario['category'], _text(texts.get(write, '')), write,
            ', '.join('`%s`' % g for g in scenario['interfaces']), ', '.join('`%s`' % r for r in rules)))
    lines += ['', '## Part 3: the catalog and the ontologies', '',
              'The column "Catalog" names the questions of the catalog of OntoGSN with the same question or a part',
              'of it (`docs/CQ-GSN.md`). The column "Ontology" names the components of OntoGSN and the domain',
              'ontologies whose terms the read uses.', '',
              '| ID | Catalog | Ontology |', '| --- | --- | --- |']
    notes = []
    for _scenario, read in questions(design):
        row = by_hand.get(read) or {}
        lines.append('| `%s` | %s | %s |' % (read, _ids(row.get('catalog', '')),
                                             ', '.join(ontologies(read + '.rq'))))
        if row.get('note'):
            notes.append('- `%s`: %s' % (read, row['note']))
    if notes:
        lines += [''] + notes
    lines += ['', '## Part 4: the proof', '']
    if not found:
        lines += ['No record of a proof is there. Make it with `python tools/gen_cq_cia.py --proof`.']
        return '\n'.join(lines) + '\n'
    close = found['close']
    lines += [
        'The proof plays the world `%s` under `%s`: %s actions. It closes the audit cycle, which settles %s'
        % (found['world'], found['version'], _number(found['actions']), _number(close['settled'])),
        'triples and %d controls that failed, and leaves %d rows open. The graph has %s triples, and the domain'
        % (close['failed'], close['open'], _number(found['triples'])),
        'data of the world has %s. Each scenario runs once with 1 change, under the rule setting `%s`.'
        % (_number(found['domain_triples']), found['setting']), '',
        'The world has these targets: %s.' % ', '.join('%d of the change `%s`' % (n, name)
                                                        for name, n in found['targets'].items()), '',
        'A question gives no row before the change. The answer of a cell is the set of items that the change',
        'adds to the read of the next cycle. The expected items come from the structure of the argument and of',
        'the domain data (`%s`). An extra item is in the answer and not expected.' % qid(design['expected']['read']),
        'A missing item is expected and not in the answer.', '',
        '| Scenario | Target | Read | Rows before the change | Rows after the analysis | Expected items | Extra '
        '| Missing |', '| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |']
    for scenario in design['scenarios']:
        one = cells.get(scenario['id'])
        read = qid(scenario['question'])
        if not one or one['status'] != 'ok':
            lines.append('| `%s` | | `%s` | | | | | |' % (scenario['id'], read))
            continue
        asked, held = one['question'], one['expected']
        lines.append('| `%s` | `%s` | `%s` | %d | %s | %s | %d | %d |' % (
            scenario['id'], '`, `'.join(_local(t) for t in one['targets']), read, asked['before'], _number(asked['after']),
            _number(held['items']), held['extra'], held['missing']))
    lines += ['', 'The read `%s` answers over all scenarios. It gives rows before a change: the elements of the'
              % qid(design['next_cycle']['read']),
              'pattern that no audit instantiates, the settled issues, and the claims of the controls that failed.',
              'The table gives the rows and the items that a change adds. The mixed scenario enters one change per',
              'software product, of all kinds together.', '',
              '| Scenario | Changes | Rows before the change | Rows that the change adds | Items | Items that the '
              'analysis made | Expected items | Extra | Missing |',
              '| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |']
    for name in [s['id'] for s in design['scenarios']] + ([mixed] if mixed in cells else []):
        one = cells.get(name)
        if not one or one['status'] != 'ok':
            lines.append('| `%s` | | | | | | | | |' % name)
            continue
        work, held = one['next_cycle'], one['expected']
        lines.append('| `%s` | %d | %s | %s | %s | %d | %s | %d | %d |' % (
            name, one['changes_made'], _number(work['before']), _number(work['rows']), _number(work['items']),
            held['made'], _number(held['items']), held['extra'], held['missing']))
    lines += ['', 'The table names the rules that derived a triple after the change, with the number of triples that',
              'each one added.', '', '| Scenario | Rules that derived |', '| --- | --- |']
    for name in [s['id'] for s in design['scenarios']] + ([mixed] if mixed in cells else []):
        one = cells.get(name)
        if one and one['status'] == 'ok':
            lines.append('| `%s` | %s |' % (name, ', '.join('`%s` %d' % pair for pair in one['derived'].items())))
    return '\n'.join(lines) + '\n'


def write_document(check=False):
    text = document()
    current = None
    if os.path.isfile(OUT):
        with open(OUT, encoding='utf-8') as fh:
            current = fh.read()
    if check:
        changed = stale(proof())
        if changed:
            log('%s is older than %s: run python tools/gen_cq_cia.py --proof' % (name_of(PROOF), ', '.join(changed)))
        if current != text:
            log('%s is not current: run python tools/gen_cq_cia.py' % name_of(OUT))
        if changed or current != text:
            return 1
        log('%s is current' % name_of(OUT))
        return 0
    with open(OUT, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(text)
    log('wrote %s' % name_of(OUT))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description='Write docs/CQ-CIA.md, the competency questions of a change impact '
                                             'analysis (Qual3).')
    ap.add_argument('--proof', action='store_true',
                    help='play the world %s, run each scenario once, and write the record of the proof first' % WORLD)
    ap.add_argument('--check', action='store_true', help='compare, and write nothing')
    ap.add_argument('--verbose', action='store_true', help='print a line every 50 actions of the play')
    args = ap.parse_args(argv)
    if args.check:
        return write_document(check=True)
    code = 0
    if args.proof:
        code = prove(args.verbose)
        if code == 2:
            return code
    return write_document() or code


if __name__ == '__main__':
    sys.exit(main())
