#!/usr/bin/env python3
"""
gen_cia_domain.py -- makes the part of a synthetic domain ontology that a
change enters after an audit cycle, for the domain ontology of
tools/gen_world.py.

    python tools/gen_world.py --out <folder> --world n5   writes the part of a world into its root
    python tools/eval_cia.py inputs                       adds the links of each input graph
    python tools/eval_cia.py inputs --domain              makes the domain data again, and no play of an audit

An audit reads the organization (`nf:`) and no Azure DevOps. The change
impact analysis reads both, with the facts that link them. `around` makes
one structure per software product. The content is random: the numbers of
the items, the dates, the people and the words. The structure is fixed,
because the rules and the attach writes of the analysis read it:

| Per | What the tool makes | Who reads it |
| --- | --- | --- |
| Software product | An Azure DevOps project with one repository, its main branch and some feature branches | `WQ-CM-attach_configuration`, the group `defeater` |
| Main branch | A reviewer policy of the branch, and a policy of the project that overrides it | The group `context` |
| Main branch | Pull requests of the audited period, each approved by another person than its creator | `WQ-CM-change_pull_request` takes a creator from them. None is counterevidence |
| Software product | Its operation in some countries, each under a licence | The group `impact` |
| Software product | Business processes that depend on it, and processes that depend on those | The group `impact` |
| Control | Its version | The group `instantiation` |
| Evidence file of a design test | Excerpts with a text and its checksum | The group `evidence` |
| Audit cycle | The period that it audited | The group `defeater` |
| Store of the run that is a repository | `dom:source` to the repository of Azure DevOps | The group `defeater` |
| Entry of the first evidence file of a test of effectiveness, per product | `dom:source` to the main branch of the product | The group `defeater` |

`around` reads the organization data of the domain ontology. It returns the
triples by item: a control, an evidence file of a design test or a software
product. The seed and the item give the data of an item, so an item has the
same data in each world that holds it. The scope of tools/gen_world.py keeps
the parts of the items of a world. The first six rows of the table are this
part.

`links` makes the last four rows. It reads the organization data of a world
and the input graph of the analysis: the entries of the run have their
names there. tools/eval_cia.py writes all of it beside the input graph.

`OPTIONS` holds each range.
"""

from __future__ import annotations

import hashlib
import os
import random
import re

import rdflib
from rdflib import Literal, RDF, RDFS, URIRef, XSD

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

NF = rdflib.Namespace('https://w3id.org/OntoGSN/example/n-financials/nf#')
ADO = rdflib.Namespace('https://w3id.org/OntoGSN/example/n-financials/ado#')
DOM = rdflib.Namespace('https://w3id.org/OntoGSN/example/audit-domain#')
GSNAUG = rdflib.Namespace('https://w3id.org/OntoGSN/augmentation#')

#: The year that the audit of a synthetic world audits (tools/gen_world.py).
YEAR = 2025
#: The ranges of the random numbers: (the least, the most).
OPTIONS = {
    'feature_branches': (1, 3),
    'pull_requests': (3, 8),
    'reviewers': (1, 2),
    'control_version': (1, 3),
    'policy_revision': (1, 5),
    'excerpts': (2, 5),
    'countries': (1, 3),
    'processes': (1, 3),
    'dependent_processes': (0, 2),
}
#: The number of countries that the operations of a world share.
COUNTRIES = 6
SYLLABLES = ('bal dax fen gri hux jad kor lum mir nel pol quo ryn sul tov vek wex yal zim zor '
             'bre cav dor eld fro gan hib isk jun kel lod mur nav orb pim rud sen tul urv').split()
BRANCH_KINDS = ('feature', 'bugfix', 'hotfix')


def _local(term):
    return re.sub(r'^.*[#/]', '', str(term))


def _time(rng):
    """A time of day inside the audited year."""
    return Literal('%d-%02d-%02dT%02d:%02d:00Z' % (YEAR, rng.randint(1, 12), rng.randint(1, 28), rng.randint(8, 17),
                                                  rng.choice((0, 15, 30, 45))), datatype=XSD.dateTime)


class _Words:
    """Invented words from syllables. A name comes once."""

    def __init__(self, rng):
        self.rng = rng
        self.used = set()

    def word(self, syllables=2):
        return ''.join(self.rng.choice(SYLLABLES) for _ in range(syllables))

    def name(self, syllables=3):
        while True:
            text = self.word(syllables).capitalize()
            if text not in self.used:
                self.used.add(text)
                return text

    def sentence(self):
        words = [self.word(self.rng.randint(1, 3)) for _ in range(self.rng.randint(8, 16))]
        return ' '.join(words).capitalize() + '.'


def _rng(seed, *names):
    """The random numbers of one item: the seed and the name of the item give
    them. So an item has the same data in each world that holds it."""
    return random.Random('|'.join([str(seed)] + [str(n) for n in names]))


def around(world, seed=1, options=None):
    """The part of the domain ontology that a change enters, for the
    organization data `world`: {the item that a part belongs to: its triples}.
    An item is a control, an evidence file of a design test or a software
    product. The data of an item depends on the seed, on the item and on the
    people of `world`, and on no other item. So the scope of a domain ontology
    keeps the parts of the items that it keeps (tools/gen_world.py)."""
    ranges = dict(OPTIONS, **{k: tuple(v) for k, v in (options or {}).items()})
    unknown = sorted(set(ranges) - set(OPTIONS))
    if unknown:
        raise ValueError('not an option of the generated domain data: %s' % ', '.join(unknown))
    parts = {}

    products = sorted(world.subjects(RDF.type, NF.SoftwareProduct), key=str)
    controls = sorted(world.subjects(RDF.type, NF.Control), key=str)
    people = sorted(world.subjects(RDF.type, NF.naturalPerson), key=str)
    if not products or not controls or len(people) < 2:
        raise ValueError('the world has no software product, no control, or fewer than two people')

    def part(item):
        out = parts.setdefault(item, set())

        def add(s, p, o):
            out.add((s, p, o if isinstance(o, (URIRef, Literal)) else Literal(o)))
        return add

    # ---- the organization: the version of each control
    for control in controls:
        rng = _rng(seed, 'control', _local(control))
        part(control)(control, NF.hasVersion, Literal(rng.randint(*ranges['control_version'])))

    # ---- the organization: the excerpts of each evidence file of a design test
    design = sorted({f for p in world.subjects(NF.facilitates, NF.designAndImplementation)
                     for f in world.objects(p, NF.groundedBy)}, key=str)
    for file in design:
        code = _local(file).replace('File_', '')
        rng = _rng(seed, 'file', code)
        words, add = _Words(rng), part(file)
        label = str(next(world.objects(file, RDFS.label), code))
        for k in range(1, rng.randint(*ranges['excerpts']) + 1):
            excerpt = NF['Excerpt_%s_%d' % (code, k)]
            text = words.sentence()
            add(excerpt, RDF.type, NF.Excerpt)
            add(excerpt, RDFS.label, '%s#%d' % (label, k))
            add(excerpt, NF.excerptOf, file)
            add(excerpt, NF.hasText, text)
            add(excerpt, NF.hasTextChecksum, hashlib.sha256(text.encode('utf-8')).hexdigest())

    # ---- the organization: the countries that the operations share
    names = _Words(_rng(seed, 'countries'))
    countries = [(NF['Country_' + name], name) for name in (names.name(2) for _ in range(COUNTRIES))]

    for index, product in enumerate(products):
        name = _local(product)
        repo = name.lower()
        rng = _rng(seed, 'product', name)
        words, add = _Words(rng), part(product)

        def pick(option):
            return rng.randint(*ranges[option])

        def identity(person):
            label = str(next(world.objects(person, RDFS.label), _local(person)))
            node = ADO['Person_' + _local(person)]
            add(node, RDF.type, ADO.ADOPerson)
            add(node, RDFS.label, label)
            add(node, ADO.uniqueName, '%s@synthetic.example' % label.lower().replace(' ', '.'))
            return node

        owner = next(world.objects(product, NF.hasOwner), None)
        team = [owner] if owner is not None else []
        team += rng.sample([p for p in people if p != owner], k=min(3, len(people) - 1))

        # What every project shares.
        add(ADO.Git, RDF.type, ADO.VersionControlSystem)
        add(ADO.Git, RDFS.label, Literal('Git', lang='en'))
        add(ADO.ProcessTemplate_Agile, RDF.type, ADO.ADOProcessTemplate)
        add(ADO.ProcessTemplate_Agile, RDFS.label, Literal('Agile', lang='en'))

        # The project, its repository and its branches.
        project = ADO['Project_' + name]
        add(project, RDF.type, ADO.ADOProject)
        add(project, RDFS.label, Literal(name, lang='en'))
        add(project, ADO.description, 'Repository, boards and pipelines of %s.' % name)
        add(project, ADO.state, 'wellFormed')
        add(project, ADO.visibility, 'private')
        add(project, ADO.revisionNum, Literal(rng.randint(20, 400)))
        add(project, ADO.controlledBy, ADO.Git)
        add(project, ADO.basedOn, ADO.ProcessTemplate_Agile)
        repository = repository_of(product)
        add(repository, RDF.type, ADO.ADORepository)
        add(repository, RDFS.label, Literal(repo, lang='en'))
        add(repository, ADO.hasProject, project)
        main = main_branch_of(product)
        add(main, RDF.type, ADO.ADOBranch)
        add(main, RDFS.label, Literal('main', lang='en'))
        add(main, ADO.hasRepository, repository)
        branches = []
        for _ in range(pick('feature_branches')):
            kind, topic = rng.choice(BRANCH_KINDS), words.name(2).lower()
            branch = ADO['Branch_%s_%s_%s' % (repo, kind, topic)]
            add(branch, RDF.type, ADO.ADOBranch)
            add(branch, RDFS.label, Literal('%s/%s' % (kind, topic), lang='en'))
            add(branch, ADO.hasRepository, repository)
            branches.append(branch)

        # The reviewer policy of the main branch, and the policy of the project over it.
        number = 100 * (index + 2)
        local = ADO['Policy_%d' % (number + 1)]
        add(local, RDF.type, ADO.ADOPolicy)
        add(local, RDFS.label, 'Policy %d' % (number + 1))
        add(local, ADO.hasType, ADO.PolicyType_MinimumNumberOfReviewers)
        add(local, ADO.implementedIn, main)
        add(local, ADO.enabled, Literal(True))
        add(local, ADO.blocking, Literal(True))
        add(local, ADO.revisionNum, Literal(pick('policy_revision')))
        add(local, ADO.numMinApprovers, Literal(1))
        add(local, ADO.creatorVoteCounts, Literal(False))
        wide = ADO['Policy_%d' % (number + 51)]
        add(wide, RDF.type, ADO.ADOPolicy)
        add(wide, RDFS.label, 'Policy %d (project-wide)' % (number + 51))
        add(wide, ADO.hasType, ADO.PolicyType_MinimumNumberOfReviewers)
        add(wide, ADO.scopedToProject, project)
        add(wide, ADO.overrides, local)
        add(wide, ADO.enabled, Literal(True))
        add(wide, ADO.blocking, Literal(True))
        add(wide, ADO.revisionNum, Literal(pick('policy_revision')))
        add(wide, ADO.numMinApprovers, Literal(1))
        add(wide, ADO.creatorVoteCounts, Literal(False))

        # The pull requests of the audited period: another person than the creator approves.
        request = 1000 * (index + 1)
        for _ in range(pick('pull_requests')):
            request += rng.randint(1, 9)
            creator = rng.choice(team)
            reviewers = rng.sample([p for p in team if p != creator], k=min(pick('reviewers'), len(team) - 1))
            node = ADO['PullRequest_%d' % request]
            when = _time(rng)
            add(node, RDF.type, ADO.ADOPullRequest)
            add(node, RDFS.label, 'Pull Request %d' % request)
            add(node, ADO.pullRequestId, Literal(request))
            add(node, ADO.title, words.sentence())
            add(node, ADO.hasStatus, 'completed')
            add(node, ADO.isDraft, Literal(False))
            add(node, ADO.hasDate, when)
            add(node, ADO.createdOn, when)
            add(node, ADO.closedOn, when)
            add(node, ADO.createdBy, identity(creator))
            add(node, ADO.sourceBranch, rng.choice(branches))
            add(node, ADO.targetBranch, main)
            add(node, ADO.numReviewers, Literal(len(reviewers)))
            add(node, ADO.numApproved, Literal(len(reviewers)))
            for reviewer in reviewers:
                vote = ADO['Vote_%d_%s' % (request, _local(reviewer))]
                add(node, ADO.reviewedBy, identity(reviewer))
                add(node, ADO.hasVote, vote)
                add(vote, RDF.type, ADO.ADOVote)
                add(vote, ADO.votedBy, identity(reviewer))
                add(vote, ADO.voteValue, 'Approved')
                add(vote, ADO.isRequired, Literal(True))
                add(vote, ADO.isFlagged, Literal(False))
                add(vote, ADO.reviewerHasDeclined, Literal(False))

        # The operations of the product, each in a country under a licence.
        for country, word in rng.sample(countries, k=min(pick('countries'), len(countries))):
            licence = NF['Licence_%s_%s' % (name, word)]
            operation = NF['Operation_%s_%s' % (name, word)]
            add(country, RDF.type, NF.Country)
            add(country, RDFS.label, Literal(word, lang='en'))
            add(licence, RDF.type, NF.Licence)
            add(licence, RDFS.label, Literal('Licence of %s (%s)' % (name, word), lang='en'))
            add(licence, NF.issuedBy, 'Authority of %s' % word)
            add(operation, RDF.type, NF.Operation)
            add(operation, RDFS.label, Literal('%s in %s' % (name, word), lang='en'))
            add(operation, NF.ofProduct, product)
            add(operation, NF.inCountry, country)
            add(operation, NF.underLicence, licence)
            add(operation, NF.suspended, Literal(False))

        # The business that needs the product: some processes need the product
        # itself, and some need the result of another process.
        chain = []
        direct = pick('processes')
        for k in range(direct + pick('dependent_processes')):
            word = words.name(3)
            process = NF['Process_%s_%s' % (name, word)]
            add(process, RDF.type, NF.BusinessProcess)
            add(process, RDFS.label, Literal('Process %s of %s' % (word, name), lang='en'))
            add(process, NF.dependsOn, product if k < direct else rng.choice(chain))
            add(process, NF.atRisk, Literal(False))
            chain.append(process)
    return parts


def repository_of(product):
    """The repository of Azure DevOps of a software product."""
    return ADO['Repo_' + _local(product).lower()]


def main_branch_of(product):
    """The main branch of the repository of a software product."""
    return ADO['Branch_%s_main' % _local(product).lower()]


#: The kinds of the items that `items` counts: the name, and the class.
KINDS = (('branches', ADO.ADOBranch), ('excerpts', NF.Excerpt), ('identities', ADO.ADOPerson),
         ('operations', NF.Operation), ('policies', ADO.ADOPolicy), ('processes', NF.BusinessProcess),
         ('projects', ADO.ADOProject), ('pull_requests', ADO.ADOPullRequest), ('votes', ADO.ADOVote))


def items(triples):
    """The numbers of the items of some domain data, by kind."""
    triples = set(triples)
    counts = {'controls': len({s for s, p, _o in triples if p == NF.hasVersion})}
    for name, kind in KINDS:
        counts[name] = len({s for s, p, o in triples if p == RDF.type and o == kind})
    counts['review_tables'] = len({o for _s, p, o in triples if p == DOM.source and str(o).endswith('_main')})
    return dict(sorted(counts.items()))


def links(world, case):
    """What ties the input graph of the analysis to the domain ontology of
    its world: the period that the audit cycle audited, the repository of
    each store of the run, and the main branch behind the first evidence
    file of a test of effectiveness on each software product. `world` is
    the organization data of the world, and `case` the input graph. An
    input graph without the entries that the links need is a ValueError:
    the analysis has no use for it."""
    out = set()
    cycles = sorted(case.subjects(RDF.type, GSNAUG.AuditCycle), key=str)
    if not cycles:
        raise ValueError('the input graph has no audit cycle')
    for cycle in cycles:
        out.add((cycle, DOM.auditedFrom, Literal('%d-01-01T00:00:00Z' % YEAR, datatype=XSD.dateTime)))
        out.add((cycle, DOM.auditedUntil, Literal('%d-12-31T23:59:59Z' % YEAR, datatype=XSD.dateTime)))
    stores = {}
    for store in case.subjects(RDF.type, DOM.StorageSystem):
        for folder in case.objects(store, DOM.source):
            stores[_local(folder)] = store
    entries = {}
    for entry in case.subjects(RDF.type, DOM.EvidenceFile):
        for file in case.objects(entry, DOM.source):
            entries[file] = entry
    for product in sorted(world.subjects(RDF.type, NF.SoftwareProduct), key=str):
        name = _local(product)
        store = stores.get('Folder_Repo_' + name.lower())
        if store is None:
            raise ValueError('the input graph has no store of the repository %s' % name.lower())
        out.add((store, DOM.source, repository_of(product)))
        tests = sorted((p for p in world.subjects(NF.controls, product)
                        if (p, NF.facilitates, NF.testOfEffectiveness) in world), key=str)
        files = sorted((f for p in tests[:1] for f in world.objects(p, NF.groundedBy) if f in entries), key=str)
        if not files:
            raise ValueError('the input graph has no evidence file of a test of effectiveness on %s' % name)
        out.add((entries[files[0]], DOM.source, main_branch_of(product)))
    return out
