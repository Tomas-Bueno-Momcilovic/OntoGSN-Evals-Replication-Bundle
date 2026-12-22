#!/usr/bin/env python3
"""
gen_impact_rules.py -- writes the rules of the change impact analysis, each in
its two forms.

    python tools/gen_impact_rules.py           write the files
    python tools/gen_impact_rules.py --check   compare, and write nothing

A rule of the change impact analysis reads a domain ontology and the argument.
The domain ontologies are those of an organization: Azure DevOps (`ado:`,
world/kg/ado/ado.ttl, with process/impact/cia/ado-extension.ttl) and the
organization (`nf:`, world/kg/nf/nf.ttl, with
process/impact/cia/nf-business.ttl). No rule derives a class or a property
of Azure DevOps: a rule reads the domain as the organization has it.

From the domain to the argument, the one interface is an artefact of the case
(`gsn:Artefact`) that was derived from an item of the domain
(`prov:wasDerivedFrom`). The artefact holds what the audit read
(process/impact/cia/audit-reading.ttl): the revision or the checksum of its
source. The audit cycle holds the period that it audited. So a rule tells a
change after the audit from the state that the audit read. A rule is in one of
six groups, the `interfaces` of process/impact/cia/cia.json:

| Group | The chain | What its rules conclude |
| --- | --- | --- |
| `instantiation` | element <-- data reference --> artefact --> control | The control has a newer version than the artefact read: each claim of the control and each piece of its evidence has to be instantiated again |
| `evidence` | goal --> solution --> artefact <-- part --> excerpt | The text of an excerpt is not the text that the part read: the check of the part writes a failing report, and a rule of the Augmentation makes the solution not valid |
| `defeater` | goal <-- solution --> artefact --> pull request | A pull request after the audited period was approved by its creator. It is counterevidence: it gets an artefact, and a valid solution that challenges each claim whose evidence was derived from the branch. A rule of OntoGSN defeats the claim |
| `context` | goal --> context --> artefact --> policy of the project | The policy has a newer revision than the artefact read: the context is not valid |
| `term` | solution --> artefact --> mechanism --> term | A term of a domain ontology has a definition from after the audited period: each solution whose artefact was retrieved, generated or checked with a mechanism that reads the term is in doubt. One rule for each of the three uses of a mechanism, because SWRL states no choice between properties |
| `impact` | goal --> system --> product <-- operation, process | From the argument to the organization, whatever the cause: when the goal of a product is not valid, or false, each operation of the product is suspended, its licence is under review, and each process that depends on the product is at risk |

A rule of the first four groups is the check of a mechanism: an attach write
gives each artefact that a rule reads a `gsnaug:Mechanism` (`gsnaug:checkableWith`).
A rule of the group `term` reads the mechanisms that the audit used, and the
terms that an attach write states for them (`gsnaug:readsTerm`).

The rules of OntoGSN and of the Augmentation run beside them and do the
rest: a failing report makes a solution not valid, a valid solution that
challenges an element defeats it, and a defeated element is not valid.
Five of them carry a result through the argument. `RL-GSN-context_scope` and
`RL-GSN-context_scope_inheritance` of OntoGSN-Main put each element under the
holder of a context in the scope of that context (`gsn:inScopeOf`). The
group `validity_propagation` of the Augmentation does the rest:
`RL-AUG-uninstantiated_invalid` (an element that has to be instantiated
again is not valid), `RL-AUG-invalid_support` (invalidity rises through a
support) and `RL-AUG-invalid_context` (an element in the scope of a context
that is not valid is not valid). This file holds no rule for these steps.

Each rule is one row of `RULES`: its slug, its label, its group, its body
and its head. The tool writes

* process/impact/cia/RL-CM-<slug>.rq: the SPARQL form, an update.
* process/impact/cia/impact-rules.ttl: the SWRL forms, one `swrl:Imp` per rule,
  with the label of the rule as its `rdfs:label`.

The two forms are twins: one label, the same atoms. The SPARQL form adds what
SWRL cannot state. A rule with one data value in its head replaces another
value of that property (`DELETE`), as the rules of OntoGSN do. A rule with
another head writes only where its head is not there yet. A rule that makes
a node names it with two `BIND` lines (`?iriKey`, then `IRI(...)`), as the
rules of OntoGSN do: tools/ac/rules.py gives the node of the SWRL form the
same name. `NAMES` holds the start of the name of a node, and the arguments
that the name is made of. A rule makes one node, and its head links the node
to each argument: tools/ac/rules.py finds the arguments of a node that way.
A rule builds a text, such as an identifier or a statement, from data values
(`concat`): SWRL cannot read the name of an individual as a string.

An atom is a tuple:

    ('class', 'ado:ADOPullRequest', 'x')      ?x a ado:ADOPullRequest
    ('prop', 'ado:targetBranch', 'x', 'b')    ?x ado:targetBranch ?b
    ('prop', 'gsnaug:issueType', 'd', IRI('gsnaug:resolve'))
    ('data', 'gsn:valid', 'g', False)         ?g gsn:valid false
    ('data', 'ado:hasStatus', 'x', 'completed')
    ('data', 'ado:revisionNum', 'p', Var('r'))  ?p ado:revisionNum ?r
    ('greater', 'r', 'a')                     swrlb:greaterThan(?r, ?a), FILTER(?r > ?a)
    ('differs', 'k', 'q')                     swrlb:notEqual(?k, ?q), FILTER(?k != ?q)
    ('make', 'd', 'x', 'g')                   swrlx:makeOWLThing(?d, ?x, ?g): one new node ?d per ?x and ?g
    ('concat', 's', Text('PR-'), 'n')         swrlb:stringConcat(?s, "PR-", ?n), BIND(CONCAT("PR-", STR(?n)) AS ?s)
"""

from __future__ import annotations

import argparse
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'process', 'impact', 'cia')
SWRL_FILE = 'impact-rules.ttl'

PREFIXES = (
    ('gsn', 'https://w3id.org/OntoGSN/ontology#'),
    ('gsnaug', 'https://w3id.org/OntoGSN/augmentation#'),
    ('dom', 'https://w3id.org/OntoGSN/example/audit-domain#'),
    ('ado', 'https://w3id.org/OntoGSN/example/n-financials/ado#'),
    ('nf', 'https://w3id.org/OntoGSN/example/n-financials/nf#'),
    ('prov', 'http://www.w3.org/ns/prov#'),
    ('schema', 'http://schema.org/'),
    ('rdf', 'http://www.w3.org/1999/02/22-rdf-syntax-ns#'),
    ('sh', 'http://www.w3.org/ns/shacl#'),
)
#: The namespace of the SWRL variables, and the IRI of the rule file.
VARIABLES = 'https://w3id.org/OntoGSN/example/audit-domain/impact-rules#'
ONTOLOGY = 'https://w3id.org/OntoGSN/example/audit-domain/impact-rules'
SWRLB = 'http://www.w3.org/2003/11/swrlb#'
SWRLX = 'http://swrl.stanford.edu/ontologies/built-ins/3.3/swrlx.owl#'


class IRI(str):
    """A named individual in an atom, as a prefixed name."""


class Var(str):
    """A variable in the place of a data value."""


class Text(str):
    """A fixed text in a `concat` atom."""


# ------------------------------------------------------------- the patterns

#: A control has a newer version than the one that its artefact read, and an
#: element of the case was instantiated from that artefact.
COPY = [
    ('class', 'nf:Control', 'w'),
    ('data', 'nf:hasVersion', 'w', Var('v')),
    ('prop', 'prov:wasDerivedFrom', 'a', 'w'),
    ('class', 'gsn:Artefact', 'a'),
    ('data', 'dom:sourceRevision', 'a', Var('q')),
    ('greater', 'v', 'q'),
    ('class', 'gsn:InstantiationDataReference', 'i'),
    ('prop', 'gsn:refersTo', 'i', 'a'),
    ('prop', 'gsn:attachedTo', 'i', 'e'),
]
#: A pull request that was completed after the period of an audit cycle, and
#: that its creator approved.
SELF_APPROVED = [
    ('class', 'ado:ADOPullRequest', 'x'),
    ('data', 'ado:hasStatus', 'x', 'completed'),
    ('prop', 'ado:targetBranch', 'x', 'b'),
    ('data', 'ado:hasDate', 'x', Var('t')),
    ('class', 'gsnaug:AuditCycle', 'k'),
    ('data', 'dom:auditedUntil', 'k', Var('u')),
    ('greater', 't', 'u'),
    ('prop', 'ado:createdBy', 'x', 'p'),
    ('prop', 'ado:hasVote', 'x', 'v'),
    ('prop', 'ado:votedBy', 'v', 'p'),
    ('data', 'ado:voteValue', 'v', 'Approved'),
]
#: The repository of the branch is a store of the case.
STORE = [
    ('prop', 'ado:hasRepository', 'b', 'r'),
    ('class', 'gsnaug:System', 'st'),
    ('prop', 'dom:source', 'st', 'r'),
]
#: A term of a domain ontology was defined again after the period of an audit
#: cycle, and a mechanism reads the term.
REVISED_TERM = [
    ('data', 'dom:revisedAt', 't', Var('m')),
    ('class', 'gsnaug:AuditCycle', 'k'),
    ('data', 'dom:auditedUntil', 'k', Var('u')),
    ('greater', 'm', 'u'),
    ('prop', 'gsnaug:readsTerm', 'mc', 't'),
]
#: The start of the name of a node that a rule makes, and the arguments in
#: the name, by the variable of the node. Another node: 'I-' and every argument.
NAMES = {'e': ('Ev-', ('x',)), 'c': ('Sn-', ('e', 'g')), 'rep': ('Report-', ('pt',))}


def _term(use):
    """A solution refers to an artefact that a mechanism of a revised term
    retrieved, generated or checked (`use`)."""
    return REVISED_TERM + [('prop', use, 'a', 'mc'), ('class', 'gsn:Solution', 's'), ('prop', 'gsn:refersTo', 's', 'a')]


def _product(state):
    """The goal that assures a software product has a state."""
    return [
        ('class', 'gsn:Goal', 'g'),
        state,
        ('prop', 'gsnaug:assures', 'g', 'sw'),
        ('prop', 'dom:source', 'sw', 'p'),
    ]


def _operation(state):
    """The goal of a product has a state, and the product operates somewhere."""
    return _product(state) + [('class', 'nf:Operation', 'o'), ('prop', 'nf:ofProduct', 'o', 'p')]


def _dependent(state):
    """The goal of a product has a state, and a process depends on the product."""
    return _product(state) + [('prop', 'nf:dependsOn', 'y', 'p')]


#: (slug, label, group, body, head). The order is the order of a run.
RULES = (
    # Instantiation: element <-- data reference --> artefact --> control.
    ('control_revised_claim', 'Control Revised Claim', 'instantiation',
     COPY + [('class', 'gsn:Goal', 'e'), ('prop', 'gsnaug:requiredBy', 'e', 'rq')],
     [('data', 'gsn:uninstantiated', 'e', True)]),
    ('control_revised_evidence', 'Control Revised Evidence', 'instantiation',
     COPY + [('class', 'gsn:Solution', 'e'), ('prop', 'gsn:supportedBy', 'g', 'e'),
             ('prop', 'gsnaug:requiredBy', 'g', 'rq')],
     [('data', 'gsn:uninstantiated', 'e', True)]),
    # Evidence: goal --> solution --> artefact <-- part --> excerpt. The check of the
    # part writes a failing report, and the Augmentation takes it to the solution.
    ('excerpt_changed_report', 'Excerpt Changed Report', 'evidence',
     [('class', 'nf:Excerpt', 'x'), ('data', 'nf:hasTextChecksum', 'x', Var('k')),
      ('prop', 'prov:wasDerivedFrom', 'pt', 'x'), ('class', 'gsnaug:ArtefactPart', 'pt'),
      ('data', 'dom:sourceChecksum', 'pt', Var('q')),
      # The SWRLAPI reads a string without a datatype as rdf:PlainLiteral, and its
      # swrlb:notEqual refuses that type. swrlb:stringConcat takes it and gives an xsd:string.
      ('concat', 'ks', 'k'), ('concat', 'qs', 'q'), ('differs', 'ks', 'qs'),
      ('prop', 'gsnaug:checkableWith', 'pt', 'm'), ('data', 'gsnaug:decides', 'm', 'validity'),
      ('make', 'rep', 'pt', 'm')],
     [('class', 'sh:ValidationReport', 'rep'), ('prop', 'prov:wasGeneratedBy', 'rep', 'm'),
      ('prop', 'prov:used', 'rep', 'pt'), ('data', 'sh:conforms', 'rep', False),
      ('prop', 'gsnaug:currentReport', 'pt', 'rep')]),
    # Defeater: goal <-- solution --> artefact --> pull request.
    ('self_approval_counterevidence', 'Self Approval Counterevidence', 'defeater',
     SELF_APPROVED + STORE + [('data', 'ado:pullRequestId', 'x', Var('n')),
                              ('concat', 'id', Text('Ev.PR-'), 'n'), ('make', 'e', 'x', 'st')],
     [('class', 'gsn:Artefact', 'e'), ('prop', 'prov:wasDerivedFrom', 'e', 'x'),
      ('prop', 'gsnaug:storedIn', 'e', 'st'), ('data', 'schema:identifier', 'e', Var('id'))]),
    # The claim is a goal that a requirement asks for, as in the group instantiation:
    # an issue of the audit and its response are goals with a solution too.
    ('counterevidence_challenges_claim', 'Counterevidence Challenges Claim', 'defeater',
     [('class', 'ado:ADOPullRequest', 'x'), ('prop', 'ado:targetBranch', 'x', 'b'),
      ('prop', 'prov:wasDerivedFrom', 'a', 'b'), ('class', 'gsn:Solution', 's'), ('prop', 'gsn:refersTo', 's', 'a'),
      ('prop', 'gsn:supportedBy', 'g', 's'), ('class', 'gsn:Goal', 'g'), ('prop', 'gsnaug:requiredBy', 'g', 'rq'),
      ('prop', 'prov:wasDerivedFrom', 'e', 'x'), ('class', 'gsn:Artefact', 'e'),
      ('data', 'ado:pullRequestId', 'x', Var('n')), ('data', 'ado:title', 'x', Var('tt')),
      ('data', 'schema:identifier', 'g', Var('gid')),
      ('concat', 'id', 'gid', Text('.counter.PR-'), 'n'),
      ('concat', 'stm', Text('Pull request '), 'n',
       Text(', which its creator approved after the audited period: '), 'tt'),
      ('make', 'c', 'e', 'g')],
     [('class', 'gsn:Solution', 'c'), ('prop', 'gsn:refersTo', 'c', 'e'), ('prop', 'gsn:challenges', 'c', 'g'),
      ('data', 'gsn:valid', 'c', True), ('data', 'schema:identifier', 'c', Var('id')),
      ('data', 'gsn:statement', 'c', Var('stm'))]),
    # Context: goal --> context --> artefact --> policy of the project.
    ('configuration_revised', 'Configuration Revised', 'context',
     [('class', 'ado:ADOPolicy', 'p'), ('data', 'ado:revisionNum', 'p', Var('v')),
      ('prop', 'prov:wasDerivedFrom', 'a', 'p'), ('data', 'dom:sourceRevision', 'a', Var('q')),
      ('greater', 'v', 'q'), ('prop', 'gsn:refersTo', 'c', 'a'), ('class', 'gsn:Context', 'c')],
     [('data', 'gsn:valid', 'c', False)]),
    # Term: solution --> artefact --> mechanism --> term. One rule per use of a mechanism.
    ('term_revised_retrieval', 'Term Revised Retrieval', 'term',
     _term('gsnaug:retrievedWith'), [('data', 'gsn:inDoubt', 's', True)]),
    ('term_revised_generation', 'Term Revised Generation', 'term',
     _term('gsnaug:generatedWith'), [('data', 'gsn:inDoubt', 's', True)]),
    ('term_revised_check', 'Term Revised Check', 'term',
     _term('gsnaug:checkedWith'), [('data', 'gsn:inDoubt', 's', True)]),
    # From the argument to the organization, whatever the cause.
    ('invalid_goal_suspends_operation', 'Invalid Goal Suspends Operation', 'impact',
     _operation(('data', 'gsn:valid', 'g', False)), [('data', 'nf:suspended', 'o', True)]),
    ('false_goal_suspends_operation', 'False Goal Suspends Operation', 'impact',
     _operation(('data', 'gsn:true', 'g', False)), [('data', 'nf:suspended', 'o', True)]),
    ('suspension_reviews_licence', 'Suspension Reviews Licence', 'impact',
     [('class', 'nf:Operation', 'o'), ('data', 'nf:suspended', 'o', True),
      ('prop', 'nf:underLicence', 'o', 'l')],
     [('data', 'nf:underReview', 'l', True)]),
    ('invalid_goal_risks_dependent', 'Invalid Goal Risks Dependent', 'impact',
     _dependent(('data', 'gsn:valid', 'g', False)), [('data', 'nf:atRisk', 'y', True)]),
    ('false_goal_risks_dependent', 'False Goal Risks Dependent', 'impact',
     _dependent(('data', 'gsn:true', 'g', False)), [('data', 'nf:atRisk', 'y', True)]),
    ('risk_reaches_dependent', 'Risk Reaches Dependent', 'impact',
     [('data', 'nf:atRisk', 'y', True), ('prop', 'nf:dependsOn', 'z', 'y')],
     [('data', 'nf:atRisk', 'z', True)]),
)


def rule_id(slug):
    return 'RL-CM-' + slug


# ----------------------------------------------------------------- SPARQL

def _value(value):
    if isinstance(value, bool):
        return 'true' if value else 'false'
    if isinstance(value, Var):
        return '?' + value
    return '"%s"' % value


def _triple(atom):
    if atom[0] == 'class':
        return '?%s a %s .' % (atom[2], atom[1])
    if atom[0] == 'prop':
        return '?%s %s %s .' % (atom[2], atom[1], atom[3] if isinstance(atom[3], IRI) else '?' + atom[3])
    if atom[0] == 'greater':
        return 'FILTER(?%s > ?%s)' % (atom[1], atom[2])
    if atom[0] == 'differs':
        return 'FILTER(?%s != ?%s)' % (atom[1], atom[2])
    if atom[0] == 'concat':
        return 'BIND(CONCAT(%s) AS ?%s)' % (', '.join('"%s"' % part if isinstance(part, Text) else 'STR(?%s)' % part
                                                       for part in atom[2:]), atom[1])
    return '?%s %s %s .' % (atom[2], atom[1], _value(atom[3]))


def _local(name):
    return 'REPLACE(STR(?%s), "^.*[#/]", "")' % name


def sparql(label, body, head):
    lines = ['PREFIX %s: <%s>' % pair for pair in PREFIXES]
    lines += ['', '# name:      %s' % label]
    made = [atom for atom in body if atom[0] == 'make']
    body = [atom for atom in body if atom[0] != 'make']
    flag = len(head) == 1 and head[0][0] == 'data' and isinstance(head[0][3], bool)
    if flag:
        _kind, prop, subject, value = head[0]
        lines.append('DELETE { ?%s %s ?old }' % (subject, prop))
    lines.append('INSERT {')
    lines += ['  ' + _triple(atom) for atom in head]
    lines += ['}', 'WHERE {']
    lines += ['  ' + _triple(atom) for atom in body]
    if made:
        # One node per combination of the arguments, named from the local
        # names of some of them (`NAMES`), in the namespace of the last one.
        node, given = made[0][1], made[0][2:]
        start, named = NAMES.get(node, ('I-', given))
        lines.append('  BIND(CONCAT("%s", %s) AS ?iriKey)' % (start, ', "-", '.join(_local(name) for name in named)))
        lines.append('  BIND(IRI(CONCAT(REPLACE(STR(?%s), "[^#/]*$", ""),' % given[-1])
        lines.append('                  ENCODE_FOR_URI(?iriKey))) AS ?%s)' % node)
        lines.append('  FILTER NOT EXISTS {')
        lines += ['    ' + _triple(atom).replace('?%s ' % node, '?known ') for atom in head
                  if not (atom[0] == 'data' and isinstance(atom[3], Var))]
        lines.append('  }')
    elif flag:
        lines.append('  OPTIONAL { ?%s %s ?old }' % (subject, prop))
        lines.append('  FILTER(!BOUND(?old) || STR(?old) != "%s")' % _value(value))
    else:
        lines.append('  FILTER NOT EXISTS {')
        lines += ['    ' + _triple(atom) for atom in head]
        lines.append('  }')
    lines.append('}')
    return '\n'.join(lines) + '\n'


# ------------------------------------------------------------------- SWRL

def _argument(value):
    if isinstance(value, bool):
        return '"%s"^^xsd:boolean' % ('true' if value else 'false')
    if isinstance(value, IRI):
        return str(value)
    if isinstance(value, Var):
        return 'v:' + value
    return '"%s"' % value


def _atom(atom, pad):
    if atom[0] == 'class':
        rows = ['rdf:type swrl:ClassAtom', 'swrl:classPredicate %s' % atom[1], 'swrl:argument1 v:%s' % atom[2]]
    elif atom[0] == 'prop':
        rows = ['rdf:type swrl:IndividualPropertyAtom', 'swrl:propertyPredicate %s' % atom[1],
                'swrl:argument1 v:%s' % atom[2],
                'swrl:argument2 %s' % (atom[3] if isinstance(atom[3], IRI) else 'v:' + atom[3])]
    elif atom[0] in ('greater', 'differs'):
        rows = ['rdf:type swrl:BuiltinAtom',
                'swrl:builtin swrlb:%s' % ('greaterThan' if atom[0] == 'greater' else 'notEqual'),
                'swrl:arguments ( %s )' % ' '.join('v:' + name for name in atom[1:])]
    elif atom[0] == 'concat':
        rows = ['rdf:type swrl:BuiltinAtom', 'swrl:builtin swrlb:stringConcat',
                'swrl:arguments ( %s )' % ' '.join('"%s"' % part if isinstance(part, Text) else 'v:' + part
                                                    for part in atom[1:])]
    elif atom[0] == 'make':
        rows = ['rdf:type swrl:BuiltinAtom', 'swrl:builtin swrlx:makeOWLThing',
                'swrl:arguments ( %s )' % ' '.join('v:' + name for name in atom[1:])]
    else:
        rows = ['rdf:type swrl:DatavaluedPropertyAtom', 'swrl:propertyPredicate %s' % atom[1],
                'swrl:argument1 v:%s' % atom[2], 'swrl:argument2 %s' % _argument(atom[3])]
    return '[ ' + (' ;\n' + pad + '  ').join(rows) + ' ]'


def _list(atoms, pad):
    """A `swrl:AtomList`, in the form in which OntoGSN writes one."""
    if not atoms:
        return 'rdf:nil'
    inner = pad + '  '
    return ('[ rdf:type swrl:AtomList ;\n%srdf:first %s ;\n%srdf:rest %s\n%s]'
            % (inner, _atom(atoms[0], inner), inner, _list(atoms[1:], inner), pad))


def _variables(rules):
    names = set()
    for _slug, _label, _scenario, body, head in rules:
        for atom in body + head:
            if atom[0] in ('greater', 'differs', 'make', 'concat'):
                names.update(name for name in atom[1:] if not isinstance(name, Text))
                continue
            names.add(atom[2])
            if atom[0] == 'prop' and not isinstance(atom[3], IRI):
                names.add(atom[3])
            if atom[0] == 'data' and isinstance(atom[3], Var):
                names.add(str(atom[3]))
    return sorted(names)


def swrl(rules):
    lines = ['# The rules of the change impact analysis as SWRL rules. Written by',
             '# tools/gen_impact_rules.py: do not edit this file by hand.',
             '']
    lines += ['@prefix %s: <%s> .' % pair for pair in PREFIXES]
    lines += ['@prefix v: <%s> .' % VARIABLES,
              '@prefix owl: <http://www.w3.org/2002/07/owl#> .',
              '@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .',
              '@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .',
              '@prefix swrl: <http://www.w3.org/2003/11/swrl#> .',
              '@prefix swrla: <http://swrl.stanford.edu/ontologies/3.3/swrla.owl#> .',
              '@prefix swrlb: <%s> .' % SWRLB,
              '@prefix swrlx: <%s> .' % SWRLX,
              '',
              '<%s> a owl:Ontology ;' % ONTOLOGY,
              '    rdfs:label "Change impact rules (SWRL)"@en .',
              '']
    lines += ['v:%s a swrl:Variable .' % name for name in _variables(rules)]
    for _slug, label, _scenario, body, head in rules:
        lines += ['',
                  '[ a swrl:Imp ;',
                  '  rdfs:label "%s" ;' % label,
                  '  swrla:isRuleEnabled "true"^^xsd:boolean ;',
                  '  swrl:body %s ;' % _list(body, '  '),
                  '  swrl:head %s' % _list(head, '  '),
                  '] .']
    return '\n'.join(lines) + '\n'


# ------------------------------------------------------------------- main

def files():
    """{the file name: its text} of everything that the tool writes."""
    out = {rule_id(slug) + '.rq': sparql(label, body, head) for slug, label, _scenario, body, head in RULES}
    out[SWRL_FILE] = swrl(RULES)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description='Write the rules of the change impact analysis in their two forms.')
    ap.add_argument('--check', action='store_true', help='compare with the files, and write nothing')
    args = ap.parse_args(argv)
    stale = []
    for name, text in files().items():
        path = os.path.join(OUT, name)
        current = None
        if os.path.isfile(path):
            with open(path, encoding='utf-8') as fh:
                current = fh.read()
        if current == text:
            continue
        stale.append(name)
        if not args.check:
            with open(path, 'w', encoding='utf-8', newline='\n') as fh:
                fh.write(text)
    if args.check:
        print('process/impact/cia/ holds the rules of the generator' if not stale else 'stale: %s' % ', '.join(stale))
        return 1 if stale else 0
    print('wrote %d files, %d changed' % (len(files()), len(stale)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
