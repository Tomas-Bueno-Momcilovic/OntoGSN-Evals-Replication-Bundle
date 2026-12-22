"""Write docs/CQ-AUDIT.md, the competency questions of the audit (Qual2).

    python tools/gen_cq_audit.py            # write docs/CQ-AUDIT.md
    python tools/gen_cq_audit.py --check    # exit 1 if the file is not current
    python tools/gen_cq_audit.py --proof    # play the world n10, and write docs/cq-audit-proof.json first

The document comes from these sources, and from nothing else:

| Part | Source |
| --- | --- |
| The question of a read, the operation of a write | the `text` of its row in `registry.csv` or in a vendored registry |
| The arrows and their reads, the boxes and their writes, the reads of the runner | `process/rsc-audit.json`, the version with the Augmentation (`augmentation`) |
| The names of the boxes | the names of the drawing, `process/drawing/drawing.json` |
| The column "Ontology" | the terms of each query file |
| The columns "Catalog", the notes, and the column "Ontology" of a read whose terms its caller binds | `docs/cq-audit-catalog.csv`, kept by hand |
| The proof | `docs/cq-audit-proof.json`, which `--proof` writes |

`--proof` plays the world `n10` under `sparql`, as the proof of Qual1 does
(`play_proof` of tools/eval_catalog.py). It takes each read that the runner
ran from the log of the play, where the runner counted its rows. No arrow
runs a read of the catalog that the audit only names, so `--proof` runs such
a read over the graph after the load and then after every 25 actions, with
the two ontologies. A parameter of such a read takes its value from that
graph (`evaluation/reasoners/catalog-values.json`).
"""
from __future__ import annotations

import argparse
import csv
import glob
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROCESS = os.path.join(ROOT, 'process')
SPEC = os.path.join(PROCESS, 'rsc-audit.json')
DRAWING = os.path.join(PROCESS, 'drawing', 'drawing.json')
OUT = os.path.join(ROOT, 'docs', 'CQ-AUDIT.md')
CATALOG = os.path.join(ROOT, 'docs', 'cq-audit-catalog.csv')
PROOF = os.path.join(ROOT, 'docs', 'cq-audit-proof.json')
#: The world of the proof, as for Qual1 and Qual3.
WORLD = 'n10'
REGISTRIES = (os.path.join(ROOT, 'registry.csv'),
              os.path.join(ROOT, 'vendor', 'ontogsn', 'ontology', 'queries', 'registry.csv'),
              os.path.join(ROOT, 'vendor', 'ontogsn', 'augmentation', 'queries', 'registry.csv'))
IMPACT = os.path.join(PROCESS, 'impact')
#: the vendored reads of change management, besides the walk of process/impact/
UPSTREAM_CHANGE = ('RQ-AUG-requirement_revised', 'RQ-AUG-system_revised', 'RQ-AUG-context_revised',
                   'RQ-AUG-term_impact', 'RQ-AUG-element_revisions', 'RQ-AUG-revision_diff',
                   'RQ-AUG-artefacts_to_change')

#: Terms of the Augmentation and of the vocabularies it adopts. A query with one of
#: them needs the Augmentation. `dom:` is the domain, and counts for neither.
AUGMENTATION_PREFIXES = ('gsnaug', 'prov', 'dcterms', 'sh')
AUGMENTATION_TERMS = ('schema:url',)
TERM = re.compile(r'(?<![\w<#/:])([A-Za-z][\w-]*):([A-Za-z_][\w-]*)')


def qid(path):
    return os.path.splitext(os.path.basename(path))[0]


def local(path):
    """The file of a registry row. A vendored registry names its files from the root of
    OntoGSN_fortiss, and `vendor/ontogsn/` holds each file at that path."""
    if path.startswith(('ontology/', 'augmentation/')):
        return os.path.join(ROOT, 'vendor', 'ontogsn', path)
    return os.path.join(ROOT, path)


def registry():
    texts, files = {}, {}
    for path in REGISTRIES:
        with open(path, encoding='utf-8', newline='') as fh:
            for row in csv.DictReader(fh):
                texts[row['id']] = row['text']
                files[row['id']] = local(row['file'])
    return texts, files


def resolve(name):
    """The path of a query that the spec names, relative to process/."""
    return os.path.normpath(os.path.join(PROCESS, name))


def terms(path):
    with open(path, encoding='utf-8') as fh:
        body = '\n'.join(line for line in fh if not line.lstrip().upper().startswith('PREFIX'))
    body = re.sub(r'<[^>\s]*>', ' ', body)
    body = re.sub(r'"[^"\n]*"', ' ', body)
    return {'%s:%s' % m.groups() for m in TERM.finditer(body)}


def ontology(path):
    found = terms(path)
    if any(t.split(':')[0] in AUGMENTATION_PREFIXES or t in AUGMENTATION_TERMS for t in found):
        return 'Augmentation'
    return 'OntoGSN'


def labels():
    """The name of each lane and each box of the drawing, by its id."""
    with open(DRAWING, encoding='utf-8') as fh:
        drawing = json.load(fh)
    return {**drawing['lanes'], **drawing['boxes']}


def catalog():
    out = {}
    if os.path.exists(CATALOG):
        with open(CATALOG, encoding='utf-8', newline='') as fh:
            for row in csv.DictReader(fh):
                out[row['id']] = row
    return out


def ids(cell):
    return [x for x in re.findall(r'`([A-Z]{2}-[A-Z]+-[\w]+)`', cell or '')]


def code(names):
    return ', '.join('`%s`' % n for n in names) if names else 'None'


class Audit:
    def __init__(self):
        with open(SPEC, encoding='utf-8') as fh:
            self.spec = json.load(fh)
        self.texts, self.files = registry()
        self.labels = labels()
        self.catalog = catalog()
        self.paths = {}
        steps = self.spec['steps']
        self.arrows = [s for s in steps if 'transfer' in s]
        self.boxes = [s for s in steps if 'activity' in s]
        self.reads = []          # the reads, in the order of the arrows, then of the runner

        def add(name):
            path = resolve(name)
            i = qid(path)
            if not i.startswith('RQ-') or '/domain/' in path.replace(os.sep, '/') and 'registered' not in i:
                return
            self.paths.setdefault(i, path)
            if i not in self.reads:
                self.reads.append(i)
        for a in self.arrows:
            for name in ([a['query']] if a.get('query') else []) + list(a.get('augmentation') or []):
                add(name)
        self.arrow_reads = list(self.reads)
        runner = self.spec['runner']
        self.runner = []         # (id, who)
        for key in ('template', 'lanes'):
            add(runner[key])
            self.runner.append((qid(runner[key]), 'The runner, at the start of a run'))
        for kind in ('instantiated', 'fanout'):
            who = {}
            for b in self.boxes:
                name = (b.get('run') or {}).get(kind)
                if name:
                    path = resolve(name)
                    if '/domain/' in path.replace(os.sep, '/') and 'registered' not in qid(path):
                        continue
                    add(name)
                    who.setdefault(qid(path), []).append(self.box_name(b))
            for i, names in who.items():
                self.runner.append((i, '%s (`%s`)' % (', '.join(dict.fromkeys(names)), kind)))
        self.writes = []         # (id, path), in the order of the boxes
        for b in self.boxes:
            for i, path in self.box_writes(b):
                if i not in [w for w, _ in self.writes]:
                    self.writes.append((i, path))
                    self.paths.setdefault(i, path)

    @staticmethod
    def box_writes(box):
        """The writes of a box: those of the version with OntoGSN alone (`queries`), then
        those that the version with the Augmentation adds (`augmentation`)."""
        out = []
        for name in list(box.get('queries') or []) + list(box.get('augmentation') or []):
            path = resolve(name)
            i = qid(path)
            if i.startswith('WQ-') and i not in [o for o, _ in out]:
                out.append((i, path))
        return out

    def box_name(self, box):
        return self.labels.get(box['activity'], box['step'])

    def question(self, i):
        return self.texts.get(i, '')

    def onto(self, i):
        """The column Ontology: from the terms of the file, unless the catalog file says
        otherwise for a read whose terms the caller binds."""
        fixed = self.catalog.get(i, {}).get('ontology')
        if fixed:
            return fixed
        path = self.paths.get(i) or self.files.get(i)
        return ontology(path)

    # ---- the document

    def table1(self):
        lines = ['| ID | Competency question | Catalog | Ontology |', '| --- | --- | --- | --- |']
        for i in self.reads:
            row = self.catalog.get(i, {})
            lines.append('| `%s` | %s | %s | %s |' % (i, self.question(i), code(row.get('catalog', '').split()),
                                                     self.onto(i)))
        return lines

    def notes(self, ids_):
        rows = [(i, self.catalog[i]['note']) for i in ids_ if self.catalog.get(i, {}).get('note')]
        if not rows:
            return []
        lines = ['| Query | Note |', '| --- | --- |']
        lines += ['| `%s` | %s |' % r for r in rows]
        return lines

    def table2(self):
        lines = ['| Arrow | From, to | Path | Reads |', '| --- | --- | --- | --- |']
        for a in self.arrows:
            names = []
            for name in ([a['query']] if a.get('query') else []) + list(a.get('augmentation') or []):
                i = qid(resolve(name))
                if i not in names:
                    names.append(i)
            lines.append('| `%s` | %s to %s | %s | %s |' % (a['step'], a['from'], a['to'], a.get('path', ''),
                                                          code(names)))
        return lines

    def table3(self):
        lines = ['| ID | Who runs it |', '| --- | --- |']
        lines += ['| `%s` | %s |' % r for r in self.runner]
        return lines

    def operations(self):
        groups = {}
        for i, _ in self.writes:
            groups.setdefault(self.question(i), []).append(i)
        return groups

    def table4(self):
        lines = ['| Queries | Operation | Catalog: operation | Catalog: makes answerable | Ontology |',
                 '| --- | --- | --- | --- | --- |']
        for text, members in self.operations().items():
            row = self.catalog.get(members[0], {})
            ont = 'Augmentation' if any(self.onto(m) == 'Augmentation' for m in members) else 'OntoGSN'
            lines.append('| %s | %s | %s | %s | %s |' % (code(sorted(members)), text,
                                                         code(row.get('catalog', '').split()),
                                                         code(row.get('answerable', '').split()), ont))
        return lines

    def table5(self):
        seen, order = {}, []
        for b in self.boxes:
            name = self.box_name(b)
            names = tuple(i for i, _ in self.box_writes(b))
            key = (name, names)
            if key not in seen:
                seen[key] = 0
                order.append((key, b))
            seen[key] += 1
        lines = ['| Box | Query |', '| --- | --- |']
        for (name, names), b in order:
            title = name + (' (%d boxes)' % seen[(name, names)] if seen[(name, names)] > 1 else '')
            own = [qid(resolve(n)) for n in (b.get('queries') or [])]
            first = True
            if not own:
                lines.append('| %s | - |' % title)
                first = False
            for n in names:
                lines.append('| %s | `%s` |' % (title if first else '', n))
                first = False
        return lines

    def change(self):
        lines = ['| ID | Question | Catalog | Ontology |', '| --- | --- | --- | --- |']
        walk = sorted(qid(p) for p in glob.glob(os.path.join(IMPACT, 'RQ-CM-*.rq')))
        for i in walk:
            self.paths.setdefault(i, os.path.join(IMPACT, i + '.rq'))
            row = self.catalog.get(i, {})
            lines.append('| `%s` | %s | %s | %s |' % (i, self.question(i), code(row.get('catalog', '').split()),
                                                     self.onto(i)))
        for i in UPSTREAM_CHANGE:
            lines.append('| `%s` | %s | `%s` | %s |' % (i, self.question(i), i, self.onto(i)))
        return walk, lines

    def proof_table(self, proof):
        lines = ['| Read | Where it ran | Runs or states with rows | Rows at the end | First step with rows |',
                 '| --- | --- | --- | --- | --- |']
        for i in self.reads + [r for r in UPSTREAM_CHANGE if r not in self.reads]:
            p = proof.get(i)
            if p is None:
                lines.append('| `%s` | not played | | | |' % i)
            elif p['where'] == 'log':
                lines.append('| `%s` | the runner, on the arrows of the play | %d of %d runs | %s | %s |' % (
                    i, p['with_rows'], p['runs'], p['last_rows'], p['first'] or 'none'))
            else:
                first = 'none' if p['first'] is None else ('the load' if p['first'] == 0
                                                          else 'after %d actions' % p['first'])
                last = 'no value' if p['last_rows'] is None else '%d' % p['last_rows']
                lines.append('| `%s` | over the states of the play | %d of %d states | %s | %s |' % (
                    i, p['with_rows'], p['runs'], last, first))
        return lines

    def document(self):
        record = {}
        if os.path.exists(PROOF):
            with open(PROOF, encoding='utf-8') as fh:
                record = json.load(fh)
        proof = record.get('reads') or {}
        ops = self.operations()
        onto_reads = sum(1 for i in self.reads if self.onto(i) == 'OntoGSN')
        onto_ops = sum(1 for m in ops.values() if all(self.onto(x) == 'OntoGSN' for x in m))
        walk, change = self.change()
        not_played = [i for i in self.reads if i not in proof]
        out = [
            '# Competency questions of the audit',
            '',
            'Generated by `python tools/gen_cq_audit.py` from the registries, `process/rsc-audit.json`,',
            'the drawing and `docs/cq-audit-catalog.csv`. Do not edit this file. Edit its sources, and run',
            'the tool again. The ontology is OntoGSN %s with the Augmentation %s (`vendor/ontogsn/`).' % self.versions(),
            '',
            '## How to read the list',
            '',
            'The audit has two kinds of queries.',
            '',
            '1. A read (i.e., SELECT) query answers a question over the case. They are listed by their IDs, `RQ-...`.',
            '2. A write (i.e., INSERT, DELETE, or CONSTRUCT) query changes the case, and shows that some system can '
            'record the audit outcome in the ontology. They are listed by their IDs, `WQ-...`, under the operation '
            'that they record.',
            '',
            'Notes:',
            '',
            '- The column "Catalog" names the CQs of OntoGSN_fortiss with the same question or a part of it. The '
            'catalog is the two registries of OntoGSN, `vendor/ontogsn/ontology/queries/registry.csv` and '
            '`vendor/ontogsn/augmentation/queries/registry.csv`. `RQ-GSN-` and `WQ-GSN-` are the reads and writes of '
            'OntoGSN, and `RQ-AUG-` are the reads of the Augmentation. "None" means that the catalog has no such '
            'question.',
            '- The column "Ontology" comes from the terms of the query file. "Augmentation" means that the query '
            'uses a term of the Augmentation, or of PROV, Dublin Core, SHACL or `schema:url`, which the '
            'Augmentation adopts. "OntoGSN" means that OntoGSN alone has every term. The audit keeps no key of '
            'its own in the case, so no row depends on a hub key.',
            '- Domain ontology (`dom:`) queries are not included, apart from the reads of the runner that read '
            'the case and the domain together (`process/INTERFACES.md`).',
            '',
            '## Part 1: the read queries (the competency questions)',
            '',
            'There are %d reads. OntoGSN alone answers %d of them, and the' % (len(self.reads), onto_reads),
            'Augmentation answers %d.' % (len(self.reads) - onto_reads),
            '',
            '### Table 1: the reads',
            '',
        ] + self.table1()
        notes = self.notes(self.reads)
        if notes:
            out += ['', 'Notes on table 1:', ''] + notes
        out += ['', '### Table 2: the reads of each arrow', ''] + self.table2()
        out += ['', '### Table 3: the reads of the runner', ''] + self.table3()
        out += [
            '', '## Part 2: the write queries (operations)', '',
            'There are %d operations over the %d write queries of the boxes.' % (len(ops), len(self.writes)),
            'OntoGSN alone records %d of them, and the Augmentation records %d.' % (onto_ops, len(ops) - onto_ops),
            'Several queries can record one operation. For example, each `WQ-RSC-*_link` query links the copies',
            'of one branch, and all of them record the same operation. Table 5 names the queries of each box,',
            'and Table 4 gives the operation of each query.',
            '',
            'The column "Catalog" names two kinds of CQ. "Operation" names the writes of the catalog (`WQ-GSN-`)',
            'that do the same kind of change. "Makes answerable" names the reads of the catalog that find what',
            'the operation recorded.',
            '', '### Table 4: the operations', '',
        ] + self.table4()
        notes = self.notes([w for w, _ in self.writes])
        if notes:
            out += ['', 'Notes on table 4:', ''] + notes
        out += [
            '', '### Table 5: the write queries of each box', '',
            'Boxes that the drawing repeats run the same queries, so the table names them once. A dash in the',
            'column "Query" means that OntoGSN alone has no query for the box. The field `missing` of the step',
            'in the spec says why.', '',
        ] + self.table5()
        out += [
            '', '## Part 3: change management', '',
            'A change of the domain or of the case reaches the claims that rest on it. The walk of the hub',
            '(`process/impact/`, %d reads) follows the argument from an artefact up to the top goals, and down' % len(walk),
            'from an element to its artefacts. Nothing runs the walk: the change impact analysis of',
            '`process/impact/cia/` has reads of its own (`evaluation/cia/README.md`). The vendored reads of the',
            'Augmentation answer the questions of a changed requirement, system, context, domain term, element',
            'or artefact, and Part 4 runs them.', '',
        ] + change
        notes = self.notes(walk)
        if notes:
            out += ['', 'Notes on part 3:', ''] + notes
        out += ['', '## Part 4: the proof over the world `%s`' % WORLD, '']
        if not record:
            out += ['No record of a proof is there. `python tools/gen_cq_audit.py --proof` plays the world `%s`' % WORLD,
                    'and writes it (`docs/cq-audit-proof.json`).']
            return '\n'.join(out) + '\n'
        out += [
            'Each read ran in a play of the world `%s` under `%s`, which has %s actions. The runner ran the'
            % (record['world'], record['version'], '{:,}'.format(record['actions'])),
            'reads of the audit on the arrows of the play and counted their rows in its log. No arrow runs a read',
            'of the catalog that the audit only names. Such a read ran over the graph after the load and then after',
            'every %d actions, with a value from that graph for each parameter. %s' % (
                record['every'], 'A read that is not played lies on an arrow that this play does not take.'
                if not_played else 'The play ran each read of the audit.'),
            '`python tools/gen_cq_audit.py --proof` plays the world again (`docs/cq-audit-proof.json`).', '',
        ] + self.proof_table(proof)
        return '\n'.join(out) + '\n'

    def versions(self):
        text = open(os.path.join(ROOT, 'vendor', 'ontogsn', 'ontology', 'ontogsn-main.ttl'), encoding='utf-8').read()
        aug = open(os.path.join(ROOT, 'vendor', 'ontogsn', 'augmentation', 'ontogsn-augmentation.ttl'),
                   encoding='utf-8').read()
        return (re.search(r'owl:versionInfo "([^"]+)"', text).group(1),
                re.search(r'owl:versionInfo "([^"]+)"', aug).group(1))


def run_proof(audit, verbose=False):
    """Play the world of the proof, and write the record of the proof.
    Returns False when the world or a read of the catalog is missing."""
    sys.path.insert(0, os.path.join(ROOT, 'tools'))
    import eval_audit as A
    import eval_catalog as K
    worlds = A.worlds_of([WORLD])
    if worlds is None:
        return False
    world = worlds[0]
    known = {q['id']: q for q in K.of_kind(K.catalog(), 'read')}
    upstream = [i for i in dict.fromkeys(audit.reads + list(UPSTREAM_CHANGE)) if i.startswith(('RQ-GSN-', 'RQ-AUG-'))]
    missing = [i for i in upstream if i not in known]
    if missing:
        print('no read of the catalog for: %s' % ', '.join(missing))
        return False
    print('the play of %s under %s' % (WORLD, A.VERSIONS[0]), flush=True)
    entries = []
    _triples, states, _rules, actions = K.play_proof(world, [known[i] for i in upstream], K.values(), verbose, entries)
    reads = {}
    for e in entries:
        for f, q in (e.get('queries') or {}).items():
            i = qid(f)
            if not i.startswith('RQ-'):
                continue
            p = reads.setdefault(i, {'where': 'log', 'runs': 0, 'with_rows': 0, 'last_rows': 0, 'first': None})
            p['runs'] += q['runs']
            p['with_rows'] += 1 if q['rows'] else 0
            p['last_rows'] = q['rows']
            if q['rows'] and not p['first']:
                p['first'] = e.get('step') or e.get('what') or ''
    for i in upstream:
        if i not in reads:
            s = states[i]
            reads[i] = {'where': 'states', 'runs': s['states'], 'with_rows': s['with_rows'],
                        'last_rows': s['end_rows'], 'first': s['first'], 'without_values': s['without_values']}
    found = {'world': WORLD, 'call': world.get('call'), 'sha256': world.get('sha256'), 'version': A.VERSIONS[0],
             'database': A.database(), 'actions': actions, 'every': K.EVERY, 'reads': reads}
    with open(PROOF, 'w', encoding='utf-8', newline='\n') as fh:
        json.dump(found, fh, indent=1, sort_keys=True)
        fh.write('\n')
    print('wrote docs/cq-audit-proof.json: %d reads, %d actions' % (len(reads), actions))
    return True


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('--check', action='store_true', help='exit 1 if docs/CQ-AUDIT.md is not current')
    ap.add_argument('--proof', action='store_true', help='play the world n10, and write the record of the proof first')
    ap.add_argument('--verbose', action='store_true', help='print a line at each sampled state of the play')
    args = ap.parse_args()
    audit = Audit()
    missing = [i for i in audit.reads + [w for w, _ in audit.writes] if i not in audit.texts]
    if missing:
        sys.exit('no registry row for: %s' % ', '.join(missing))
    if args.proof and not run_proof(audit, args.verbose):
        return 2
    text = audit.document()
    if args.check:
        current = open(OUT, encoding='utf-8').read() if os.path.exists(OUT) else ''
        if current != text:
            print('docs/CQ-AUDIT.md is not current: run python tools/gen_cq_audit.py')
            return 1
        print('docs/CQ-AUDIT.md is current')
        return 0
    with open(OUT, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(text)
    print('wrote docs/CQ-AUDIT.md: %d reads, %d writes' % (len(audit.reads), len(audit.writes)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
