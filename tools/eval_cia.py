#!/usr/bin/env python3
"""
eval_cia.py -- Quant3: the change impact analysis
(CIA) over the graph at the end of an audit, through the domain ontology.

    python tools/eval_cia.py inputs                     take the graph at the end of the play of each world, and write the input graphs
    python tools/eval_cia.py inputs --domain            make the domain data of the synthetic worlds again
    python tools/eval_cia.py check                      every scenario once over one world: does it end and derive?
    python tools/eval_cia.py check --world n5 --changes 1,5   the same over another world, at two numbers of changes
    python tools/eval_cia.py run                        measure the cells of the series, and write a result folder
    python tools/eval_cia.py run --settings analysis    the same, with the rules of the analysis alone
    python tools/eval_cia.py run --changes 1,2,5        each scenario at these numbers of changes, and not the series
    python tools/eval_cia.py run --out <folder>         go on in a result folder: the cells that it lacks
    python tools/eval_cia.py run --counts               a diagnosis: what each rule derived, and no measurement
    python tools/eval_cia.py report <folder>            print the tables of a result folder
    python tools/eval_cia.py report <folder> --audit <folder>   the share of the play against this folder of the audit

`python tools/plot_cia.py <folder>` draws the time of the analysis against
the size of the graph.

The question: what does a change in an organization mean for its assurance
case, and for the organization through the case? `process/impact/cia/cia.json`
holds the design as data: the domain ontologies, the changes, the groups of
rules, the rules of OntoGSN that run beside them, and the scenarios. A
scenario is in one of two categories:

| Category | Where it starts | The impact |
| --- | --- | --- |
| `domain_to_case` | A change in Azure DevOps, in the organization or in a domain ontology | On the assurance case |
| `case_to_domain` | A state of the assurance case, whatever its cause | On the organization |

The rules of a scenario are the rules of its groups (`RL-CM-`, in
process/impact/cia/, `interfaces` of the spec) and every rule of OntoGSN and
of the Augmentation. A cell runs under one of two rule settings (`settings`
of the spec): `all` runs these rules, and `analysis` the rules of the groups
alone, the rules that connect the domain. The difference between the times
of the two settings is the cost of the rules of OntoGSN and of the
Augmentation. The impact under `analysis` is not complete, so the report
compares its times and not its impact. A rule `RL-CM-` crosses between a domain ontology and
the argument. From the domain to the argument, it goes through an artefact
of the case that was derived from an item of the domain. The steps in the
argument alone are rules of OntoGSN: `RL-GSN-context_scope` and
`RL-GSN-context_scope_inheritance` state the scope of each context
(`gsn:inScopeOf`), and the group `validity_propagation` of the Augmentation
carries `gsn:valid false` through the argument. Each rule has a SPARQL form and a SWRL form
(tools/gen_impact_rules.py), and the two versions of the evaluation are the
two engines of tools/ac/rules.py:

| Version | What runs |
| --- | --- |
| `sparql` | Every rule as a SPARQL update, in the store |
| `swrl` | Every rule as a SWRL rule, in the reasoners of the spec (`ontogsn`, `reasoners`): Openllet, and the SWRLAPI with Drools for a rule that Openllet does not run. A cell names a rule that none of them runs. The rules that the audit guards (`rules.guarded` of `process/rsc-audit.json`) run behind the same guard |

The domain ontologies are those of an organization, and not of the audit:
Azure DevOps (`ado:`) and the organization itself (`nf:`), in world/kg/.
`attach` of the spec names the writes that link the case to their data. The
root of a world holds its data (tools/gen_world.py): one structure per
software product, with random content. It is the part of the domain
ontology that a change enters, under the criteria of the world. `inputs`
adds the links of the input graph to it (tools/gen_cia_domain.py).

A cell has two sizes (`scale` of the spec). The world gives the size of the
graph. The number of changes is the number of items that the change of the
scenario changes: its targets, such as a control, an excerpt, a main branch,
a policy of a project or the goal of a product. A read lists the targets of
each change in a world. A cell with k changes draws k of them with the seed
of the spec (`scale`, `seed`), enters one write per target, and runs the
analysis once. Both versions get the same targets in a pass, and each pass
has its own draw. A caller of `cell` can name the target of each change of
the scenario (`fixed`). Then the cell draws nothing.

The mixed scenario (`mixed` of the spec) is the closest to a year of
changes and then one analysis. Its cell draws its k targets from the
targets of the changes of all scenarios together, enters them, and runs the
rules of the groups of all scenarios once.

Without `--changes`, an evaluation run takes the cells of the series
(`scale`, `series` of the spec), and not the full grid: each scenario with
1 change and with n changes over a world of size n (one change per software
product, the number after `--n` of the call of the world), and the mixed
cell with n changes over each world. With `--changes`, each scenario and
the mixed cell run over a world at each of these numbers that the world
has targets for.

Each scenario names its question (`question` of the scenario): a read that
answers the competency question of the scenario over the graph after the
analysis. `check` runs it before the change and after the analysis. Before
the change it gives no row, and after the analysis it gives the answer.

Under `swrl`, each Java reasoner gets the heap limit of every evaluation
(`HEAP` of tools/ac/rules.py). The SWRLAPI holds one fact per pair of
individuals, so it fills the default heap of Java over the largest world.

The dataset is the worlds of the audit evaluation (tools/eval_audit.py),
each played to its end, with the audit cycle closed: the input of a cell is
the graph of a complete audit with its domain, at the end of the cycle and
before the next one. `inputs` takes the graph at the end of the play of
each world under `sparql` from the newest result folder of the audit
evaluation that holds it (`end_of` of tools/eval_audit.py). It plays a
world only when no folder holds its graph. Then it closes the cycle
(`close` of the spec), and writes the graph and a manifest. An
issue of an audit puts its target in doubt, and no rule takes the doubt
back when the issue gets its outcome. A resolution leaves `gsn:valid
false` on the claim of its control in the same way. The close removes both.
A control that failed has an issue with the outcome `declined` or
`infeasible`, and a rule of the Augmentation defeats its claim while the
issue is raised against it. The close settles it: the issue names the claim
with `dom:settledAgainst`, and the claim loses its defeat (`close.failed`
of the manifest counts these claims). The close finds the claim also by the
challenge of the issue, because the process moves an infeasible issue to an
archive copy of the claim. The next cycle audits the control
again. A world with a failed control has fewer targets of some changes than
software products, because the claim of a control without evidence rests on
no file. Its cell of the series with n changes takes each target that is
there, and its record holds that number (`changes_made`).
Then
`inputs` runs the rules and reads what is still open: a clean input has
nothing open (`close.open` of the manifest is 0).
The names in a graph that come from random numbers differ between two
plays, so the manifest holds a hash of the graph with every UUID as the
word UUID. The manifest row of a world also holds its domain data, when
`inputs` made it (`domain`), and the number of targets of each change
(`targets`).

A cell is one scenario over one world under one version and one rule
setting, with one number of changes:

1. A new store gets the input graph, the data of the domain ontologies of
   its world, and the links between the case and the domain (`attach` of
   the spec): what an audit does not write. The cell counts the elements of
   the case in this graph.
2. The baseline: the rules run over the whole graph until nothing changes.
   What they derive follows from the audit, and not from a change.
3. The change: the write of the scenario, once per target.
4. The analysis: the rules run until nothing changes. All rules of the
   scenario run under both versions: in rounds under `sparql`, each rule
   once per round, and in the passes of the reasoners under `swrl`
   (tools/ac/rules.py, `apply`).
5. The impact is what step 4 added to the graph and removed from it. The
   work of the next cycle is what the read `next_cycle` of the spec
   returns after step 4 and not after step 2.

What a cell records: the times of the baseline and of the analysis (the
whole step, and the part of the rules), the triples of the change, the
impact by property and kind of element, and for `sparql` the rounds and
the time per rule, apart for the rules of the interfaces and for the rules
of OntoGSN. A measured cell compares the graph once per round, so it does
not say what each rule derived. `run --counts` and `check` compare after
each rule and say it (`counts` of a record): the impact is the same, and
the times are not those of a measurement.
The added triples of the impact are compared with the first cell of the
scenario, the world, the number of changes and the rule setting under the
first version of `--versions`.

A result folder, `evaluation/cia/<UTC time>-run/`, holds:

    environment.json   the machine, the versions of the software, the options
    inputs.json        the manifest rows of the inputs that the evaluation run used
    cells.jsonl        one record per cell, written when the cell ends
    impacts/           per scenario, world, number of changes, pass and rule setting, the impact of the reference cell, and each impact that differs

`report` reads these files and starts nothing. It reads the plays of the
audit evaluation too, for the share of the analysis in the play of the
audit of the same world: the newest result folder under evaluation/audit/
with a play of each world and version of the folder, or the folder of
`--audit`.

Before an evaluation run: close other heavy programs, and do not edit the
code under tools/ while the evaluation run goes. The version `swrl` needs a
JDK 11 or newer.
"""

from __future__ import annotations

import argparse
import glob
import hashlib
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

import random  # noqa: E402

import rdflib  # noqa: E402

import eval_audit as A  # noqa: E402
import eval_databases as D  # noqa: E402
import gen_cia_domain  # noqa: E402
from ac import loader, play, rules as R, runner, stores, timing  # noqa: E402
from reasoners import records  # noqa: E402

#: Where the result folders, the manifest and the input graphs are. Git
#: tracks the results and the manifest, and not the graphs.
RESULTS = os.path.join(ROOT, 'evaluation', 'cia')
INPUTS = os.path.join(RESULTS, 'inputs')
MANIFEST = 'inputs.json'
IMPACT = os.path.join(ROOT, 'process', 'impact', 'cia')
SPEC = os.path.join(IMPACT, 'cia.json')
VERSIONS = ('sparql', 'swrl')
#: The world of the worst case. Its play takes hours. So without a named
#: world, `inputs` makes its input only when a folder of the audit
#: evaluation holds its graph.
WORST = 'worst'
#: The worlds of an evaluation run when none is named: those of the audit
#: evaluation, and the worst case when its input is there.
RUN_WORLDS = A.RUN_WORLDS + (WORST,)
#: The world of `check` when none is named: the smallest world.
CHECK_WORLD = A.RUN_WORLDS[0]
#: The worlds of `inputs` when none is named, with the worst case when a
#: folder of the audit evaluation holds its graph (`input_worlds`).
INPUT_WORLDS = A.RUN_WORLDS
REPEAT = 3
#: The most rounds of the SPARQL rules in one step.
ROUNDS = 30
CELLS = 'cells.jsonl'

GSN = 'https://w3id.org/OntoGSN/ontology#'
GSNAUG = 'https://w3id.org/OntoGSN/augmentation#'
DOM = 'https://w3id.org/OntoGSN/example/audit-domain#'
ADO = 'https://w3id.org/OntoGSN/example/n-financials/ado#'
NF = 'https://w3id.org/OntoGSN/example/n-financials/nf#'
SHORT = ((GSN, 'gsn:'), (GSNAUG, 'gsnaug:'), (DOM, 'dom:'), (ADO, 'ado:'), (NF, 'nf:'),
         ('http://www.w3.org/1999/02/22-rdf-syntax-ns#', 'rdf:'), ('http://www.w3.org/ns/prov#', 'prov:'),
         ('http://www.w3.org/ns/shacl#', 'sh:'), ('http://schema.org/', 'schema:'),
         ('http://www.w3.org/2002/07/owl#', 'owl:'))
#: The kind of an element in the report: the first of these types that it has.
KINDS = [GSNAUG + 'Issue'] + \
        [ADO + n for n in ('ADOPullRequest', 'ADOPolicy', 'ADOBranch', 'ADOVote', 'ADOProject')] + \
        [NF + n for n in ('Operation', 'Licence', 'BusinessProcess', 'Control', 'Procedure', 'Excerpt', 'File')] + \
        [GSN + n for n in ('Relationship', 'Solution', 'Goal', 'Context', 'Strategy', 'Justification', 'Assumption')] + \
        [GSNAUG + 'Mechanism', GSNAUG + 'ArtefactPart', GSN + 'Artefact']
#: The elements of the case: the subjects of these types. A cell counts them
#: at its start, for the share of the next cycle.
CASE_KINDS = frozenset(GSN + n for n in ('Goal', 'Strategy', 'Solution', 'Context', 'Assumption', 'Justification'))
#: The rule setting with every rule: the setting of a cell that names none.
ALL = 'all'
#: The series of the cells of an evaluation run without --changes, in the
#: order of the report: (the name in a record and in the code, the name in
#: a table).
SERIES = (('per_product', 'one change per product'), ('one', 'one change'), ('mixed', 'mixed'))


def log(text):
    print(text, flush=True)


def short(term):
    text = str(term)
    for space, prefix in SHORT:
        if text.startswith(space):
            return prefix + text[len(space):]
    return text


# ------------------------------------------------------------------ the spec

def read(name):
    with open(os.path.join(IMPACT, name), encoding='utf-8') as fh:
        return fh.read()


def spec():
    with open(SPEC, encoding='utf-8') as fh:
        return json.load(fh)


_OWN = {}


def own_rules(engine):
    """The rules of process/impact/cia/ under an engine, as {id: Rule}. The SWRL
    form of a rule is the `swrl:Imp` with the label that the SPARQL file
    names (`# name:`)."""
    if not _OWN:
        from reasoners import prepare
        sparql = {}
        for path in sorted(glob.glob(os.path.join(IMPACT, 'RL-CM-*.rq'))):
            with open(path, encoding='utf-8') as fh:
                text = fh.read()
            rid = os.path.splitext(os.path.basename(path))[0]
            name = dict(R.HEADER.findall(text)).get('name', '')
            sparql[rid] = R.Rule(rid, name, 'sparql', text=text, source=path)
        path = os.path.join(ROOT, *spec()['swrl'].split('/'))
        graph = rdflib.Graph()
        graph.parse(path)
        ids = {rule.name: rid for rid, rule in sparql.items()}
        swrl = {}
        for found in prepare.rules(graph):
            if found.label not in ids:
                raise R.RuleError('the SWRL rule %r of %s has no SPARQL twin' % (found.label, spec()['swrl']))
            swrl[ids[found.label]] = R.Rule(ids[found.label], found.label, 'swrl', body=found.body,
                                            head=found.head, source=path)
            # A rule that makes a node takes the name of the node from its SPARQL twin.
            swrl[ids[found.label]].twin = sparql[ids[found.label]].text
        lacking = sorted(set(sparql) - set(swrl))
        if lacking:
            raise R.RuleError('a rule of process/impact/cia/ has no SWRL twin: %s' % ', '.join(lacking))
        _OWN.update(sparql=sparql, swrl=swrl)
        # The reasoners get the SWRL rules and the declarations of the domain terms.
        R.add_swrl_sources([path] + [os.path.join(ROOT, *p.split('/')) for p in spec()['domain']])
    return _OWN[engine]


def ontogsn_ids():
    """The ids of the rules of OntoGSN and of the Augmentation that have both
    forms, in the order of the vendored registries."""
    swrl = R.swrl_rules()
    return [rid for rid in R.sparql_rules() if rid in swrl]


_RUNS = {}


def settings(design=None):
    """{the name of a rule setting of the spec: whether a cell under it runs
    the rules of OntoGSN and of the Augmentation}, in the order of the spec."""
    design = design or spec()
    return {name: bool(value['ontogsn']) for name, value in design['settings'].items()}


def scenario_rules(scenario, engine, design=None, setting=ALL):
    """(the rules of a scenario in their order, the ids of the rules of its
    interfaces, the ids of the rules that the version leaves out). The rules
    of the interfaces come first. Under a rule setting with `ontogsn` (the
    setting `all`), every rule of OntoGSN and of the Augmentation follows.
    Under the setting `analysis` no such rule runs.

    Under `swrl`, a rule runs when a reasoner of the spec (`ontogsn`,
    `reasoners`) runs it beside the others. `assign` of tools/ac/rules.py
    decides that. The spec names both reasoners of the runner, so no rule
    is left out. With fewer reasoners in the spec, the others take the
    rest, and the version leaves these rules out. A rule of an interface
    that is left out is a RuleError."""
    design = design or spec()
    known = settings(design)
    if setting not in known:
        raise R.RuleError('not a rule setting: %s. The spec has %s' % (setting, ', '.join(known)))
    own = own_rules(engine)
    mine = [rid for name in scenario['interfaces'] for rid in design['interfaces'][name]['rules']]
    unknown = [rid for rid in mine if rid not in own]
    if unknown:
        raise R.RuleError('no rule of process/impact/cia/ has the id %s' % ', '.join(unknown))
    rules = [own[rid] for rid in mine] + (R.select(ontogsn_ids(), engine) if known[setting] else [])
    if engine != 'swrl':
        return rules, mine, []
    names = tuple(design['ontogsn']['reasoners'])
    key = (tuple(r.id for r in rules), names)
    if key not in _RUNS:
        order = names + tuple(n for n in R.REASONERS if n not in names)
        _RUNS[key] = {r.id for name, part in R.assign(rules, order) if name in names for r in part}
    left = [r.id for r in rules if r.id not in _RUNS[key]]
    lost = [rid for rid in left if rid in mine]
    if lost:
        raise R.RuleError('the reasoners %s do not run a rule of an interface: %s' % (', '.join(names),
                                                                                    ', '.join(lost)))
    return [r for r in rules if r.id in _RUNS[key]], mine, left


_DATA = {}


def set_domain(world, triples):
    """Give the domain data of a world, for a caller that holds it: a cell
    over the world takes these triples, and not a file of `inputs`."""
    _DATA[world] = set(triples)


def attached(entry, design=None):
    """The triples of the domain data of a world, or None when the world has
    none: the triples that a caller gave (`set_domain`), or the file that
    `inputs` made for the world (`domain` of its manifest row)."""
    world = entry['world']
    if world not in _DATA:
        data = read_domain(entry)
        if data is None:
            return None
        _DATA[world] = data
    return _DATA[world]


def run_worlds(design=None):
    """The worlds that an evaluation run takes when none is named: those with
    the domain data that `inputs` made."""
    made = {e['world'] for e in manifest()['inputs'] if e.get('domain')}
    return [name for name in RUN_WORLDS if name in made]


def attach(part, entry, triples, design):
    """Add the domain data of a world to a part, and the links between the
    case and the domain. Returns the triples that each step added."""
    data = attached(entry, design)
    if data is None:
        raise R.RuleError('the world %s has no data of a domain ontology. Make it with: python tools/eval_cia.py '
                          'inputs' % entry['world'])
    part.add(data)
    out = {'data': len(set(part.triples())) - len(triples)}
    for query in design['attach']['writes']:
        more, _less = part.update(read(query))
        out[os.path.splitext(query)[0]] = len(more)
    return out


def targets(part, design=None):
    """{a change of the spec: the items that it can change, in the order of
    their names}. The read is `scale`, `read` of the spec. A cell with k
    changes draws k of them (`draw`)."""
    design = design or spec()
    _columns, rows = part.select(read(design['scale']['read']))
    out = {name: [] for name in design['changes']}
    for row in rows:
        out.setdefault(str(row[0]), []).append(row[1])
    return {name: sorted(set(found), key=str) for name, found in out.items()}


def mixed_scenario(design=None):
    """The mixed scenario (`mixed` of the spec) as a scenario, or None: the
    changes of all scenarios (`changes`), and the groups of rules of all
    scenarios. It names no question."""
    design = design or spec()
    info = design.get('mixed')
    if not info:
        return None
    return {'id': info['id'], 'category': info['category'],
            'changes': list(dict.fromkeys(s['change'] for s in design['scenarios'])),
            'interfaces': list(dict.fromkeys(g for s in design['scenarios'] for g in s['interfaces']))}


def changes_of(scenario):
    """The changes of a scenario: its change, or those of the mixed scenario."""
    return list(scenario['changes']) if 'changes' in scenario else [scenario['change']]


def size(entry):
    """The size n of a world: the number of its software products (`size` of
    its manifest row), or None when the row holds none."""
    return entry.get('size')


def levels(entry, scenario, design=None, wanted=()):
    """The numbers of changes of a scenario over a world. With `wanted`,
    these numbers that the world has targets for. Without, the series
    (`scale`, `series` of the spec): over a world of size n, 1 and n for a
    scenario, and n for the mixed scenario, when the world has a target."""
    design = design or spec()
    have = sum((entry.get('targets') or {}).get(name, 0) for name in changes_of(scenario))
    n = size(entry)
    if wanted:
        found = list(wanted)
    elif 'changes' in scenario:
        found = [n] if n else []
    else:
        found = sorted({1, n}) if n else [1]
    if wanted:
        return [k for k in found if k <= have]
    # A world with a failed control has fewer targets of some changes than
    # software products. Its cell of the series with n changes stays, and
    # changes each target that is there (`changes_made` of the record).
    return [k for k in found if have]


def series_of(world, scenario, changes, n, design=None):
    """The series of a cell (`SERIES`), from its world, the id of its
    scenario, its number of changes and the size n of its world. A cell
    over a world of size 1 is in two series. A cell off the series, such as
    a cell of `run --changes 2`, is in none."""
    design = design or spec()
    mixed = scenario == (design.get('mixed') or {}).get('id')
    if mixed:
        return ['mixed'] if n and changes == n else []
    return [name for name, holds in (('per_product', n and changes == n), ('one', changes == 1)) if holds]


def draw(found, changes, change, design=None, turn=1):
    """(the targets of a cell, the seed of the draw): `changes` of the
    targets of a change, in the order of their names. The seed holds the
    seed of the spec (`scale`, `seed`), the change, the number of changes
    and the number of the pass. So both versions get the same targets in a
    pass, and another pass gets another draw."""
    design = design or spec()
    seed = '%s|%s|%d|%d' % (design['scale'].get('seed', 1), change, changes, turn)
    chosen = random.Random(seed).sample(sorted(found, key=str), changes)
    return sorted(chosen, key=str), seed


def pick_cell(entry, scenario, found, changes, design=None, turn=1, fixed=None):
    """(the targets of a cell as pairs (change, target), the seed of the
    draw). `found` holds the targets of each change of the world
    (`targets`). With `fixed`, {a change: its target}, the cell takes the
    target of each change of the scenario and draws nothing, and its seed is
    the word `fixed`. A change without a target in `fixed`, or a target that
    is no target of the change in the world, is a RuleError. Without `fixed`,
    a scenario with one change draws its targets with `draw`, and the mixed
    scenario draws its targets from the targets of all its changes together,
    with the seed of the spec, the id of the scenario, the number of changes
    and the pass."""
    design = design or spec()
    names = changes_of(scenario)
    if fixed is not None:
        out = []
        for name in names:
            if not fixed.get(name):
                raise R.RuleError('the caller names no target of the change %s' % name)
            target = rdflib.URIRef(fixed[name])
            if target not in set(found[name]):
                raise R.RuleError('the target %s is not a target of the change %s in the world %s'
                                  % (short(target), name, entry['world']))
            out.append((name, target))
        return out, 'fixed'
    if len(names) == 1 and 'changes' not in scenario:
        chosen, seed = draw(found[names[0]], changes, names[0], design, turn)
        return [(names[0], target) for target in chosen], seed
    pool = [(name, target) for name in names for target in found[name]]
    seed = '%s|%s|%d|%d' % (design['scale'].get('seed', 1), scenario['id'], changes, turn)
    chosen = random.Random(seed).sample(pool, changes)
    return sorted(chosen, key=lambda pair: (names.index(pair[0]), str(pair[1]))), seed


def _values(change):
    """The fixed values of the write of a change, as terms."""
    fixed = {}
    for name, value in (change.get('values') or {}).items():
        if name == 'time':
            fixed[name] = rdflib.Literal(value, datatype=rdflib.XSD.dateTime)
        elif str(value).startswith(('http://', 'https://')):
            fixed[name] = rdflib.URIRef(value)
        else:
            fixed[name] = rdflib.Literal(value)
    return fixed


def writes_of(chosen, design=None):
    """[(the text of a write, its values)] of some targets, given as pairs
    (change, target): one write per target, in the order of `chosen`. The
    value that `numbered` of a change names goes up by one per target of
    that change, so each item that a write makes has its own number."""
    design = design or spec()
    out, texts, seen = [], {}, {}
    for name, target in chosen:
        change = design['changes'][name]
        if name not in texts:
            texts[name] = (read(change['query']), _values(change))
        text, fixed = texts[name]
        values = dict(fixed, target=target)
        numbered = change.get('numbered')
        if numbered:
            values[numbered] = rdflib.Literal(int(change['values'][numbered]) + seen.get(name, 0))
        seen[name] = seen.get(name, 0) + 1
        out.append((text, values))
    return out


def change_writes(scenario, found, design=None):
    """[(the text of a write, its values)] of the change of a scenario with
    one change: one write per target (`writes_of`)."""
    return writes_of([(scenario['change'], target) for target in found], design)


# ---------------------------------------------------------------- the inputs

def manifest():
    path = os.path.join(RESULTS, MANIFEST)
    if not os.path.isfile(path):
        return {'inputs': []}
    with open(path, encoding='utf-8') as fh:
        return json.load(fh)


def _sha(lines):
    return hashlib.sha256('\n'.join(lines).encode('utf-8')).hexdigest()


def play_world(world, limit=A.LIMIT, verbose=False):
    """Play a world to its end under the first version. Returns (the triples
    of the audit run's graph, the triples of its domain, the number of
    actions)."""
    folder = tempfile.mkdtemp(prefix='ciaeval-')
    run = None
    t0 = time.perf_counter()

    def step(n, _task):
        if time.perf_counter() > t0 + limit * 60:
            raise D.Late('no end after %d minutes and %d actions' % (limit, n))
        if verbose and n % 50 == 0:
            log('    %d actions, %.0f s' % (n, time.perf_counter() - t0))

    try:
        run = runner.Run.create(world['root'], world['run'], namespace=world['namespace'], rules=VERSIONS[0],
                                folder=os.path.join(folder, world['run']), store=A.database())
        run.now = D.Clock()
        run.counts = False
        loader.load(run)
        play.Play(run).play(snapshots=False, progress=step)
        actions = timing.report(run.state['log'], run.flow, run.engine)['totals']['actions']
        return set(run.case.triples()), set(run.facts.triples()), actions
    finally:
        if run is not None:
            run.release()
        shutil.rmtree(folder, ignore_errors=True)


def fill(triples):
    """A new store with some triples in its main part: (the store, the part)."""
    store = stores.get(A.database())
    part = store.part('run', main=True)
    part.add(triples)
    return store, part


def _write_nt(path, triples):
    graph = rdflib.Graph()
    for t in triples:
        graph.add(t)
    lines = sorted(line for line in graph.serialize(format='nt').splitlines() if line.strip())
    with open(path, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write('\n'.join(lines) + '\n')


def read_input(entry):
    """The triples of an input graph, or None when its file is not the one
    of the manifest."""
    path = os.path.join(INPUTS, entry['file'])
    if not os.path.isfile(path):
        return None
    graph = rdflib.Graph()
    graph.parse(path, format='nt')
    if _sha(D.canonical(graph)) != entry['sha256_names_masked']:
        return None
    return set(graph)


def read_domain(entry):
    """The triples of the domain data that `inputs` made for a world, or None
    when the world has none, or when its file is not the one of the manifest."""
    info = entry.get('domain')
    if not info:
        return None
    path = os.path.join(INPUTS, info['file'])
    if not os.path.isfile(path):
        return None
    graph = rdflib.Graph()
    graph.parse(path, format='nt')
    if _sha(D.canonical(graph)) != info['sha256']:
        return None
    return set(graph)


def domain_data(world, triples, design):
    """The domain data of a world that has none of its own, as three sets
    of triples: the organization data of the world, the part of its domain
    ontology that a change enters, and the links of an input graph to both
    (tools/gen_cia_domain.py). The root of the world holds the first two:
    they are the scope of the domain ontology under the criteria of the
    world (tools/gen_world.py)."""
    options = design['attach']['generated']

    def read_files(names):
        graph = rdflib.Graph()
        for name in names:
            graph.parse(os.path.join(world['root'], *name.split('/')))
        return graph

    graph = read_files([options['world']])
    around = set(read_files(options['around']))
    case = rdflib.Graph()
    for triple in triples:
        case.add(triple)
    return set(graph), around, gen_cia_domain.links(graph, case)


def make_domain(world, entry, triples, design):
    """Write the domain data of a world that has none of its own
    (`domain_data`). Sets `domain` of the manifest row."""
    own, around, links = domain_data(world, triples, design)
    data = own | around | links
    name = entry['world'] + '.domain.nt'
    _write_nt(os.path.join(INPUTS, name), data)
    entry['domain'] = {'made_with': 'tools/gen_world.py, tools/gen_cia_domain.py', 'file': name,
                       'triples': len(data), 'world_triples': len(own), 'around_triples': len(around - own),
                       'link_triples': len(links - own - around), 'items': gen_cia_domain.items(around | links),
                       'sha256': _sha(D.canonical(data))}
    _DATA.pop(entry['world'], None)


def count_targets(entry, triples, design):
    """{a change of the spec: the number of items that it can change in a
    world}, read after the attachment."""
    store, part = fill(triples)
    try:
        attach(part, entry, triples, design)
        return {name: len(found) for name, found in targets(part, design).items()}
    finally:
        store.close()


#: The property that names the claim of a control that failed, after the close.
SETTLED = 'https://w3id.org/OntoGSN/example/audit-domain#settledAgainst'


def close_cycle(triples, design):
    """Close the audit cycle of the graph of a complete audit (`close` of
    the spec): (the triples after the close, the number of triples
    that the close removed, the rows of the read of `close` after the rules
    ran over the closed graph). A clean input has no such row."""
    store, part = fill(triples)
    try:
        # The end of the cycle: the doubt that its issues raised is settled.
        _more, less = part.update(read(design['close']['write']))
        closed = set(part.triples())
        # A clean input: after the rules, nothing of the cycle is open.
        rules, _mine, _left = scenario_rules({'interfaces': list(design['interfaces'])}, VERSIONS[0], design)
        _step(part, rules)
        _columns, rows = part.select(read(design['close']['read']))
        return closed, len(less), rows
    finally:
        store.close()


def open_rows(name, rows):
    return '%s: %d rows are open at the end of the cycle, such as: %s' % (
        name, len(rows), '; '.join('%s %s' % (short(row[0]), row[2]) for row in rows[:3]))


def play_input(world, design, limit, verbose, faults):
    """Take the graph at the end of the play of a world, close its audit
    cycle, and write the input graph. The graph comes from the newest folder
    of the audit evaluation that holds it (`end_of` of tools/eval_audit.py).
    When no folder holds it, the tool plays the world itself, and the
    manifest row says so (`audit.taken` is false). Returns the manifest row,
    or None when the play did not end."""
    name = world['id']
    entry = {'world': name, 'call': world.get('call'), 'size': world.get('size'), 'run': world['run'],
             'namespace': world['namespace'], 'version': VERSIONS[0]}
    found = A.end_of(name, VERSIONS[0])
    if found:
        folder, case, facts, record = found
        actions = record['actions']
        log('%s  %s: the graph at the end of its play in %s' % (time.strftime('%H:%M:%S'), name, folder))
        entry['audit'] = {'folder': folder, 'taken': True}
    else:
        log('%s  %s: no folder of the audit evaluation holds its graph, so the play of the audit'
            % (time.strftime('%H:%M:%S'), name))
        t0 = time.perf_counter()
        try:
            case, facts, actions = play_world(world, limit, verbose)
        except (D.Late, runner.RunError, stores.StoreError, OSError) as exc:
            faults.append('%s: the play did not end: %s' % (name, str(exc)[:300]))
            return None
        entry['play_s'] = round(time.perf_counter() - t0, 1)
        entry['audit'] = {'folder': None, 'taken': False}
    entry.update(actions=actions, audit_triples=len(case), domain_triples=len(facts))
    triples, removed, rows = close_cycle(case | facts, design)
    entry['close'] = {'settled': removed, 'open': len(rows),
                      'failed': len({o for _s, p, o in triples if str(p) == SETTLED})}
    if rows:
        faults.append(open_rows(name, rows))
    entry['file'] = name + '.nt'
    entry['triples'] = len(triples)
    _write_nt(os.path.join(INPUTS, entry['file']), triples)
    entry['sha256_names_masked'] = _sha(D.canonical(triples))
    log('    %d actions, %d triples of the audit and its domain, %d triples settled at the close, %d controls '
        'that failed' % (actions, len(triples), entry['close']['settled'], entry['close']['failed']))
    return entry


def input_worlds():
    """The worlds of `inputs` when none is named."""
    if A.end_of(WORST, VERSIONS[0]):
        return A.RUN_WORLDS + (WORST,)
    log('no folder of the audit evaluation holds the graph of %s, so it gets no input. To play it here, '
        'name it: --worlds %s --limit 1200' % (WORST, WORST))
    return INPUT_WORLDS


def make_inputs(names, limit=A.LIMIT, verbose=False, again=False, domain=False):
    """Write what each world lacks, and the manifest: the input graph, the
    domain data of a world that has none of its own, and the number of
    targets of each change. `again` makes all of it again, and `domain` only
    the domain data. Returns the faults."""
    design = spec()
    worlds = A.worlds_of(names)
    if worlds is None:
        return ['a world of the audit evaluation is missing']
    known = {e['world']: e for e in manifest()['inputs']}
    os.makedirs(INPUTS, exist_ok=True)
    faults = []
    for world in worlds:
        name = world['id']
        entry = known.get(name)
        triples = None if again or entry is None else read_input(entry)
        if triples is None:
            entry = play_input(world, design, limit, verbose, faults)
            if entry is None:
                continue
            triples = read_input(entry)
        else:
            log('%-5s is there: %d triples' % (name, entry['triples']))
        known[name] = entry
        try:
            if again or domain or read_domain(entry) is None:
                make_domain(world, entry, triples, design)
                log('    the domain data: %d triples of the world, %d of the part that a change enters, '
                    '%d of links: %s' % (
                    entry['domain']['world_triples'], entry['domain']['around_triples'],
                    entry['domain']['link_triples'],
                    ', '.join('%d %s' % (n, kind) for kind, n in entry['domain']['items'].items())))
            entry['targets'] = count_targets(entry, triples, design)
            log('    the targets of a change: %s' % ', '.join('%s %d' % pair for pair in entry['targets'].items()))
        except (ValueError, R.RuleError, stores.StoreError, OSError) as exc:
            faults.append('%s: no domain data: %s' % (name, str(exc)[:300]))
        order = list(RUN_WORLDS) + sorted(set(known) - set(RUN_WORLDS))
        D._dump(os.path.join(RESULTS, MANIFEST),
                {'made_with': 'tools/eval_cia.py inputs', 'spec': 'process/impact/cia/cia.json',
                 'inputs': [known[n] for n in order if n in known]})
    return faults


def inputs_of(names):
    """[(the manifest row, the triples)] of some worlds, or None."""
    known = {e['world']: e for e in manifest()['inputs']}
    out = []
    for name in names:
        triples = read_input(known[name]) if name in known else None
        if triples is None:
            log('the input of the world %s is missing or differs. Make it with: python tools/eval_cia.py inputs'
                % name)
            return None
        out.append((known[name], triples))
    return out


# ------------------------------------------------------------------ one cell

def _step(part, rules, session=None, counts=False):
    """Run the rules until nothing changes: (the fields of the step, the
    log of the rules). With `counts`, the log says what each rule added
    and removed."""
    store = part.store
    t0, c0 = time.perf_counter(), store.clock()
    stats = R.apply(part, rules, rounds=ROUNDS, session=session, counts=counts)
    wall = (time.perf_counter() - t0) * 1000
    out = {'wall_ms': round(wall, 1), 'rules_ms': round(sum(s['ms'] for s in stats.values()), 1),
           'runs': sum(s['runs'] for s in stats.values())}
    if stats.rounds:
        out['rounds'] = stats.rounds
    if rules and rules[0].engine == 'swrl':
        out['engine_ms'] = round(sum(s.get('engine_ms', 0.0) for s in stats.values()), 1)
        warmup = sum(s.get('warmup_ms', 0.0) for s in stats.values())
        if warmup:
            out['warmup_ms'] = round(warmup, 1)
    else:
        out['store_ms'] = round(store.clock() - c0, 1)
    return out, stats


def _work(part, design):
    """The rows of the read of the next cycle: (item, kind, reason)."""
    _columns, rows = part.select(read(design['next_cycle']['read']))
    return {tuple(row[:3]) for row in rows}


#: The most items that a record names as extra or as missing.
NAMED = 20


def expected_items(part, scenario, chosen, design=None):
    """The items that the changes of a cell must reach, or None when the
    spec names no read for them (`expected`). The read follows the
    structure of the argument and of the domain data from each changed
    target, and no rule ran after the change. `chosen` holds the targets of
    the cell as pairs (change, target). A row that goes on from the
    argument to the organization (`via` is `impact`) counts only when the
    scenario runs the rules of that group (`through` of the spec)."""
    design = design or spec()
    info = design.get('expected')
    if not info:
        return None
    _columns, rows = part.select(read(info['read']))
    pairs = {(name, str(target)) for name, target in chosen}
    through = info.get('through') in scenario['interfaces']
    return {row[2] for row in rows
            if (str(row[0]), str(row[1])) in pairs and (through or str(row[3]) == 'change')}


def against_expected(answer, wanted, known):
    """The answer of a cell against its expected items: the numbers of
    both, of the items that the answer holds and the expected set does not
    (`extra`), and of the expected items that the answer lacks
    (`missing`), with some of their names. An item that the analysis made,
    such as the solution of counterevidence, is in no expected set: the
    record counts it apart (`made`). `known` holds the subjects of the
    graph before the analysis."""
    made = answer - known
    answer = answer - made
    extra, missing = answer - wanted, wanted - answer
    return {'items': len(wanted), 'answer': len(answer), 'made': len(made),
            'extra': len(extra), 'missing': len(missing),
            'extra_items': sorted(short(item) for item in extra)[:NAMED],
            'missing_items': sorted(short(item) for item in missing)[:NAMED]}


def _elements(triples):
    """The elements of the case in some triples: the subjects with a type of
    `CASE_KINDS`."""
    return {s for s, p, o in triples if str(p) == stores.RDF_TYPE and str(o) in CASE_KINDS}


def kinds_of(triples):
    """{a subject: its kind} from the types of a graph."""
    types = {}
    for s, p, o in triples:
        if str(p) == stores.RDF_TYPE:
            types.setdefault(s, set()).add(str(o))
    return {s: next((short(k) for k in KINDS if k in found), 'other') for s, found in types.items()}


def summary(triples, kinds):
    """{property and value: {kind of the subject: number}} of some triples."""
    out = {}
    for s, p, o in triples:
        key = short(p) if str(p) != stores.RDF_TYPE else 'a'
        key += ' ' + (short(o) if isinstance(o, (rdflib.URIRef, rdflib.Literal)) else '[]')
        if isinstance(o, rdflib.URIRef) and str(p) != stores.RDF_TYPE \
                and not str(o).startswith((GSN, GSNAUG, DOM, ADO, NF)):
            key = short(p)
        by = out.setdefault(key, {})
        kind = kinds.get(s, 'other')
        by[kind] = by.get(kind, 0) + 1
    return {key: dict(sorted(by.items())) for key, by in sorted(out.items())}


def term(value):
    """A term of a row or of a triple in the syntax of N-Triples, and '' for
    a column without a value."""
    return '' if value is None else stores.nt(stores.canon(value))


def _ask(part, scenario):
    """(the columns, the rows) of the question of a scenario (`question`),
    with the rows in the order of their terms."""
    columns, rows = part.select(read(scenario['question']))
    return list(columns), sorted(rows, key=lambda row: [term(t) for t in row])


def cell(entry, triples, scenario, version, session=None, design=None, changes=1, turn=1, counts=False,
         question=False, trace=None, setting=ALL, fixed=None):
    """One scenario over one input under one version and one rule setting,
    with a number of changes. `turn` is the number of the pass: it is part
    of the seed of the targets. With `fixed`, {a change: its target}, the
    cell has one change per change of the scenario, and it takes these
    targets (`pick_cell`). With `counts`, the store compares the graph
    after each rule, and the record says what each rule derived. With
    `question`, the record holds the rows of the question of the scenario
    before the change and after the analysis (`question`), when the
    scenario names one. A dict `trace` gets the graph after each step, the
    rows and the counts of the rules, for a caller that records the steps. Returns (the record,
    the lines of the added triples of the impact, those of the removed)."""
    design = design or spec()
    if fixed is not None:
        changes = len(changes_of(scenario))
    record = {'world': entry['world'], 'scenario': scenario['id'], 'category': scenario['category'],
              'changes': changes, 'version': version, 'setting': setting, 'counts': counts, 'status': 'failed',
              'error': '', 'triples_input': len(triples)}
    question = bool(question and scenario.get('question'))
    store, added, gone = None, [], []
    t0 = time.perf_counter()
    try:
        rules, mine, left = scenario_rules(scenario, version, design, setting)
        record['rules'] = len(rules)
        record['rules_left_out'] = left
        if version == 'swrl':
            record['rules_guarded'] = guarded(rules, design)
        store, part = fill(triples)
        # The domain data of the world, and the links between the case and the domain.
        record['attach'] = attach(part, entry, triples, design)
        before = set(part.triples())
        record['triples_start'] = len(before)
        # The total of the share of the next cycle: the elements of the case at the start.
        record['case_elements'] = len(_elements(before))
        record['baseline'], first = _step(part, rules, session, counts)
        base = set(part.triples())
        record['baseline']['added'] = len(base - before)
        record['baseline']['removed'] = len(before - base)
        if version == 'sparql' and counts:
            # A clean start: no rule of an interface derives before the change.
            record['baseline']['interface_added'] = sum(s['added'] for rid, s in first.items() if rid in mine)
        work = _work(part, design)
        # The rows of the next cycle before the change: the elements of the pattern
        # that no audit instantiates, and the settled issues of the cycle.
        record['baseline']['open'] = len(work)
        if question:
            asked = _ask(part, scenario)
        # The change: the targets that the caller names, or some targets of the world,
        # drawn with the seed of the pass.
        found = targets(part, design)
        record['targets'] = sum(len(found[name]) for name in changes_of(scenario))
        # A world with a failed control has fewer targets of some changes than
        # software products. The cell changes each target that is there.
        made = min(changes, record['targets'])
        if not made:
            raise R.RuleError('the world %s has no target of the changes %s'
                              % (entry['world'], ', '.join(changes_of(scenario))))
        record['changes_made'] = made
        chosen, record['target_seed'] = pick_cell(entry, scenario, found, made, design, turn, fixed)
        record['chosen'] = [short(target) for _name, target in chosen]
        record['by_change'] = {}
        for name, _target in chosen:
            record['by_change'][name] = record['by_change'].get(name, 0) + 1
        writes = writes_of(chosen, design)
        # The writes alone: the cell reads the graph once after them.
        t1 = time.perf_counter()
        for text, values in writes:
            part.write(text, values)
        record['change'] = {'ms': round((time.perf_counter() - t1) * 1000, 1)}
        seeded = set(part.triples())
        record['change'].update(added=len(seeded - base), removed=len(base - seeded))
        # The items that the changes must reach, from the structure alone.
        wanted = expected_items(part, scenario, chosen, design)
        # The analysis.
        record['analysis'], stats = _step(part, rules, session, counts)
        after = set(part.triples())
        new, old = after - seeded, seeded - after
        kinds = kinds_of(after | seeded)
        record['analysis'].update(added=len(new), removed=len(old))
        record['impact'] = {'added': summary(new, kinds), 'removed': summary(old, kinds),
                            'subjects': len({t[0] for t in new | old})}
        # What the change adds to the work of the next cycle.
        more = _work(part, design) - work
        by = {}
        for _item, kind, reason in more:
            key = '%s: %s' % (short(kind), reason)
            by[key] = by.get(key, 0) + 1
        record['next_cycle'] = {'rows': len(more), 'items': len({row[0] for row in more}),
                                'case_items': len({row[0] for row in more if str(row[1]) in CASE_KINDS}),
                                'by': dict(sorted(by.items()))}
        if wanted is not None:
            record['expected'] = against_expected({row[0] for row in more}, wanted, {t[0] for t in seeded})
        if question:
            # The answer: no row before the change, and the rows after the analysis.
            answer = _ask(part, scenario)
            record['question'] = {'read': os.path.splitext(scenario['question'])[0], 'columns': answer[0],
                                  'before': len(asked[1]),
                                  'after': [['' if t is None else short(t) for t in row] for row in answer[1]]}
        if trace is not None:
            trace.update(attachment=before, baseline=base, change=seeded, analysis=after,
                         chosen=[target for _name, target in chosen], rules=stats, next_cycle=more)
            if question:
                trace.update(columns=answer[0], before=asked[1], after=answer[1])
        if version == 'sparql':
            own = [s for rid, s in stats.items() if rid in mine]
            others = [s for rid, s in stats.items() if rid not in mine]
            record['by_rule'] = stats
            for key, found in (('interface_rules', own), ('ontogsn_rules', others)):
                record[key] = {'ms': round(sum(s['ms'] for s in found), 1)}
                if counts:
                    record[key].update(added=sum(s['added'] for s in found),
                                       removed=sum(s['removed'] for s in found))
        else:
            record['by_reasoner'] = stats
        added, gone = D.canonical(new), D.canonical(old)
        record['impact_sha256'] = _sha(added)
        record['triples'] = len(after)
        record['status'] = 'ok'
    except (R.RuleError, stores.StoreError, OSError) as exc:
        record['error'] = '%s: %s' % (type(exc).__name__, str(exc)[:600])
        if getattr(exc, 'status', None):
            record['status'] = exc.status
    finally:
        if store is not None:
            store.close()
    record['wall_s'] = round(time.perf_counter() - t0, 2)
    return record, added, gone


def _compare(record, added, reference):
    """Set `same_impact` on a record: None for the reference itself."""
    if record['status'] != 'ok':
        return
    if reference is None or reference['record'] is record:
        record['same_impact'] = None
        return
    record['same_impact'] = added == reference['added']
    if not record['same_impact']:
        here, there = set(added) - set(reference['added']), set(reference['added']) - set(added)
        record['differs'] = {'only_here': len(here), 'only_reference': len(there),
                             'such_as': sorted(here)[:6] + sorted(there)[:6]}


def _show(record):
    if record['status'] != 'ok':
        return '%-7s %-8s %s' % (record['version'], record['status'], record['error'][:300])
    same = {True: 'the same impact', False: 'ANOTHER IMPACT', None: 'the reference'}[record.get('same_impact')]
    if record.get('same_impact') is False:
        same = 'the impact differs in %d and %d triples' % (record['differs']['only_here'],
                                                          record['differs']['only_reference'])
    return ('%-7s ok  %2d changes of %3d triples, impact +%d -%d triples on %d subjects, next cycle %d items, '
            'analysis %8.1f ms (rules %8.1f ms), baseline rules %8.1f ms  %s'
            % (record['version'], record.get('changes_made', record['changes']),
               record['change']['added'] + record['change']['removed'],
               record['analysis']['added'], record['analysis']['removed'], record['impact']['subjects'],
               record['next_cycle']['items'],
               record['analysis']['wall_ms'], record['analysis']['rules_ms'], record['baseline']['rules_ms'], same))


def _session(scenario, version, design, setting=ALL):
    """The open reasoners of a scenario under `swrl` and a rule setting, or
    None."""
    if version != 'swrl':
        return None
    rules, _mine, _left = scenario_rules(scenario, version, design, setting)
    return R.Reasoners(rules, reasoners=design['ontogsn']['reasoners'], guarded=guarded(rules, design),
                       memory=R.HEAP)


def guarded(rules, design=None):
    """The ids of the rules of a scenario that run behind the guard under
    `swrl`: those that the process spec of the audit guards (`ontogsn`,
    `guarded` of the spec names its file). So an analysis reads the graph
    of an audit as the audit wrote it."""
    design = design or spec()
    path = design['ontogsn'].get('guarded')
    if not path:
        return []
    with open(os.path.join(ROOT, *path.split('/')), encoding='utf-8') as fh:
        held = set(json.load(fh)['rules']['guarded'])
    return [r.id for r in rules if r.id in held]


# --------------------------------------------------------------- check, run

def _scenarios(names, design, mixed=True):
    """The scenarios of some ids, or None. Without ids: every scenario of
    the spec, and the mixed scenario after them when `mixed` holds."""
    mix = mixed_scenario(design)
    known = dict({s['id']: s for s in design['scenarios']}, **({mix['id']: mix} if mix else {}))
    unknown = [n for n in names if n not in known]
    if unknown:
        log('not a scenario: %s. The spec has %s' % (', '.join(unknown), ', '.join(known)))
        return None
    if names:
        return [known[n] for n in names]
    return list(design['scenarios']) + ([mix] if mix and mixed else [])


def check(worlds, versions, names=(), wanted=(1,)):
    """Every scenario once over some worlds, at some numbers of changes. A
    scenario passes when it ends under each version, when a rule of an
    interface derives a triple under `sparql` after the change and none
    before it, when its question gives no row before the change and a
    row after the analysis, and when its answer under the first version has
    no extra and no missing item against the expected set. It prints the targets and the rows of the
    question. It says so when no rule of OntoGSN derives a triple.
    Where the versions do not add the same triples, it prints some of them:
    `swrl` removes no value. A cell of the check compares the graph after
    each rule (`counts`), so that it knows which rule derived. It runs all
    rules (the setting `all`), and writes no result. The mixed scenario has
    no question: the check takes it only by its id, and tests the rest."""
    design = spec()
    found = inputs_of(worlds)
    scenarios = _scenarios(names, design, mixed=False)
    if found is None or scenarios is None:
        return 2
    mix = (design.get('mixed') or {}).get('id')
    lacking = [s['id'] for s in scenarios if not s.get('question') and s['id'] != mix]
    if lacking:
        log('a scenario of the spec names no question: %s' % ', '.join(lacking))
        return 2
    bad = 0
    for scenario in scenarios:
        sessions = {}
        try:
            for entry, triples in found:
                for k in levels(entry, scenario, design, wanted):
                    log('%s (%s) over %s, %d changes' % (scenario['id'], scenario['category'], entry['world'], k))
                    reference = None
                    for version in versions:
                        try:
                            if version == 'swrl' and version not in sessions:
                                sessions[version] = _session(scenario, version, design)
                            record, added, _gone = cell(entry, triples, scenario, version, sessions.get(version),
                                                        design, k, counts=True, question=True)
                        except R.RuleError as exc:
                            record, added = {'version': version, 'status': 'failed', 'error': str(exc)}, []
                        if reference is None and record['status'] == 'ok':
                            reference = {'record': record, 'added': added}
                        _compare(record, added, reference)
                        log('  ' + _show(record))
                        faults = []
                        if record['status'] != 'ok':
                            faults.append('it did not end')
                        else:
                            log('      targets (%s): %s' % (record['target_seed'], ', '.join(record['chosen'])))
                            asked = record.get('question')
                            if asked:
                                log('      %s: %d rows before the change, %d after the analysis (%s)' % (
                                    asked['read'], asked['before'], len(asked['after']),
                                    ', '.join(asked['columns'])))
                                for row in asked['after']:
                                    log('        ' + '  '.join(row))
                                if asked['before']:
                                    faults.append('the question %s gave %d rows before the change'
                                                  % (asked['read'], asked['before']))
                                if not asked['after']:
                                    faults.append('the question %s gave no row after the analysis' % asked['read'])
                            if not record['analysis']['added']:
                                faults.append('the analysis derived nothing')
                            if record['baseline'].get('interface_added'):
                                faults.append('the rules of the interfaces derived %d triples before the change'
                                              % record['baseline']['interface_added'])
                            if version == 'sparql' and not record['interface_rules']['added']:
                                faults.append('no rule of an interface derived a triple')
                            if version == 'sparql' and not record['ontogsn_rules']['added']:
                                log('      note: no rule of OntoGSN derived a triple after the change')
                            if record.get('same_impact') is False:
                                for line in record['differs']['such_as']:
                                    log('      differs: ' + line[:240])
                            for key, n in record['next_cycle']['by'].items():
                                log('      next cycle: %-40s %d' % (key, n))
                            held = record.get('expected')
                            if held:
                                log('      expected: %d items, and the answer has %d of the graph before the analysis: '
                                    '%d extra, %d missing. The analysis made %d items'
                                    % (held['items'], held['answer'], held['extra'], held['missing'], held['made']))
                                for key in ('extra', 'missing'):
                                    for name in held[key + '_items']:
                                        log('        %s: %s' % (key, name))
                                if version == versions[0] and (held['extra'] or held['missing']):
                                    faults.append('the answer has %d extra and %d missing items against the expected set'
                                                  % (held['extra'], held['missing']))
                            for key, by in record['impact']['added'].items():
                                log('      + %-28s %s' % (key, ', '.join('%s %d' % pair for pair in by.items())))
                            for key, by in record['impact']['removed'].items():
                                log('      - %-28s %s' % (key, ', '.join('%s %d' % pair for pair in by.items())))
                        for fault in faults:
                            log('    FAULT: ' + fault)
                        bad += bool(faults)
        finally:
            for session in sessions.values():
                if session is not None:
                    session.close()
    return 1 if bad else 0


def _cells(folder):
    path = os.path.join(folder, CELLS)
    if not os.path.isfile(path):
        return []
    with open(path, encoding='utf-8') as fh:
        return [json.loads(line) for line in fh if line.strip()]


def _impact_file(folder, name):
    return os.path.join(folder, 'impacts', name + '.nt')


def _reference(folder, name, record):
    path = _impact_file(folder, name)
    if not os.path.isfile(path):
        return None
    with open(path, encoding='utf-8') as fh:
        added = fh.read().partition('\n# removed\n')[0]
    return {'record': record, 'added': [line for line in added.split('\n') if line]}


def run(names, scenario_names, versions, repeat=REPEAT, out=None, wanted=(), counts=False, rule_settings=()):
    """Measure the cells of some worlds, scenarios, versions and rule
    settings, and write a result folder. Without `wanted`, the numbers of
    changes are those of the series (`levels`). Without `rule_settings`,
    each setting of the spec. `out` goes on in a result folder."""
    design = spec()
    found = inputs_of(names)
    scenarios = _scenarios(scenario_names, design)
    if found is None or scenarios is None:
        return 2
    known = settings(design)
    rule_settings = list(rule_settings) or list(known)
    unknown = [s for s in rule_settings if s not in known]
    if unknown:
        log('not a rule setting: %s. The spec has %s' % (', '.join(unknown), ', '.join(known)))
        return 2
    if 'swrl' in versions:
        try:
            for scenario in scenarios:
                for setting in rule_settings:
                    session = _session(scenario, 'swrl', design, setting)
                    session.check()
                    session.close()
        except R.RuleError as exc:
            log('the version swrl cannot run: %s' % exc)
            return 2
    folder = out or os.path.join(RESULTS, time.strftime('%Y%m%dT%H%M%SZ', time.gmtime()) + '-run')
    os.makedirs(os.path.join(folder, 'impacts'), exist_ok=True)
    done = {(c['world'], c['scenario'], c['changes'], c['version'], c['repeat'], c['setting']): c
            for c in _cells(folder)}
    env_path = os.path.join(folder, records.ENVIRONMENT)
    before = records.read_environment(folder) if os.path.isfile(env_path) else None
    env = records.describe(verb='run', worlds=list(names), scenarios=[s['id'] for s in scenarios],
                           versions=list(versions), settings=rule_settings, repeat=repeat, database=A.database(),
                           changes=list(wanted), series=not wanted,
                           target_seed=design['scale'].get('seed', 1),
                           heap=R.HEAP,
                           reasoners=list(design['ontogsn']['reasoners']), profile=R.PROFILE, pass_timeout_s=R.TIMEOUT,
                           passes_limit=R.PASSES, rounds_limit=ROUNDS, counts=counts,
                           spec='process/impact/cia/cia.json')
    call = {'utc': env['utc'], 'worlds': list(names), 'scenarios': [s['id'] for s in scenarios],
            'versions': list(versions), 'settings': rule_settings, 'repeat': repeat, 'changes': list(wanted),
            'git': env['git']}
    if before:
        held = before['options']['counts']
        if bool(held) != counts:
            log('the folder %s holds cells of another form of the rule loop: %s. Name another folder'
                % (D.relative(folder), 'a comparison per rule (--counts)' if held else 'a comparison per round'))
            return 2
        env = before
    env['calls'] = (before or {}).get('calls', []) + [call]
    records.write_environment(folder, env)
    # A call that goes on in a folder keeps the rows of the worlds of the
    # calls before it: the report takes the size of each world from them.
    held = {e['world']: e for e in inputs_rows(folder)}
    held.update((entry['world'], entry) for entry, _triples in found)
    D._dump(os.path.join(folder, MANIFEST), {'inputs': list(held.values())})
    log('the result folder: %s' % D.relative(folder))
    bad = 0
    for scenario in scenarios:
        for setting in rule_settings:
            # One session per scenario and setting: the reasoners of one cell are open at a time.
            sessions = {}
            try:
                for entry, triples in found:
                    for n in levels(entry, scenario, design, wanted):
                        for k in range(1, repeat + 1):
                            # A pass has its own targets, so it has its own reference. The
                            # versions of a pass end before the tool compares and records them,
                            # because the reference version is not the first in every pass.
                            reference = None
                            name = '%s-%s-c%d-p%d-%s' % (scenario['id'], entry['world'], n, k, setting)
                            shift = (k - 1) % len(versions)
                            order = list(versions) if k == 1 else list(versions[shift:]) + list(versions[:shift])
                            ended = []
                            for version in order:
                                key = (entry['world'], scenario['id'], n, version, k, setting)
                                if key in done and done[key]['status'] == 'ok':
                                    if version == versions[0]:
                                        reference = _reference(folder, name, done[key])
                                    continue
                                log('%s  %s over %s with %d changes under %s, rules %s, pass %d of %d' % (
                                    time.strftime('%H:%M:%S'), scenario['id'], entry['world'], n, version, setting,
                                    k, repeat))
                                try:
                                    if version == 'swrl' and version not in sessions:
                                        sessions[version] = _session(scenario, version, design, setting)
                                    record, added, gone = cell(entry, triples, scenario, version,
                                                               sessions.get(version), design, n, k, counts,
                                                               setting=setting)
                                except R.RuleError as exc:
                                    record, added, gone = {'world': entry['world'], 'scenario': scenario['id'],
                                                           'category': scenario['category'], 'changes': n,
                                                           'version': version, 'setting': setting,
                                                           'status': 'failed', 'error': str(exc)[:600]}, [], []
                                record['repeat'] = k
                                if version == versions[0] and record['status'] == 'ok':
                                    reference = {'record': record, 'added': added}
                                ended.append((version, record, added, gone))
                            for version, record, added, gone in ended:
                                first = reference is not None and reference['record'] is record
                                _compare(record, added, reference)
                                if first or record.get('same_impact') is False:
                                    path = _impact_file(folder, name if first else '%s-%s' % (name, version))
                                    with open(path, 'w', encoding='utf-8', newline='\n') as fh:
                                        fh.write('\n'.join(added) + '\n# removed\n' + '\n'.join(gone) + '\n')
                                with open(os.path.join(folder, CELLS), 'a', encoding='utf-8', newline='\n') as fh:
                                    fh.write(json.dumps(record, ensure_ascii=False) + '\n')
                                log('    ' + _show(record))
                                bad += record['status'] != 'ok'
            finally:
                for session in sessions.values():
                    if session is not None:
                        session.close()
    log('')
    report(folder)
    return 1 if bad else 0


# ------------------------------------------------------------------ the report

def _median(values, digits=1):
    values = [v for v in values if isinstance(v, (int, float))]
    return '' if not values else '%.*f' % (digits, statistics.median(values))


def _count(values):
    """A count over the passes of a cell: the number where all passes have
    the same, and their median where the draws of the targets differ."""
    values = [v for v in values if isinstance(v, (int, float))]
    if not values:
        return ''
    return values[0] if len(set(values)) == 1 else '%.1f' % statistics.median(values)


def _value(values):
    """The median of some numbers, or None."""
    values = [v for v in values if isinstance(v, (int, float))]
    return statistics.median(values) if values else None


def inputs_rows(folder):
    """The manifest rows of the inputs that a result folder used."""
    path = os.path.join(folder, MANIFEST)
    if not os.path.isfile(path):
        return []
    with open(path, encoding='utf-8') as fh:
        return json.load(fh).get('inputs') or []


def series(cells, rows, design=None):
    """The rows of the table of the series, from the cells of a result
    folder and the manifest rows of its inputs, which give the size of each
    world: one per world, series (`series_of`) and rule setting, in the
    order of the worlds of the cells, of `SERIES` and of the settings of
    the cells. A row holds the cells that ended by version and scenario
    (`cells`), the number of cells that did not end, its number of changes,
    the triples at the start of a cell and the elements of the case."""
    design = design or spec()
    sizes = {e['world']: size(e) for e in rows}
    found = {}
    for c in cells:
        for name in series_of(c['world'], c['scenario'], c['changes'], sizes.get(c['world']), design):
            row = found.setdefault((c['world'], name, c['setting']), {
                'world': c['world'], 'series': name, 'setting': c['setting'], 'changes': c['changes'],
                'scenarios': [], 'cells': {}, 'not_ended': 0, 'triples': None, 'elements': None})
            if c['scenario'] not in row['scenarios']:
                row['scenarios'].append(c['scenario'])
            if c['status'] != 'ok':
                row['not_ended'] += 1
                continue
            row['cells'].setdefault(c['version'], {}).setdefault(c['scenario'], []).append(c)
            row['triples'] = row['triples'] or c['triples_start']
            row['elements'] = row['elements'] or c['case_elements']
    worlds = list(dict.fromkeys(c['world'] for c in cells))
    order = [name for name, _label in SERIES]
    kept = list(dict.fromkeys(c['setting'] for c in cells))
    return sorted(found.values(), key=lambda r: (worlds.index(r['world']), order.index(r['series']),
                                                 kept.index(r['setting'])))


def per_scenario(row, version, pick):
    """[the median over the passes of each scenario of a row of `series`],
    of the number that `pick` takes from a cell."""
    each = [_value([pick(c) for c in found]) for found in (row['cells'].get(version) or {}).values()]
    return [v for v in each if v is not None]


def analysis_ms(c):
    """The whole step of the analysis."""
    return c['analysis']['wall_ms']


def rules_ms(c):
    """The part of the analysis in which the rules ran."""
    return c['analysis']['rules_ms']


def store_ms(c):
    """The part of the analysis outside the rules: the store reads the graph
    after each round, or after each pass of the reasoners."""
    return c['analysis']['wall_ms'] - c['analysis']['rules_ms']


def audit_plays(keys, audit=None):
    """{(world, version): (the median of the plays of the audit that ended,
    in seconds, the name of their folder)} for some pairs of a world and a
    version. The folder is `audit`, a result folder of tools/eval_audit.py
    or its name under evaluation/audit/. Without it, the newest result
    folder there with a play of each pair, and else, for each pair, the
    newest folder with a play of it."""
    if audit:
        if not os.path.isdir(audit) and os.path.isdir(os.path.join(A.RESULTS, audit)):
            audit = os.path.join(A.RESULTS, audit)
        folders = [audit]
    else:
        folders = sorted(glob.glob(os.path.join(A.RESULTS, '*-run')), reverse=True)
    plays = {}
    for folder in folders:
        by = {}
        for c in A._cells(folder):
            if c.get('status') == 'ok' and isinstance(c.get('play_s'), (int, float)):
                by.setdefault((c['world'], c['version']), []).append(c['play_s'])
        plays[folder] = by
    keys = set(keys)
    whole = next((f for f in folders if keys <= set(plays[f])), None)
    out = {}
    for key in keys:
        folder = whole or next((f for f in folders if key in plays[f]), None)
        if folder:
            out[key] = (statistics.median(plays[folder][key]), os.path.basename(os.path.normpath(folder)))
    return out


def _number(value, digits=1):
    return '' if value is None else '%.*f' % (digits, value)


def _share(part, whole):
    return '' if part is None or not whole else '%.1f %%' % (100.0 * part / whole)


def _series_tables(cells, folder, design, audit):
    """Print the table of the series, with the share of the analysis in the
    play of the audit, and the table of the share of the next cycle in the
    case."""
    rows = series(cells, inputs_rows(folder), design)
    if not rows:
        return
    labels = dict(SERIES)
    versions = list(dict.fromkeys(c['version'] for c in cells))
    plays = audit_plays({(row['world'], v) for row in rows for v in versions}, audit)
    log('')
    log('The series: one row per world, series and rule setting. "one change per product" has n changes over a world')
    log('of size n, "one change" 1, and "mixed" the mixed cell. A')
    log('time is the median over the scenarios of the row, each the median of its passes, in milliseconds. The')
    log('analysis has the shortest and the longest scenario in brackets. "store" is the part of the analysis outside')
    log('the rules: the store reads the graph after each round. "share of the audit play" is the analysis against')
    log('the median play of the audit of the same world and version.')
    head = ['world', 'triples', 'series', 'rules', 'changes', 'scenarios']
    for version in versions:
        head += ['%s analysis ms' % version, '%s rules ms' % version, '%s store ms' % version,
                 '%s share of the audit play' % version]
    if len(versions) == 2:
        head.append('%s against %s' % (versions[1], versions[0]))
    head.append('not ended')
    table = [head]
    for row in rows:
        line = [row['world'], row['triples'] or '', labels[row['series']], row['setting'], row['changes'],
                len(row['scenarios'])]
        whole = {}
        for version in versions:
            each = per_scenario(row, version, analysis_ms)
            whole[version] = _value(each)
            play = plays.get((row['world'], version))
            line += [A._mid(each), _number(_value(per_scenario(row, version, rules_ms))),
                     _number(_value(per_scenario(row, version, store_ms))),
                     _share(whole[version], play and play[0] * 1000)]
        if len(versions) == 2:
            first, second = whole[versions[0]], whole[versions[1]]
            line.append('' if first is None or second is None or not first else '%.1f' % (second / first))
        line.append(row['not_ended'] or '')
        table.append(line)
    A._table(table)
    used = {}
    for world in dict.fromkeys(row['world'] for row in rows):
        for version in versions:
            if (world, version) in plays:
                used.setdefault(plays[(world, version)][1], []).append('%s %s' % (world, version))
    if len(used) == 1:
        log('The plays of the audit are those of %s.' % next(iter(used)))
    elif used:
        log('The plays of the audit: %s.' % '. '.join('%s: %s' % (name, ', '.join(pairs))
                                                    for name, pairs in sorted(used.items())))
    else:
        log('No result folder of the audit evaluation holds a play of these worlds, so the share is empty. '
            'report --audit names a folder.')
    full = [row for row in rows if row['setting'] == ALL]
    if not full:
        return
    log('')
    log('The items of the next cycle as a share of the elements of the case, under the rules all and the version')
    log('%s. A count is the median over the scenarios of the row, each the median of its passes. "elements of' % versions[0])
    log('the case" are the goals, strategies, solutions, contexts, assumptions and justifications of the graph at')
    log('the start of a cell, those of the pattern among them. The share counts only the items of the next cycle')
    log('that are elements of the case.')
    table = [['world', 'series', 'changes', 'elements of the case', 'next cycle items', 'of them elements of the case',
              'share of the case']]
    for row in full:
        items = _value(per_scenario(row, versions[0], lambda c: c['next_cycle']['items']))
        case = _value(per_scenario(row, versions[0], lambda c: c['next_cycle']['case_items']))
        table.append([row['world'], labels[row['series']], row['changes'], row['elements'] or '',
                      _number(items, 0 if items is None or items == int(items) else 1),
                      _number(case, 0 if case is None or case == int(case) else 1), _share(case, row['elements'])])
    A._table(table)


def report(folder, audit=None):
    """Print the tables of a result folder. It starts nothing. `audit` names
    the result folder of the audit evaluation for the share of the play
    (`audit_plays`)."""
    cells = _cells(folder)
    if not cells:
        log('no cell in %s' % folder)
        return 1
    design = spec()
    groups = {}
    for c in cells:
        groups.setdefault((c['scenario'], c['world'], c['changes'], c['version'], c['setting']), []).append(c)
    log('The analysis of a change. A time is the median of the passes that ended, in milliseconds.')
    log('"analysis" is the whole step after the changes, and "rules" the part of it in which the rules ran.')
    log('"baseline" is the time of the rules before the changes, over the whole graph. "rules" all is every rule of')
    log('the scenario, and "rules" analysis the rules of its groups alone: no rule of OntoGSN, so its impact is')
    log('not complete.')
    log('"expected items" are the items that the changes must reach, by the structure of the argument and of the '
        'domain data. "extra" items are in the answer and not expected, and "missing" items are expected and not in '
        'the answer. The answer is the items that the change adds to the read of the next cycle.')
    log('"made" is the number of changes that a cell entered: a world with a failed control has fewer targets of '
        'some changes than the cell asks for.')
    log('Each pass draws its own targets. So a count of triples or items is the median of the passes, where they '
        'differ.')
    table = [['scenario', 'world', 'changes', 'made', 'version', 'rules', 'passes', 'not ended', 'start triples',
              'change triples', 'impact added', 'impact removed', 'subjects', 'next cycle items', 'expected items',
              'extra', 'missing', 'analysis ms', 'rules ms', 'baseline rules ms', 'impact against the reference']]
    for (scenario, world, changes, version, setting), found in groups.items():
        ok = [c for c in found if c['status'] == 'ok']
        if not ok:
            table.append([scenario, world, changes, '', version, setting, 0, len(found)] + [''] * 13)
            continue
        same = [c.get('same_impact') for c in ok]
        impact = 'the reference' if None in same else 'the same' if all(same) else 'differs in %s triples' % _median(
            [c['differs']['only_here'] + c['differs']['only_reference'] for c in ok if c.get('differs')], 0)
        table.append([scenario, world, changes, ok[0].get('changes_made', changes), version, setting, len(ok),
                      len(found) - len(ok),
                      ok[0]['triples_start'], _count([c['change']['added'] + c['change']['removed'] for c in ok]),
                      _count([c['analysis']['added'] for c in ok]), _count([c['analysis']['removed'] for c in ok]),
                      _count([c['impact']['subjects'] for c in ok]), _count([c['next_cycle']['items'] for c in ok])]
                     + [_count([c['expected'][key] for c in ok]) if all(c.get('expected') for c in ok) else ''
                        for key in ('items', 'extra', 'missing')]
                     + [_median([c['analysis']['wall_ms'] for c in ok]),
                      _median([c['analysis']['rules_ms'] for c in ok]),
                      _median([c['baseline']['rules_ms'] for c in ok]), impact])
    A._table(table)
    _series_tables(cells, folder, design, audit)
    worlds = list(dict.fromkeys(c['world'] for c in cells))
    counts = sorted({c['changes'] for c in cells})
    versions = list(dict.fromkeys(c['version'] for c in cells))
    kept = list(dict.fromkeys(c['setting'] for c in cells))
    start = {}
    for c in cells:
        if c['status'] == 'ok':
            start.setdefault(c['world'], c['triples_start'])
    for field, title in (('analysis', 'The time of the analysis'), ('next_cycle', 'The items of the next cycle')):
        log('')
        log('%s by the size of the graph and the number of changes: per scenario, version and rules, one row per '
            'world (with the triples at the start of a cell), one column per number of changes.%s'
            % (title, ' The median, in milliseconds.' if field == 'analysis' else ''))
        table = [['scenario', 'version', 'rules', 'world', 'triples'] + ['%d' % n for n in counts]]
        for scenario in dict.fromkeys(c['scenario'] for c in cells):
            for version in versions if field == 'analysis' else versions[:1]:
                # The impact under the rules of the analysis alone is not complete.
                for setting in kept if field == 'analysis' else [ALL] if ALL in kept else kept[:1]:
                    for world in worlds:
                        row = []
                        for n in counts:
                            ok = [c for c in groups.get((scenario, world, n, version, setting), [])
                                  if c['status'] == 'ok']
                            row.append('' if not ok else _median([c['analysis']['wall_ms'] for c in ok])
                                       if field == 'analysis' else _count([c['next_cycle']['items'] for c in ok]))
                        if any(value != '' for value in row):
                            table.append([scenario, version, setting, world, start.get(world, '')] + row)
        A._table(table)
    early = sorted({(c['scenario'], c['world'], c['baseline']['interface_added']) for c in cells
                    if c['status'] == 'ok' and c['baseline'].get('interface_added')})
    if early:
        log('')
        log('Not a clean start: the rules of the interfaces derived before the change: %s'
            % ', '.join('%s over %s %d triples' % row for row in early))
    log('')
    log('The rules of the interfaces and the rules of OntoGSN in the analysis, under sparql: the rounds, the')
    log('time of each group in milliseconds, and the triples that it added. Only a cell that compares the graph')
    log('after each rule knows the triples per group (run --counts).')
    table = [['scenario', 'world', 'changes', 'rules', 'rounds', 'interface rules: ms', 'added',
              'rules of OntoGSN: ms', 'added']]
    for (scenario, world, changes, version, setting), found in groups.items():
        ok = [c for c in found if c['status'] == 'ok' and 'interface_rules' in c]
        if ok:
            table.append([scenario, world, changes, setting, _count([c['analysis'].get('rounds') for c in ok]),
                          _median([c['interface_rules']['ms'] for c in ok]),
                          _count([c['interface_rules'].get('added') for c in ok]),
                          _median([c['ontogsn_rules']['ms'] for c in ok]),
                          _count([c['ontogsn_rules'].get('added') for c in ok])])
    if len(table) > 1:
        A._table(table)
    log('')
    full = ALL if ALL in kept else kept[0]
    log('The impact per scenario in the world %s with %d changes, under %s and the rules %s, in the first pass that '
        'ended: the triples by property and kind of element.' % (worlds[-1], counts[0], cells[0]['version'], full))
    for scenario in design['scenarios']:
        found = [c for c in cells if c['scenario'] == scenario['id'] and c['world'] == worlds[-1]
                 and c['status'] == 'ok' and c['version'] == cells[0]['version']
                 and c['changes'] == counts[0] and c['setting'] == full]
        if not found:
            continue
        log('  %s' % scenario['id'])
        for sign, part in (('+', 'added'), ('-', 'removed')):
            for key, by in found[0]['impact'][part].items():
                log('    %s %-30s %s' % (sign, key, ', '.join('%s %d' % pair for pair in by.items())))
        for key, n in found[0]['next_cycle']['by'].items():
            log('    next cycle: %-40s %d' % (key, n))
    left = sorted({rid for c in cells for rid in c.get('rules_left_out') or []})
    if left:
        log('')
        log('The %d rules of OntoGSN that the version swrl leaves out: %s' % (len(left), ', '.join(left)))
    held = sorted({rid for c in cells for rid in c.get('rules_guarded') or []})
    if held:
        log('')
        log('The %d rules that run behind the guard under swrl: %s' % (len(held), ', '.join(held)))
    failed = [c for c in cells if c['status'] != 'ok']
    if failed:
        log('')
        log('The cells that did not end:')
        for c in failed:
            log('  %s over %s with %s changes under %s, rules %s, pass %s: %s. %s' % (
                c['scenario'], c['world'], c['changes'], c['version'], c['setting'], c.get('repeat'),
                c['status'], c.get('error', '')[:300]))
    return 0


def _list(text):
    return [part.strip() for part in str(text).split(',') if part.strip()]


def main(argv=None):
    ap = argparse.ArgumentParser(description='Quant3: the change impact analysis through the '
                                             'domain ontology.')
    verbs = ap.add_subparsers(dest='verb', required=True)
    p = verbs.add_parser('inputs', help='take the graph at the end of the play of each world from the audit '
                                        'evaluation, or play the world, and write the input graphs')
    p.add_argument('--worlds',
                   help='the ids of the worlds (default: %s, and %s when a folder of the audit evaluation holds '
                        'its graph). A named world without such a graph is played, which takes hours for %s'
                        % (','.join(INPUT_WORLDS), WORST, WORST))
    p.add_argument('--limit', type=float, default=A.LIMIT,
                   help='minutes for the play of one world (default: %(default)s)')
    p.add_argument('--again', action='store_true', help='make an input again that is there')
    p.add_argument('--domain', action='store_true',
                   help='make the domain data of the synthetic worlds again, and no play of an audit')
    p.add_argument('--verbose', action='store_true', help='print a line every 50 actions of a play')
    p = verbs.add_parser('check', help='every scenario once over a small world: does it end and propagate?')
    p.add_argument('--world', default=CHECK_WORLD, help='the ids of the worlds (default: %(default)s)')
    p.add_argument('--changes', default='1', help='the numbers of changes (default: %(default)s)')
    p.add_argument('--scenarios', default='',
                   help='the ids of the scenarios (default: all of the spec, and not the mixed scenario)')
    p.add_argument('--versions', default=','.join(VERSIONS), help='the versions (default: %(default)s)')
    p = verbs.add_parser('run', help='measure, and write a result folder')
    p.add_argument('--worlds', default=','.join(run_worlds()),
                   help='the ids of the worlds (default: those with domain data, %(default)s)')
    p.add_argument('--scenarios', default='',
                   help='the ids of the scenarios (default: all of the spec, and the mixed scenario)')
    p.add_argument('--versions', default=','.join(VERSIONS),
                   help='the versions, the reference first (default: %(default)s)')
    p.add_argument('--settings', default='',
                   help='the rule settings: all, analysis (default: each setting of the spec)')
    p.add_argument('--repeat', type=int, default=REPEAT, help='the passes of each cell (default: %(default)s)')
    p.add_argument('--changes', default='',
                   help='the numbers of changes of each scenario (default: the series: 1 and n over a world of size '
                        'n, n for the mixed scenario)')
    p.add_argument('--out', help='the result folder. An existing folder gets the cells that it lacks')
    p.add_argument('--counts', action='store_true',
                   help='compare the graph after each rule, so that a cell says what each rule derived. A diagnosis: '
                        'its times are not those of a measurement')
    p = verbs.add_parser('report', help='print the tables of a result folder, from its files alone')
    p.add_argument('folder')
    p.add_argument('--audit',
                   help='the result folder of the audit evaluation for the share of the play, or its name under '
                        'evaluation/audit/ (default: the newest with a play of each world and version)')
    args = ap.parse_args(argv)
    if args.verb == 'report':
        return report(args.folder, args.audit)
    try:
        if args.verb == 'inputs':
            faults = make_inputs(_list(args.worlds) if args.worlds else list(input_worlds()), limit=args.limit, verbose=args.verbose, again=args.again,
                                 domain=args.domain)
            for fault in faults:
                log('FAULT: ' + fault)
            return 1 if faults else 0
        versions = _list(args.versions)
        unknown = [v for v in versions if v not in VERSIONS]
        if unknown:
            log('not a version: %s' % ', '.join(unknown))
            return 2
        try:
            wanted = [int(n) for n in _list(args.changes)]
        except ValueError:
            log('not a number of changes: %s' % args.changes)
            return 2
        if args.verb == 'check':
            return check(_list(args.world), versions, _list(args.scenarios), wanted)
        return run(_list(args.worlds), _list(args.scenarios), versions, args.repeat, args.out, wanted, args.counts,
                   _list(args.settings))
    except (stores.StoreError, R.RuleError) as exc:
        log('refused: %s' % exc)
        return 2


if __name__ == '__main__':
    sys.exit(main())
