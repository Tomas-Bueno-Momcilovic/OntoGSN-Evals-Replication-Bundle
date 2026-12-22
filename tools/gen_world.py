#!/usr/bin/env python3
"""
gen_world.py -- writes a synthetic world: a root that a run can load and play.

    python tools/gen_world.py --out <folder> --world n5
    python tools/gen_world.py --out <folder> --products 3 --controls 5 --issues 6 --check
    python tools/gen_world.py --domain <folder>
    python tools/gen_world.py --check

    python hub.py --root <folder> run new 2025 --namespace <the namespace in process/play.json>
    python hub.py --root <folder> run load 2025
    python hub.py --root <folder> run play 2025 --no-snapshots

A world is the result of a scope (docs/TERMINOLOGY.md):

    Scope : AC_Templates x Criteria x Domain_Ontologies -> Worlds

The tool makes one domain ontology from the seed (`build`). The domain
ontology holds everything that a world can hold: every software product,
each control on each software product, the evidence files, the issues with
their responses, the questions with their answers, the scripts, the findings
with their resolutions or their refusals, the losses, the regulations, the
people and the mechanisms. It also
holds the part that a change enters after an audit cycle
(tools/gen_cia_domain.py): the code projects with their policies and pull
requests, the licences and the business processes. All names are invented
from syllables. The same seed gives the same domain ontology.

A criteria names the instances that one audit cycle takes (`criteria`): its
software products, its controls, its combinations of the two, its evidence
files, its issues, its questions, its findings and its losses. `WORLDS` gives the sizes of each world of the
evaluations, and the size options give the sizes of another world. The
sizes say how many instances a criteria takes, in the order of the domain
ontology:

* The first software products and the first controls.
* Each control on one software product, in turn. With `--every-product`,
  each control on every software product.
* The first evidence files of each evidence type of a combination: 1, or
  the numbers of `--files`.
* The first issues that stand on one of these evidence files.
* The first questions, the first findings, the first findings with a
  refusal and the first losses that stand on one of these combinations.

`scope` gives the world: the instances of the criteria, and what the RSC
template reads around them (`ALWAYS`, `AUDIT_ROLES`, `FOLLOW`, `BACK`). A
scope only removes. So each count of a world follows one rule:

| Count | The rule |
| --- | --- |
| Regulations | One for each control, with 2 requirements |
| Mechanisms | One for each evidence type, and one for each software product |
| Persons | One owner and one developer for each software product, 2 compliance officers and 2 auditors |
| Issues | A size of the world, with the three kinds: evidence, relation and claim |
| Scripts | One for each software product |
| Questions | A size of the world, with the kinds of `QUESTIONS` in turn |
| Findings | Two sizes of the world: the findings with a resolution, and the findings with a refusal |
| Losses | A size of the world |

The worlds of `WORLDS` are nested: each world is a part of the next one.
The domain ontology holds its issues so: the issues of the first world come
first and stand on its evidence files, then the issues that the second
world adds, and so on. It holds its questions and its findings in the same
way.

The root of a world has the layout of the hub. The loader
(tools/ac/loader.py) and the play (tools/ac/play.py) feed it to the runner.
The tool writes

* kg/nf/nf-data.ttl: the organization with its people, software products,
  policies, controls, procedures, evidence files, issues and responses.
* kg/regulation/regulation-data.ttl: the regulations and their items.
* kg/ado/ado-data.ttl and kg/business/business-data.ttl: the part of the
  domain ontology that a change enters. No read of the audit takes it. The
  change impact analysis reads it (tools/eval_cia.py).
* process/: a copy of load.json, load/*.rq and play/*.rq of the folder
  world/process/ of the hub, and a play.json: the base of that folder, with
  the reads, the order and the answers of the paths that the base does not
  hold.
* assurance/instantiation/world.*.labels.json: the words of each evidence
  file, issue and response. A question and a finding have their words with
  the issues, and an answer and a resolution with the responses.
* assurance/argument/manual-mechanisms.ttl: the manual checks.
* files/: one small text file per evidence file.
* criteria.json: the criteria of the world.

`--domain` writes the whole domain ontology in the same layout, without
process/, and the criteria of each world of `WORLDS` under criteria/.

The copied queries stay unchanged. So the data uses the names that they
hold: the namespaces of world/kg/, the audit `nf:RSCAudit` and the
year 2025. The root has no copy of the pattern: the runner takes the hub's.
Every world is an RSC audit: only the criteria differ.

A control on a software product is a combination, with two procedures: one
for each evidence type, design and implementation (DnI) and test of
effectiveness (ToE). The reads know these two evidence types only. Each
evidence file is an artefact of its own in the run: the play names no
artefact part of a file.

Each software product has an owner and a developer. The owner is
responsible for the procedures of the product and makes its ToE files. The
developer makes its DnI files and writes the responses.

The manual mechanisms: the owner checks the first ToE file of the software
product under the control with the same place in the order, with a
mechanism of the product. A compliance officer checks every other file,
with one mechanism for each evidence type.

Each issue stands on one evidence file and has a response, so the play
ends. The kinds come in turn (evidence, relation, claim), and so do the
raisers of the evidence and relation issues (compliance, auditor, owner).
An auditor raises every claim issue: only the auditor's revision request
has an arrow to Revise Controls. A claim issue adds one evidence file, made
after the issue: the play delivers it in the second round. An issue takes
an evidence file without an issue while one is left, and a claim issue
takes a control without a claim issue while one is left.

A play of a world takes the six paths of the process. A world with one
control takes five: all but `fail`.

* `automation`: a script of the developer makes the first DnI file of each
  software product, under the control with the same place in the order. The
  play makes the file with the script each time.
* `clarification`: a question stands at the box of the role that asks it. A
  compliance officer asks about a control at Define Control, an owner about
  an evidence file at Interpret Evidence Request, a developer about an
  evidence file at Retrieve Evidence, and an auditor about a control at
  Check Control Compliance. Each question has an answer, so the play ends.
  The first four questions take each box of the path. In two more kinds,
  the role that the process asks first cannot answer and passes the
  question on. A question takes the combination with the fewest questions.
* `resolution`: a finding makes its control not compliant at Check Control
  Compliance, one time. Its resolution is implemented, and the evidence of
  the control is made and checked again. On a combination with a question
  of the auditor, the finding comes with the answer. A finding takes a
  combination without a finding while one is left.
* `fail`: a loss says that an evidence file cannot be produced. At Retrieve
  Evidence, the play takes the arrow to Fail: Missing Evidence, and the
  combination of the file gets no compliance check. So a loss takes a
  combination without a finding, without a question of the auditor and
  without a claim issue, and a ToE file without an issue and without a
  question. A finding with a refusal has no resolution: the role that
  refuses decides the box where the resolution ends in Fail: Cannot Resolve
  (`REFUSALS`). The three roles come in turn, so three such findings take
  the three arrows into that box.

`--check` with `--out` tests the written world without a play: in seconds,
and in a few minutes for the world `worst`. It compares the written files
with the scope. Then it runs every read of the written load.json and
play.json over the world and prints the rows. It fails when a play would
stop: an issue without a response, a question without an answer, a finding
without a resolution and without a refusal, a control that is not
compliant, a claim issue that no auditor raised, a combination whose
questions, findings or loss the play spec cannot act out, or more tasks
than a play acts on (`LIMIT` of tools/ac/play.py). The rows give the least number of tasks of a play.

`--check` alone tests the worlds of `WORLDS` together: each world has the
counts of the rules above, each world holds each kind of thing that another
world holds (a world with one control holds no refusal and no loss), each
world is a part of the next one, and the reads of each
world are complete.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import shutil
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
#: The template of a world: the schemas of its domain ontologies (kg/), and
#: the reads of the loader and of the play with their specs (process/).
TEMPLATE = os.path.join(ROOT, 'world')

NF = 'https://w3id.org/OntoGSN/example/n-financials/nf#'
REG = 'https://w3id.org/OntoGSN/example/n-financials/regulation#'
ADO = 'https://w3id.org/OntoGSN/example/n-financials/ado#'
GSNAUG = 'https://w3id.org/OntoGSN/augmentation#'
SCHEMA = 'http://schema.org/'
SPACE = 'https://w3id.org/OntoGSN/example/synthetic/%s'

#: The year that load/software.rq reads.
YEAR = '2025'
LABELS = 'assurance/instantiation/world.%s.labels.json'
MECHANISMS = 'assurance/argument/manual-mechanisms.ttl'
CRITERIA = 'criteria.json'
#: The files of the graphs of a root, by the name of the graph.
GRAPHS = {'world': 'kg/nf/nf-data.ttl', 'regulation': 'kg/regulation/regulation-data.ttl',
          'mechanisms': MECHANISMS, 'ado': 'kg/ado/ado-data.ttl', 'business': 'kg/business/business-data.ttl'}
#: The graphs of the part that a change enters. No read of the audit takes them.
AROUND = ('ado', 'business')

#: The worlds of the evaluations, from small to large: the sizes of the
#: criteria of each one. `worst` has the size of the biggest recorded RSC
#: audit (docs/FINDINGS.md). The domain ontology has the largest size of each
#: kind, and the issues of all worlds.
WORLDS = {
    'n1': {'products': 1, 'controls': 1, 'issues': 3, 'questions': 4, 'findings': 1},
    'n5': {'products': 5, 'controls': 5, 'issues': 5, 'questions': 6, 'findings': 2, 'refusals': 2, 'losses': 1},
    'n10': {'products': 10, 'controls': 10, 'issues': 15, 'questions': 12, 'findings': 4, 'refusals': 3,
            'losses': 1},
    'n20': {'products': 20, 'controls': 20, 'issues': 30, 'questions': 24, 'findings': 8, 'refusals': 6,
            'losses': 2},
    'worst': {'products': 20, 'controls': 20, 'every_product': True, 'files': {'DnI': 2, 'ToE': 1}, 'issues': 50,
              'questions': 36, 'findings': 12, 'refusals': 9, 'losses': 2},
}
#: The sizes that a criteria has when its sizes do not name them.
DEFAULTS = {'every_product': False, 'files': {'DnI': 1, 'ToE': 1}, 'questions': 0, 'findings': 0, 'refusals': 0,
            'losses': 0}
#: The requirements of a regulation, and the people of the audit itself.
ITEMS, OFFICERS, AUDITORS = 2, 2, 2

SYLLABLES = ('bal dax fen gri hux jad kor lum mir nel pol quo ryn sul tov vek wex yal zim zor '
             'bre cav dor eld fro gan hib isk jun kel lod mur nav orb pim rud sen tul urv').split()

#: The issue kinds, in turn: (the name, nf:targetKind, words of the issue, words of the response).
KINDS = (('evidence', 'EvidenceItem', 'a gap in %s', 'the file made again in full'),
         ('relation', 'SupportLink', '%s does not cover the whole year', 'the file made again for the whole year'),
         ('claim', 'Claim', '%s shows a case that the control does not cover',
          'the control changed to cover the case'))
#: The raisers of the evidence and relation issues, in turn: (the role, the
#: check box of its issues). The role decides the box (play/issues.rq).
RAISERS = (('Role_Compliance', 'check-2'), ('Role_Auditor', 'check-3'), ('Role_Owner', 'check-1'))
#: The raiser of a claim issue. The process has no other way to Revise Controls.
CLAIM_RAISER = ('Role_Auditor', 'check-3')
#: The question kinds, in turn: (the name, the role that asks, the role
#: that answers, the evidence type of the file that the question is about,
#: words of the question, words of the answer). The role that asks decides
#: the box of the question, and the two roles decide who passes it on
#: (play/RQ-RSC-play_questions.rq, play/RQ-RSC-play_passes.rq). The first
#: four kinds take each box of the path `clarification`. In the last two,
#: the role that the process asks first cannot answer, and passes the
#: question on.
QUESTIONS = (('control', 'Role_Compliance', 'Role_Auditor', None, 'which systems the control %s covers',
              'every system of the software product'),
             ('request', 'Role_Owner', 'Role_Compliance', 'DnI', 'which period %s covers', 'the whole year'),
             ('retrieval', 'Role_Developer', 'Role_Owner', 'ToE', 'which store holds %s', 'the audit file exchange'),
             ('compliance', 'Role_Auditor', 'Role_Developer', None, 'what the sample for %s holds',
              'every record of the year'),
             ('request, passed on', 'Role_Owner', 'Role_Auditor', 'DnI', 'which release %s describes',
              'the release at the end of the year'),
             ('retrieval, passed on', 'Role_Developer', 'Role_Compliance', 'ToE', 'which records %s samples',
              'the records of each quarter'))
#: The kind whose answer comes back to Define Control. The evidence request
#: then runs again for the combination, so the kind takes a combination
#: without a claim issue: the play counts the rounds of a claim issue by the
#: visits of the evidence request.
BACK_TO_CONTROL = 'request, passed on'
#: The words of a finding and of its resolution.
FINDING = ('the control %s on %s misses a second reviewer', 'a second reviewer is now required')
#: The refusals of a finding, in turn: (the role that refuses, the words of
#: the refusal). The role decides the box where the resolution ends, and how
#: it ends (play/RQ-RSC-play_refusals.rq): a compliance officer and an owner
#: decline the request, and a developer finds the resolution infeasible.
REFUSALS = (('Role_Compliance', 'the regulation asks for no review of an exception'),
            ('Role_Owner', 'the process has no person for a review of an exception'),
            ('Role_Developer', 'the system keeps no record of an exception'))
#: The words of a finding that gets a refusal.
REFUSED = 'the control %s on %s has no review of its exceptions'
#: The kinds of the fail ends. A world with one control holds none: a loss
#: ends its control, and the one combination has a finding already.
FAIL_KINDS = ('Refusal', 'Loss')
#: The words of a loss: an evidence file that cannot be produced.
LOSS = 'the store that held %s was retired, and no copy of the file is left'
ROLES = (('Role_Owner', 'Process/Software Owner'), ('Role_Developer', 'Developer'),
         ('Role_Compliance', 'Compliance Officer'), ('Role_Auditor', 'Auditor'))
TESTS = (('DnI', 'designAndImplementation', 'Design & Implementation', 'Design record'),
         ('ToE', 'testOfEffectiveness', 'Test of Effectiveness', 'Sample of the records'))

# What the RSC template reads around the instances of a criteria. The local
# names are terms of `nf:`.
#: The classes whose instances every world holds: the organization, and
#: the fixed lists of the audit.
ALWAYS = ('Organization', 'Role', 'auditType', 'IssueTarget', 'Audit')
#: The roles whose people every world holds: the people of the audit itself.
AUDIT_ROLES = ('Role_Compliance', 'Role_Auditor')
#: A world holds what an instance names with one of these properties.
FOLLOW = ('hasOwner', 'requiredBy', 'createdBy', 'storedIn', 'hasResponsiblePerson', 'raisedBy', 'generatedBy')
#: A world holds what names an instance with one of these properties: the
#: response to an issue, and the audit statement of a procedure.
BACK = (NF + 'responds', 'http://www.w3.org/1999/02/22-rdf-syntax-ns#subject')


class Names:
    """Invented names from syllables. Each name comes once."""

    def __init__(self, seed):
        self.random = random.Random(seed)
        self.used = set()

    def word(self, syllables=2):
        while True:
            text = ''.join(self.random.choice(SYLLABLES) for _ in range(syllables))
            if text not in self.used:
                self.used.add(text)
                return text.capitalize()

    def code(self):
        """Three capital letters, for the number of a control. Each comes
        once, until none is left."""
        free = [s for s in SYLLABLES if s.upper() not in self.used]
        while True:
            text = self.random.choice(SYLLABLES).upper()
            if text not in self.used or not free:
                self.used.add(text)
                return text

    def key(self):
        """Eight hex digits, the key of an evidence file."""
        while True:
            text = '%08x' % self.random.getrandbits(32)
            if text not in self.used:
                self.used.add(text)
                return text


class WorldError(ValueError):
    """Sizes that the domain ontology does not hold, or a criteria that names
    no instance of it."""


def sizes_of(sizes):
    """The sizes of a criteria, each one named."""
    full = dict(DEFAULTS, **sizes)
    full['files'] = dict(full['files'])
    return full


def _largest():
    """The sizes of the domain ontology: the largest of each kind in `WORLDS`."""
    worlds = [sizes_of(sizes) for sizes in WORLDS.values()]
    return {'products': max(w['products'] for w in worlds), 'controls': max(w['controls'] for w in worlds),
            'files': {test[0]: max(w['files'][test[0]] for w in worlds) for test in TESTS}}


def select(domain, sizes):
    """The software products, the controls, the combinations and the evidence
    files that sizes take from a domain ontology, in its order."""
    sizes = sizes_of(sizes)
    for kind in ('products', 'controls'):
        if not 1 <= sizes[kind] <= len(domain[kind]):
            raise WorldError('the domain ontology has %d %s: a criteria takes 1 to %d of them, and not %d'
                             % (len(domain[kind]), kind, len(domain[kind]), sizes[kind]))
    for test, number in sizes['files'].items():
        if not 1 <= number <= domain['sizes']['files'][test]:
            raise WorldError('the domain ontology has %d %s files for each combination: a criteria takes 1 to %d, '
                             'and not %d' % (domain['sizes']['files'][test], test, domain['sizes']['files'][test],
                                             number))
    products, controls = domain['products'][:sizes['products']], domain['controls'][:sizes['controls']]
    if sizes['every_product']:
        combinations = [(control, product) for control in controls for product in products]
    else:
        combinations = [(control, products[c % len(products)]) for c, control in enumerate(controls)]
    evidence = [file for pair in combinations for test in TESTS
                for file in domain['pairs'][pair][test[0]][:sizes['files'][test[0]]]]
    return products, controls, combinations, evidence


def criteria(domain, sizes, name=None):
    """The criteria of one audit cycle: the instances of the domain ontology
    that sizes take."""
    products, controls, combinations, evidence = select(domain, sizes)
    chosen, issues = set(evidence), []
    for issue in domain['issues']:
        if len(issues) < sizes['issues'] and issue['file'] in chosen:
            issues.append(issue['name'])
            if issue['later']:
                evidence.append(issue['later'])
    if len(issues) < sizes['issues']:
        raise WorldError('the domain ontology has %d issues on the evidence files of these sizes, and not %d'
                         % (len(issues), sizes['issues']))
    sizes = sizes_of(sizes)
    pairs = set(combinations)
    questions = [q['name'] for q in domain['questions']
                 if q['pair'] in pairs and q['file'] in chosen | {None}][:sizes['questions']]
    findings = [f['name'] for f in domain['findings'] if f['pair'] in pairs][:sizes['findings']]
    refusals = [f['name'] for f in domain['refusals'] if f['pair'] in pairs][:sizes['refusals']]
    losses = [one['name'] for one in domain['losses'] if one['pair'] in pairs and one['file'] in chosen][:sizes['losses']]
    for what, found in (('questions', questions), ('findings', findings), ('refusals', refusals),
                        ('losses', losses)):
        if len(found) < sizes[what]:
            raise WorldError('the domain ontology has %d %s on the combinations of these sizes, and not %d'
                             % (len(found), what, sizes[what]))
    return {'about': 'The criteria of one audit cycle: the instances of the domain ontology that the cycle takes, '
                     'each by its name in the knowledge graph (tools/gen_world.py, seed %d). A scope with the RSC '
                     'template gives the world.' % domain['seed'],
            'world': name, 'seed': domain['seed'], 'sizes': sizes_of(sizes), 'software': products,
            'controls': controls, 'combinations': [list(pair) for pair in combinations], 'evidence': evidence,
            'issues': issues, 'questions': questions, 'findings': findings, 'refusals': refusals, 'losses': losses}


def build(seed=1):
    """The domain ontology: its graphs (organization, regulation, mechanisms),
    the part that a change enters (`around`, by item), the three label
    tables, the files, and the names of its instances in their order."""
    import rdflib
    from rdflib import Literal, Namespace, RDF, RDFS, XSD
    import gen_cia_domain
    nf, reg = Namespace(NF), Namespace(REG)
    gsnaug, schema = Namespace(GSNAUG), Namespace(SCHEMA)
    names = Names(seed)
    org = names.word(3)
    space = SPACE % org.lower()
    mech = Namespace(space + '/case#')
    largest = _largest()

    g, r, m = rdflib.Graph(), rdflib.Graph(), rdflib.Graph()

    def en(text):
        return Literal(text, lang='en')

    def stamp(month, day, hour=9):
        return Literal('%s-%02d-%02dT%02d:00:00' % (YEAR, month, day, hour), datatype=XSD.dateTime)

    def thing(graph, node, kind, label, **facts):
        graph.add((node, RDF.type, kind))
        graph.add((node, RDFS.label, label))
        for name, value in facts.items():
            for one in value if isinstance(value, list) else [value]:
                graph.add((node, nf[name], one))
        return node

    # ---- the organization, the roles and the people of the audit
    thing(g, nf[org], nf.Organization, en(org),
          description=en('An organization that tools/gen_world.py invented (seed %d).' % seed))
    for role, label in ROLES:
        thing(g, nf[role], nf.Role, en(label))

    def person(role):
        label = '%s %s' % (names.word(2), names.word(2))
        return thing(g, nf[label.replace(' ', '')], nf.naturalPerson, Literal(label),
                     hasRole=nf[role], worksFor=nf[org])

    people = {'Role_Compliance': [person('Role_Compliance') for _ in range(OFFICERS)],
              'Role_Auditor': [person('Role_Auditor') for _ in range(AUDITORS)]}

    # ---- the software products, each with an owner, a developer and a repository
    exchange = thing(g, nf['Folder_Exchange'], nf.Folder, en('Audit file exchange of %s, %s' % (org, YEAR)))
    products = []
    for _ in range(largest['products']):
        label = names.word(3)
        owner, developer = person('Role_Owner'), person('Role_Developer')
        node = thing(g, nf[label], nf.SoftwareProduct, en(label), hasOwner=owner,
                     description=en('A system of %s (invented).' % org))
        folder = thing(g, nf['Folder_Repo_' + label.lower()], nf.Folder, en('Repository %s' % label.lower()))
        products.append({'node': node, 'label': label, 'owner': owner, 'developer': developer, 'folder': folder})

    # ---- the two evidence types
    for _test, local, label, _words in TESTS:
        thing(g, nf[local], nf.auditType, en(label))

    # ---- the regulations and their items: one regulation for each control
    items = []
    for _ in range(largest['controls']):
        label = names.word(2)
        source = reg[label]
        r.add((source, RDF.type, reg.Regulation))
        r.add((source, RDFS.label, Literal(label)))
        r.add((source, reg.fullName, en('The %s rules (invented)' % label)))
        own = []
        for k in range(1, ITEMS + 1):
            number = '%d.%d' % (1 + (k - 1) // 3, 1 + (k - 1) % 3)
            item = reg['%s_%s' % (label, number)]
            r.add((item, RDF.type, reg.Reference))
            r.add((item, RDFS.label, en('%s %s' % (label, number))))
            r.add((item, reg.hasRefNum, Literal('%s %s' % (label, number))))
            r.add((item, reg.fullText, en('The institution keeps the %s of every system in order, and records it.'
                                          % names.word(2).lower())))
            r.add((item, reg.hasSource, source))
            own.append(item)
        items.append(own)

    # ---- the audit
    audit = thing(g, nf['RSCAudit'], nf.Audit, en('Regulatory Software Controls'), audits=nf[org])

    # ---- the controls, each with a policy, and each on every software
    # product with two procedures
    labels = {'evidence': {}, 'issue': {}, 'response': {}}
    files, paths, pairs, where, checks = {}, {}, {}, {}, []

    def evidence(procedure, product, control, test, words, by, folder, when, tail):
        key = names.key()
        name = '%s-%s-%s-%s.txt' % (product['label'].lower(), control.lower(), test.lower(), tail)
        path = 'files/%s/%s' % (product['label'].lower(), name)
        thing(g, nf['File_' + key], nf.File, Literal(name), hasPath=Literal(path), storedIn=folder,
              createdBy=by, createdOn=when, hasYear=Literal(YEAR, datatype=XSD.gYear))
        g.add((procedure, nf.groundedBy, nf['File_' + key]))
        statement = '%s of %s on %s, part %s' % (words, control, product['label'], tail)
        labels['evidence']['File_' + key] = {'statement': statement, 'file': name}
        files[path] = statement + '.\n\nA synthetic evidence file (tools/gen_world.py).\n'
        paths['File_' + key] = path
        return 'File_' + key

    controls = []
    for c in range(largest['controls']):
        number = '%s-%02d' % (names.code(), c + 1)
        controls.append(number)
        policy = thing(g, nf['POL_' + number], nf.Policy, en('%s standard' % number),
                       requiredBy=list(items[c]), description=en('What %s asks of the control %s.' % (org, number)))
        control = thing(g, nf[number], nf.Control, en('Control %s' % number), hasRefNum=Literal(number),
                        requiredBy=policy, description=en('An invented control, number %s.' % number))
        for p, product in enumerate(products):
            pair = pairs[(number, product['label'])] = {'place': (c, p)}
            for test, local, _label, words in TESTS:
                name = '%s_%s_%s' % (number, product['label'], test)
                procedure = thing(g, nf[name], nf.Procedure,
                                  Literal('%s on %s (%s)' % (number, product['label'], test)),
                                  implements=control, controls=product['node'], facilitates=nf[local],
                                  hasResponsiblePerson=product['owner'], hasStatus=Literal('active'))
                g.add((control, nf.implementedBy, procedure))
                thing(g, nf['Statement_' + name], RDF.Statement, Literal('Audit statement of ' + name),
                      refersTo=audit, hasYear=Literal(YEAR, datatype=XSD.gYear), Status=Literal('Approve'))
                g.add((nf['Statement_' + name], RDF.subject, procedure))
                design = test == TESTS[0][0]
                pair[test] = []
                for n in range(1, largest['files'][test] + 1):
                    file = evidence(procedure, product, number, test, words,
                                    product['developer'] if design else product['owner'],
                                    product['folder'] if design else exchange, stamp(2 + c % 6, 1 + n), '%d' % n)
                    pair[test].append(file)
                    where[file] = {'pair': (number, product['label']), 'test': test, 'procedure': procedure,
                                   'product': product}
                    # The owner checks one file of each software product.
                    checks.append((file, test, product if (not design and n == 1 and c == p) else None))
                    if design and n == 1 and c == p:
                        # A script of the developer makes one file of each software product.
                        script = thing(g, nf['Script_' + product['label']], nf.Script,
                                       Literal('Export-%s.ps1' % product['label']), createdBy=product['developer'])
                        g.add((nf[file], nf.generatedBy, script))

    # ---- the issues and the responses, world by world
    for _name, kind, _a, _b in KINDS:
        thing(g, nf[kind], nf.IssueTarget, en(kind))
    issues, held, claimed, earlier, others = [], {}, set(), set(), 0
    domain = {'seed': seed, 'sizes': largest, 'products': [p['label'] for p in products], 'controls': controls,
              'pairs': pairs}
    orders = []
    for sizes in WORLDS.values():
        sizes = sizes_of(sizes)
        _products, _controls, combinations, _files = select(domain, sizes)
        # The combinations in the order of the issues: the control and the
        # software product with the same place first, then one place apart.
        order = sorted(combinations, key=lambda pair: ((pairs[pair]['place'][1] - pairs[pair]['place'][0])
                                                       % len(products), pairs[pair]['place'][0]))
        order = [pair for pair in order if pair not in earlier] + [pair for pair in order if pair in earlier]
        orders.append((sizes, order))
        slots = [pairs[pair][test][n] for n in range(max(sizes['files'].values())) for flip in (0, 1)
                 for k, pair in enumerate(order) for test in [TESTS[(k + 1 + flip) % 2][0]] if n < sizes['files'][test]]
        slots = [file for file in slots if file not in earlier] + [file for file in slots if file in earlier]
        place = {file: k for k, file in enumerate(slots)}
        earlier |= set(slots) | set(combinations)
        while len(issues) < sizes['issues']:
            j = len(issues)
            kind_name, kind, issue_words, response_words = KINDS[j % len(KINDS)]
            if kind == 'Claim':
                role, box = CLAIM_RAISER
            else:
                role, box = RAISERS[others % len(RAISERS)]
                others += 1
            # An evidence file without an issue while one is left, and for a
            # claim issue a control without one while one is left.
            file = min(slots, key=lambda f: (kind == 'Claim' and where[f]['pair'][0] in claimed,
                                             box in held.get(f, ()), len(held.get(f, ())), place[f]))
            held.setdefault(file, []).append(box)
            at = where[file]
            number, product = at['pair'][0], at['product']
            if kind == 'Claim':
                claimed.add(number)
            raiser = product['owner'] if role == 'Role_Owner' else people[role][j % len(people[role])]
            name = str(g.value(nf[file], RDFS.label))
            issue = thing(g, nf['Issue_I%d' % (j + 1)], nf.Issue, Literal('I-%d' % (j + 1)),
                          raisedAgainst=at['procedure'], targetKind=nf[kind], concernsFile=nf[file], raisedBy=raiser,
                          createdOn=stamp(10, 1 + j % 28), description=en((issue_words % name).capitalize() + '.'))
            thing(g, nf['Response_R%d' % (j + 1)], nf.Response, Literal('R-%d' % (j + 1)), responds=issue,
                  createdBy=product['developer'], createdOn=stamp(11, 1 + j % 28),
                  description=en(response_words.capitalize() + '.'))
            labels['issue']['Issue_I%d' % (j + 1)] = 'Issue I-%d (%s)' % (j + 1, issue_words % name)
            labels['response']['Response_R%d' % (j + 1)] = 'Response R-%d (%s)' % (j + 1, response_words)
            later = None
            if kind == 'Claim':
                # The evidence of the changed control, made after the issue.
                words = next(t[3] for t in TESTS if t[0] == at['test'])
                later = evidence(at['procedure'], product, number, at['test'], words + ', after the change',
                                 product['developer'], exchange, stamp(11, 1 + j % 28, 8), 'i%d' % (j + 1))
                where[later] = at
                checks.append((later, at['test'], None))
            issues.append({'name': 'Issue_I%d' % (j + 1), 'response': 'Response_R%d' % (j + 1), 'file': file,
                           'later': later, 'kind': kind_name, 'role': role,
                           'where': '%s on %s, %s' % (number, product['label'], name)})

    # ---- the questions with their answers, and the findings with their
    # resolutions, world by world. A question takes the combination with the
    # fewest questions, and a finding a combination without a finding.
    by_product = {p['label']: p for p in products}
    with_claim = {where[issue['file']]['pair'] for issue in issues if issue['kind'] == 'claim'}
    questions, findings, refusals, losses, asked, found = [], [], [], [], {}, set()
    troubled = {issue[key] for issue in issues for key in ('file', 'later') if issue[key]}
    for sizes, order in orders:
        place = {pair: k for k, pair in enumerate(order)}
        while len(questions) < sizes['questions']:
            j = len(questions)
            kind, asks, answers, test, question_words, answer_words = QUESTIONS[j % len(QUESTIONS)]
            pair = min(order, key=lambda one: (kind == BACK_TO_CONTROL and one in with_claim,
                                               kind in asked.get(one, ()), len(asked.get(one, ())), place[one]))
            asked.setdefault(pair, []).append(kind)
            number, product = pair[0], by_product[pair[1]]
            file = pairs[pair][test][0] if test else None
            procedure = nf['%s_%s_%s' % (number, product['label'], test or TESTS[0][0])]

            def who(role):
                return {'Role_Owner': product['owner'], 'Role_Developer': product['developer']}.get(role) \
                    or people[role][j % len(people[role])]
            about = str(g.value(nf[file], RDFS.label)) if file else number
            facts = {'concernsFile': nf[file]} if file else {}
            question = thing(g, nf['Question_Q%d' % (j + 1)], nf.Question, Literal('Q-%d' % (j + 1)),
                             raisedAgainst=procedure, raisedBy=who(asks), createdOn=stamp(9, 1 + j % 28),
                             description=en((question_words % about).capitalize() + '?'), **facts)
            thing(g, nf['Answer_A%d' % (j + 1)], nf.Answer, Literal('A-%d' % (j + 1)), responds=question,
                  createdBy=who(answers), createdOn=stamp(9, 1 + j % 28, 15),
                  description=en(answer_words.capitalize() + '.'))
            labels['issue']['Question_Q%d' % (j + 1)] = 'Question Q-%d (%s)' % (j + 1, question_words % about)
            labels['response']['Answer_A%d' % (j + 1)] = 'Answer A-%d (%s)' % (j + 1, answer_words)
            questions.append({'name': 'Question_Q%d' % (j + 1), 'answer': 'Answer_A%d' % (j + 1), 'pair': pair,
                              'file': file, 'kind': kind,
                              'where': '%s on %s%s' % (number, product['label'], ', ' + about if file else '')})
        # A loss ends the evidence of its combination, so the combination
        # gets no compliance check: it takes one without a finding, without
        # a question of the auditor and without a claim issue, and a ToE
        # file without an issue and without a question.
        while len(losses) < sizes['losses']:
            j = len(losses)
            about = {q['file'] for q in questions}
            pair = min(order, key=lambda one: (one in found, 'compliance' in asked.get(one, ()), one in with_claim,
                                               pairs[one]['ToE'][0] in troubled | about, -place[one]))
            found.add(pair)
            number, product = pair[0], by_product[pair[1]]
            file = pairs[pair]['ToE'][0]
            words = LOSS % str(g.value(nf[file], RDFS.label))
            thing(g, nf['Loss_L%d' % (j + 1)], nf.Loss, Literal('L-%d' % (j + 1)),
                  raisedAgainst=nf['%s_%s_%s' % (number, product['label'], 'ToE')], concernsFile=nf[file],
                  raisedBy=product['developer'], createdOn=stamp(10, 1 + j % 28),
                  description=en(words.capitalize() + '.'))
            labels['issue']['Loss_L%d' % (j + 1)] = 'Loss L-%d (%s)' % (j + 1, words)
            losses.append({'name': 'Loss_L%d' % (j + 1), 'pair': pair, 'file': file,
                           'where': '%s on %s, %s' % (number, product['label'], str(g.value(nf[file], RDFS.label)))})
        # A finding with a refusal takes a combination without a finding
        # and without a claim issue.
        while len(refusals) < sizes['refusals']:
            j = len(refusals)
            role, words = REFUSALS[j % len(REFUSALS)]
            pair = min(order, key=lambda one: (one in found, one in with_claim, place[one]))
            found.add(pair)
            number, product = pair[0], by_product[pair[1]]
            who = {'Role_Owner': product['owner'], 'Role_Developer': product['developer']}.get(role) \
                or people[role][j % len(people[role])]
            finding = thing(g, nf['Finding_U%d' % (j + 1)], nf.Finding, Literal('U-%d' % (j + 1)),
                            raisedAgainst=nf['%s_%s_%s' % (number, product['label'], TESTS[0][0])],
                            raisedBy=people['Role_Auditor'][j % len(people['Role_Auditor'])],
                            createdOn=stamp(12, 1 + j % 28),
                            description=en((REFUSED % (number, product['label'])).capitalize() + '.'))
            thing(g, nf['Refusal_X%d' % (j + 1)], nf.Refusal, Literal('X-%d' % (j + 1)), responds=finding,
                  createdBy=who, createdOn=stamp(12, 1 + j % 28, 15), description=en(words.capitalize() + '.'))
            labels['issue']['Finding_U%d' % (j + 1)] = 'Finding U-%d (%s)' % (j + 1,
                                                                            REFUSED % (number, product['label']))
            refusals.append({'name': 'Finding_U%d' % (j + 1), 'refusal': 'Refusal_X%d' % (j + 1), 'pair': pair,
                             'role': role, 'where': '%s on %s' % (number, product['label'])})
        while len(findings) < sizes['findings']:
            j = len(findings)
            pair = min(order, key=lambda one: (one in found, place[one]))
            found.add(pair)
            number, product = pair[0], by_product[pair[1]]
            finding = thing(g, nf['Finding_F%d' % (j + 1)], nf.Finding, Literal('F-%d' % (j + 1)),
                            raisedAgainst=nf['%s_%s_%s' % (number, product['label'], TESTS[0][0])],
                            raisedBy=people['Role_Auditor'][j % len(people['Role_Auditor'])],
                            createdOn=stamp(12, 1 + j % 28),
                            description=en((FINDING[0] % (number, product['label'])).capitalize() + '.'))
            thing(g, nf['Resolution_S%d' % (j + 1)], nf.Resolution, Literal('S-%d' % (j + 1)), responds=finding,
                  createdBy=product['developer'], createdOn=stamp(12, 1 + j % 28, 15),
                  description=en(FINDING[1].capitalize() + '.'))
            labels['issue']['Finding_F%d' % (j + 1)] = 'Finding F-%d (%s)' % (j + 1, FINDING[0] % (number, product['label']))
            labels['response']['Resolution_S%d' % (j + 1)] = 'Resolution S-%d (%s)' % (j + 1, FINDING[1])
            findings.append({'name': 'Finding_F%d' % (j + 1), 'resolution': 'Resolution_S%d' % (j + 1),
                             'pair': pair, 'where': '%s on %s' % (number, product['label'])})

    # ---- the manual mechanisms: the owner checks one ToE file of the
    # software product, a compliance officer checks every other file
    def mechanism(ident, label):
        node = mech[ident]
        m.add((node, RDF.type, gsnaug.Mechanism))
        m.add((node, schema.identifier, Literal(ident)))
        m.add((node, RDFS.label, en(label)))
        m.add((node, gsnaug.automated, Literal(False)))
        return node

    by_test = {'DnI': mechanism('M-manual-design-read', 'Manual review of the design record against the control'),
               'ToE': mechanism('M-manual-records-sample', 'Manual review of a sample of the records')}
    for file, test, product in checks:
        node = by_test[test] if product is None else mechanism(
            'M-manual-recert-' + product['label'].lower(), 'Manual check of the sign-offs of %s' % product['label'])
        m.add((mech[file.replace('File_', 'Ev_')], gsnaug.checkableWith, node))

    domain.update(org=org, space=space, graphs={'world': g, 'regulation': r, 'mechanisms': m},
                  around=gen_cia_domain.around(g, seed=seed), labels=labels, files=files, paths=paths,
                  issues=issues, questions=questions, findings=findings, refusals=refusals, losses=losses)
    return domain


def scope(domain, chosen):
    """The world of a criteria: the instances that the criteria names, and
    what the RSC template reads around them. It has the parts of a domain
    ontology, so it can be written as one. A criteria that names no instance
    of the domain ontology is a WorldError."""
    from rdflib import Namespace, RDF, URIRef
    nf, reg, mech = Namespace(NF), Namespace(REG), Namespace(domain['space'] + '/case#')
    g, r, m = (domain['graphs'][name] for name in ('world', 'regulation', 'mechanisms'))
    instances = set(g.subjects(RDF.type, None))

    named = {nf[name] for name in chosen['software'] + chosen['controls'] + chosen['evidence'] + chosen['issues']
             + chosen.get('questions', []) + chosen.get('findings', []) + chosen.get('refusals', [])
             + chosen.get('losses', [])}
    named |= {nf['%s_%s_%s' % (control, product, test[0])] for control, product in chosen['combinations']
              for test in TESTS}
    missing = sorted(str(node) for node in named - instances)
    if missing:
        raise WorldError('the criteria names %d instances that the domain ontology does not hold, such as %s'
                         % (len(missing), missing[0]))
    kept = set(named)
    for kind in ALWAYS:
        kept |= set(g.subjects(RDF.type, nf[kind]))
    for role in AUDIT_ROLES:
        kept |= set(g.subjects(nf.hasRole, nf[role]))
    todo = list(kept)
    while todo:
        node = todo.pop()
        found = [o for name in FOLLOW for o in g.objects(node, nf[name]) if o in instances]
        found += [s for name in BACK for s in g.subjects(URIRef(name), node)]
        for other in found:
            if other not in kept:
                kept.add(other)
                todo.append(other)

    def part(graph, nodes):
        out = type(graph)()
        for s in nodes:
            for triple in graph.triples((s, None, None)):
                out.add(triple)
        return out

    world = type(g)()
    for s, p, o in g:
        if s in kept and (o in kept or o not in instances):
            world.add((s, p, o))
    required = {o for s in kept for o in g.objects(s, nf.requiredBy) if o not in instances}
    regulation = part(r, required | {source for item in required for source in r.objects(item, reg.hasSource)})
    checked = {mech[name.replace('File_', 'Ev_')] for name in chosen['evidence']}
    mechanisms = part(m, checked | {o for s in checked for o in m.objects(s, None)})
    around = {item: triples for item, triples in domain['around'].items() if item in kept}
    names = set(chosen['issues']) | set(chosen.get('questions', [])) | set(chosen.get('findings', [])) \
        | set(chosen.get('refusals', [])) | set(chosen.get('losses', []))
    issues = [issue for issue in domain['issues'] if issue['name'] in names]
    questions = [question for question in domain['questions'] if question['name'] in names]
    findings = [finding for finding in domain['findings'] if finding['name'] in names]
    refusals = [finding for finding in domain['refusals'] if finding['name'] in names]
    losses = [loss for loss in domain['losses'] if loss['name'] in names]
    taken = set(chosen['evidence'])
    answers = [i['response'] for i in issues] + [q['answer'] for q in questions] + [f['resolution'] for f in findings]
    labels = {'evidence': {k: v for k, v in domain['labels']['evidence'].items() if k in taken},
              'issue': {name: domain['labels']['issue'][name] for name in sorted(names)},
              'response': {name: domain['labels']['response'][name] for name in sorted(answers)}}
    paths = {name: domain['paths'][name] for name in chosen['evidence']}
    return dict(domain, graphs={'world': world, 'regulation': regulation, 'mechanisms': mechanisms}, around=around,
                labels=labels, paths=paths, files={path: domain['files'][path] for path in paths.values()},
                issues=issues, questions=questions, findings=findings, refusals=refusals, losses=losses,
                criteria=chosen)


def graphs_of(made):
    """The graphs of a domain ontology or of a world, by the name of
    `GRAPHS`: its three graphs, and the part that a change enters as the
    Azure DevOps export and the rest. Each graph has its prefixes."""
    import rdflib
    from rdflib import Namespace
    out = dict(made['graphs'])
    for name in AROUND:
        out[name] = rdflib.Graph()
    for triples in made['around'].values():
        for triple in triples:
            out['ado' if str(triple[0]).startswith(ADO) else 'business'].add(triple)
    out['world'].bind('nf', Namespace(NF))
    out['regulation'].bind('reg', Namespace(REG))
    for prefix, ns in (('mech', made['space'] + '/case#'), ('gsnaug', GSNAUG), ('schema', SCHEMA)):
        out['mechanisms'].bind(prefix, Namespace(ns))
    for name in AROUND:
        out[name].bind('ado', Namespace(ADO))
        out[name].bind('nf', Namespace(NF))
    return out


def counts(made):
    """[(the kind, the number)] of the things of a domain ontology or of a world."""
    from rdflib import Namespace, RDF
    nf, reg, gsnaug = Namespace(NF), Namespace(REG), Namespace(GSNAUG)
    g, r, m = (made['graphs'][name] for name in ('world', 'regulation', 'mechanisms'))

    def number(graph, kind):
        return len(set(graph.subjects(RDF.type, kind)))

    return [('regulations', number(r, reg.Regulation)), ('requirements', number(r, reg.Reference)),
            ('products', number(g, nf.SoftwareProduct)), ('people', number(g, nf.naturalPerson)),
            ('controls', number(g, nf.Control)), ('policies', number(g, nf.Policy)),
            ('procedures', number(g, nf.Procedure)), ('evidence files', number(g, nf.File)),
            ('issues', number(g, nf.Issue)), ('responses', number(g, nf.Response)),
            ('questions', number(g, nf.Question)), ('answers', number(g, nf.Answer)),
            ('scripts', number(g, nf.Script)), ('findings', number(g, nf.Finding)),
            ('resolutions', number(g, nf.Resolution)), ('refusals', number(g, nf.Refusal)),
            ('losses', number(g, nf.Loss)), ('mechanisms', number(m, gsnaug.Mechanism))]


#: The boxes of a play of a world, in the order the play takes their tasks.
#: The boxes of a resolution stand before Generate Evidence: every issue of a
#: control gets its resolution before the evidence of the control is made
#: again, one time.
ORDER = ('start', 'interpret-law', 'provide-interpreted-requirement', 'define-control', 'request-clarification-2',
         'generate-clarification-2', 'request-evidence', 'interpret-evidence-request', 'request-clarification-3',
         'generate-clarification-3', 'request-resolution', 'interpret-resolution-request-1',
         'interpret-resolution-request-2', 'implement-resolution', 'fail-cannot-resolve', 'generate-evidence',
         'automate-evidence-generation', 'retrieve-evidence', 'request-clarification-4', 'generate-clarification-4',
         'fail-missing-evidence', 'provide-evidence', 'check-1', 'provide-evidence-2', 'check-2', 'provide-evidence-3', 'check-3',
         'request-revision-3', 'request-revision-2', 'request-revision-1', 'revise-controls',
         'revise-evidence-generation', 'check-control-compliance', 'request-clarification-1',
         'interpret-clarification-1', 'interpret-clarification-2', 'generate-clarification-1',
         'generate-report-entry', 'end')
#: The reads of a play of a world that the base of the play spec does not have.
READS = {
    'questions': {'from': 'kg/nf', 'query': 'play/RQ-RSC-play_questions.rq',
                  'match': ['software', 'control', 'evidence', 'clarification'], 'new': 'clarification'},
    'passes': {'from': 'kg/nf', 'query': 'play/RQ-RSC-play_passes.rq', 'match': ['clarification']},
    'answers': {'from': 'kg/nf', 'query': 'play/RQ-RSC-play_answers.rq', 'match': ['clarification']},
    'scripts': {'from': 'kg/nf', 'query': 'play/RQ-RSC-play_scripts.rq', 'match': ['software', 'control', 'evidence']},
    'findings': {'from': 'kg/nf', 'query': 'play/RQ-RSC-play_findings.rq', 'match': ['software', 'control', 'issue'],
                 'new': 'issue'},
    'refusals': {'from': 'kg/nf', 'query': 'play/RQ-RSC-play_refusals.rq', 'match': ['software', 'control', 'issue']},
    'losses': {'from': 'kg/nf', 'query': 'play/RQ-RSC-play_losses.rq', 'match': ['software', 'control', 'evidence']},
}


def _paths(boxes):
    """Add the answers of a play of a world to the boxes of the base of the
    play spec: the paths `automation`, `clarification`, `resolution` and `fail`."""

    def ask(box):
        return {'read': 'questions', 'at': 'asked', 'to': box}

    question = {'rows': [{'read': 'questions', 'at': 'box', 'new': True, 'columns': ['clarification', 'issue_label']}]}
    answer = {'rows': [{'read': 'passes', 'here': 'box', 'columns': ['new_issue']},
                       {'read': 'answers', 'here': 'box', 'columns': ['response_label']}]}
    for n in (1, 2, 3, 4):
        boxes['request-clarification-%d' % n] = dict(question)
        boxes['generate-clarification-%d' % n] = dict(answer)
    # With the answer, the auditor goes on with the check, and the developer
    # hands the answer back up.
    boxes['request-clarification-1']['take'] = 'check-control-compliance'
    boxes['generate-clarification-1']['take'] = 'interpret-clarification-2'
    boxes['define-control']['take'] = [ask('request-clarification-2'), 'request-evidence']
    boxes['interpret-evidence-request']['take'] = [ask('request-clarification-3'), 'retrieve-evidence']
    # A file with a script is made by the script, each time.
    # A file with a loss cannot be produced: the evidence of its control fails.
    boxes['retrieve-evidence']['take'] = [{'read': 'losses', 'to': 'fail-missing-evidence'},
                                          ask('request-clarification-4'),
                                          {'from': 'generate-evidence', 'to': 'provide-evidence'},
                                          {'read': 'scripts', 'to': 'generate-evidence'}, 'provide-evidence']
    boxes['generate-evidence']['take'] = [{'from': 'automate-evidence-generation', 'to': 'retrieve-evidence'},
                                          {'read': 'scripts', 'to': 'automate-evidence-generation'},
                                          'retrieve-evidence']
    boxes['automate-evidence-generation'] = {'rows': [{'read': 'scripts', 'columns': ['script'], 'required': True}]}
    # A finding makes the control not compliant, one time. After the answer
    # to a question of the auditor, the finding is recorded.
    boxes['check-control-compliance']['rows'].append(
        {'read': 'findings', 'round': 'round', 'columns': ['compliant', 'issue', 'issue_label']})
    boxes['check-control-compliance']['take'] = [ask('request-clarification-1'), 'happy']
    boxes['generate-report-entry']['take'] = [{'offered': True, 'to': 'request-resolution', 'new': True}, 'end']
    # A refusal ends the resolution at the box of the role that refuses.
    refuse = {'read': 'refusals', 'here': 'box', 'to': 'fail-cannot-resolve'}
    boxes['interpret-resolution-request-1'] = {'take': [refuse, 'interpret-resolution-request-2']}
    boxes['interpret-resolution-request-2'] = {'take': [refuse, 'implement-resolution']}
    boxes['implement-resolution'] = {'rows': [{'read': 'findings', 'columns': ['response', 'response_label']},
                                              {'read': 'issues', 'columns': ['response_label']}],
                                     'take': [refuse, 'generate-evidence']}
    boxes['fail-cannot-resolve'] = {'rows': [{'read': 'refusals', 'columns': ['outcome'], 'required': True}]}
    boxes['fail-missing-evidence'] = {'rows': [{'read': 'losses', 'columns': ['issue', 'issue_label'],
                                                'required': True}]}
    return boxes


def play_spec(made, run=YEAR):
    """The play spec of the world: the base (world/process/play.json), with
    its own run, words and start values, and with the reads, the order and
    the answers of the paths that the base does not hold (`READS`, `ORDER`,
    `_paths`)."""
    with open(os.path.join(TEMPLATE, 'process', 'play.json'), encoding='utf-8') as fh:
        spec = json.load(fh)
    org = made['org']
    spec['about'] = ('The RSC audit of %s at one scope (tools/gen_world.py, seed %d), acted out over a run whose domain '
                     'the loader entered (load.json). %s. Every issue has a response, every question an answer and '
                     'every finding a resolution or a refusal, so the play ends.'
                     % (org, made['seed'], ', '.join('%d %s' % (n, what) for what, n in counts(made))))
    spec['reads'].update(json.loads(json.dumps(READS)))
    spec['order'] = list(ORDER)
    _paths(spec['boxes'])
    spec['run'] = run
    spec['label'] = '%s %s' % (org, run)
    spec['namespace'] = '%s/audit-domain/%s#' % (made['space'], run)
    for name, how in spec['words'].items():
        how['file'] = LABELS % name.replace('_label', '')
    for read in spec['reads'].values():
        if read['from'].endswith('.ttl'):
            read['from'] = MECHANISMS
    spec['boxes']['start']['values'] = {
        'organization': org,
        'domain_ontology': 'The organization and audit ontology of %s (kg/nf)' % org}
    return spec


def write(out, made, run=None, more=None):
    """Write a world as a root, with its play spec for the run `run`. Without
    `run`, write a domain ontology: the same layout without process/. `more`
    holds other JSON files, by their path. Returns the play spec, or None."""

    def path(rel):
        full = os.path.join(out, *rel.split('/'))
        os.makedirs(os.path.dirname(full), exist_ok=True)
        return full

    def text(rel, content):
        with open(path(rel), 'w', encoding='utf-8', newline='\n') as fh:
            fh.write(content)

    def data(rel, content):
        text(rel, json.dumps(content, indent=1, ensure_ascii=False) + '\n')

    for name, graph in graphs_of(made).items():
        graph.serialize(path(GRAPHS[name]), format='turtle')
    for kind, table in made['labels'].items():
        data(LABELS % kind, {'about': 'The words of each %s of the synthetic world, keyed by its name in the '
                                      'knowledge graph (tools/gen_world.py).' % kind, 'labels': table})
    for rel, content in made['files'].items():
        text(rel, content)
    for rel, content in (more or {}).items():
        data(rel, content)
    if run is None:
        return None
    # The reads of the template, unchanged.
    source = os.path.join(TEMPLATE, 'process')
    shutil.copyfile(os.path.join(source, 'load.json'), path('process/load.json'))
    for folder in ('load', 'play'):
        for name in sorted(os.listdir(os.path.join(source, folder))):
            if name.endswith('.rq'):
                shutil.copyfile(os.path.join(source, folder, name), path('process/%s/%s' % (folder, name)))
    spec = play_spec(made, run)
    data('process/play.json', spec)
    return spec


def differs(out, made):
    """The files of a written root that do not hold the graphs of `made`."""
    import rdflib
    faults = []
    for name, graph in graphs_of(made).items():
        written = rdflib.Graph()
        try:
            written.parse(os.path.join(out, *GRAPHS[name].split('/')))
        except OSError:
            faults.append('%s is missing' % GRAPHS[name])
            continue
        if set(written) != set(graph):
            faults.append('%s is not the scope of the domain ontology under the criteria' % GRAPHS[name])
    return faults


def check(out):
    """Run every read of the written load and play specs over the written
    world, with rdflib alone. Returns the report lines and the faults. A
    fault is what stops a play: an issue without a response, a question
    without an answer, a control that is not compliant, a claim issue that
    no auditor raised, a combination whose questions or findings the play
    spec cannot act out, a finding without a resolution and without a
    refusal, a loss on a combination or on a file that the play acts on in
    another way, a product label that is not its identifier, more tasks
    than the limit of a play."""
    import glob
    import re
    import rdflib
    from ac.play import LIMIT

    graphs = {}

    def graph(source):
        if source not in graphs:
            path = os.path.join(out, *source.split('/'))
            found = sorted(glob.glob(os.path.join(path, '**', '*.ttl'), recursive=True)) \
                if os.path.isdir(path) else [path]
            graphs[source] = rdflib.Graph()
            for one in found:
                graphs[source].parse(one)
        return graphs[source]

    def term(value):
        return rdflib.URIRef(value) if value.startswith(('http://', 'https://')) else rdflib.Literal(value)

    def select(spec, read, bound=None):
        with open(os.path.join(out, 'process', *read['query'].split('/')), encoding='utf-8') as fh:
            res = graph(read['from']).query(fh.read(), initBindings=bound or {})
        return [{str(v): str(r[i]) for i, v in enumerate(res.vars) if r[i] is not None} for r in res]

    def count(rows, column):
        return len({row.get(column) for row in rows})

    def per(rows, column):
        seen = {}
        for row in rows:
            seen.setdefault(row.get(column), set()).add(row.get('issue'))
        return ', '.join('%s %d' % (key, len(seen[key])) for key in sorted(seen)) or 'none'

    with open(os.path.join(out, 'process', 'load.json'), encoding='utf-8') as fh:
        load = json.load(fh)
    with open(os.path.join(out, 'process', 'play.json'), encoding='utf-8') as fh:
        play = json.load(fh)
    lines, faults, rows = [], [], {}
    for read in load['reads']:
        if read.get('per'):
            found = []
            for earlier in rows[read['per']]:
                found += select(load, read, {v: term(earlier[c]) for v, c in read['bind'].items() if c in earlier})
        else:
            found = select(load, read)
        rows[read['name']] = found
        lines.append('load %-12s %d rows' % (read['name'], len(found)))
        if not found:
            faults.append('the load read %s gives no row' % read['name'])
    for row in rows['software']:
        if re.sub(r'[^A-Za-z0-9.]', '', row['software_label']) != row['software_label']:
            faults.append('the product label %r is not its identifier' % row['software_label'])

    space = {'namespace': rdflib.URIRef(play['namespace'])}
    played = {name: select(play, read, space) for name, read in play['reads'].items()}
    for name, found in played.items():
        lines.append('play %-12s %d rows' % (name, len(found)))
    evidence, issues, compliance = played['evidence'], played['issues'], played['compliance']
    lines.append('products %d, controls %d, requirements %d, people %d, procedures %d'
                 % (count(rows['software'], 'software_label'), count(rows['controls'], 'control'),
                    count(rows['requirements'], 'requirement'), count(rows['people'], 'person_name'),
                    len(rows['procedures'])))
    lines.append('evidence rows %d (%d in round 2), evidence files %d'
                 % (len(evidence), sum(1 for row in evidence if row.get('round') == '2'), count(evidence, 'evidence')))
    lines.append('issues %d: by fault: %s. By check box: %s' % (count(issues, 'issue'), per(issues, 'at_fault'),
                                                                 per(issues, 'box')))
    places = {}
    for row in issues:
        places.setdefault((row['evidence'], row['box']), set()).add(row['issue'])
    lines.append('evidence files with several issues at one check box: %d'
                 % sum(1 for found in places.values() if len(found) > 1))
    silent = sorted({row['issue'] for row in issues if not row.get('response')})
    lines.append('issues with a response: %d of %d' % (count(issues, 'issue') - len(silent), count(issues, 'issue')))
    if silent:
        faults.append('no response to %s: the play has no answer for it' % ', '.join(silent))
    stray = sorted({row['issue'] for row in issues if row['at_fault'] == 'claim' and row['box'] != 'check-3'})
    if stray:
        faults.append('the claim issue %s is not raised at check-3: the process has no arrow for it'
                      % ', '.join(stray))
    questions, findings = played.get('questions', []), played.get('findings', [])
    answered = {row['clarification'] for row in played.get('answers', [])}
    passed = {row['clarification'] for row in played.get('passes', [])}
    lines.append('questions %d: by box: %s. Passed on: %d. Files with a script: %d. Findings: %d'
                 % (len(questions), ', '.join('%s %d' % (box, sum(1 for row in questions if row['box'] == box))
                                              for box in sorted({row['box'] for row in questions})) or 'none',
                    len(passed), len(played.get('scripts', [])), len(findings)))
    silent = sorted(row['clarification'] for row in questions if row['clarification'] not in answered)
    if silent:
        faults.append('no answer to %s at a box of the process: the play has no answer for it' % ', '.join(silent))
    claims = {(row['software'], row['control']) for row in issues if row['at_fault'] == 'claim'}
    audit, back = {}, []
    for row in questions:
        pair = (row['software'], row['control'])
        if row['box'] == 'request-clarification-1':
            audit.setdefault(pair, []).append(row['clarification'])
        if row['box'] == 'request-clarification-3' and row['clarification'] in passed and pair in claims:
            back.append(row['clarification'])
    if back:
        faults.append('the question %s comes back to Define Control on a combination with a claim issue: the '
                      'play counts the rounds of the claim issue by the visits of the evidence request'
                      % ', '.join(sorted(back)))
    twice = sorted(', '.join(found) for found in audit.values() if len(found) > 1)
    if twice:
        faults.append('two questions of an auditor on one combination (%s): the play records a finding after '
                      'one answer' % '; '.join(twice))
    several = {}
    for row in findings:
        several.setdefault((row['software'], row['control']), []).append(row['issue'])
    twice = sorted(', '.join(found) for found in several.values() if len(found) > 1)
    if twice:
        faults.append('two findings on one combination (%s): the play records one finding at a check'
                      % '; '.join(twice))
    refusals, losses = played.get('refusals', []), played.get('losses', [])
    lines.append('refusals %d: by box: %s. Losses: %d'
                 % (len(refusals), ', '.join('%s %d' % (box, sum(1 for row in refusals if row['box'] == box))
                                             for box in sorted({row['box'] for row in refusals})) or 'none',
                    len(losses)))
    open_findings = sorted(row['issue'] for row in findings if not row.get('response')
                           and row['issue'] not in {r['issue'] for r in refusals})
    if open_findings:
        faults.append('no resolution and no refusal for %s: the play has no answer for it' % ', '.join(open_findings))
    lost = {(row['software'], row['control']) for row in losses}
    stuck = sorted('%s on %s' % (control, software) for software, control in lost
                   if (software, control) in several or (software, control) in audit or (software, control) in claims)
    if stuck:
        faults.append('a loss on a combination with a finding, a question of an auditor or a claim issue (%s): '
                      'the combination gets no compliance check' % ', '.join(stuck))
    held = sorted(row['issue'] for row in losses
                  if any(other.get('evidence') == row['evidence'] for other in issues + questions))
    if held:
        faults.append('the loss %s is on an evidence file with an issue or a question' % ', '.join(held))
    bad = ['%s on %s' % (row['control'], row['software']) for row in compliance if row.get('compliant') != 'true']
    lines.append('compliance: %d of %d "true"' % (len(compliance) - len(bad), len(compliance)))
    if bad:
        faults.append('not compliant: %s' % ', '.join(bad))
    # The tasks of a play, at least: 9 for each evidence file (the choice at
    # interpret-evidence-request, the box and the choice at retrieve-evidence,
    # the three boxes provide-evidence and the three checks), 5 for each
    # control claim (the choice at define-control, request-evidence,
    # interpret-evidence-request, the box and the choice at
    # check-control-compliance), 1 for each control (define-control) and 5 for
    # the play (start, interpret-law, provide-interpreted-requirement,
    # generate-report-entry, end). An issue adds more.
    tasks = 9 * len(evidence) + 5 * len(compliance) + count(rows['controls'], 'control') + 5
    lines.append('tasks of a play: at least %d, and a play stops after %d' % (tasks, LIMIT))
    if tasks >= LIMIT:
        faults.append('a play takes at least %d tasks, and it stops after %d (LIMIT of tools/ac/play.py)'
                      % (tasks, LIMIT))
    for column, how in play['words'].items():
        with open(os.path.join(out, *how['file'].split('/')), encoding='utf-8') as fh:
            known = json.load(fh)['labels']
        missing = {row[how['by']] for found in played.values() for row in found
                   if row.get(how['by']) and row[how['by']] not in known}
        if missing:
            faults.append('no %s for %s' % (column, ', '.join(sorted(missing))))
    return lines, faults


def check_worlds(seed=1, say=print):
    """Test the worlds of `WORLDS` together: the counts of each world, the
    kinds of things, each world as a part of the next one, and the reads of
    each world. Returns the faults."""
    from rdflib import RDF
    domain = build(seed)
    say('the domain ontology: %s' % ', '.join('%d %s' % (n, what) for what, n in counts(domain)))
    made, kinds, faults = {}, {}, []
    for name, sizes in WORLDS.items():
        sizes = sizes_of(sizes)
        made[name] = world = scope(domain, criteria(domain, sizes, name))
        graphs = graphs_of(world)
        kinds[name] = {(graph, str(o)) for graph, triples in graphs.items() for o in triples.objects(None, RDF.type)}
        kinds[name] |= {('issue', issue['kind']) for issue in world['issues']}
        number = dict(counts(world))
        say('%-6s %s' % (name, ', '.join('%d %s' % (n, what) for what, n in counts(world))))
        rules = (('regulations', number['controls'], 'one for each control'),
                 ('requirements', ITEMS * number['controls'], '%d for each regulation' % ITEMS),
                 ('mechanisms', len(TESTS) + number['products'],
                  'one for each evidence type and one for each software product'),
                 ('people', 2 * number['products'] + OFFICERS + AUDITORS,
                  'one owner and one developer for each software product, %d compliance officers and %d auditors'
                  % (OFFICERS, AUDITORS)),
                 ('issues', sizes['issues'], 'the size of the world'),
                 ('responses', number['issues'], 'one for each issue'),
                 ('scripts', number['products'], 'one for each software product'),
                 ('questions', sizes['questions'], 'the size of the world'),
                 ('answers', number['questions'], 'one for each question'),
                 ('findings', sizes['findings'] + sizes['refusals'], 'the two sizes of the world'),
                 ('resolutions', sizes['findings'], 'one for each finding without a refusal'),
                 ('refusals', sizes['refusals'], 'the size of the world'),
                 ('losses', sizes['losses'], 'the size of the world'))
        for what, expected, rule in rules:
            if number[what] != expected:
                faults.append('%s has %d %s, and not %d: %s' % (name, number[what], what, expected, rule))
    everything = set().union(*kinds.values())
    for name in WORLDS:
        # A world with one control holds no fail end (`FAIL_KINDS`).
        free = {('world', NF + kind) for kind in FAIL_KINDS} if sizes_of(WORLDS[name])['controls'] == 1 else set()
        lacks = sorted(everything - kinds[name] - free)
        if lacks:
            faults.append('%s holds no %s, which another world holds'
                          % (name, ', '.join('%s (%s)' % (kind.rsplit('#', 1)[-1], graph) for graph, kind in lacks)))
    order = list(WORLDS)
    for small, large in zip(order, order[1:]):
        a, b = made[small], made[large]
        ga, gb = graphs_of(a), graphs_of(b)
        outside = [name for name in GRAPHS if not set(ga[name]) <= set(gb[name])]
        outside += ['the %s labels' % kind for kind in a['labels'] if not a['labels'][kind].items() <= b['labels'][kind].items()]
        outside += ['the files'] * (not a['files'].items() <= b['files'].items())
        if outside:
            faults.append('%s is no part of %s: %s' % (small, large, ', '.join(outside)))
    say('each world is a part of the next one: %s' % ('no' if any(' is no part of ' in f for f in faults) else 'yes'))
    for name, world in made.items():
        out = tempfile.mkdtemp(prefix='hubworld-')
        try:
            write(out, world, YEAR, more={CRITERIA: world['criteria']})
            found = differs(out, world)
            lines, stops = check(out)
            say('%-6s the reads are %s. %s' % (name, 'NOT complete' if stops else 'complete', lines[-1].capitalize()))
            faults += ['%s: %s' % (name, fault) for fault in found + stops]
        finally:
            shutil.rmtree(out, ignore_errors=True)
    return faults


def files_of(text):
    """The value of --files: one number for both evidence types, or the number of
    the DnI files and of the ToE files with a comma. Returns the number per type."""
    try:
        numbers = [int(part) for part in str(text).split(',')]
    except ValueError:
        numbers = []
    if len(numbers) == 1:
        numbers *= 2
    if len(numbers) != len(TESTS) or min(numbers) < 1:
        raise argparse.ArgumentTypeError('one number, or two numbers with a comma, each at least 1: not %r' % text)
    return {test[0]: number for test, number in zip(TESTS, numbers)}


def main(argv=None):
    ap = argparse.ArgumentParser(description='Write a synthetic world that a run can load and play: the scope of '
                                             'one domain ontology under a criteria.')
    ap.add_argument('--out', help='the root of the world to write, a new or an empty folder')
    ap.add_argument('--domain', help='a new or an empty folder for the whole domain ontology, with the criteria of '
                                     'each world of the evaluations')
    ap.add_argument('--world', choices=list(WORLDS),
                    help='a world of the evaluations. Without it, the size options give the criteria')
    ap.add_argument('--n', type=int, help='the size: the default of the software products and of the controls '
                                          '(default 1)')
    ap.add_argument('--products', type=int, help='the software products (default: n)')
    ap.add_argument('--controls', type=int, help='the controls, each on one software product, in turn (default: n)')
    ap.add_argument('--every-product', action='store_true',
                    help='each control applies to every software product, and not to one in turn')
    ap.add_argument('--files', type=files_of,
                    help='the evidence files of each evidence type of a combination: one number for both, or the '
                         'DnI files and the ToE files with a comma, for example 2,1 (default 1)')
    ap.add_argument('--issues', type=int,
                    help='the issues, each with a response (default: the controls, and at least %d)' % len(KINDS))
    ap.add_argument('--questions', type=int, help='the questions, each with an answer (default 0)')
    ap.add_argument('--findings', type=int, help='the findings, each with a resolution (default 0)')
    ap.add_argument('--refusals', type=int, help='the findings with a refusal and no resolution (default 0)')
    ap.add_argument('--losses', type=int, help='the evidence files that cannot be produced (default 0)')
    ap.add_argument('--seed', type=int, default=1, help='the seed of the domain ontology (default 1)')
    ap.add_argument('--run', default=YEAR, help='the name of the run in play.json (default %s)' % YEAR)
    ap.add_argument('--check', action='store_true',
                    help='with --out: compare the written world with the scope, run the reads of the load and the '
                         'play over it and report their rows, without a play. Alone: test the worlds of the '
                         'evaluations together')
    args = ap.parse_args(argv)
    given = [name for name in ('n', 'products', 'controls', 'files', 'issues', 'questions', 'findings', 'refusals',
                               'losses')
             if getattr(args, name) is not None]
    given += ['every-product'] * args.every_product
    if args.world and given:
        ap.error('--world names the criteria: leave out --%s' % ', --'.join(given))
    if not args.out and (args.world or given):
        ap.error('--out names the root of the world')
    for folder in (args.out, args.domain):
        if folder and os.path.isdir(folder) and os.listdir(folder):
            ap.error('%s holds files already: name a new or an empty folder' % folder)
    if not args.out and not args.domain:
        if not args.check:
            ap.error('name --out, --domain or --check')
        faults = check_worlds(args.seed)
        for fault in faults:
            print('FAULT: ' + fault, file=sys.stderr)
        print('the worlds are %s' % ('NOT in order' if faults else 'in order'))
        return 1 if faults else 0

    if args.world:
        sizes = WORLDS[args.world]
    else:
        n = 1 if args.n is None else args.n
        sizes = {'products': n if args.products is None else args.products,
                 'controls': n if args.controls is None else args.controls, 'every_product': args.every_product}
        if args.files:
            sizes['files'] = args.files
        sizes['issues'] = max(len(KINDS), sizes['controls']) if args.issues is None else args.issues
        for what in ('questions', 'findings', 'refusals', 'losses'):
            sizes[what] = getattr(args, what) or 0
        if min(sizes[what] for what in ('issues', 'questions', 'findings', 'refusals', 'losses')) < 0:
            ap.error('--issues, --questions, --findings, --refusals and --losses are at least 0')
    code = 0
    domain = build(args.seed)
    if args.out:
        try:
            made = scope(domain, criteria(domain, sizes, args.world))
        except WorldError as exc:
            ap.error(str(exc))
        spec = write(args.out, made, args.run, more={CRITERIA: made['criteria']})
        print('wrote %s: %s' % (args.out, ', '.join('%d %s' % (n, what) for what, n in counts(made))))
        for n, issue in enumerate(made['issues'], 1):
            print('  issue %s: %s, raised by %s, on %s' % (issue['name'].replace('Issue_I', 'I-'), issue['kind'],
                                                           issue['role'].replace('Role_', '').lower(), issue['where']))
        for question in made['questions']:
            print('  question %s: %s, on %s' % (question['name'].replace('Question_Q', 'Q-'), question['kind'],
                                                question['where']))
        for finding in made['findings']:
            print('  finding %s: on %s' % (finding['name'].replace('Finding_F', 'F-'), finding['where']))
        for finding in made['refusals']:
            print('  finding %s: refused by %s, on %s' % (finding['name'].replace('Finding_U', 'U-'),
                                                          finding['role'].replace('Role_', '').lower(),
                                                          finding['where']))
        for loss in made['losses']:
            print('  loss %s: on %s' % (loss['name'].replace('Loss_L', 'L-'), loss['where']))
        print('next:')
        print('  python hub.py --root %s run new %s --namespace %s' % (args.out, spec['run'], spec['namespace']))
        print('  python hub.py --root %s run load %s' % (args.out, spec['run']))
        print('  python hub.py --root %s run play %s --no-snapshots' % (args.out, spec['run']))
    if args.domain:
        write(args.domain, domain, more={'criteria/%s.json' % name: criteria(domain, s, name)
                                         for name, s in WORLDS.items()})
        print('wrote the domain ontology %s: %s' % (args.domain, ', '.join('%d %s' % (n, what)
                                                                           for what, n in counts(domain))))
    if args.out and args.check:
        found = differs(args.out, made)
        lines, faults = check(args.out)
        print('check of the reads:')
        for line in lines:
            print('  ' + line)
        for fault in found + faults:
            print('  FAULT: ' + fault, file=sys.stderr)
        print('  the world is %sthe scope of the domain ontology under its criteria' % ('NOT ' if found else ''))
        print('  the reads are %s' % ('NOT complete: a play would stop' if faults else 'complete'))
        code = 1 if found or faults else 0
    return code


if __name__ == '__main__':
    sys.exit(main())
