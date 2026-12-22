#!/usr/bin/env python3
"""
eval_reasoners.py -- Quant1 and the pre-check of the reasoners: a comparable
evaluation of the reasoners of tools/reasoners/.

    python tools/eval_reasoners.py inputs            # make the input graphs and their manifest
    python tools/eval_reasoners.py inputs --only-rules   # make only the data of the 82 rules again
    python tools/eval_reasoners.py agree             # compare the results of the engines with the reference
    python tools/eval_reasoners.py expect            # each of the 82 rules alone, one pass: does it fire?
    python tools/eval_reasoners.py run --mode cold,warm   # measure, and write a result folder
    python tools/eval_reasoners.py run --mode rules  # measure each of the 82 rules alone, over its own data
    python tools/eval_reasoners.py agree --changes   # the agreement, with each input as changes of the one before
    python tools/eval_reasoners.py agree --vote      # no reference: the SWRL engines vote, over the data of the 82 rules
    python tools/eval_reasoners.py report <folder>   # print the tables of a result folder
    python tools/eval_reasoners.py run --resume <folder>   # go on in a result folder, after a break or with other lines
    python tools/eval_reasoners.py status <folder>   # the cells of a result folder that are done and left
    python tools/eval_reasoners.py selftest          # the passes of a cell and of a slow cell, without an engine

The verb `run` is Quant1: the times of the rules. The verbs `agree`,
`expect` and `agree --vote` are a part of the pre-check of the reasoners,
with the brief test of `tools/reasoners/smoke.py` (`docs/EVALS.md`).

`tools/reasoners/README.md`, "The evaluation", holds the rules
of the measurement. This
script is outside the package `tools/reasoners/`, because it needs the rule
ids and the rule engines of the runner (`tools/ac/rules.py`).

The inputs
----------

Every engine must get the same graphs. `inputs` writes them as sorted
N-Triples into `tools/reasoners/.cache/inputs/` (not tracked), with the
manifest `inputs.json`. An evaluation run copies the manifest into its
result folder.

| Kind | Ids | What it is |
| --- | --- | --- |
| world | `world-n1`, `world-n5`, `world-n10`, `world-n20`, `world-worst` | The graph of a world at the end of its play in Quant2: the newest folder of `evaluation/audit/` that holds it (`end_of` of `tools/eval_audit.py`). No play of this tool |
| state | `state-1` to `state-6` | The graph of the world `n5` at six moments of a play of this tool: the first snapshot, the last one, and four at even steps between them. The pre-check runs before Quant2 |
| rule | `rule-<id>-k<N>`, for each of the 82 rules and N = 1, 10, 100, 1000 | The data of one rule: N witnesses of its body |
| rules | `rules-k<N>` | The data of all 82 rules in one graph |

The rules get the graph of the audit run alone, as in the runner
(`Run._rules`), so no input holds the domain ontology of an audit run.

The data of the rules
---------------------

The worlds of the audit make only the 18 rules of the audit fire. So each
of the 82 rules of OntoGSN and the Augmentation gets data of its own, from
`tools/reasoners/witness.py`. A witness is one match of the body of the
SWRL form: each variable gets a name of its own, and each atom becomes one
triple. One witness makes the rule fire once, so the smallest input of a
rule gives the triples of one head. N witnesses make it fire N times.

For the 9 rules that make a node, the SPARQL twin reads a triple that the
SWRL form does not read (`TWIN_READS`): the `schema:identifier` from which
the twin makes the name of the new node. A witness holds these triples
too, so both forms fire on the same data.

The rules are those of `vendor/ontogsn/`: OntoGSN-Main 1.5.0 (63 rules) and
OntoGSN-Augmentation 0.8.0 (19 rules) (`vendor/ontogsn/README.md`).

The expected triples of an input are the heads of its rules for its
witnesses. They are the least that a line must derive. A node that a rule
makes has another name in each line, so the comparison counts every new
node as the same node. Each record of a pass over such an input holds
`expected` and `expected_missing`. The data holds no rule result, so it is
not stripped.

A played graph already holds what the rules derived, so an engine would find
almost nothing new. Each input is therefore stripped of the rule results:

1. Remove the triples with a property or a class that a head of the selected
   rules produces.
2. Run the reference over the rest. The reference is the reasoner behind
   the `swrl` engine of the runner (`REASONER` and `PROFILE` of
   `tools/ac/rules.py`: the SWRLAPI with Drools, under the profile `rules`).
   One pass runs the rules until nothing changes.
3. Put back the removed triples that the reference does not derive.
4. A triple that was put back can still follow from the others, because
   step 1 also took the premises away. A reasoner does not say which held
   triple it can derive. So take a part of these triples out, and keep out
   those that the reference derives from the rest. The parts are the two
   halves by each binary digit of the number of a triple: for every two
   triples, one pass has the first in and the second out. Repeat until a
   sweep takes nothing out.

The reference over a stripped input gives back every removed triple. Step 4
finds a triple that follows from the rest with one other put-back triple. It
can miss a triple that needs two of them, and such a triple stays in the
input.

The agreement
-------------

`agree` runs each engine over a few small inputs, under both profiles, and
compares its rule triples with the reference: the reasoner of the runner
over the same input, with the rules that the engine ran. The comparison of
that reasoner with itself tests only that two passes give the same result.
It writes a result folder under `evaluation/reasoners/` with the record of
each pass and `agreement.csv`: one row per input, engine, profile and
property, with the rule triples that are missing and that are extra.

With `--changes`, a session gets the first input whole, and each next input
as the changes against the input before it (`session.change`). The result
must be the same: a pass with changes answers the same question.

The vote
--------

`agree --vote` has no reference. It runs each line
once over the data of the rules with `--scale` witnesses, in a folder
`<UTC time>-vote/`: each rule alone over its own data, and the data of all
rules in one pass, where a result of one rule is the input of another.

| Part | Rule |
| --- | --- |
| The voters | The SWRL engines: `swrlapi`, `openllet`, `hermit`, `graphdb`. A line votes in a cell when it runs every rule of the cell and finishes the pass |
| A right triple | More than half of the voters derive it. With two voters, both must |
| A tie | Half of the voters derive the triple: it is undecided, and `vote-differences.jsonl` names the lines of each side |
| Fewer than two voters | The cell is not tested |
| `sparql` | It does not vote. It is compared with the right triples. A difference over one of the 27 rules of `FORMS_DIFFER` has the verdict `forms differ`, and it is no error |
| A new node | Two new nodes are the same when their triples are the same, after every new node lost its name (`vote_items`) |
| The pass with all rules | Once per set of rules that a voter runs: all 82, the 70 of Openllet, the 54 of HermiT. Every line of such a cell gets the same rules, because a line with fewer rules derives fewer triples |

`vote.csv` holds one row per cell and line, and `vote-differences.jsonl`
one line per triple, or new node, that not every line of its cell derived.

The measurement
---------------

`run` writes one record per pass into a new folder under
`evaluation/reasoners/` (`records.jsonl`), with `summary.csv`, `inputs.json`,
`environment.json` and `phases.json`. `report` reads these files and prints
the tables. It starts no reasoner.

| Mode | What runs |
| --- | --- |
| cold | Per engine and input: a new session, one pass, close. The record holds the warm-up and the pass |
| warm | Per engine and input: one session, K passes that do not count (`measured: false`), then N measured passes. A slow cell has fewer passes (see below) |
| rules | Per engine, rule and input: a session with this one rule, K passes that do not count, then N measured passes, and fewer in a slow cell. And the same with all rules, so that the sum of the single rules stands next to it. The line `graphdb-load` runs once per input, because the load depends on no rule. Writes `per_rule.csv` too |

K is 2 and N is 5. A cell of the modes warm and rules is slow when its first
pass takes more than 30 seconds (`SLOW_S`). A slow cell has 1 pass that does
not count and 3 measured passes (`SLOW_K`, `SLOW_N`, `pass_plan`). The first
pass alone decides, and it is the pass that does not count. Each record of a
cell holds the passes of the cell as `k` and `n`, and `slow`. `summary.csv`
holds the same three columns, next to `passes`, the measured passes that
finished. A pass that does not finish ends a slow cell as it ends each other
cell.

A time per rule comes from the mode `rules`, because a reasoner reports one
time per pass and not one per rule. The sum of the single rules and the pass
with all rules need not be equal: each pass loads and reads the whole graph,
and a single rule lacks the triples that the other rules derive.

The load of the graph is most of a pass over a small input. So the report
of the rules shows two times side by side: the whole pass, and the
reasoning phase of the same passes (`reason_ms_median` of `summary.csv` and
`per_rule.csv`). `REASONING` of `tools/reasoners/records.py` names the
phases of each engine:

| Line | The reasoning phase |
| --- | --- |
| `swrlapi` | `ms_reason`: the time of Drools |
| `openllet`, `hermit` | `ms_consistency` + `ms_reason` + `ms_extract`. HermiT derives a data value only in an entailment test of `ms_extract` |
| `graphdb` | The median pass less the median pass of `graphdb-load` over the same input. GraphDB reports no reasoning time |
| `sparql` | `ms_reason`: the time of Oxigraph in the rule updates |

The engines do not split a pass in the same way, so the reasoning phases of
two engines are not the same work.

The mode `rules` runs all 82 rules, or those of `--rules`. Its inputs are
`--rule-inputs`. The token `own-k<N>` names the data of the rule of the
cell with N witnesses (`rule-<id>-k<N>`), and the data of all rules
(`rules-k<N>`) for the pass with all rules. Every other id is one input
for every rule. The default is `own-k1`, `own-k10`, `own-k100` and
`own-k1000`.

`expect` is the mode `rules` with one pass per cell, without the pass with
all rules, in a folder `<UTC time>-expect/`. It then prints the report: per
rule and line, whether the line derived the expected triples.

A session with a rule that has a DifferentIndividualsAtom states that all
named individuals of the data differ (`unique_names`), because an OWL
reasoner matches the atom only then. No rule of the audit has one.

| Line of the comparison | What it is |
| --- | --- |
| `swrlapi`, `openllet`, `hermit`, `graphdb` | A session of the package |
| `owlready` | In the mode cold only: owlready2 starts Pellet again for each pass |
| `graphdb-load` | GraphDB under its rule set `empty`: the load alone. The difference to `graphdb` is the reasoning |
| `sparql` | The SPARQL twins of the rules in Oxigraph (`DATABASE`), as the runner applies them |

The baseline runs in a Python process of its own, which holds the triples
of the last input. A pass loads them into a new Oxigraph store
(`tools/ac/stores.py`), calls `apply` of `tools/ac/rules.py`, and compares
the graph with the input. So a pass of the baseline is the same work as a
pass of an engine of the package: a graph goes in, and the rule triples
come out. No file is read or written in a pass. Oxigraph is the database of
the evaluations.

The rule sets: `A` is the 18 rules that the audit selects, for every line
but `hermit`. `B` is the 14 of them that HermiT runs, for every line.
`all` is the 82 rules of OntoGSN and the Augmentation: each line runs the
rules that its engine can, and its records name the others
(`rules_skipped`). `common` is those of the 82 that every engine runs.

One engine runs at a time. The cells (an engine, a profile, a rule set and
an input) run from the smallest input to the largest, and a seed shuffles
the cells of one input. After a timeout or an error, an engine stops for the
inputs that are as large or larger: each gets a record with the status
`skipped`. `--order shuffle` shuffles all cells instead.

An evaluation run in parts, and an evaluation run that stops
------------------------------------------------------------

A result folder holds every option of its evaluation run
(`environment.json`), so a later call can go on in it:

    python tools/eval_reasoners.py run --mode rules --profiles rules --lines swrlapi,openllet,hermit,sparql
    python tools/eval_reasoners.py run --resume <folder>                       # after a break
    python tools/eval_reasoners.py run --resume <folder> --lines graphdb,graphdb-load   # other lines
    python tools/eval_reasoners.py run --resume <folder> --redo error          # failed cells again
    python tools/eval_reasoners.py run --resume <folder> --rule-inputs own-k10 # one more scale of the mode rules
    python tools/eval_reasoners.py status <folder>                             # where the folder stands
    python tools/eval_reasoners.py run --mode rules --profiles rules --lines swrlapi --only-together \
        --rule-inputs own-k10,own-k100,own-k1000                               # only the pass with all rules

`--resume` takes every option from the folder, apart from `--lines` and
`--rule-inputs`. The call runs the cells of its lines that the folder does
not hold yet. So each line can run in a call of its own, and GraphDB must
answer only in a call with a line of GraphDB. `--rule-inputs` adds inputs
of the mode rules to the folder: an evaluation run can start with
`--rule-inputs own-k1`, and each larger scale can follow in a call of its
own. The folder keeps the added inputs, so a later call without the option
runs them too. A call stops before its first cell when a line cannot run:
no JDK, no GraphDB that answers, no pyoxigraph.

| State of a cell | What a resume does |
| --- | --- |
| Every pass finished | Nothing. A slow cell is finished with its 4 passes: its first record says that it is slow |
| The evaluation run broke inside the cell | The cell runs again from its first pass, in a new session |
| The cell ended with a timeout, an error or a skip | Nothing: that is its result. `--redo` with the status runs it again, and with it the cells that were skipped after it |

The records of a cell that runs again go to `records-replaced.jsonl`, so
`records.jsonl` holds one attempt per cell. A resume refuses a folder whose
inputs or rule sets are not those of today: it would mix two measurements.
`environment.json` keeps the environment of the first call and lists every
call under `calls`, with its lines, its time and the git commit.

| File of a result folder | What it holds |
| --- | --- |
| `run.log` | The lines that the calls printed, one per cell |
| `progress.json` | The state of the last call: `running`, `finished` or `stopped`, its cells and the last cell. A call that was killed leaves `running` |
| `records-replaced.jsonl` | The records that a resume took out |

`status` reads these files and `records.jsonl`, and starts no reasoner. It
can run next to a call. `--out` with a folder that holds records adds
records to it, without this bookkeeping.
"""

from __future__ import annotations

import argparse
import csv
import json
import multiprocessing
import os
import random
import re
import shutil
import statistics
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (ROOT, HERE):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import rdflib  # noqa: E402
from rdflib import URIRef  # noqa: E402
from rdflib.namespace import RDF  # noqa: E402

from ac import rules as R  # noqa: E402
from reasoners import ReasonerError, ReasonerTimeout, get, javabridge, records, witness  # noqa: E402
from reasoners import prepare as prep  # noqa: E402
from reasoners.base import FIELDS, SCHEMA_VERSION  # noqa: E402

#: The ontology with the vocabulary and the `swrl:Imp` rules, as the runner
#: gives it to a reasoner: with our improved SWRL forms in the place of
#: their vendored rules (`swrl_sources` of `tools/ac/rules.py`).
ONTOLOGY = R.swrl_sources()
#: The files that the ontology comes from.
ONTOLOGY_FILES = list(R.SWRL_SOURCES) + [path for path in R.LOCAL_SWRLS if os.path.isfile(path)]
#: Where the input graphs are. Git does not track the folder.
INPUTS = os.path.join(javabridge.CACHE, 'inputs')
MANIFEST = 'inputs.json'
#: The worlds whose graph at the end of a play is an input, `world-<id>`.
#: The audit evaluation plays them, and `inputs` takes the graph from its
#: newest result folder that holds it.
WORLDS = ('n1', 'n5', 'n10', 'n20', 'worst')
#: Where the result folders are. Git tracks them.
RESULTS = os.path.join(ROOT, 'evaluation', 'reasoners')
ENGINES = ('swrlapi', 'openllet', 'owlready', 'hermit', 'graphdb')
#: The baselines: the name of the line, and the engine of tools/ac/rules.py.
BASELINES = {'sparql': 'sparql'}
#: The store of a baseline (`tools/ac/stores.py`): the database of the
#: evaluations.
DATABASE = 'oxigraph'
#: The reference of the results: the reasoner behind the engine `swrl` of the
#: runner, as a line of the comparison, and its profile.
REFERENCE = (R.REASONER, R.PROFILE)
#: Every line of the comparison, in the order of the report.
LINES = ('swrlapi', 'openllet', 'owlready', 'hermit', 'graphdb', 'graphdb-load', 'sparql')
MODES = ('cold', 'warm', 'rules')
#: The numbers of witnesses in the data of a rule (`tools/reasoners/witness.py`).
SCALES = (1, 10, 100, 1000)
#: The kinds of the inputs that hold the data of the rules.
RULE_KINDS = ('rule', 'rules')
#: The kinds of the inputs from a played world.
WORLD_KINDS = ('world', 'state')
#: The inputs of the mode rules. `own-k<N>` is the data of the rules
#: themselves with N witnesses: the input `rule-<id>-k<N>` for one rule, and
#: `rules-k<N>`, the data of all rules in one graph, for the pass with all
#: rules. Every other id names one input for every rule.
RULE_INPUTS = tuple('own-k%d' % k for k in SCALES)
OWN = re.compile(r'^own-k(\d+)$')
PER_RULE = 'per_rule.csv'
_IDENTIFIER = URIRef('http://schema.org/identifier')
#: What the SPARQL twin of a rule reads and its SWRL form does not, as
#: triples of a witness. The data of a rule holds them, so that both forms
#: fire on the same data.
TWIN_READS = {
    # The twin makes the name of the new node from the identifiers.
    'RL-GSN-support_relation_creation': [('?A', _IDENTIFIER, '?idA'), ('?B', _IDENTIFIER, '?idB')],
    'RL-GSN-context_relation_creation': [('?A', _IDENTIFIER, '?idA'), ('?B', _IDENTIFIER, '?idB')],
    'RL-GSN-confidence_relation_creation': [('?A', _IDENTIFIER, '?idA')],
    'RL-GSN-strategy_confidence_relation': [('?S', _IDENTIFIER, '?idS'), ('?G2', _IDENTIFIER, '?idG2')],
    'RL-GSN-goal_strategy_confidence': [('?S', _IDENTIFIER, '?idS'), ('?G2', _IDENTIFIER, '?idG2')],
    'RL-GSN-solution_confidence_relation': [('?G', _IDENTIFIER, '?idG'), ('?S2', _IDENTIFIER, '?idS2')],
    'RL-GSN-goal_confidence_relation': [('?G', _IDENTIFIER, '?idG'), ('?S2', _IDENTIFIER, '?idS2')],
    'RL-GSN-challenge_relation_creation': [('?A', _IDENTIFIER, '?idA'), ('?B', _IDENTIFIER, '?idB')],
    'RL-GSN-challenge_chain_invalidation': [('?G3', _IDENTIFIER, '?idG3')],
}
#: The inputs of the modes cold and warm, from small to large.
RUN_INPUTS = ('world-n1', 'world-n5', 'world-n10', 'world-n20')
#: The passes of a warm session that do not count, and the measured passes.
K, N = 2, 5
#: A cell of the modes warm and rules is slow when its first pass takes more
#: than this number of seconds.
SLOW_S = 30
#: The passes of a slow cell: those that do not count, and the measured ones.
SLOW_K, SLOW_N = 1, 3
PROFILES = ('rules', 'full')
#: The heap limit of a Java reasoner, and the seconds for one pass: the
#: constants of every evaluation (tools/ac/rules.py).
HEAP = R.HEAP
TIMEOUT = R.TIMEOUT
#: The world whose play gives the states of the agreement, the call of
#: tools/gen_world.py for it, and the number of the states. The play takes a
#: snapshot after each phase.
AGREE_WORLD, AGREE_CALL, STATES = 'n5', ['--world', 'n5', '--seed', '1'], 6
#: The inputs of the agreement: one small world over the course of its audit.
AGREE_INPUTS = tuple('state-%d' % n for n in range(1, STATES + 1))


#: The file that `log` also writes to: `run.log` of the result folder of
#: an evaluation run.
_LOG_FILE = None


def log(text):
    print(text, flush=True)
    if _LOG_FILE is not None:
        _LOG_FILE.write(text + '\n')
        _LOG_FILE.flush()


def _utc():
    return time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())


def relative(path):
    return os.path.relpath(path, ROOT).replace('\\', '/')


# ------------------------------------------------------------------ the rules

def rule_ids():
    """The ids of the rules that the audit selects (`rules.select` of the
    process spec that hub.json names)."""
    with open(os.path.join(ROOT, 'hub.json'), encoding='utf-8') as fh:
        spec = json.load(fh)['process']['spec']
    with open(os.path.join(ROOT, spec), encoding='utf-8') as fh:
        return list(json.load(fh)['rules']['select'])


def all_ids():
    """The ids of every rule of OntoGSN and the Augmentation that has both
    twins, in the order of the SPARQL files: the core, then the
    Augmentation."""
    swrl = R.swrl_rules()
    return [i for i in R.sparql_rules() if i in swrl]


def labels(ids):
    """The labels of the `swrl:Imp` rules with these ids. A SWRL rule has the
    name of its SPARQL twin, as in `swrl_rules()` of the runner."""
    known = R.sparql_rules()
    return [known[i].name for i in ids]


def different(ids):
    """True when a rule of these ids has a DifferentIndividualsAtom. A
    session with such a rule states that all named individuals differ: an
    OWL reasoner matches the atom only then."""
    swrl = R.swrl_rules()
    return any(kind == 'different' for i in ids for kind, _pred, _args in swrl[i].body)


# ------------------------------------------------------ the data of the rules

_EVERYTHING = None
_PLANS = {}


def _everything():
    """The ontology with every rule: what depends on no selection, for
    example the kinds of the properties."""
    global _EVERYTHING
    if _EVERYTHING is None:
        _EVERYTHING = prep.static(ONTOLOGY, None, builtin=lambda iri: True)
    return _EVERYTHING


def rule_plan(rid):
    """The plan of the witnesses of a rule (`tools/reasoners/witness.py`):
    the body of its SWRL form, and what only its SPARQL twin reads
    (`TWIN_READS`)."""
    if rid not in _PLANS:
        rule = R.swrl_rules()[rid]
        _PLANS[rid] = witness.plan(rule.body, rule.head, _everything().kinds, TWIN_READS.get(rid, ()))
    return _PLANS[rid]


def expected(ids, k):
    """The triples that the heads of these rules give for k witnesses of
    each: the least that a line must derive from the data of the rules."""
    out = set()
    for rid in ids:
        out |= witness.expected(rule_plan(rid), rid, k)
    return out


def own(token, rule=None):
    """The id of the input that a token `own-k<N>` names: the data of one
    rule, or without a rule the data of all rules. Another id stays."""
    found = OWN.match(token)
    if not found:
        return token
    return 'rule-%s-k%s' % (rule, found.group(1)) if rule else 'rules-k%s' % found.group(1)


def data_of(input_id):
    """The token `own-k<N>` of an input with the data of the rules, and the
    id itself for another input."""
    found = re.match(r'^rules?-(?:.+-)?k(\d+)$', input_id or '')
    return 'own-k%s' % found.group(1) if found else input_id


# -------------------------------------------------------------- the reference

_REFERENCES = {}


def reference(ids):
    """The session of the reference for these rule ids: the reasoner behind
    the engine `swrl` of the runner. One session per rule set, which stays
    open until Python ends."""
    key = tuple(ids)
    if key not in _REFERENCES:
        _REFERENCES[key] = R.Reasoning(R.select(ids, 'swrl'))
    return _REFERENCES[key]


def derived(triples, ids):
    """The rule triples that the reference derives from some triples and
    that they do not hold: one pass, which runs the rules until nothing
    changes."""
    graph = triples
    if not isinstance(graph, rdflib.Graph):
        graph = rdflib.Graph()
        for t in triples:
            graph.add(t)
    return set(reference(ids).derive(graph).rule_triples)


def closure(graph, ids):
    """A copy of the graph with all that the reference derives."""
    out = rdflib.Graph()
    for t in graph:
        out.add(t)
    for t in derived(out, ids):
        out.add(t)
    return out


def head_terms(ids):
    """(the properties, the classes) that a head of the rules produces."""
    return prep.head_terms(R.select(ids, 'swrl'))


def strip(graph, ids):
    """(the graph without the rule results, facts about the strip). See the
    module docstring for the steps."""
    props, classes = head_terms(ids)
    removed = set()
    for p in props:
        removed |= set(graph.triples((None, p, None)))
    for c in classes:
        removed |= set(graph.triples((None, RDF.type, c)))
    asserted = set(graph) - removed
    asserted |= removed - derived(asserted, ids)
    rounds = 0
    while True:
        rounds += 1
        candidates = sorted(removed & asserted)
        taken = 0
        for bit in range(max(len(candidates) - 1, 0).bit_length()):
            for half in (0, 1):
                out = {t for n, t in enumerate(candidates) if n >> bit & 1 == half and t in asserted}
                if out:
                    found = out & derived(asserted - out, ids)
                    asserted -= found
                    taken += len(found)
        if not taken:
            break
    out = rdflib.Graph()
    for t in asserted:
        out.add(t)
    again = closure(out, ids)
    missing = [t for t in removed if t not in again]
    return out, {'removed': len(removed), 'put_back': len(removed & asserted), 'rounds': rounds,
                 'reference_new': len(again) - len(out), 'removed_not_derived_again': len(missing)}


# ----------------------------------------------------------------- the inputs

def play_states():
    """The folder of the snapshots of the world of the agreement. Its play
    runs once, with a snapshot after each phase."""
    out = os.path.join(INPUTS, 'worlds', AGREE_WORLD)
    done = os.path.join(out, 'played.json')
    if os.path.isfile(done):
        with open(done, encoding='utf-8') as fh:
            before = json.load(fh)
        if before.get('call') != AGREE_CALL or not before.get('snapshots'):
            shutil.rmtree(out)
    if not os.path.isfile(done):
        if os.path.isdir(out):
            shutil.rmtree(out)
        os.makedirs(os.path.dirname(out), exist_ok=True)
        t0 = time.time()
        log('playing %s (gen_world.py %s)' % (AGREE_WORLD, ' '.join(AGREE_CALL)))
        subprocess.run([sys.executable, os.path.join(HERE, 'gen_world.py'), '--out', out] + AGREE_CALL,
                       check=True, stdout=subprocess.DEVNULL)
        with open(os.path.join(out, 'process', 'play.json'), encoding='utf-8') as fh:
            namespace = json.load(fh)['namespace']
        hub = [sys.executable, os.path.join(ROOT, 'hub.py'), '--root', out, 'run']
        for verb in (['new', '2025', '--namespace', namespace], ['load', '2025'], ['play', '2025']):
            subprocess.run(hub + verb, check=True, stdout=subprocess.DEVNULL)
        with open(done, 'w', encoding='utf-8') as fh:
            json.dump({'call': AGREE_CALL, 'snapshots': True, 'seconds': round(time.time() - t0)}, fh)
    return os.path.join(out, 'assurance', 'runs', '2025', 'snapshots')


def states(folder):
    """The snapshots of a played world that give the states of the agreement:
    the first one, the last one, and those at even steps between them."""
    # A snapshot has the number of its phase in front: sort by that number.
    names = sorted((n for n in os.listdir(folder) if n.endswith('.ttl')), key=lambda n: (int(n.split('-')[0]), n))
    if len(names) < STATES:
        raise SystemExit('the play of %s has %d snapshots, and the agreement takes %d' % (AGREE_WORLD, len(names), STATES))
    return [names[round(k * (len(names) - 1) / (STATES - 1))] for k in range(STATES)]


def world_entries(static, ids):
    """The rows of the manifest for the played worlds: the states of the
    agreement, from a play of this tool, and the graph at the end of the
    play of each world, from the audit evaluation. A world that the audit
    evaluation did not play yet has no row."""
    import eval_audit
    entries = []
    folder = play_states()
    for number, snapshot in enumerate(states(folder), 1):
        graph = rdflib.Graph()
        graph.parse(os.path.join(folder, snapshot))
        entries.append(_entry(static, ids, 'state-%d' % number, 'state', graph,
                              'the snapshot %s of a play of %s (python tools/gen_world.py %s)'
                              % (snapshot[:-4], AGREE_WORLD, ' '.join(AGREE_CALL)), seed=1,
                              triples_before=len(graph)))
    missing = []
    for name in WORLDS:
        found = eval_audit.end_of(name)
        if found is None:
            missing.append(name)
            continue
        folder, case, _facts, _record = found
        graph = rdflib.Graph()
        for triple in case:
            graph.add(triple)
        entries.append(_entry(static, ids, 'world-' + name, 'world', graph,
                              'the graph at the end of the play of %s in evaluation/audit/%s' % (name, folder),
                              seed=1, triples_before=len(graph)))
    if missing:
        log('no folder of the audit evaluation holds the graph of %s. After its play (python tools/eval_audit.py '
            'run), add it with: python tools/eval_reasoners.py inputs --only-worlds' % ', '.join(missing))
    return entries


def _entry(static, ids, name, kind, graph, source, **more):
    """Strip one input, write it, and return its row of the manifest."""
    graph, facts = strip(graph, ids)
    path = prep.write_sorted(graph, os.path.join(INPUTS, name + '.nt'))
    entry = {'id': name, 'kind': kind, 'stripped': True, 'source': source, 'file': os.path.basename(path),
             'triples': len(graph), 'individuals': len(prep.individuals(static, graph)),
             'sha256': prep.digest(graph)}
    entry.update(more)
    entry.update(facts)
    log('%-12s %6d triples, %5d individuals, %4d removed, %4d put back, the reference derives %d'
        % (name, entry['triples'], entry['individuals'], entry.get('removed', 0), entry.get('put_back', 0),
           entry.get('reference_new', 0)))
    return entry


def _rule_entry(name, kind, graph, source, scale, want, **more):
    """Write one input with the data of the rules and return its row of the
    manifest. Such an input holds no rule result, so nothing is stripped."""
    path = prep.write_sorted(graph, os.path.join(INPUTS, name + '.nt'))
    entry = {'id': name, 'kind': kind, 'stripped': False, 'source': source, 'file': os.path.basename(path),
             'triples': len(graph), 'individuals': len(prep.individuals(_everything(), graph)),
             'sha256': prep.digest(graph), 'scale': scale, 'expected': want}
    entry.update(more)
    return entry


def make_rule_inputs(scales=SCALES):
    """Write the data of every rule, and return the rows of the manifest.
    Per number of witnesses k: one input per rule (`rule-<id>-k<k>`), and one
    with the data of all rules (`rules-k<k>`)."""
    ids = all_ids()
    entries = []
    for k in scales:
        union, total = rdflib.Graph(), 0
        for rid in ids:
            found = rule_plan(rid)
            graph = rdflib.Graph()
            for t in witness.data(found, rid, k):
                graph.add(t)
                union.add(t)
            want = len(witness.expected(found, rid, k))
            total += want
            entries.append(_rule_entry('rule-%s-k%d' % (rid, k), 'rule', graph,
                                       '%d witnesses of the body of %s' % (k, rid), k, want, rule=rid,
                                       different=found.different, new_nodes=bool(found.new)))
        entries.append(_rule_entry('rules-k%d' % k, 'rules', union,
                                   '%d witnesses of the body of each of the %d rules' % (k, len(ids)), k, total))
        log('k = %-5d %d rules, %d to %d triples for one rule, %d triples for all, %d expected triples'
            % (k, len(ids), min(e['triples'] for e in entries[-len(ids) - 1:-1]),
               max(e['triples'] for e in entries[-len(ids) - 1:-1]), len(union), total))
    keep = {e['file'] for e in entries}
    for name in os.listdir(INPUTS):
        if name.startswith(('rule-', 'rules-')) and name.endswith('.nt') and name not in keep:
            os.remove(os.path.join(INPUTS, name))
    return entries


def make_inputs(worlds=True, only_rules=False, only_worlds=False):
    """Write every input graph and the manifest. Returns the manifest. With
    `only_rules`, only the data of the rules is made again, and the other
    inputs stay as the manifest lists them. With `only_worlds`, only the
    inputs of the played worlds are made again."""
    os.makedirs(INPUTS, exist_ok=True)
    if only_worlds:
        if not os.path.isfile(os.path.join(INPUTS, MANIFEST)):
            sys.exit('no manifest of the inputs: make them first with python tools/eval_reasoners.py inputs')
        found = manifest()
        ids = rule_ids()
        static = prep.static(ONTOLOGY, labels(ids), builtin=lambda iri: True)
        old = {e['file'] for e in found['inputs'] if e['kind'] in WORLD_KINDS}
        new = world_entries(static, ids)
        for name in old - {e['file'] for e in new}:
            if os.path.isfile(os.path.join(INPUTS, name)):
                os.remove(os.path.join(INPUTS, name))
        found['inputs'] = [e for e in found['inputs'] if e['kind'] not in WORLD_KINDS] + new
        return _write_manifest(found)
    rule_data = {'rules': all_ids(), 'scales': list(SCALES), 'twin_reads': sorted(TWIN_READS)}
    if only_rules and os.path.isfile(os.path.join(INPUTS, MANIFEST)):
        found = manifest()
        found['inputs'] = [e for e in found['inputs'] if e['kind'] not in RULE_KINDS] + make_rule_inputs()
        # The sums of the ontology: those of the strip, and those of the data of the rules.
        rule_data.update(ontology=[relative(p) for p in ONTOLOGY_FILES], ontology_hash=prep.source_hash(ONTOLOGY))
        found['rule_data'] = rule_data
        return _write_manifest(found)
    ids = rule_ids()
    static = prep.static(ONTOLOGY, labels(ids), builtin=lambda iri: True)
    # Without a manifest, `only_rules` makes a manifest with the data of the rules alone.
    entries = world_entries(static, ids) if worlds and not only_rules else []
    return _write_manifest({'rules': ids, 'rules_hash': prep.rules_hash(static.rules),
                            'ontology': [relative(p) for p in ONTOLOGY_FILES],
                            'ontology_hash': prep.source_hash(ONTOLOGY), 'rule_data': rule_data,
                            'inputs': entries + make_rule_inputs()})


def _write_manifest(found):
    with open(os.path.join(INPUTS, MANIFEST), 'w', encoding='utf-8', newline='\n') as fh:
        json.dump(found, fh, indent=1, ensure_ascii=False)
        fh.write('\n')
    return found


def manifest():
    """The manifest of the inputs, or an error that says how to make them."""
    path = os.path.join(INPUTS, MANIFEST)
    if not os.path.isfile(path):
        sys.exit('the inputs are not there. Run: python tools/eval_reasoners.py inputs')
    with open(path, encoding='utf-8') as fh:
        return json.load(fh)


def load_input(entry):
    """The graph of one row of the manifest."""
    graph = rdflib.Graph()
    graph.parse(os.path.join(INPUTS, entry['file']), format='nt')
    return graph


def check_inputs(found):
    """The check of the inputs: the manifest lists every file, each file has
    its sum, and the reference gives back the removed triples. True when a
    check fails."""
    bad = False
    listed = {e['file'] for e in found['inputs']}
    on_disk = {f for f in os.listdir(INPUTS) if f.endswith('.nt')}
    if listed != on_disk:
        bad = True
        log('the manifest and the folder differ: %s' % sorted(listed ^ on_disk))
    wrong = [e['id'] for e in found['inputs'] if prep.digest(load_input(e)) != e['sha256']]
    if wrong:
        bad = True
        log('the sum of a file differs from the manifest: %s' % ', '.join(wrong))
    lost = [e['id'] for e in found['inputs'] if e.get('removed_not_derived_again')]
    if lost:
        bad = True
        log('the reference does not give back every removed triple: %s' % ', '.join(lost))
    kinds = {}
    for e in found['inputs']:
        kinds[e['kind']] = kinds.get(e['kind'], 0) + 1
    log('%d inputs (%s), %d to %d triples: %s' % (
        len(found['inputs']), ', '.join('%d %s' % (n, k) for k, n in kinds.items()),
        min(e['triples'] for e in found['inputs']), max(e['triples'] for e in found['inputs']),
        'A CHECK FAILED' if bad else 'the manifest lists every file, each sum is right, and the reference '
        'gives back the removed triples'))
    return bad


# ---------------------------------------------------------------- the engines

def reasoner(name, heap=HEAP, keep=None):
    """A reasoner of the package with the configuration of the evaluation: a
    heap limit for a Java process. `keep` is the number of compiled rule
    sets that the repository of GraphDB keeps."""
    if name == 'graphdb':
        return get(name, **({'keep': keep} if keep else {}))
    if name == 'graphdb-load':
        return get('graphdb', rules=False)
    if name == 'owlready':
        megabytes = int(float(heap[:-1]) * (1000 if heap[-1].lower() == 'g' else 1))
        return get(name, memory=megabytes)
    return get(name, memory=heap)


def result_folder(kind):
    """A new result folder: `evaluation/reasoners/<UTC time>-<kind>/`."""
    folder = os.path.join(RESULTS, time.strftime('%Y%m%dT%H%M%SZ', time.gmtime()) + '-' + kind)
    os.makedirs(folder)
    return folder


def write_manifest(folder, found, used):
    """Copy the manifest into a result folder, with the rows of the inputs
    that the evaluation run used."""
    part = dict(found, inputs=[e for e in found['inputs'] if e['id'] in set(used)])
    with open(os.path.join(folder, MANIFEST), 'w', encoding='utf-8', newline='\n') as fh:
        json.dump(part, fh, indent=1, ensure_ascii=False)
        fh.write('\n')


def runs_of(name, ids):
    """Those of the rule ids that an engine of the package runs, when it
    gets all of them in one session."""
    engine = get(name)
    kept = prep.static(ONTOLOGY, labels(ids), builtin=engine.builtin, refuse=engine.refuses).rules
    id_of = dict(zip(labels(ids), ids))
    return [id_of[r.label] for r in kept]


def rule_sets():
    """The rule sets of the comparison. `A` is every rule that the audit
    selects, and `B` is those of them that HermiT runs. `all` is every rule
    of OntoGSN and the Augmentation, and `common` is those of them that
    every engine runs."""
    ids, every = rule_ids(), all_ids()
    common = every
    for name in ENGINES:
        kept = set(runs_of(name, every))
        common = [i for i in common if i in kept]
    return {'A': ids, 'B': runs_of('hermit', ids), 'all': every, 'common': common}


# -------------------------------------------------------------- the baselines

def _baseline_worker(conn, engine, ids, database):
    """The process of a baseline. It reads the path of an input and keeps its
    triples. A pass loads them into a new store, applies the rules, compares
    the graph with the input, and answers with the times and the sizes."""
    try:
        from ac import stores
        rules = R.select(ids, engine)
        terms = head_terms(ids)
        # A first store: the import of its engine is part of the warm-up.
        first = stores.get(database)
        described = first.describe()
        first.close()
        conn.send({'ready': True, 'store': described})
    except Exception as e:  # noqa: BLE001
        conn.send({'error': repr(e)})
        return
    held = (None, None, None)
    wanted = (None, None)
    while True:
        message = conn.recv()
        if message is None:
            return
        path, expect, keep = message
        try:
            if held[0] != path:
                graph = rdflib.Graph()
                graph.parse(path, format='nt')
                held = (path, set(graph), set(graph.subjects()) | set(graph.objects()))
            t0 = time.perf_counter()
            store = stores.get(database)
            part = store.part('run', main=True)
            part.add(held[1])
            # A copy, in the form in which the store keeps a literal.
            before = set(part.triples())
            t1, loaded = time.perf_counter(), store.clock()
            # The twins run as in the runner: at most ten rounds.
            R.apply(part, rules)
            t2, worked = time.perf_counter(), store.clock()
            after = part.triples()
            new = after - before
            found = prep.rule_triples(new, terms)
            t3 = time.perf_counter()
            store.close()
            pass_ms, reason = round((t3 - t0) * 1000, 1), round(worked - loaded, 1)
            answer = {'pass_ms': pass_ms, 'engine_ms': round(worked, 1),
                      'python_ms': round(pass_ms - worked, 1), 'ms_load': round((t1 - t0) * 1000, 1),
                      'ms_reason': reason, 'ms_changes': round((t2 - t1) * 1000 - reason, 1),
                      'ms_diff': round((t3 - t2) * 1000, 1),
                      'triples_in': len(held[1]), 'new_triples': len(new),
                      'removed_triples': len(before - after), 'entailed': len(after),
                      'rule_triples': len(found), 'rule_triples_hash': prep.digest(found)}
            if expect:
                if wanted[0] != (path, expect):
                    wanted = ((path, expect), expected(*expect))
                answer.update(expected=len(wanted[1]), expected_missing=len(
                    witness.missing(wanted[1], set(found), held[2].__contains__)))
            if keep:
                answer['triples'] = list(found)
            conn.send(answer)
        except Exception as e:  # noqa: BLE001
            conn.send({'error': repr(e)})


class BaselineSession:
    """A baseline behind the calls of a session: a Python process that keeps
    the rules, and the triples of the last input. Each pass gets a new store
    of `DATABASE`."""

    def __init__(self, name, ids, timeout=None):
        self.name, self.ids = name, list(ids)
        self.id = '%s-%x' % (name, random.getrandbits(40))
        self.passes = 0
        self._start(timeout)

    def _start(self, timeout):
        t0 = time.perf_counter()
        context = multiprocessing.get_context('spawn')
        self._conn, child = context.Pipe()
        self._process = context.Process(target=_baseline_worker,
                                        args=(child, BASELINES[self.name], self.ids, DATABASE), daemon=True)
        self._process.start()
        #: The store of the passes and the form of its queries (`Store.describe`).
        self.store = self._answer(timeout)['store']
        self.warmup_ms = round((time.perf_counter() - t0) * 1000, 1)
        self._report_warmup = True

    def _answer(self, timeout):
        if not self._conn.poll(timeout):
            self._process.terminate()
            raise ReasonerTimeout('%s did not finish in %s seconds' % (self.name, timeout))
        try:
            answer = self._conn.recv()
        except EOFError:
            raise ReasonerError('%s stopped' % self.name)
        if 'error' in answer:
            raise ReasonerError('%s failed: %s' % (self.name, answer['error']))
        return answer

    def reason(self, entry, timeout=None, expect=None, keep=False):
        """One pass over an input of the manifest, as the fields of a record.
        `expect` is (the rule ids, the number of witnesses) of the expected
        triples, for an input with the data of the rules. With `keep`,
        `triples` then holds the rule triples of the pass."""
        if not self._process.is_alive():
            self._start(timeout)
        self.triples = None
        self._conn.send((os.path.join(INPUTS, entry['file']), expect, keep))
        answer = self._answer(timeout)
        self.triples = answer.pop('triples', None)
        self.passes += 1
        rec = dict.fromkeys(FIELDS)
        rec.update(schema_version=SCHEMA_VERSION, reasoner=self.name,
                   engine_version='tools/ac/rules.py, the engine %s, the store %s %s'
                                  % (BASELINES[self.name], self.store['store'], self.store['version']),
                   rules_run=labels(self.ids), rules_skipped=[], session=self.id, status='ok',
                   individuals=entry['individuals'])
        rec['pass'] = self.passes
        rec.update(answer)
        if self._report_warmup:
            rec['warmup_ms'] = self.warmup_ms
            self._report_warmup = False
        return rec

    def close(self):
        if self._process.is_alive():
            try:
                self._conn.send(None)
                self._process.join(5)
            except OSError:
                pass
            if self._process.is_alive():
                self._process.terminate()


# ------------------------------------------------------------ the measurement

class Line:
    """One line of the comparison, open for a profile and rule ids: a session
    of the package, or a baseline. `run` gives the record of one pass and
    never raises."""

    def __init__(self, name, profile, ids, timeout, heap, graphs, keep=None):
        self.name, self.graphs = name, graphs
        #: The expected triples of the last input with the data of the rules.
        self._want = (None, None)
        #: With `keep`, `triples` holds the rule triples of the last pass, or
        #: None when it did not finish.
        self.keep, self.triples = False, None
        if name in BASELINES:
            self.session = BaselineSession(name, ids, timeout)
            self.ran = list(ids)
        else:
            # The load of GraphDB has no profile: no rule reads the ontology.
            self.session = reasoner(name, heap, keep).open(ONTOLOGY, labels(ids), profile=profile or 'rules',
                                                           unique_names=different(ids), timeout=timeout)
            id_of = dict(zip(labels(ids), ids))
            self.ran = [id_of[label] for label in self.session.rules]
        #: The number of rules that the line runs, and why it runs fewer.
        self.rules = len(self.ran)
        self.skipped = [] if name in BASELINES else list(self.session.skipped)

    def expect(self, entry):
        """(the rule ids, the number of witnesses) of the triples that the
        line must derive from an input with the data of the rules, or None:
        for the data of one rule that rule, when the line runs it, and for
        the data of all rules every rule that the line runs."""
        if entry['kind'] not in RULE_KINDS:
            return None
        ids = [i for i in self.ran if entry['kind'] == 'rules' or i == entry.get('rule')]
        return (tuple(ids), entry['scale']) if ids else None

    def run(self, entry, timeout, **protocol):
        """The record of one pass over an input. For an input with the data of the rules, the record
        holds the number of the expected triples and how many are missing.
        That comparison is not part of the time of the pass."""
        protocol.update(input=entry['id'], input_hash=entry['sha256'], timeout_s=timeout)
        expect = self.expect(entry)
        self.triples = None
        if self.name in BASELINES:
            t0 = time.perf_counter()
            try:
                record = self.session.reason(entry, timeout, expect, keep=self.keep)
                if self.keep:
                    self.triples = set(self.session.triples)
                return dict(record, **protocol)
            except ReasonerError as e:
                status = 'timeout' if isinstance(e, ReasonerTimeout) else 'error'
                return records.failed(self.name, status, e, triples_in=entry['triples'],
                                      pass_ms=round((time.perf_counter() - t0) * 1000, 1), **protocol)
        graph = self.graphs(entry)
        call = lambda: self.session.reason(graph, timeout=timeout)  # noqa: E731
        try:
            result, record = records.run_pass(self.name, call, triples_in=entry['triples'], **protocol)
            if result is not None and self.keep:
                self.triples = set(result.rule_triples)
            if result is not None and expect:
                if self._want[0] != (entry['id'], expect):
                    self._want = ((entry['id'], expect), expected(*expect))
                lost = witness.missing(self._want[1], set(result.rule_triples), lambda term: (
                    (term, None, None) in graph or (None, None, term) in graph))
                record.update(expected=len(self._want[1]), expected_missing=len(lost))
        except Exception as e:  # noqa: BLE001
            # An error that is no ReasonerError: a pass that does not finish is a result too.
            record = records.failed(self.name, 'error', '%s: %s' % (type(e).__name__, e),
                                    triples_in=entry['triples'], **protocol)
        record['reasoner'] = self.name
        return record

    def close(self):
        try:
            self.session.close()
        except Exception as e:  # noqa: BLE001
            log('%s did not close: %s' % (self.name, str(e)[:200]))


def _graphs():
    """A function that gives the graph of an input, and keeps the last one."""
    held = {}

    def graph(entry):
        if entry['id'] not in held:
            held.clear()
            held[entry['id']] = load_input(entry)
        return held[entry['id']]

    return graph


def _finished(record):
    return record.get('status') in ('ok', 'inconsistent')


def pass_plan(k, n, slow=False):
    """(the passes that do not count, the measured passes) of a cell of the
    modes warm and rules. A slow cell has `SLOW_K` and `SLOW_N`, and never
    more than `k` and `n`."""
    return (min(k, SLOW_K), min(n, SLOW_N)) if slow else (k, n)


def slow_pass(record):
    """True when the first pass of a cell makes the cell slow: the pass
    finished, and it took more than `SLOW_S` seconds."""
    ms = record.get('pass_ms')
    return _finished(record) and isinstance(ms, (int, float)) and ms > SLOW_S * 1000


def slow_cell(group):
    """True when the records of a cell say that the cell is slow. The first
    record holds the answer (`slow`), which `measure` took from the time of
    that pass. So the answer is the same in each later call. A cell of a
    mode other than warm and rules holds no `slow`, and it is not slow."""
    return bool(group and group[0].get('slow'))


def measure(line, mode, entries, k, n, timeout, protocol, write):
    """Run the passes of one cell, and give the record of each pass to
    `write`. Returns (the times of the measured passes, the last record, the
    input of the last pass). A pass that does not finish ends the cell.

    In the modes warm and rules, the first pass decides the number of the
    passes (`slow_pass`, `pass_plan`). Each record of the cell holds the
    passes of the cell as `k` and `n`, and `slow`. The first record of a slow
    cell gets them before it is written."""
    warm = mode in ('warm', 'rules')
    if warm:
        passes = [(entries[0], number >= k) for number in range(k + n)]
    else:
        passes = [(entries[0], True)]
    times, last, entry, number = [], None, None, 0
    while number < len(passes):
        entry, measured = passes[number]
        last = line.run(entry, timeout, measured=measured, **protocol)
        if warm and number == 0 and slow_pass(last):
            k, n = pass_plan(k, n, slow=True)
            protocol = dict(protocol, k=k, n=n, slow=True)
            last.update(k=k, n=n, slow=True)
            passes = [(entries[0], later >= k) for later in range(k + n)]
        write(last)
        if not _finished(last):
            break
        if measured:
            times.append(last['pass_ms'])
        number += 1
    return times, last, entry


def cells(modes, lines, profiles, sets, inputs, full_sets=None):
    """The cells of an evaluation run: (mode, line, profile, rule set,
    input). HermiT is not in the rule set A, because B is its part of A. In
    every other rule set an engine runs the rules that it can, and its
    records name the others. owlready2 is in the mode cold only. A baseline
    and the load of GraphDB have no profile, and the load has no rule. With
    `full_sets`, only these rule sets run under the profile `full`."""
    out = []
    for mode in modes:
        if mode == 'rules':
            continue
        for name in lines:
            if name == 'owlready' and mode != 'cold':
                continue
            for rule_set in (['-'] if name == 'graphdb-load' else sets):
                if name == 'hermit' and rule_set == 'A':
                    continue
                for profile in (profiles if name in ENGINES else ['-']):
                    if profile == 'full' and full_sets is not None and rule_set not in full_sets:
                        continue
                    for i in inputs:
                        out.append((mode, name, profile, rule_set, i))
    return out


def rule_cells(lines, profiles, inputs, ids, together=None):
    """The cells of the mode rules: each rule alone, and with `together` the
    rule set of that name, which holds all these rules. Per line, profile
    and input. A token `own-k<N>` of the inputs names the data of the rule
    of the cell, and the data of all rules for the rule set (see `own`).
    owlready2 is not in this mode. The load of GraphDB depends on no rule,
    so it runs once per input of these cells: the reasoning phase of
    GraphDB is its pass less that load."""
    out = []
    rule_sets = ['rule:' + i for i in ids] + ([together] if together else [])
    for name in lines:
        if name in ('owlready', 'graphdb-load'):
            continue
        for rule_set in rule_sets:
            rule = rule_set[5:] if rule_set.startswith('rule:') else None
            for profile in (profiles if name in ENGINES else ['-']):
                for i in inputs:
                    out.append(('rules', name, profile, rule_set, own(i, rule)))
    if 'graphdb-load' in lines:
        loads = []
        for rule_set in rule_sets:
            for i in inputs:
                found = own(i, rule_set[5:] if rule_set.startswith('rule:') else None)
                if found not in loads:
                    loads.append(found)
        out += [('rules', 'graphdb-load', '-', '-', i) for i in loads]
    return out


class Plan:
    """The cells of a measurement in their order, and what they need."""

    def __init__(self, modes, lines, profiles, sets, inputs, seed=1, order='size', full_sets=None,
                 rule_inputs=RULE_INPUTS, rules=None, together=True, known=None):
        self.found = manifest()
        #: The inputs of the manifest by id.
        self.by_id = {e['id']: e for e in self.found['inputs']}
        # Only the modes cold and warm read these inputs. The mode rules
        # reads the data of the rules, which it tests below.
        missing = [i for i in inputs if i not in self.by_id] if set(modes) - {'rules'} else []
        if missing:
            sys.exit('no such input: %s' % ', '.join(missing))
        #: The rule ids of each rule set. `known` gives rule sets that take the
        #: place of those of the rules now: the sets that a folder recorded.
        self.ids_of = dict(rule_sets(), **(known or {}), **{'-': []})
        missing = [s for s in sets if s not in self.ids_of]
        if missing:
            sys.exit('no such rule set: %s' % ', '.join(missing))
        todo = cells(modes, lines, profiles, sets, inputs, full_sets)
        #: The rules of the mode rules, and the rule set of the pass with all of them.
        self.single = list(rules or self.ids_of['all'])
        self.whole = None
        if 'rules' in modes:
            missing = [i for i in self.single if i not in self.ids_of['all']]
            if missing:
                sys.exit('no such rule: %s' % ', '.join(missing))
            self.ids_of.update({'rule:' + i: [i] for i in self.single})
            if together:
                # The pass with all rules: every rule, or the rules of --rules.
                self.whole = 'all' if set(self.single) == set(self.ids_of['all']) else 'selection'
                self.ids_of.setdefault(self.whole, self.single)
            # With 'only', no rule runs alone: the cells are those of the pass with all rules.
            rule_todo = rule_cells(lines, profiles, rule_inputs, [] if together == 'only' else self.single,
                                   self.whole)
            missing = sorted({c[4] for c in rule_todo if c[4] not in self.by_id})
            if missing:
                sys.exit('no such input: %s%s. The data of the rules comes from: python tools/eval_reasoners.py '
                         'inputs --only-rules' % (', '.join(missing[:5]), ' and %d more' % (len(missing) - 5)
                                                  if len(missing) > 5 else ''))
            todo += rule_todo
        random.Random(seed).shuffle(todo)
        if order == 'size':
            todo.sort(key=self.size)
        #: The cells: (mode, line, profile, rule set, input).
        self.cells = todo
        #: The ids of the inputs that the cells read.
        self.used = {c[4] for c in todo}

    def entries(self, cell):
        """The inputs of a cell: its one input."""
        return [self.by_id[cell[4]]]

    def size(self, cell):
        return max(e['triples'] for e in self.entries(cell))

    def passes(self, cell, k, n, slow=False):
        """The number of passes of a cell that runs to its end. `slow` says
        that the first pass of the cell made it slow (`pass_plan`)."""
        return sum(pass_plan(k, n, slow)) if cell[0] in ('warm', 'rules') else 1


# ------------------------------------------------- the state of a result folder

#: The records that a resume took out of `records.jsonl`: those of a cell in
#: which the evaluation run broke, and those of a cell that runs again.
REPLACED = 'records-replaced.jsonl'
PROGRESS = 'progress.json'
RUN_LOG = 'run.log'
#: The statuses of a record that end a cell before its last pass.
ENDED = ('timeout', 'error', 'skipped')
#: The start of the error text of a cell that was skipped after a cell of
#: the same line and rules that did not finish.
AFTER_STOP = 'the engine did not finish the input'
#: The options of `environment.json` that make a folder one that an
#: evaluation run can resume: every argument of the plan.
PLAN_OPTIONS = ('modes', 'lines', 'profiles', 'sets', 'inputs', 'k', 'n', 'timeout_s', 'heap', 'seed', 'order',
                'full_sets', 'rule_inputs', 'rules', 'together')


def cell_of(record):
    """The cell of a record, as `Plan.cells` names it."""
    mode = record.get('mode')
    return (mode, record.get('reasoner'), record.get('profile') or '-', record.get('rule_set') or '-',
            record.get('input'))


def cell_states(recs, passes, redo=()):
    """{cell: state} for the cells that have a record. `passes` gives the
    number of passes of a cell, from the cell and from whether its records
    say that it is slow (`slow_cell`).

    | State | What it means |
    | --- | --- |
    | done | Every pass finished |
    | ended | The last record is a timeout, an error or a skip: the cell has its result |
    | partial | The evaluation run broke inside the cell |
    | redo | The last status is one of `redo`, or the cell was skipped after such a cell |
    """
    by = {}
    for r in recs:
        by.setdefault(cell_of(r), []).append(r)
    states = {}
    for cell, group in by.items():
        last = group[-1].get('status')
        if last in ENDED:
            states[cell] = 'redo' if last in redo else 'ended'
        else:
            states[cell] = 'done' if len(group) >= passes(cell, slow_cell(group)) else 'partial'
    again = {cell[:4] for cell, state in states.items() if state == 'redo'}
    for cell, group in by.items():
        if states[cell] == 'ended' and cell[:4] in again and group[-1].get('status') == 'skipped' \
                and str(group[-1].get('error')).startswith(AFTER_STOP):
            states[cell] = 'redo'
    return states


def stopped_by(recs, states):
    """{(mode, line, profile, rule set): (triples, input)} of the smallest
    input that a line did not finish, from the records of the cells that
    keep their result."""
    out = {}
    for r in recs:
        cell = cell_of(r)
        size = r.get('triples_in')
        if states.get(cell) == 'ended' and r.get('status') in ('timeout', 'error') and isinstance(size, int):
            if cell[:4] not in out or size < out[cell[:4]][0]:
                out[cell[:4]] = (size, r.get('input'))
    return out


def set_aside(folder, recs, cells_out):
    """Move the records of some cells from `records.jsonl` to
    `records-replaced.jsonl`. Returns the records that stay."""
    gone = [r for r in recs if cell_of(r) in cells_out]
    if not gone:
        return recs
    keep = [r for r in recs if cell_of(r) not in cells_out]
    moved = _utc()
    with open(os.path.join(folder, REPLACED), 'a', encoding='utf-8', newline='\n') as fh:
        for r in gone:
            fh.write(json.dumps(dict(r, replaced_utc=moved), ensure_ascii=False) + '\n')
    path = os.path.join(folder, records.RECORDS)
    with open(path + '.tmp', 'w', encoding='utf-8', newline='\n') as fh:
        for r in keep:
            fh.write(json.dumps(r, ensure_ascii=False) + '\n')
    os.replace(path + '.tmp', path)
    return keep


def plan_of(folder, lines=None, rule_inputs=None, own=False):
    """(the options of a result folder, its plan). `lines` names other lines
    than those of the folder. `rule_inputs` names more inputs of the mode
    rules: the options that come back hold those of the folder and then
    these. A folder that does not hold every option of its plan
    (`PLAN_OPTIONS`) is refused: no evaluation run can resume it. With
    `own`, the plan takes the rules and the rule sets that the folder
    recorded, and not the rules now.
    `status` uses it, so that it counts the cells that the folder planned. A
    resume takes the rules now, and it refuses a folder with other rule sets."""
    options = records.read_environment(folder).get('options', {})
    lacking = [key for key in PLAN_OPTIONS if key not in options]
    if lacking:
        sys.exit('%s holds no %s: the folder lacks options of its plan, and no evaluation run can resume it'
                 % (relative(folder), ', '.join(lacking)))
    if rule_inputs:
        if 'rules' not in options['modes']:
            sys.exit('%s has no mode rules, so --rule-inputs adds nothing to it' % relative(folder))
        options = dict(options, rule_inputs=list(options['rule_inputs']) + [
            i for i in rule_inputs if i not in options['rule_inputs']])
    rules, known = options['rules'], None
    if own:
        rules, known = rules or options.get('single_rules') or None, options.get('rule_sets')
    return options, Plan(options['modes'], lines or options['lines'], options['profiles'], options['sets'],
                         options['inputs'], options['seed'], options['order'], options['full_sets'],
                         options['rule_inputs'], rules, options['together'], known=known)


def _progress(folder, **fields):
    """Write `progress.json` of a result folder: where the evaluation run is."""
    path = os.path.join(folder, PROGRESS)
    with open(path + '.tmp', 'w', encoding='utf-8', newline='\n') as fh:
        json.dump(dict(fields, updated_utc=_utc()), fh, indent=1, ensure_ascii=False)
        fh.write('\n')
    os.replace(path + '.tmp', path)


def ready(lines):
    """Stop with a message when a line cannot run on this machine now: no
    JDK, no GraphDB that answers, no pyoxigraph. A cell that fails for such
    a reason is no result."""
    for name in lines:
        try:
            if name in BASELINES:
                from ac import stores
                stores.get(DATABASE).close()
            else:
                reasoner(name).check()
        except Exception as e:  # noqa: BLE001
            sys.exit('the line %s cannot run: %s' % (name, str(e)[:300]))


def run(modes, lines, profiles, sets, inputs, k=K, n=N, timeout=TIMEOUT, heap=HEAP, seed=1, order='size',
        folder=None, full_sets=None, rule_inputs=None, rules=None, together=True, kind='run',
        resume=None, redo=()):
    """Measure, and write the records into a result folder. Returns the
    folder. `together` adds the pass with all rules to the mode rules, and
    the value 'only' runs that pass without the rules alone. `kind` is the
    end of the name of a new result folder.

    `resume` is a result folder of an earlier call. The options come from
    that folder, apart from `lines`: the call runs the cells of its lines
    that the folder does not hold yet. `rule_inputs` adds inputs of the
    mode rules to those of the folder, for this call and every later one.
    Without `resume`, None is `RULE_INPUTS`. A cell in which an evaluation
    run broke runs again from its first pass. A cell that ended with a
    timeout, an error or a skip keeps its result, unless `redo` names its
    status. The records of a cell that runs again go to
    `records-replaced.jsonl`."""
    global _LOG_FILE
    recs, before = [], None
    if resume:
        folder = resume
        before = records.read_environment(folder)
        options, plan = plan_of(folder, lines, rule_inputs)
        modes, profiles, sets, inputs = options['modes'], options['profiles'], options['sets'], options['inputs']
        k, n, timeout, heap, seed, order = (options[key] for key in ('k', 'n', 'timeout_s', 'heap', 'seed',
                                                                      'order'))
        full_sets, rule_inputs, rules, together = (options[key] for key in ('full_sets', 'rule_inputs', 'rules',
                                                                             'together'))
        lines = list(lines or options['lines'])
        kind = options.get('verb', kind)
        was = {key: ids for key, ids in options.get('rule_sets', {}).items()}
        now = {key: plan.ids_of[key] for key in was if key in plan.ids_of}
        if was != now:
            sys.exit('the rule sets of %s are not those of the rules now: a resume would mix two measurements'
                     % relative(folder))
        with open(os.path.join(folder, MANIFEST), encoding='utf-8') as fh:
            held = {e['id']: e['sha256'] for e in json.load(fh)['inputs']}
        changed = sorted(i for i, digest in held.items() if plan.by_id.get(i, {}).get('sha256') != digest)
        if changed:
            sys.exit('%d inputs of %s changed since its evaluation run, for example %s: a resume would mix two '
                     'measurements' % (len(changed), relative(folder), changed[0]))
        recs = records.read(folder)
    else:
        rule_inputs = list(rule_inputs or RULE_INPUTS)
        plan = Plan(modes, lines, profiles, sets, inputs, seed, order, full_sets, rule_inputs, rules, together)
        held = {}
    ready(lines)
    ids_of, single, whole = plan.ids_of, plan.single, plan.whole
    states = cell_states(recs, lambda cell, slow: plan.passes(cell, k, n, slow), redo)
    todo = [cell for cell in plan.cells if states.get(cell) not in ('done', 'ended')]
    # Only the cells of the lines of this call run again: the others keep their records.
    again = {cell for cell in todo if cell in states}
    folder = folder or result_folder(kind)
    os.makedirs(folder, exist_ok=True)
    recs = set_aside(folder, recs, again)
    stopped = stopped_by(recs, states)
    first = max([r.get('order') or 0 for r in recs] or [0])
    write_manifest(folder, plan.found, plan.used | set(held))
    env = records.describe(
        verb=kind, modes=list(modes), lines=list(lines), profiles=list(profiles), sets=list(sets),
        rule_sets={key: ids_of[key] for key in list(sets) + ([whole] if whole else [])},
        inputs=list(inputs), k=k, n=n, timeout_s=timeout, heap=heap, java_flags=javabridge.heap(heap), seed=seed,
        order=order, database=DATABASE if set(lines) & set(BASELINES) else None,
        full_sets=list(full_sets) if full_sets is not None else None,
        full_rule_sets=list(full_sets) if full_sets is not None else list(sets),
        rule_inputs=list(rule_inputs), rules=list(rules) if rules else None,
        together='only' if together == 'only' else bool(together),
        single_rules=single if 'rules' in modes else [],
        twin_reads=sorted(TWIN_READS) if 'rules' in modes else [])
    call = {'utc': env['utc'], 'lines': list(lines), 'rule_inputs': list(rule_inputs) if 'rules' in modes else [],
            'resume': bool(resume), 'redo': list(redo), 'cells': len(todo), 'cells_again': len(again), 'git': env['git'], 'graphdb': env['graphdb']}
    if before:
        # The folder keeps the environment of its first call, and gets the lines, the rule inputs and the call.
        env = dict(before, graphdb=before.get('graphdb') or env['graphdb'])
        env['options'] = dict(before['options'], rule_inputs=list(rule_inputs), lines=before['options']['lines'] + [
            name for name in lines if name not in before['options']['lines']])
    env['calls'] = (before or {}).get('calls', []) + [call]
    records.write_environment(folder, env)
    records.phases(folder)
    graphs = _graphs()
    t_start = time.time()
    done, finished = 0, False
    started = _utc()

    def progress(state, last=''):
        _progress(folder, state=state, pid=os.getpid(), started_utc=started, lines=list(lines), cells=len(todo),
                  cells_done=done, minutes=round((time.time() - t_start) / 60, 1), last=last)

    _LOG_FILE = open(os.path.join(folder, RUN_LOG), 'a', encoding='utf-8', newline='\n')
    log('%s: %s %d cells of the lines %s in %s%s' % (
        started, 'resume with' if resume else 'evaluation run of', len(todo), ', '.join(lines), relative(folder),
        ', %d of them again' % len(again) if again else ''))
    progress('running')
    try:
        with records.Writer(folder) as out:
            def write(record):
                out.write(dict(record, utc=_utc()))

            for index, cell in enumerate(todo, 1):
                mode, name, profile, rule_set, i = cell
                entries = plan.entries(cell)
                size = plan.size(cell)
                protocol = {'mode': mode, 'profile': None if profile == '-' else profile,
                            'rule_set': None if rule_set == '-' else rule_set, 'order': first + index,
                            'k': k if mode in ('warm', 'rules') else 0,
                            'n': n if mode in ('warm', 'rules') else len(entries)}
                if mode in ('warm', 'rules'):
                    protocol['slow'] = False
                where = '[%d/%d, %d min] %-6s %-12s %-5s %s %-11s' % (
                    index, len(todo), (time.time() - t_start) / 60, mode, name, profile, rule_set, i)
                key = (mode, name, profile, rule_set)
                if key in stopped and size >= stopped[key][0]:
                    write(records.failed(name, 'skipped', '%s %s with %d triples'
                                         % (AFTER_STOP, stopped[key][1], stopped[key][0]), input=i,
                                         triples_in=size, timeout_s=timeout, **protocol))
                    log(where + ' skipped: %s did not finish' % stopped[key][1])
                    done += 1
                    progress('running', where)
                    continue
                try:
                    # In the mode rules, GraphDB keeps the rule set of every rule compiled.
                    line = Line(name, None if profile == '-' else profile, ids_of[rule_set], timeout, heap,
                                graphs, keep=len(single) + 4 if mode == 'rules' else None)
                except Exception as e:  # noqa: BLE001
                    status = 'timeout' if isinstance(e, ReasonerTimeout) else 'error'
                    write(records.failed(name, status, 'the session did not open: %s' % e, input=i,
                                         triples_in=size, timeout_s=timeout, **protocol))
                    stopped[key] = (size, i)
                    log(where + ' did not open: %s' % str(e)[:200])
                    done += 1
                    progress('running', where)
                    continue
                if ids_of[rule_set] and not line.rules:
                    why = line.skipped[0][1] if line.skipped else 'the engine got no rule'
                    line.close()
                    write(records.failed(name, 'skipped', 'the engine does not run the rule: %s' % why, input=i,
                                         triples_in=size, timeout_s=timeout, **protocol))
                    log(where + ' skipped: the engine does not run the rule')
                    done += 1
                    progress('running', where)
                    continue
                try:
                    times, last, entry = measure(line, mode, entries, k, n, timeout, protocol, write)
                finally:
                    line.close()
                if last is not None and not _finished(last):
                    stopped[key] = (entry['triples'], entry['id'])
                    log(where + ' %s: %s' % (last['status'], str(last.get('error'))[:160].replace('\n', ' ')))
                else:
                    want = last.get('expected')
                    log(where + ' %d passes%s, median %.0f ms, %s rule triples%s'
                        % (len(times), ' of a slow cell' if last.get('slow') else '',
                           statistics.median(times), last.get('rule_triples'),
                           '' if want is None else ', %d of %d expected triples missing'
                           % (last['expected_missing'], want) if last['expected_missing'] else
                           ', all %d expected triples' % want))
                done += 1
                progress('running', where)
        finished = True
    except KeyboardInterrupt:
        log('stopped by the user after %d of %d cells' % (done, len(todo)))
    finally:
        progress('finished' if finished else 'stopped')
        if not finished:
            log('the evaluation run stopped. Go on with: python tools/eval_reasoners.py run --resume %s'
                % relative(folder))
        _LOG_FILE.close()
        _LOG_FILE = None
    records.summarize(folder)
    if 'rules' in modes:
        per_rule(folder)
    return folder


def status(folder):
    """Print where a result folder stands: per line, the cells that are
    done, that ended without a time, and that are left. It reads the files
    of the folder and starts no reasoner."""
    options, plan = plan_of(folder, own=True)
    path = os.path.join(folder, records.RECORDS)
    recs = records.read(folder) if os.path.isfile(path) else []
    states = cell_states(recs, lambda cell, slow: plan.passes(cell, options['k'], options['n'], slow))
    last = {cell_of(r): r.get('status') for r in recs}
    log('Result folder: %s' % relative(folder))
    table = [('line', 'cells', 'done', 'slow', 'timeout', 'error', 'skipped', 'broken', 'left',
              'minutes measured')]
    left = 0
    first = {}
    for r in recs:
        first.setdefault(cell_of(r), r)
    for name in options['lines']:
        mine = [cell for cell in plan.cells if cell[1] == name]
        ended = [last[cell] for cell in mine if states.get(cell) == 'ended']
        open_ = sum(1 for cell in mine if states.get(cell) not in ('done', 'ended'))
        left += open_
        ms = sum((r.get('pass_ms') or 0) + (r.get('warmup_ms') or 0) for r in recs if r.get('reasoner') == name)
        table.append((name, len(mine), sum(1 for cell in mine if states.get(cell) == 'done'),
                      sum(1 for cell in mine if states.get(cell) == 'done' and first[cell].get('slow')),
                      ended.count('timeout'), ended.count('error'), ended.count('skipped'),
                      sum(1 for cell in mine if states.get(cell) == 'partial'), open_, '%.0f' % (ms / 60000)))
    _table(table)
    log('"slow" is a cell of "done" whose records say `slow`: its first pass took more than %d seconds, so it '
        'had %d pass not counted, then %d measured.'
        % ((SLOW_S,) + pass_plan(options['k'], options['n'], slow=True)))
    log('"broken" is a cell in which an evaluation run stopped. It is part of "left", and a resume runs it again.')
    try:
        with open(os.path.join(folder, PROGRESS), encoding='utf-8') as fh:
            progress = json.load(fh)
        log('The last call: %s, %s of %s cells, updated %s. %s' % (
            progress.get('state'), progress.get('cells_done'), progress.get('cells'),
            progress.get('updated_utc'), (progress.get('last') or '').strip()))
    except (OSError, ValueError):
        pass
    if left:
        log('%d cells are left. Go on with: python tools/eval_reasoners.py run --resume %s' % (left, relative(folder)))
    return left


PER_RULE_COLUMNS = ('rule', 'name', 'reasoner', 'profile', 'data', 'input', 'triples_in', 'passes',
                    'not_finished', 'statuses', 'pass_ms_median', 'pass_ms_min', 'pass_ms_max',
                    'reason_ms_median', 'reason_ms_noise', 'engine_ms_median', 'warmup_ms_median',
                    'rule_triples', 'expected', 'expected_missing')


def per_rule_rows(recs):
    """The rows of `per_rule.csv`: one per rule, line and input of the mode
    rules. `data` is `own-k<N>` for the data of the rules themselves, and
    the id of the input for another input. Then per line and data: the sum
    of the single rules that finished, and the pass with all rules.
    `reason_ms_median` is the reasoning phase (`records.REASONING`). The
    load of GraphDB without rules has no row: it is in the reasoning phase
    of GraphDB. A sum has a reasoning phase only when each of its rules has
    one. `reason_ms_noise` is the range of the passes behind a reasoning
    phase that is a difference of two cells (`records.below_noise`), and
    for a sum the sum of these ranges."""
    names = {i: r.name for i, r in R.sparql_rules().items()}
    rows = []
    for row in records.summary([r for r in recs if r['mode'] == 'rules']):
        if row['reasoner'] in records.LOAD_OF.values():
            continue
        rule_set = row['rule_set'] or ''
        single = rule_set.startswith('rule:')
        rid = rule_set[5:] if single else 'all'
        rows.append(dict({key: row.get(key) for key in PER_RULE_COLUMNS}, rule=rid, data=data_of(row['input']),
                         name=names.get(rid, '') if single else 'all rules in one pass (rule set %s)' % rule_set))
    sums, reasons = {}, {}
    for row in rows:
        if row['rule'] != 'all' and row['passes']:
            shared = row['data'] == row['input']
            key = (row['reasoner'], row['profile'], row['data'])
            total = sums.setdefault(key, dict(
                row, rule='sum', name='the sum of the single rules that finished', passes=0, not_finished=0,
                statuses='', pass_ms_median=0.0, pass_ms_min=None, pass_ms_max=None, reason_ms_median=None,
                reason_ms_noise=None, engine_ms_median=None, warmup_ms_median=None, rule_triples=0, expected=None,
                expected_missing=None, input=row['input'] if shared else '',
                triples_in=row['triples_in'] if shared else 0))
            total['passes'] += 1
            total['pass_ms_median'] = round(total['pass_ms_median'] + row['pass_ms_median'], 1)
            if row['reason_ms_median'] is not None:
                reasons.setdefault(key, []).append((row['reason_ms_median'], row['reason_ms_noise']))
            total['rule_triples'] += row['rule_triples'] if isinstance(row['rule_triples'], int) else 0
            if not shared and isinstance(row['triples_in'], int):
                total['triples_in'] += row['triples_in']
            for field in ('expected', 'expected_missing'):
                if isinstance(row[field], int):
                    total[field] = (total[field] or 0) + row[field]
    for key, total in sums.items():
        if len(reasons.get(key, ())) == total['passes']:
            total['reason_ms_median'] = round(sum(ms for ms, _noise in reasons[key]), 1)
            if all(noise is not None for _ms_, noise in reasons[key]):
                total['reason_ms_noise'] = round(sum(noise for _ms_, noise in reasons[key]), 1)
    return rows + list(sums.values())


def per_rule(folder):
    """Write `per_rule.csv` of a result folder from its records."""
    rows = per_rule_rows(records.read(folder))
    with open(os.path.join(folder, PER_RULE), 'w', encoding='utf-8', newline='') as fh:
        writer = csv.DictWriter(fh, PER_RULE_COLUMNS, lineterminator='\n')
        writer.writeheader()
        for row in rows:
            writer.writerow({k: ('' if v is None else v) for k, v in row.items()})
    return rows


# ----------------------------------------------------------------- the report

def _table(rows):
    """Print rows as a Markdown table. The first row is the header."""
    widths = [max(len(str(r[i])) for r in rows) for i in range(len(rows[0]))]
    for number, row in enumerate(rows):
        log('| ' + ' | '.join(str(c).ljust(w) for c, w in zip(row, widths)) + ' |')
        if number == 0:
            log('| ' + ' | '.join('-' * max(w, 3) for w in widths) + ' |')


def _ms(value):
    if value is None:
        return ''
    return '{:,.0f}'.format(value) if value >= 100 else '%.1f' % value


def _cell(row, key='pass_ms_median'):
    """The text of a summary row in a table: the time, or why there is none."""
    if row is None:
        return ''
    if row['passes']:
        return _ms(row[key])
    statuses = str(row['statuses']).split(' / ')
    return next((status for status in statuses if status != 'ok'), statuses[0])


def report(folder, against=None):
    """Print the tables of a result folder, from its files alone."""
    recs = records.read(folder)
    rows = records.summary(recs)
    with open(os.path.join(folder, MANIFEST), encoding='utf-8') as fh:
        found = json.load(fh)
    with open(os.path.join(folder, records.ENVIRONMENT), encoding='utf-8') as fh:
        env = json.load(fh)
    sizes = {e['id']: e['triples'] for e in found['inputs']}
    at = {tuple(row[k] for k in records.GROUP): row for row in rows}
    lines = [name for name in LINES if any(row['reasoner'] == name for row in rows)]
    options = env.get('options', {})
    log('Result folder: %s' % relative(folder))
    log('%d records, written on %s. Timeout %s s, heap %s, K = %s, N = %s, order %s, seed %s.'
        % (len(recs), env.get('utc'), options.get('timeout_s'), options.get('heap'), options.get('k'),
           options.get('n'), options.get('order'), options.get('seed')))
    slow = sum(1 for row in rows if row.get('slow') is True)
    if slow:
        log('%d cells are slow (`slow` of their records): the first pass took more than %d seconds. Such a cell '
            'has K = %s and N = %s (`k` and `n` of its records). A cell whose records hold no `slow` is '
            'not in this count.' % ((slow, SLOW_S) + pass_plan(options.get('k') or 0,
                                                                               options.get('n') or 0, slow=True)))
    log('%s. %s logical CPUs, %s GB. Java: %s. GraphDB %s.'
        % (env['machine'].get('processor'), env['machine'].get('logical_cpus'), env['machine'].get('memory_gb'),
           (env.get('java') or '').splitlines()[0] if env.get('java') else '-', env.get('graphdb')))

    def row_of(name, profile, rule_set, mode, i):
        if name in BASELINES:
            profile = None
        if name == 'graphdb-load':
            profile, rule_set = None, None
        return at.get((name, profile, rule_set, mode, i))

    groups = sorted({(row['rule_set'], row['profile']) for row in rows
                     if row['rule_set'] is not None and row['profile'] is not None})
    for mode, title, key in (('warm', 'A warm pass: the median of the measured passes, in ms', 'pass_ms_median'),
                             ('warm', 'The same warm passes: the part that waited for the engine, in ms',
                              'engine_ms_median'),
                             ('cold', 'A cold pass: the one pass of a new session, in ms, without its warm-up',
                              'pass_ms_median')):
        inputs = sorted({row['input'] for row in rows if row['mode'] == mode}, key=lambda i: sizes.get(i, 0))
        if not inputs:
            continue
        for rule_set, profile in groups:
            names = [name for name in lines if any(row_of(name, profile, rule_set, mode, i) for i in inputs)
                     and (key != 'engine_ms_median' or name not in BASELINES)]
            if not names:
                continue
            log('')
            log('%s. Rule set %s, profile `%s`.' % (title, rule_set, profile))
            log('')
            _table([('input', 'triples') + tuple(names)] + [
                (i, '{:,}'.format(sizes.get(i, 0))) + tuple(_cell(row_of(name, profile, rule_set, mode, i), key)
                                                           for name in names) for i in inputs])
    for mode, title in (('warm', 'The warm-up of a warm session: the median over the inputs, in ms'),
                        ('cold', 'The warm-up of a cold session: the median over the inputs, in ms')):
        table = [('line',) + tuple('%s, `%s`' % g for g in groups)]
        for name in lines:
            cells_ = []
            for rule_set, profile in groups:
                values = [r['warmup_ms'] for r in recs if r['reasoner'] == name and r['mode'] == mode
                          and r.get('warmup_ms') is not None and _finished(r)
                          and (name in BASELINES or name == 'graphdb-load'
                               or (r['rule_set'], r['profile']) == (rule_set, profile))
                          and (name not in BASELINES or r['rule_set'] == rule_set)]
                cells_.append(_ms(statistics.median(values)) if values else '')
            if any(cells_):
                table.append((name,) + tuple(cells_))
        if len(table) > 1:
            log('')
            log(title + '.')
            log('')
            _table(table)
    single = per_rule_rows(recs)
    if single:
        order_of = {i: n for n, i in enumerate(options.get('single_rules') or [])}
        def size(row):
            return row['triples_in'] if isinstance(row['triples_in'], int) else 0

        def derived(row):
            """Whether a line derived the expected triples of a rule."""
            if row is None:
                return ''
            if not row['passes']:
                return _cell(row)
            if not isinstance(row['expected'], int):
                return ''
            return 'x' if not row['expected_missing'] else '%s of %s missing' % (row['expected_missing'],
                                                                                  row['expected'])

        if any(row['reason_ms_median'] is not None for row in single):
            log('')
            log('The reasoning phase of each line. The engines do not split a pass in the same way, so two '
                'lines do not show the same work.')
            log('')
            _table([('line', 'the reasoning phase')] + [
                (name, records.PHASES['the reasoning phase'][name]) for name in lines
                if name in records.PHASES['the reasoning phase']
                and any(row['reasoner'] == name and row['reason_ms_median'] is not None for row in single)])
        for profile in sorted({row['profile'] or '' for row in single if row['reasoner'] in ENGINES}) or ['']:
            places = {}
            for row in single:
                if row['rule'] != 'sum':
                    places[row['data']] = max(places.get(row['data'], 0), size(row))
            for place in sorted(places, key=places.get):
                names = [name for name in lines if any(row['reasoner'] == name and row['data'] == place
                                                       for row in single)]
                found = {(row['rule'], row['reasoner']): row for row in single if row['data'] == place
                         and (row['profile'] or profile) == profile}
                rules_here = sorted({rule for rule, _name in found},
                                    key=lambda r: (r == 'all', r == 'sum', order_of.get(r, 999), r))
                first = {rule: next(row for (r, _n), row in found.items() if r == rule) for rule in rules_here}
                where = ('The data of each rule itself (`%s`): %s of its body. The pass with all rules gets '
                         'the data of all rules' % (place, '1 witness' if place == 'own-k1' else
                                                    '%s witnesses' % place[5:]) if OWN.match(place)
                         else 'Input %s' % place)
                # A line has a reasoning column when a row of it has a reasoning phase.
                reasoned = {name for (_rule, name), row in found.items() if row['reason_ms_median'] is not None}
                log('')
                log('Each rule alone: the median of the measured passes in ms%s. %s. Profile `%s`. The sum of '
                    'the single rules and the pass with all rules need not be equal.'
                    % (', and next to it the reasoning phase of the same passes' if reasoned else '',
                       where, profile))
                log('')
                table = [('rule', 'name', 'triples') + tuple(
                    column for name in names for column in ((name, name + ': reasoning') if name in reasoned
                                                             else (name,)))]
                for rule in rules_here:
                    # The sum has no size of its own: each line sums the rules that it finished.
                    line_cells = []
                    for name in names:
                        row = found.get((rule, name))
                        line_cells.append(_cell(row) if rule != 'sum' or row is None
                                          else _ms(row['pass_ms_median']))
                        if name in reasoned:
                            line_cells.append('' if not row or not row['passes'] else _ms(row['reason_ms_median'])
                                              + (' *' if records.below_noise(row) else ''))
                    table.append((rule, first[rule]['name'],
                                  '' if rule == 'sum' else '{:,}'.format(size(first[rule]))) + tuple(line_cells))
                _table(table)
                if any(records.below_noise(row) for row in found.values()):
                    log('')
                    log('* The reasoning phase is the difference of two cells, and it is smaller than the range '
                        'of their passes, from the shortest to the longest: the value is below the noise.')
                if not any(isinstance(row['expected'], int) for row in found.values()):
                    continue
                log('')
                log('The expected triples of each rule, for the same passes: what the head of the rule gives '
                    'for its witnesses. "x" means that the line derived all of them. Another cell says how '
                    'many are missing, or why the line has no pass.')
                log('')
                table = [('rule', 'name', 'expected') + tuple(names)]
                for rule in rules_here:
                    if rule != 'sum':
                        want = [row['expected'] for (r, _n), row in found.items()
                                if r == rule and isinstance(row['expected'], int)]
                        table.append((rule, first[rule]['name'], '{:,}'.format(max(want)) if want else '')
                                     + tuple(derived(found.get((rule, name))) for name in names))
                _table(table)
    # The results: the sum of the rule triples of each line against the reference.
    for rule_set, profile in groups:
        inputs = sorted({row['input'] for row in rows if row['mode'] in ('warm', 'cold')},
                        key=lambda i: sizes.get(i, 0))
        table = [('input', 'reference') + tuple(name for name in lines if name != 'graphdb-load')]
        for i in inputs:
            want = next((row_of(REFERENCE[0], REFERENCE[1], rule_set, mode, i) for mode in ('warm', 'cold')
                         if row_of(REFERENCE[0], REFERENCE[1], rule_set, mode, i)), None)
            line_cells = []
            for name in table[0][2:]:
                row = next((row_of(name, profile, rule_set, mode, i) for mode in ('warm', 'cold')
                            if row_of(name, profile, rule_set, mode, i)), None)
                if row is None or not row['passes']:
                    line_cells.append('')
                elif want is None or not want['passes']:
                    line_cells.append(str(row['rule_triples']))
                else:
                    same = row['rule_triples_hash'] == want['rule_triples_hash']
                    line_cells.append('same' if same else '%s differ' % row['rule_triples'])
            table.append((i, str(want['rule_triples']) if want and want['passes'] else '') + tuple(line_cells))
        if len(table) > 1 and any(any(c for c in row[2:]) for row in table[1:]):
            log('')
            log('The rule triples against the reference (%s under the profile `%s`). Rule set %s, '
                'profile `%s`.' % (REFERENCE + (rule_set, profile)))
            log('')
            _table(table)
    if against:
        other = {tuple(row[k] for k in records.GROUP): row for row in records.summary(records.read(against))}
        log('')
        log('The medians of this folder against %s, for the cells that both hold.' % relative(against))
        log('')
        by_line = {}
        for key, row in at.items():
            twin = other.get(key)
            if twin and row['passes'] and twin['passes'] and row['pass_ms_median'] and twin['pass_ms_median']:
                by_line.setdefault((key[0], key[3]), []).append(row['pass_ms_median'] / twin['pass_ms_median'])
        table = [('line', 'mode', 'cells', 'smallest ratio', 'median ratio', 'largest ratio')]
        for (name, mode), ratios in sorted(by_line.items()):
            table.append((name, mode, len(ratios), '%.2f' % min(ratios), '%.2f' % statistics.median(ratios),
                          '%.2f' % max(ratios)))
        _table(table)


# -------------------------------------------------------------- the agreement

AGREEMENT = 'agreement.csv'
AGREEMENT_COLUMNS = ('input', 'reasoner', 'profile', 'status', 'rules_run', 'rules_skipped', 'property',
                     'reference', 'engine', 'missing', 'extra')


def _by_property(triples):
    out = {}
    for s, p, o in triples:
        key = str(o) if p == RDF.type else str(p)
        out.setdefault(key, set()).add((s, p, o))
    return out


def reference_rule_triples(graph, ids):
    """The rule triples that the reference derives for a graph and rule ids."""
    return derived(graph, ids)


def agree(engines, profiles, inputs, timeout=TIMEOUT, heap=HEAP, changes=False):
    """Run the engines over the inputs and compare their rule triples with
    the reference. Returns (the result folder, the rows of agreement.csv).
    With `changes`, a session gets the first input whole and each next input
    as the changes against the input before it."""
    found = manifest()
    by_id = {e['id']: e for e in found['inputs']}
    missing = [i for i in inputs if i not in by_id]
    if missing:
        sys.exit('no such input: %s' % ', '.join(missing))
    ids = rule_ids()
    id_of = dict(zip(labels(ids), ids))
    graphs = {i: load_input(by_id[i]) for i in inputs}
    references = {}
    folder = result_folder('agree-changes' if changes else 'agree')
    write_manifest(folder, found, inputs)
    records.environment(folder, verb='agree', engines=list(engines), profiles=list(profiles),
                        inputs=list(inputs), timeout_s=timeout, heap=heap, rules=ids, changes=bool(changes))
    records.phases(folder)
    rows = []
    with records.Writer(folder) as out:
        for profile in profiles:
            for name in engines:
                try:
                    session = reasoner(name, heap).open(ONTOLOGY, labels(ids), profile=profile, timeout=timeout)
                except Exception as e:  # noqa: BLE001
                    log('%s, %s: did not open: %s' % (name, profile, str(e)[:300]))
                    for i in inputs:
                        out.write(records.failed(name, 'error', e, mode='agree', profile=profile, input=i))
                        rows.append(dict.fromkeys(AGREEMENT_COLUMNS, ''), )
                        rows[-1].update(input=i, reasoner=name, profile=profile, status='error')
                    continue
                ran = [id_of[label] for label in session.rules]
                with session:
                    before = None
                    for i in inputs:
                        call = lambda: session.reason(graphs[i], timeout=timeout)  # noqa: E731
                        if changes and before is not None:
                            now, was = set(graphs[i]), set(graphs[before])
                            call = lambda: session.change(now - was, was - now, timeout=timeout)  # noqa: E731
                        result, record = records.run_pass(
                            name, call, mode='agree-changes' if changes else 'agree',
                            profile=profile, rule_set='A', input=i, input_hash=by_id[i]['sha256'],
                            timeout_s=timeout)
                        out.write(record)
                        # After a pass that did not finish, the next input goes whole.
                        before = i if result is not None else None
                        base = {'input': i, 'reasoner': name, 'profile': profile, 'status': record['status'],
                                'rules_run': len(ran), 'rules_skipped': len(ids) - len(ran)}
                        if result is None:
                            rows.append(dict(dict.fromkeys(AGREEMENT_COLUMNS, ''), **base))
                            log('%-9s %-5s %-12s %s' % (name, profile, i, record['status']))
                            continue
                        key = (i, tuple(ran))
                        if key not in references:
                            references[key] = reference_rule_triples(graphs[i], ran)
                        want, got = _by_property(references[key]), _by_property(result.rule_triples)
                        lost = extra = 0
                        for prop in sorted(set(want) | set(got)):
                            w, g = want.get(prop, set()), got.get(prop, set())
                            rows.append(dict(base, property=prop, reference=len(w), engine=len(g),
                                             missing=len(w - g), extra=len(g - w)))
                            lost += len(w - g)
                            extra += len(g - w)
                        if not want and not got:
                            rows.append(dict(base, property='', reference=0, engine=0, missing=0, extra=0))
                        log('%-9s %-5s %-12s reference %3d, engine %3d, missing %3d, extra %3d, %8.1f ms'
                            % (name, profile, i, len(references[key]), len(result.rule_triples), lost, extra,
                               record['pass_ms']))
    with open(os.path.join(folder, AGREEMENT), 'w', encoding='utf-8', newline='') as fh:
        writer = csv.DictWriter(fh, AGREEMENT_COLUMNS, lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
    records.summarize(folder)
    return folder, rows


def agreement_report(rows):
    """Print the differences of an agreement by engine, profile and property."""
    totals = {}
    for row in rows:
        key = (row['reasoner'], row['profile'])
        t = totals.setdefault(key, {'inputs': set(), 'failed': 0, 'reference': 0, 'engine': 0, 'by': {}})
        t['inputs'].add(row['input'])
        if row['status'] not in ('ok', 'inconsistent'):
            t['failed'] += 1
            continue
        if row['status'] == 'inconsistent':
            t['inconsistent'] = t.get('inconsistent', 0) + 1
        t['reference'] += row['reference'] or 0
        t['engine'] += row['engine'] or 0
        if row['missing'] or row['extra']:
            b = t['by'].setdefault(row['property'], [0, 0])
            b[0] += row['missing']
            b[1] += row['extra']
    log('')
    log('%-9s %-7s %6s %9s %7s  %s' % ('reasoner', 'profile', 'inputs', 'reference', 'engine',
                                         'the differences by property: missing, extra'))
    for (name, profile), t in totals.items():
        parts = ['%s -%d +%d' % (prop.split('#')[-1], lost, extra) for prop, (lost, extra) in sorted(t['by'].items())]
        if t['failed']:
            parts.append('%d passes did not finish' % t['failed'])
        if t.get('inconsistent'):
            parts.append('inconsistent in %d rows' % t['inconsistent'])
        log('%-9s %-7s %6d %9d %7d  %s' % (name, profile, len(t['inputs']), t['reference'], t['engine'],
                                         ', '.join(parts) or 'none'))


# ------------------------------------------------------------------- the vote

#: The lines that vote: the SWRL engines. A baseline does not vote. It is
#: compared with the result of the vote.
VOTERS = ('swrlapi', 'openllet', 'hermit', 'graphdb')
VOTE_LINES = VOTERS + tuple(BASELINES)
#: The rules whose SPARQL form can give other triples than their SWRL form
#: (`process/README.md`, "What SWRL can state of each rule"). A
#: difference of a baseline over such a rule is
#: named, and it is no error. The set holds the rules of the classes 2 and 3,
#: and the six rules of class 1 whose row there names a difference. A rule
#: whose twin only keeps a second insert out (`NOT EXISTS`) is not in the
#: set. Nor is a rule whose twin replaces the old value of its flag
#: (`DELETE`): 53 twins have a DELETE, and 44 of them, all of class 1, are
#: not in the set. So `RL-GSN-context_scope`,
#: `RL-GSN-context_scope_inheritance` and the three rules of the group
#: `validity_propagation` are not in it.
#:
#: The caveat: SWRL cannot delete, so a SWRL line keeps the old value beside
#: the new one. Under `swrl` the runner does the deletes. It derives its
#: inferred layer again after each box, so an inferred value leaves when its
#: premise is gone. It lets the value of a guarded rule in only where the
#: subject has none (`_reason` and `Reasoners.run` of tools/ac/rules.py). A
#: stated old value stays. This tool has no layer and no guard, and a vote
#: compares only the triples that a line adds. Over the data of the rules,
#: no DELETE removes a triple. That holds for one rule alone and for all
#: rules together, with 1, 10 and 100 witnesses. So a DELETE gives no
#: difference in the vote. Each cell with several rules holds
#: rules of this set already, so the 44 rules would only hide a wrong twin
#: in a cell of one rule. A DELETE does act in the warm passes of the rule
#: set A over a played world, which do not use this set:
#: `RL-GSN-solution_propagation_false` replaces the `gsn:true true` that
#: `RL-AUG-revise_issue_challenges_goal`
#: or `RL-AUG-revise_issue_challenges_solution` set on an issue goal, so
#: `RL-GSN-challenge_doubt` puts no target in doubt. The SWRL lines keep the
#: true value beside the false one, and they derive the doubt.
FORMS_DIFFER = frozenset(
    ('RL-AUG-conforming_report_confirms_solution',
     'RL-AUG-failing_report_refutes_solution',
     'RL-AUG-conforming_part_report_confirms_solution',
     'RL-AUG-failing_part_report_refutes_solution',
     'RL-AUG-conforming_report_validates_solution',
     'RL-AUG-failing_report_invalidates_solution',
     'RL-AUG-conforming_part_report_validates_solution',
     'RL-AUG-failing_part_report_invalidates_solution',
     'RL-AUG-issue_goal_statement',
     'RL-AUG-issue_goal_context',
     'RL-AUG-issue_goal_context_from_solution',
     'RL-GSN-goal_top_flag',
     'RL-GSN-solution_propagation_true',
     'RL-GSN-support_relation_creation',
     'RL-GSN-context_relation_creation',
     'RL-GSN-context_consistency',
     'RL-GSN-confidence_relation_creation',
     'RL-GSN-strategy_confidence_relation',
     'RL-GSN-goal_strategy_confidence',
     'RL-GSN-solution_confidence_relation',
     'RL-GSN-goal_confidence_relation',
     'RL-GSN-challenge_relation_creation',
     'RL-GSN-challenge_chain_invalidation',
     'RL-GSN-module_membership',
     'RL-GSN-support_closure',
     'RL-GSN-module_context_closure',
     'RL-GSN-challenge_closure',))
VOTE = 'vote.csv'
VOTE_COLUMNS = ('input', 'rule_set', 'rules', 'reasoner', 'role', 'status', 'rules_run', 'voters', 'verdict',
                'derived', 'right', 'missing', 'extra', 'undecided')
VOTE_DIFFERENCES = 'vote-differences.jsonl'


def vote_items(triples, known):
    """The rule triples of one pass as the items of a vote. `known(term)`
    says whether the data holds a term. A subject that the data does not
    hold is a node that a rule made. A triple without such a node is one
    item: ('triple', the triple). A new node is one item: ('node', its
    triples with `witness.NEW` in the place of every new node, a number).
    So two new nodes are the same when their triples are the same without
    the names, and the number counts the nodes that are the same."""
    new = {t[0] for t in triples if not known(t[0])}
    out, of = set(), {}
    for t in triples:
        nodes = {x for x in (t[0], t[2]) if x in new}
        if not nodes:
            out.add(('triple', t))
            continue
        bare = tuple(witness.NEW if x in new else x for x in t)
        for node in nodes:
            of.setdefault(node, set()).add(bare)
    count = {}
    for found in of.values():
        found = frozenset(found)
        count[found] = count.get(found, 0) + 1
        out.add(('node', found, count[found]))
    return out


def _item_triples(item):
    return [item[1]] if item[0] == 'triple' else sorted(item[1])


def tally(found, voters):
    """{item: 'right', 'wrong' or 'undecided'} for every item that a voter
    derived. `found` is {line: its items}. An item is right when more than
    half of the voters derive it, and undecided when exactly half do. So
    with two voters both must derive it. Fewer than two voters decide
    nothing: the result is empty."""
    if len(voters) < 2:
        return {}
    out = {}
    for item in set().union(*(found[v] for v in voters)):
        yes = 2 * sum(1 for v in voters if item in found[v])
        out[item] = 'right' if yes > len(voters) else 'undecided' if yes == len(voters) else 'wrong'
    return out


def vote_cells(lines, ids, scale, together=True):
    """The cells of a vote: (the name of the rule set, its rule ids, the id
    of the input). Each rule alone over its own data. And with `together`
    the pass over the data of all rules, once per set of rules that a voter
    of `lines` runs out of `ids`: every voter of a cell must run the same
    rules, or a missing triple says nothing. 'only' leaves out the rules
    alone."""
    out = [] if together == 'only' else [('rule:' + i, [i], 'rule-%s-k%d' % (i, scale)) for i in ids]
    if together:
        sets = {}
        for name in lines:
            if name in VOTERS:
                sets.setdefault(tuple(runs_of(name, ids)), []).append(name)
        for kept, names in sorted(sets.items(), key=lambda pair: -len(pair[0])):
            if kept:
                whole = 'all' if len(kept) == len(all_ids()) else 'runs:' + '+'.join(names)
                out.append((whole, list(kept), 'rules-k%d' % scale))
    return out


def vote(lines, scale=SCALES[0], rules=None, timeout=TIMEOUT, heap=HEAP, together=True):
    """Run each line once over each cell of `vote_cells`, let the SWRL
    engines vote on each rule triple, and compare each line with the result.
    Returns (the result folder, the rows of vote.csv).

    | File of the folder | What it holds |
    | --- | --- |
    | `records.jsonl` | The record of each pass, in the mode `vote` |
    | `vote.csv` | One row per cell and line: its role, its verdict, and its rule triples that are right, missing, extra and undecided |
    | `vote-differences.jsonl` | One line per item that not every line of its cell derived: the triples, the verdict, and the lines of each side |

    A line votes in a cell when it is a SWRL engine, runs every rule of the
    cell and finishes the pass. The counts are triples: a new node counts
    with all its triples."""
    found = manifest()
    by_id = {e['id']: e for e in found['inputs']}
    every = all_ids()
    ids = list(rules or every)
    unknown = [i for i in ids if i not in every]
    if unknown:
        sys.exit('no such rule: %s' % ', '.join(unknown))
    todo = vote_cells(lines, ids, scale, together)
    missing = sorted({c[2] for c in todo if c[2] not in by_id})
    if missing:
        sys.exit('no such input: %s. The data of the rules comes from: python tools/eval_reasoners.py inputs '
                 '--only-rules' % ', '.join(missing[:5]))
    ready(lines)
    folder = result_folder('vote')
    write_manifest(folder, found, {c[2] for c in todo})
    records.environment(folder, verb='vote', lines=list(lines), scale=scale, rules=list(rules) if rules else None,
                        timeout_s=timeout, heap=heap, java_flags=javabridge.heap(heap), profile=R.PROFILE,
                        together='only' if together == 'only' else bool(together),
                        database=DATABASE if set(lines) & set(BASELINES) else None,
                        rule_sets={c[0]: c[1] for c in todo if not c[0].startswith('rule:')},
                        forms_differ=sorted(FORMS_DIFFER))
    records.phases(folder)
    graphs = _graphs()
    rows, t_start = [], time.time()
    with records.Writer(folder) as out, \
            open(os.path.join(folder, VOTE_DIFFERENCES), 'w', encoding='utf-8', newline='\n') as differences:
        for index, (rule_set, cell_ids, input_id) in enumerate(todo, 1):
            entry = by_id[input_id]
            graph = graphs(entry)
            nodes = set(graph.subjects()) | set(graph.objects())
            protocol = {'mode': 'vote', 'rule_set': rule_set, 'order': index, 'k': 0, 'n': 1}
            items, state = {}, {}
            for name in lines:
                profile = None if name in BASELINES else R.PROFILE
                base = {'input': input_id, 'rule_set': rule_set, 'rules': len(cell_ids), 'reasoner': name,
                        'role': 'no vote', 'rules_run': 0}
                try:
                    line = Line(name, profile, cell_ids, timeout, heap, graphs, keep=len(every) + 8)
                except Exception as e:  # noqa: BLE001
                    status = 'timeout' if isinstance(e, ReasonerTimeout) else 'error'
                    out.write(dict(records.failed(name, status, 'the session did not open: %s' % e,
                                                  input=input_id, triples_in=entry['triples'],
                                                  timeout_s=timeout, profile=profile, **protocol), utc=_utc()))
                    state[name] = dict(base, status=status, verdict='did not finish')
                    continue
                try:
                    base['rules_run'] = line.rules
                    if set(line.ran) != set(cell_ids):
                        # A line that runs fewer rules derives fewer triples: it has no part in this cell.
                        state[name] = dict(base, status='skipped', verdict='does not run the rule' if not line.rules
                                           else 'runs %d of the %d rules' % (line.rules, len(cell_ids)))
                        continue
                    line.keep = True
                    record = line.run(entry, timeout, measured=True, profile=profile, **protocol)
                    out.write(dict(record, utc=_utc()))
                    if line.triples is None:
                        state[name] = dict(base, status=record['status'], verdict='did not finish')
                        continue
                    items[name] = vote_items(line.triples, nodes.__contains__)
                    state[name] = dict(base, status=record['status'],
                                       role='voter' if name in VOTERS else 'compared')
                finally:
                    line.close()
            voters = [name for name in lines if name in VOTERS and name in items]
            verdicts = tally(items, voters)
            right = {item for item, verdict in verdicts.items() if verdict == 'right'}
            open_items = {item for item, verdict in verdicts.items() if verdict == 'undecided'}
            size = lambda found_items: sum(len(_item_triples(item)) for item in found_items)  # noqa: E731
            differs = bool(FORMS_DIFFER & set(cell_ids))
            first = len(rows)
            for name in lines:
                row = dict(dict.fromkeys(VOTE_COLUMNS, ''), **state[name])
                row['voters'] = len(voters)
                if name in items:
                    lost, extra = right - items[name], items[name] - right - open_items
                    row.update(derived=size(items[name]))
                    if len(voters) < 2:
                        row['verdict'] = 'not tested'
                    else:
                        row.update(right=size(right), missing=size(lost), extra=size(extra),
                                   undecided=size(open_items))
                        row['verdict'] = ('forms differ' if differs and name in BASELINES else 'differs') \
                            if lost or extra else 'undecided' if open_items else 'agrees'
                rows.append(row)
            if len(voters) >= 2:
                for item in sorted(set().union(*items.values()), key=repr):
                    yes = [name for name in lines if name in items and item in items[name]]
                    no = [name for name in lines if name in items and item not in items[name]]
                    if no:
                        differences.write(json.dumps({
                            'input': input_id, 'rule_set': rule_set, 'verdict': verdicts.get(item, 'no voter'),
                            'new_node': item[0] == 'node',
                            'triples': [' '.join(x.n3() for x in t) for t in _item_triples(item)],
                            'derived_by': yes, 'not_derived_by': no}, ensure_ascii=False) + '\n')
            log('[%d/%d, %d min] %-14s %-14s %d voters: %s' % (
                index, len(todo), (time.time() - t_start) / 60, rule_set, input_id, len(voters),
                ', '.join('%s %s' % (row['reasoner'], row['verdict']) for row in rows[first:])))
    with open(os.path.join(folder, VOTE), 'w', encoding='utf-8', newline='') as fh:
        writer = csv.DictWriter(fh, VOTE_COLUMNS, lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
    records.summarize(folder)
    return folder, rows


def vote_report(rows):
    """Print the result of a vote: per line the number of cells of each
    verdict, and then every cell that is not in agreement."""
    verdicts = ('agrees', 'differs', 'forms differ', 'undecided', 'not tested', 'did not finish', 'no part')
    lines, count = [], {}
    for row in rows:
        kind = row['verdict'] if row['verdict'] in verdicts else 'no part'
        if row['reasoner'] not in lines:
            lines.append(row['reasoner'])
        count[row['reasoner'], kind] = count.get((row['reasoner'], kind), 0) + 1
    log('')
    log('The cells of each line by verdict. "no part": the line does not run every rule of the cell.')
    _table([['line'] + list(verdicts)] + [[name] + [count.get((name, kind), 0) for kind in verdicts]
                                          for name in lines])
    open_rows = [row for row in rows if row['verdict'] in verdicts[1:6]]
    if open_rows:
        log('')
        log('The cells that are not in agreement. The counts are rule triples.')
        _table([['rule set', 'input', 'line', 'verdict', 'voters', 'derived', 'right', 'missing', 'extra',
                 'undecided']] + [[row[key] for key in ('rule_set', 'input', 'reasoner', 'verdict', 'voters',
                                                        'derived', 'right', 'missing', 'extra', 'undecided')]
                                  for row in open_rows])


# --------------------------------------------------------------- the selftest

class _TimedLine:
    """A line without an engine, for the selftest: pass number i takes
    `seconds[i]`, and the pass `fails` ends with a timeout."""

    def __init__(self, seconds, fails=None):
        self.seconds, self.fails, self.passes = seconds, fails, 0

    def run(self, entry, timeout, **protocol):
        number, self.passes = self.passes, self.passes + 1
        ms = self.seconds[min(number, len(self.seconds) - 1)] * 1000.0
        if number == self.fails:
            return records.failed('selftest', 'timeout', 'no end', pass_ms=ms, input=entry['id'], **protocol)
        return dict(protocol, reasoner='selftest', status='ok', input=entry['id'], pass_ms=ms)


def selftest():
    """Test the passes of a cell without an engine: what `measure` writes
    for a fast cell, a slow cell and a cell that does not finish, and how
    `cell_states` counts whole and broken cells. Then test that each id of
    `FORMS_DIFFER` is the id of a rule. Returns the number of failures."""
    plan = Plan.__new__(Plan)

    def cell(mode, seconds, fails=None, k=K, n=N):
        out = []
        protocol = {'mode': mode, 'profile': 'rules', 'rule_set': 'A', 'k': k, 'n': n, 'slow': False}
        measure(_TimedLine(seconds, fails), mode, [{'id': 'input', 'triples': 1}], k, n, 600, protocol, out.append)
        return out

    def state(recs, k=K, n=N):
        return list(cell_states(recs, lambda c, slow: plan.passes(c, k, n, slow)).values())[0]

    def shape(recs):
        return [(r['k'], r['n'], r['slow'], r['measured']) for r in recs]

    failures = []

    def check(what, ok):
        if not ok:
            failures.append(what)
            log('FAILED: %s' % what)

    limit = float(SLOW_S)
    for mode in ('warm', 'rules'):
        fast = cell(mode, [limit, 1])
        check('%s: a first pass of %d seconds gives %d and %d passes' % (mode, SLOW_S, K, N),
              shape(fast) == [(K, N, False, False)] * K + [(K, N, False, True)] * N and state(fast) == 'done')
        slow = cell(mode, [limit + 0.1, 500])
        check('%s: a slower first pass gives %d and %d passes, and each record says so' % (mode, SLOW_K, SLOW_N),
              shape(slow) == [(SLOW_K, SLOW_N, True, False)] * SLOW_K + [(SLOW_K, SLOW_N, True, True)] * SLOW_N
              and state(slow) == 'done')
        row = records.summary(slow)[0]
        check('%s: the summary takes the median of the %d measured passes of a slow cell' % (mode, SLOW_N),
              (row['passes'], row['pass_ms_median'], row['k'], row['n'], row['slow'])
              == (SLOW_N, 500000.0, SLOW_K, SLOW_N, True))
        check('%s: only the first pass decides' % mode, len(cell(mode, [1, limit + 60])) == K + N)
        check('%s: a broken cell is partial, slow or not' % mode,
              all(state(slow[:i]) == 'partial' for i in range(1, len(slow)))
              and all(state(fast[:i]) == 'partial' for i in range(1, len(fast))))
        ended = cell(mode, [limit + 0.1], fails=2)
        check('%s: a pass that does not finish ends a slow cell' % mode,
              [r['status'] for r in ended] == ['ok', 'ok', 'timeout'] and state(ended) == 'ended'
              and ended[-1]['slow'] is True)
        first = cell(mode, [limit + 0.1], fails=0)
        check('%s: a first pass that does not finish ends the cell, and the cell is not slow' % mode,
              len(first) == 1 and first[0]['slow'] is False and state(first) == 'ended')
        one = cell(mode, [limit + 0.1], k=0, n=1)
        check('%s: a slow cell never has more passes than K and N' % mode,
              shape(one) == [(0, 1, True, True)] and state(one, 0, 1) == 'done')
    check('a cold cell has one pass', len(cell('cold', [limit + 0.1])) == 1)
    unknown = sorted(FORMS_DIFFER - set(all_ids()))
    check('each id of FORMS_DIFFER is a rule: %s' % ', '.join(unknown), not unknown)
    log('selftest: %s' % ('%d failures' % len(failures) if failures else 'passed'))
    return len(failures)


# ------------------------------------------------------------------- the CLI

def main(argv=None):
    parser = argparse.ArgumentParser(description='Quant1 and the pre-check of the reasoners of tools/reasoners/.')
    verbs = parser.add_subparsers(dest='verb', required=True)
    p = verbs.add_parser('inputs', help='make the input graphs and their manifest')
    p.add_argument('--no-worlds', action='store_true',
                   help='only the data of the rules: no state and no graph of a played world')
    p.add_argument('--only-worlds', action='store_true',
                   help='make only the inputs of the played worlds again: the states of the agreement, and the '
                        'graph at the end of each play of the audit evaluation. The other inputs stay as they are')
    p.add_argument('--only-rules', action='store_true',
                   help='make only the data of the rules again. The other inputs stay as they are')
    p.add_argument('--check', action='store_true', help='check the inputs that are there, and write nothing')
    p = verbs.add_parser('agree', help='compare the rule triples of the engines with the reference')
    p.add_argument('--engines', default=','.join(ENGINES), help='the reasoners, with a comma between them')
    p.add_argument('--profiles', default=','.join(PROFILES), help='rules, full, or both')
    p.add_argument('--inputs', default=','.join(AGREE_INPUTS), help='the ids of the inputs')
    p.add_argument('--changes', action='store_true',
                   help='give a session the first input whole, and each next input as the changes against '
                        'the input before it')
    p.add_argument('--timeout', type=float, default=TIMEOUT, help='seconds for one pass (default %(default)s)')
    p.add_argument('--heap', default=HEAP, help='the heap limit of a Java reasoner (default %(default)s)')
    p.add_argument('--vote', action='store_true',
                   help='no reference: the SWRL engines vote on each rule triple, over the data of the rules, '
                        'and each line is compared with the result. Takes --lines, --scale, --rules, '
                        '--no-together and --only-together, and not --engines, --profiles, --inputs and '
                        '--changes')
    p.add_argument('--lines', default=','.join(VOTE_LINES),
                   help='with --vote: the lines (default: %(default)s)')
    p.add_argument('--scale', type=int, default=SCALES[0],
                   help='with --vote: the number of witnesses of a rule in its data (default %(default)s)')
    p.add_argument('--rules', help='with --vote: the ids of the rules (default: all 82 rules)')
    p.add_argument('--no-together', action='store_true',
                   help='with --vote: each rule alone, without the passes over the data of all rules')
    p.add_argument('--only-together', action='store_true',
                   help='with --vote: only the passes over the data of all rules')
    p = verbs.add_parser('run', help='measure, and write a result folder')
    p.add_argument('--mode', default='warm',
                   help='cold, warm, rules, with a comma between them')
    p.add_argument('--rule-inputs',
                   help='the inputs of the mode rules: own-k<N> for the data of each rule itself with N '
                        'witnesses, or the id of one input for every rule (default: %s). With --resume: '
                        'more inputs for the folder, next to those that it holds' % ','.join(RULE_INPUTS))
    p.add_argument('--rules', help='the ids of the rules of the mode rules (default: all 82 rules)')
    p.add_argument('--no-together', action='store_true',
                   help='the mode rules runs each rule alone, without the pass with all its rules together')
    p.add_argument('--only-together', action='store_true',
                   help='the mode rules runs only the pass with all its rules together, and no rule alone')
    p.add_argument('--lines',
                   help='the lines of the comparison (default: %s, and with --resume the lines of the folder)'
                        % ','.join(LINES))
    p.add_argument('--resume', metavar='FOLDER',
                   help='go on in a result folder: run the cells of the lines that the folder does not hold '
                        'yet. Every other option comes from the folder. --lines can name other lines, so '
                        'that each line runs in a call of its own, and --rule-inputs can add inputs of '
                        'the mode rules, so that each scale runs in a call of its own')
    p.add_argument('--redo', help='with --resume: also run again the cells that ended with these statuses '
                                  '(timeout, error, skipped), with a comma between them')
    p.add_argument('--profiles', default=','.join(PROFILES), help='rules, full, or both')
    p.add_argument('--rule-sets', default='A,B',
                   help='A (the 18 rules of the audit), B (the 14 of them that HermiT runs), all (the 82 '
                        'rules), common (those of the 82 that every engine runs) (default: %(default)s)')
    p.add_argument('--inputs', default=','.join(RUN_INPUTS), help='the ids of the inputs of cold and warm')
    p.add_argument('--k', type=int, default=K, help='the warm passes that do not count (default %(default)s)')
    p.add_argument('--n', type=int, default=N, help='the measured warm passes (default %(default)s)')
    p.add_argument('--timeout', type=float, default=TIMEOUT, help='seconds for one pass (default %(default)s)')
    p.add_argument('--heap', default=HEAP, help='the heap limit of a Java reasoner (default %(default)s)')
    p.add_argument('--seed', type=int, default=1, help='the seed of the order (default %(default)s)')
    p.add_argument('--order', default='size', choices=('size', 'shuffle'),
                   help='size: from the smallest input to the largest, shuffled within one input. '
                        'shuffle: all cells shuffled')
    p.add_argument('--full-rule-sets',
                   help='the rule sets that also run under the profile full (default: all of --rule-sets)')
    p.add_argument('--out', help='the result folder. An existing folder gets more records')
    p = verbs.add_parser('expect', help='run each rule alone over its own data, one pass, and say whether '
                                        'each line derives the expected triples')
    p.add_argument('--scale', type=int, default=SCALES[0],
                   help='the number of witnesses of a rule in its data (default %(default)s)')
    p.add_argument('--rules', help='the ids of the rules (default: all 82 rules)')
    p.add_argument('--lines', default='swrlapi,openllet,hermit,graphdb,sparql',
                   help='the lines of the comparison (default: %(default)s)')
    p.add_argument('--profiles', default='rules', help='rules, full, or both (default: %(default)s)')
    p.add_argument('--timeout', type=float, default=TIMEOUT, help='seconds for one pass (default %(default)s)')
    p.add_argument('--heap', default=HEAP, help='the heap limit of a Java reasoner (default %(default)s)')
    p = verbs.add_parser('report', help='print the tables of a result folder, from its files alone')
    p.add_argument('folder')
    p.add_argument('--against', help='another result folder: compare the medians of the cells that both hold')
    p = verbs.add_parser('status', help='print where a result folder stands: the cells that are done and '
                                        'that are left, per line')
    p.add_argument('folder')
    verbs.add_parser('selftest', help='test the passes of a cell and the ids of FORMS_DIFFER, without an engine')
    args = parser.parse_args(argv)
    if args.verb == 'run' and (args.n < 1 or args.k < 0):
        parser.error('--n is 1 or more, and --k is 0 or more')
    if args.verb == 'selftest':
        return 1 if selftest() else 0
    if args.verb == 'status':
        status(args.folder)
        return 0
    if args.verb == 'inputs':
        found = manifest() if args.check else make_inputs(not args.no_worlds, args.only_rules, args.only_worlds)
        log('the inputs are in %s' % relative(INPUTS))
        return 1 if check_inputs(found) else 0
    if args.verb == 'expect':
        unknown = [x for x in args.lines.split(',') if x not in LINES]
        if unknown:
            sys.exit('not a line: %s' % ', '.join(unknown))
        folder = run(['rules'], args.lines.split(','), args.profiles.split(','), [], [], 0, 1, args.timeout,
                     args.heap, rule_inputs=['own-k%d' % args.scale],
                     rules=args.rules.split(',') if args.rules else None, together=False, kind='expect')
        report(folder)
    if args.verb == 'agree' and args.vote:
        lines = args.lines.split(',')
        unknown = [x for x in lines if x not in VOTE_LINES]
        if unknown:
            sys.exit('not a line of the vote: %s' % ', '.join(unknown))
        if args.changes or (args.no_together and args.only_together):
            sys.exit('--vote takes no --changes, and --no-together with --only-together leaves no cell')
        folder, rows = vote(lines, args.scale, args.rules.split(',') if args.rules else None, args.timeout,
                            args.heap, together='only' if args.only_together else not args.no_together)
        vote_report(rows)
        log('the result folder is %s' % relative(folder))
    elif args.verb == 'agree':
        folder, rows = agree(args.engines.split(','), args.profiles.split(','), args.inputs.split(','),
                             args.timeout, args.heap, args.changes)
        agreement_report(rows)
        log('the result folder is %s' % relative(folder))
    if args.verb == 'run':
        modes = args.mode.split(',')
        lines = args.lines.split(',') if args.lines else None if args.resume else list(LINES)
        redo = args.redo.split(',') if args.redo else []
        unknown = [m for m in modes if m not in MODES] + [x for x in lines or [] if x not in LINES] \
            + [s for s in redo if s not in ENDED]
        if unknown:
            sys.exit('not a mode, a line or a status of --redo: %s' % ', '.join(unknown))
        if redo and not args.resume:
            sys.exit('--redo needs --resume')
        if (args.no_together or args.only_together) and args.resume:
            sys.exit('--no-together and --only-together come from the folder with --resume')
        if args.no_together and args.only_together:
            sys.exit('--no-together and --only-together leave no cell of the mode rules')
        folder = run(modes, lines, args.profiles.split(','), args.rule_sets.split(','),
                     args.inputs.split(','), args.k, args.n, args.timeout, args.heap, args.seed, args.order,
                     args.out, args.full_rule_sets.split(',') if args.full_rule_sets else None,
                     args.rule_inputs.split(',') if args.rule_inputs else None,
                     args.rules.split(',') if args.rules else None,
                     together='only' if args.only_together else not args.no_together,
                     resume=args.resume, redo=redo)
        log('the result folder is %s' % relative(folder))
        status(folder)
    if args.verb == 'report':
        report(args.folder, args.against)
    return 0


if __name__ == '__main__':
    sys.exit(main())
