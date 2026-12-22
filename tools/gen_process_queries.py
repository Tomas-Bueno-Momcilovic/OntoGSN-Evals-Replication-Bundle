#!/usr/bin/env python3
"""
gen_process_queries.py -- writes the queries of the software auditing process.

    python tools/gen_process_queries.py          write process/*.rq and
                                                 process/augmentation/*.rq
    python tools/gen_process_queries.py --check  say which files differ from
                                                 what this script writes, and
                                                 write nothing
    python tools/gen_process_queries.py --where RQ-RSC-retrieved_evidence.rq
                                                 say which line of this
                                                 script defines the file

Each box of the drawing of the process is a SPARQL update, and each arrow
is a SPARQL read. `process/rsc-audit.json` maps them. The queries are generic and carry no
comments, so what they share is written here once. A token (`@KSR@`) is an
id key or a binding filter. A family is a template whose parameters
(`@GUARD@`) say what each member keys on. `q()` fills in the parameters,
then the tokens. `process/README.md` says what each query does, and how
rdflib runs them. Edit the queries here, not in process/.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

from ac.idrule import IdRule, id_iri  # noqa: E402

P = '''PREFIX gsn: <https://w3id.org/OntoGSN/ontology#>
PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
PREFIX schema: <http://schema.org/>
'''
PE = P + '''PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
'''

# The data model of the process is written once, in the spec
# (process/rsc-audit.json, `keys`): the keys of a work item in order (audit, cycle,
# legal requirement, software, control, clarification, evidence item, issue,
# response), their placeholders in a template id, and the families, the sets
# of keys that a copy carries. tools/ac/idrule.py turns the model into the id
# rule, the data references that give the keys of a copy, and the tokens of
# a family.
with open(os.path.join(ROOT, 'process', 'rsc-audit.json'), encoding='utf-8') as _fh:
    SPEC = json.load(_fh)
RULE = IdRule(SPEC['keys'])
PLACEHOLDER = RULE.placeholder
fill_id = RULE.fill_id

# A token of a family in the IRI or the id of a copy becomes the id rule
# (`RULE.copies`). Elsewhere, after the pattern argument, `@K...@` is the
# values of the keys joined by `-` (`Arg_Audit_RSC-2025-report`), and
# `@B...@`, with the same letters, is the filter that refuses a query whose
# keys are not bound. The test of an evidence item is optional: a value of
# the item, never tested with BOUND, so a box does not ask for it.
# A query that makes a copy (?copy a ?type) states the keys of its family
# as OntoGSN data: the copy is gsn:instantiationOf its pattern element, and
# a data reference per key, attached to the copy, refers to the artefact
# whose identifier is the key (`RULE.with_keys`, process/README.md).
# So an arrow's read finds which work item an element is made for in the
# case, never out of its IRI. The audit and the cycle are inputs of every
# query, and a run holds one cycle.
# A read says which values it takes by testing them with BOUND: the runner
# binds a read those values only. Where the pattern of a read binds the
# value itself, the test does not narrow the read, and only declares the
# input. "The reads on the arrows" says what an arrow's read returns.
TOKENS = dict(RULE.tokens(), **{
    '@AUDIT@': '  BIND(IRI(CONCAT(STR(?argument), "_", ?audit)) AS ?instantiation)',
    '@CASE@': '  BIND(IRI(CONCAT(STR(?argument), "_", ?audit, "-case")) AS ?case)',
    '@ARCHIVE@': '  BIND(IRI(CONCAT(STR(?argument), "_", ?audit, "-archive")) AS ?archiveArgument)',
    '@NS@': 'REPLACE(STR(?argument), "[^#/]*$", "")',
})


# A REPLACE of three arguments gets the fourth one, the flags, as the empty
# string. The two forms mean the same: XPath defines fn:replace without
# flags as fn:replace with the flags "". The reason is the parser of
# Oxigraph (0.5.13). It reads a REPLACE with three arguments twice, first as
# the form with four. So a REPLACE inside a REPLACE doubles the time at each
# level, and the id rule nests up to ten. A store gets the values of a query
# in its text, so it parses the text at every call. Without the flags, the
# parser takes a large part of the time of the writes in a play. The end of
# this script adds the flags, to every query but those of `STATED`.
_CALL = re.compile(r'"(?:[^"\\]|\\.)*"|\bREPLACE\s*\(|[(),]', re.S)


def flags(text):
    """The text with the empty flags as the fourth argument of each REPLACE
    that has three arguments. A string is not read."""
    out, at, open_calls = [], 0, []
    for m in _CALL.finditer(text):
        out.append(text[at:m.start()])
        at, piece = m.end(), m.group()
        if piece == '(':
            open_calls.append(None)
        elif piece.endswith('(') and not piece.startswith('"'):
            open_calls.append(0)
        elif piece == ',' and open_calls and open_calls[-1] is not None:
            open_calls[-1] += 1
        elif piece == ')':
            assert open_calls, 'a bracket closes that did not open: ' + text[:m.start()][-80:]
            commas = open_calls.pop()
            assert commas is None or commas in (2, 3), 'a REPLACE of %d arguments' % (commas + 1)
            if commas == 2:
                out.append(', ""')
        out.append(piece)
    assert not open_calls, 'a bracket does not close'
    out.append(text[at:])
    return ''.join(out)


def q(text, **params):
    """The query: the parameters filled in, the keys of its copy, the ids and
    IRIs of the copies, then the tokens."""
    for name, value in params.items():
        text = text.replace('@%s@' % name, value)
    text = RULE.copies(RULE.with_keys(text))
    for token, value in TOKENS.items():
        text = text.replace(token, value)
    assert '@' not in text, text
    return text


# Where an issue is raised: an evidence fault or a claim fault in Request
# Revision, or a non-compliant verdict in Check Control Compliance.
EVIDENCE_FAULT = '@BSTE@ && BOUND(?at_fault) && (?at_fault = "evidence" || ?at_fault = "relation")'
CLAIM_FAULT = '@BST@ && BOUND(?at_fault) && ?at_fault = "claim"'
NONCOMPLIANT = '@BST@ && BOUND(?compliant) && !?compliant'

# An issue is open while its solution is true, and waits while it has no value.
OPEN = '  ?issueSolution gsn:true true .'
WAITING = '  FILTER NOT EXISTS { ?issueSolution gsn:true ?any }'


def gone(var):
    """What a query that removes the copy `var` also removes: each data
    reference of a key (`RULE.refer`) that no other element holds. Returns
    (DELETE template, UNION branch)."""
    return ('  ?keyRef ?kp ?ko .\n',
            ' UNION { ?keyRef gsn:attachedTo %(v)s ; ?kp ?ko .'
            ' FILTER NOT EXISTS { ?keyRef gsn:attachedTo ?keeper FILTER(?keeper != %(v)s) } }' % {'v': var})


def withdrawn(artefact):
    """The artefact left the argument: no solution of the audit refers to it,
    and an issue's context or a solution of the archive does."""
    return ('''(NOT EXISTS {
         ?current a gsn:Solution ;
           gsn:refersTo %(a)s .
         ?currentIn gsn:contains ?current .
         FILTER(?currentIn = IRI(CONCAT(STR(?argument), "_", ?audit)))
       }
       && (EXISTS {
         ?withdrawnBy gsn:challenges ?withdrawnFrom ;
           gsn:inContextOf ?withdrawnIn .
         ?withdrawnIn gsn:refersTo %(a)s .
       }
       || EXISTS {
         ?archived a gsn:Solution ;
           gsn:refersTo %(a)s .
         ?archivedIn gsn:contains ?archived .
         FILTER(?archivedIn = IRI(CONCAT(STR(?argument), "_", ?audit, "-archive")))
       }))''' % {'a': artefact})


# The artefact of a delivery is named after its file. When the file is an
# entry of the domain (?file, its identifier), the artefact has the id the
# hub's instantiation gives a file, `Ev.` and the file's key (Ev.678c4cbe),
# and its IRI follows the id rule (Ev_678c4cbe): a connection that adds to
# the hub's artefact finds the run's. Else it has the IRI of its file name
# (?evidence_file), else of its label. It is Artefact_ and a short UUID when
# that name is empty, names another element, or names an artefact that was
# withdrawn. ?file is never tested with BOUND, so a box does not ask for it:
# it comes with the file picked, or not at all. A named artefact takes the
# file name as its label, as the hub's artefact of a file does. The fallback
# takes the evidence words, because delivered() finds it by them.
NAMED = '''  BIND(CONCAT("Ev.", ?file) AS ?keyed)
  BIND(COALESCE(?keyed, REPLACE(REPLACE(COALESCE(?evidence_file, ?evidence_label), "[^A-Za-z0-9._-]+", "_"), "^_+|_+$", "")) AS ?name)
  BIND(IRI(CONCAT(@NS@, COALESCE(REPLACE(?keyed, "[^A-Za-z0-9_-]", "_"), ?name))) AS ?named)
  BIND(?name = "" || EXISTS { ?named a ?namedType . FILTER(?namedType != gsn:Artefact) }
       || ''' + withdrawn('?named') + ''' AS ?fallback)
'''


def delivered(solution):
    """The artefact of the delivery: the named one, or the fallback with its label."""
    return NAMED + '''  ?case gsn:contains ?artefact .
  ?artefact a gsn:Artefact .
  FILTER((!?fallback && ?artefact = ?named)
         || (?fallback && STRSTARTS(STR(?artefact), CONCAT(@NS@, "Artefact_"))
             && EXISTS { ?artefact rdfs:label ?evidence_label }
             && (NOT EXISTS { ?anyReference gsn:refersTo ?artefact } || EXISTS { %s gsn:refersTo ?artefact })))
''' % solution


# Instantiates the issue goal, its context and its solution for the issue.
# The pattern's issue goal names its alternatives, "<control> / <evidence>":
# the copy keeps the one at fault, the evidence for an evidence fault, the
# control for a claim fault or a non-compliant verdict, and both for a fault
# in the link between them (the evidence alone when no control label is bound).
# The pattern elements of an issue are a subquery, which a store evaluates
# once. As a FILTER EXISTS, Oxigraph evaluates the test once for each element
# of the pattern, each time over the whole graph.
RAISE_ISSUE = P + '''
INSERT {
  ?instantiation gsn:contains ?copy .
  ?copy a ?type ;
    schema:identifier ?id ;
    gsn:statement ?statement ;
    gsn:uninstantiated ?uninstantiated .
}
WHERE {
  {
    SELECT DISTINCT ?element
    WHERE {
      ?challenger gsn:challenges ?target ;
        gsn:supportedBy* ?level .
      ?level gsn:inContextOf? ?element .
      ?target a gsn:@TARGET@ .
      FILTER NOT EXISTS { ?target gsn:challenges ?other }
    }
  }
  ?argument gsn:contains ?element .
  ?element schema:identifier ?eid .
  FILTER(@GUARD@ && BOUND(?software_label) && BOUND(@LABEL@) && BOUND(?issue) && BOUND(?issue_label))
@AUDIT@
  BIND(IRI(CONCAT(STR(?element), "_", @KC@)) AS ?source)
  ?instantiation gsn:contains ?source .
  ?source a ?type ;
    gsn:statement ?pattern .
  BIND(COALESCE(?at_fault, "claim") AS ?fault)
  BIND(REPLACE(?pattern, "<control> */ *<evidence>",
      IF(?fault = "evidence" || (?fault = "relation" && !BOUND(?control_label)), "<evidence>",
         IF(?fault = "relation", "<control> / <evidence>", "<control>"))) AS ?chosen)
  BIND(REPLACE(REPLACE(REPLACE(REPLACE(?chosen,
      "<software>", COALESCE(?software_label, "<software>")),
      "<control>", COALESCE(?control_label, "<control>")),
      "<evidence>", COALESCE(?evidence_label, "<evidence>")),
      "<issue>", COALESCE(?issue_label, "<issue>")) AS ?statement)
  BIND(REGEX(?statement, "<[^>]+>") AS ?uninstantiated)
  BIND(CONCAT(?eid, ".", @ISSUE@) AS ?id)
  BIND(IRI(CONCAT(STR(?element), "_", @ISSUE@)) AS ?copy)
}
'''


# Links a control issue: in its context, supported by its solution, challenging
# the control goal. Of the pattern's choice of targets, only the control goal.
LINK_CONTROL_ISSUE = P + '''
INSERT {
  ?parent ?relation ?child .
}
WHERE {
  {
    ?argument gsn:contains ?p , ?c .
    ?p ?relation ?c .
    FILTER(?relation IN (gsn:supportedBy, gsn:inContextOf, gsn:challenges))
    FILTER(?relation != gsn:challenges || EXISTS { ?c a gsn:Goal })
    FILTER(@GUARD@ && BOUND(?issue))
  }
@AUDIT@
  BIND(IRI(CONCAT(STR(?p), "_", @KSTI@)) AS ?parent)
  BIND(IRI(CONCAT(STR(?c), "_", @KSTI@)) AS ?own)
  BIND(IRI(CONCAT(STR(?c), "_", @KST@)) AS ?target)
  BIND(IF(EXISTS { ?instantiation gsn:contains ?own }, ?own, ?target) AS ?child)
  FILTER EXISTS { ?instantiation gsn:contains ?parent , ?child }
}
'''


# Sets the issue's solution to true, and replaces an earlier value.
ISSUE_TRUE = P + '''
DELETE {
  ?solution gsn:true ?old .
}
INSERT {
  ?solution gsn:true true .
}
WHERE {
  ?argument gsn:contains ?element .
  ?element a gsn:Solution .
  FILTER(@GUARD@ && BOUND(?issue))
@AUDIT@
  BIND(IRI(CONCAT(STR(?element), "_", @ISSUE@)) AS ?solution)
  ?instantiation gsn:contains ?solution .
  ?challenger gsn:supportedBy ?solution ;
    gsn:challenges ?target .
  OPTIONAL { ?solution gsn:true ?old }
}
'''


# The auditor's finding, as the artefact the issue's solution refers to.
FINDING = PE + '''
INSERT {
  ?case gsn:contains ?artefact .
  ?artefact a gsn:Artefact ;
    schema:identifier ?id ;
    rdfs:label ?issue_label .
  ?solution gsn:refersTo ?artefact .
}
WHERE {
  ?argument gsn:contains ?element .
  ?element a gsn:Solution .
  FILTER(@GUARD@ && BOUND(?issue) && BOUND(?issue_label))
@AUDIT@
@CASE@
  BIND(IRI(CONCAT(STR(?element), "_", @ISSUE@)) AS ?solution)
  ?instantiation gsn:contains ?solution .
  ?challenger gsn:supportedBy ?solution ;
    gsn:challenges ?target .
  FILTER EXISTS { ?case gsn:contains ?instantiation }
  ?solution schema:identifier ?sid .
  BIND(CONCAT(?sid, "-artefact") AS ?id)
  BIND(IRI(CONCAT(STR(?solution), "-artefact")) AS ?artefact)
}
'''


# Removes the value from the issue's solution: the issue waits for the auditor.
ISSUE_WAITS = P + '''
DELETE {
  ?solution gsn:true ?old .
}
WHERE {
  ?argument gsn:contains ?element .
  ?element a gsn:Solution .
  FILTER(@BOUND@ && BOUND(?issue))
@AUDIT@
  BIND(IRI(CONCAT(STR(?element), "_", @ISSUE@)) AS ?solution)
  ?instantiation gsn:contains ?solution .
  ?challenger gsn:supportedBy ?solution ;
    gsn:challenges ?target .
  ?solution gsn:true ?old .
}
'''


# Instantiates the response goal, its context and its solution for the issue and the response.
RESPONSE = P + '''
INSERT {
  ?instantiation gsn:contains ?copy .
  ?copy a ?type ;
    schema:identifier ?id ;
    gsn:statement ?statement ;
    gsn:uninstantiated ?uninstantiated .
}
WHERE {
  ?argument gsn:contains ?element , ?level .
  ?element schema:identifier ?eid .
  ?level gsn:inContextOf? ?element .
  FILTER EXISTS {
    ?responder gsn:challenges ?issueTemplate ;
      gsn:supportedBy* ?level .
    ?issueTemplate gsn:challenges ?challenged .
  }
  FILTER(@BOUND@ && BOUND(?issue) && BOUND(?issue_label) && BOUND(?response) && BOUND(?response_label))
@AUDIT@
  FILTER EXISTS {
    ?responder gsn:challenges ?issueTemplate .
    ?issueTemplate gsn:challenges ?challenged .
    BIND(IRI(CONCAT(STR(?issueTemplate), "_", @ISSUE@)) AS ?issueGoal)
    ?instantiation gsn:contains ?issueGoal .
  }
  BIND(IRI(CONCAT(STR(?element), "_", @KC@)) AS ?source)
  ?instantiation gsn:contains ?source .
  ?source a ?type ;
    gsn:statement ?pattern .
  BIND(REPLACE(REPLACE(?pattern, "<issue>", ?issue_label), "<response>", ?response_label) AS ?statement)
  BIND(REGEX(?statement, "<[^>]+>") AS ?uninstantiated)
  BIND(CONCAT(?eid, ".", @RESPONSE@) AS ?id)
  BIND(IRI(CONCAT(STR(?element), "_", @RESPONSE@)) AS ?copy)
}
'''


# Links the response: under <a>.<cy>.G1.1.0, in its context, challenging the issue goal.
RESPONSE_LINK = P + '''
INSERT {
  ?parent ?relation ?child .
}
WHERE {
  {
    ?argument gsn:contains ?p , ?c .
    ?p ?relation ?c .
    FILTER(?relation IN (gsn:supportedBy, gsn:inContextOf, gsn:challenges))
    FILTER(@BOUND@ && BOUND(?issue) && BOUND(?response))
  }
@AUDIT@
  BIND(IRI(CONCAT(STR(?p), "_", @RESPONSE@)) AS ?pResponse)
  BIND(IRI(CONCAT(STR(?c), "_", @RESPONSE@)) AS ?cResponse)
  BIND(IF(EXISTS { ?instantiation gsn:contains ?pResponse }, ?pResponse, IRI(CONCAT(STR(?p), "_", @KC@))) AS ?parent)
  BIND(IF(EXISTS { ?instantiation gsn:contains ?cResponse }, ?cResponse, IRI(CONCAT(STR(?c), "_", @ISSUE@))) AS ?child)
  FILTER(?parent = ?pResponse || ?child = ?cResponse)
  FILTER EXISTS { ?instantiation gsn:contains ?parent , ?child }
}
'''


# The organization's response, as the artefact the response's solution refers to.
RESPONSE_ARTEFACT = PE + '''
INSERT {
  ?case gsn:contains ?artefact .
  ?artefact a gsn:Artefact ;
    schema:identifier ?id ;
    rdfs:label ?response_label .
  ?solution gsn:refersTo ?artefact .
}
WHERE {
  ?argument gsn:contains ?element .
  ?element a gsn:Solution .
  FILTER EXISTS {
    ?argument gsn:contains ?responder .
    ?responder gsn:supportedBy ?element ;
      gsn:challenges ?issueTemplate .
    ?issueTemplate gsn:challenges ?challenged .
  }
  FILTER(@BOUND@ && BOUND(?issue) && BOUND(?response) && BOUND(?response_label))
@AUDIT@
@CASE@
  BIND(IRI(CONCAT(STR(?element), "_", @RESPONSE@)) AS ?solution)
  ?instantiation gsn:contains ?solution .
  FILTER EXISTS { ?case gsn:contains ?instantiation }
  ?solution schema:identifier ?sid .
  BIND(CONCAT(?sid, "-artefact") AS ?id)
  BIND(IRI(CONCAT(STR(?solution), "-artefact")) AS ?artefact)
}
'''


# The response as the justification of the control goal it answers for: the
# pattern's <a>.<cy>.J1.1.<s>.<ct>_<i>.<r> ("<response>."), filled with the response's words. A
# clarification's answer is the same justification under another key.
RESPONSE_JUSTIFICATION = P + '''
INSERT {
  ?instantiation gsn:contains ?copy .
  ?copy a ?type ;
    schema:identifier ?id ;
    gsn:statement ?statement ;
    gsn:uninstantiated ?uninstantiated .
  ?claim gsn:inContextOf ?copy .
}
WHERE {
  ?argument gsn:contains ?goal , ?element .
  ?goal gsn:inContextOf ?element .
  ?element a gsn:Justification ;
    schema:identifier ?eid .
  FILTER(@BOUND@ && BOUND(?issue) && BOUND(?response) && BOUND(?response_label))
@AUDIT@
  BIND(IRI(CONCAT(STR(?goal), "_", @KST@)) AS ?claim)
  FILTER EXISTS { ?instantiation gsn:contains ?claim }
  BIND(IRI(CONCAT(STR(?element), "_", @KC@)) AS ?source)
  ?instantiation gsn:contains ?source .
  ?source a ?type ;
    gsn:statement ?pattern .
  BIND(REPLACE(?pattern, "<response>", ?response_label) AS ?statement)
  BIND(REGEX(?statement, "<[^>]+>") AS ?uninstantiated)
  BIND(CONCAT(?eid, ".", @RESPONSE@) AS ?id)
  BIND(IRI(CONCAT(STR(?element), "_", @RESPONSE@)) AS ?copy)
}
'''




class Files(dict):
    """The queries by file name. Each remembers the line of this script
    that defines it: the statement at the top level that set it, also when
    a helper such as read() made the query."""

    def __init__(self):
        super().__init__()
        self.line = {}

    def __setitem__(self, name, text):
        frame = sys._getframe(1)
        while frame.f_back is not None and frame.f_code.co_name != '<module>':
            frame = frame.f_back
        self.line[name] = frame.f_lineno
        super().__setitem__(name, text)


files = Files()

# ---- Start to End: the happy path

files['WQ-RSC-start.rq'] = q(P + '''
INSERT {
  ?instantiation a gsn:Argument ;
    schema:identifier ?id ;
    gsn:instantiationOf ?argument .
}
WHERE {
  ?argument a gsn:Template ;
    schema:identifier ?tid .
  FILTER(BOUND(?audit))
@AUDIT@
  BIND(CONCAT(?tid, ".", ?audit) AS ?id)
}
''')
files['WQ-RSC-start_case.rq'] = q(P + '''
INSERT {
  ?case a gsn:AssuranceCase ;
    schema:identifier ?id ;
    gsn:contains ?instantiation .
}
WHERE {
  ?argument a gsn:Template ;
    schema:identifier ?tid .
  FILTER(BOUND(?audit))
@AUDIT@
@CASE@
  FILTER EXISTS { ?instantiation a gsn:Argument }
  BIND(CONCAT(?tid, ".", ?audit, "-case") AS ?id)
}
''')
files['WQ-RSC-start_copy.rq'] = q(P + '''
INSERT {
  ?instantiation gsn:contains ?copy .
  ?copy a ?type ;
    schema:identifier ?id ;
    gsn:statement ?statement ;
    gsn:top ?top ;
    gsn:uninstantiated ?uninstantiated ;
    gsn:instantiationOf ?element .
}
WHERE {
  ?argument gsn:contains ?element .
  ?element a ?type ;
    schema:identifier ?eid ;
    gsn:statement ?pattern .
  OPTIONAL { ?element gsn:top ?top }
  OPTIONAL { ?element gsn:uninstantiated ?was }
  FILTER(@BC@)
@AUDIT@
  BIND(EXISTS {
      ?argument gsn:contains ?y .
      ?y gsn:statement ?ys .
      FILTER(CONTAINS(?ys, "<cycle>"))
      ?y (gsn:supportedBy|gsn:challenges)* ?level .
      ?level gsn:inContextOf? ?element .
    } AS ?inCycle)
  BIND(REPLACE(REPLACE(REPLACE(?pattern, "<audit>", COALESCE(?audit_label, ?audit)), "<cycle>", STR(?cycle)),
               "<organization>", COALESCE(?organization, "<organization>")) AS ?statement)
  BIND(IF(REGEX(?pattern, "<[^>]+>"), REGEX(?statement, "<[^>]+>"), COALESCE(?was, false)) AS ?uninstantiated)
  BIND(IF(?inCycle, ''' + fill_id('?eid', '@KC@') + ''',
          ''' + fill_id('?eid', '?audit') + ''') AS ?id)
  BIND(IF(?inCycle, IRI(CONCAT(STR(?element), "_", @KC@)), IRI(CONCAT(STR(?element), "_", ?audit))) AS ?copy)
}
''')
files['WQ-RSC-start_link.rq'] = q(P + '''
INSERT {
  ?parent ?relation ?child .
}
WHERE {
  ?argument gsn:contains ?p , ?c .
  ?p ?relation ?c .
  FILTER(?relation IN (gsn:supportedBy, gsn:inContextOf, gsn:challenges))
  FILTER(@BC@)
@AUDIT@
  BIND(IRI(CONCAT(STR(?p), "_", @KC@)) AS ?p1)
  BIND(IRI(CONCAT(STR(?c), "_", @KC@)) AS ?c1)
  BIND(IF(EXISTS { ?instantiation gsn:contains ?p1 }, ?p1, IRI(CONCAT(STR(?p), "_", ?audit))) AS ?parent)
  BIND(IF(EXISTS { ?instantiation gsn:contains ?c1 }, ?c1, IRI(CONCAT(STR(?c), "_", ?audit))) AS ?child)
  FILTER EXISTS { ?instantiation gsn:contains ?parent , ?child }
}
''')
files['WQ-RSC-start_data_reference.rq'] = q(PE + '''
INSERT {
  ?reference a gsn:InstantiationDataReference ;
    schema:identifier ?id ;
    rdfs:label ?label ;
    gsn:attachedTo ?instance .
}
WHERE {
  ?template a gsn:InstantiationDataReference ;
    schema:identifier ?rid ;
    rdfs:label ?pattern ;
    gsn:attachedTo ?element .
  ?argument gsn:contains ?element .
  FILTER(@BC@ && BOUND(?domain_ontology))
@AUDIT@
  BIND(IRI(CONCAT(STR(?element), "_", ?audit)) AS ?atAudit)
  BIND(IF(EXISTS { ?instantiation gsn:contains ?atAudit }, ?atAudit, IRI(CONCAT(STR(?element), "_", @KC@))) AS ?instance)
  ?instantiation gsn:contains ?instance .
  ?instance schema:identifier ?iid .
  BIND(REPLACE(?pattern, "<[Dd]omain [Oo]ntology>", ?domain_ontology) AS ?label)
  BIND(CONCAT(?rid, ".", ?iid) AS ?id)
  BIND(''' + id_iri('REPLACE(STR(?template), "[^#/]*$", "")', '?id') + ''' AS ?reference)
}
''')
# Interpret Law, once per legal statement: the statement becomes an artefact
# of the case, and the cycle's copy of the requirement description (the
# context of the control goal, which still reads <control>) refers to it,
# until Provide Interpreted Requirement hands it to the control that answers
# it.
REQUIREMENT_CONTEXT = '''  ?element a gsn:Context ;
    gsn:statement ?contextWords .
  FILTER(CONTAINS(?contextWords, "<control>"))
  ?controlGoal gsn:inContextOf ?element ;
    a gsn:Goal .
  FILTER NOT EXISTS { ?controlGoal gsn:challenges ?challenged }
'''
files['WQ-RSC-interpret_law_statement.rq'] = q(PE + '''
INSERT {
  ?case gsn:contains ?artefact .
  ?artefact a gsn:Artefact ;
    schema:identifier ?id ;
    rdfs:label ?requirement_label .
  ?context gsn:refersTo ?artefact .
}
WHERE {
  ?argument gsn:contains ?element .
''' + REQUIREMENT_CONTEXT + '''  FILTER(@BR@ && BOUND(?requirement_label))
@AUDIT@
@CASE@
  ?element schema:identifier ?eid .
  BIND(IRI(CONCAT(STR(?element), "_", @KC@)) AS ?context)
  ?instantiation gsn:contains ?context .
  BIND(CONCAT(?eid, ".", @KR@, "-statement") AS ?id)
  BIND(IRI(CONCAT(STR(?element), "_", @KR@, "-statement")) AS ?artefact)
}
''')
# Provide Interpreted Requirement, once per control: the branch of the
# control goal (the goal, what supports it, and their contexts) is copied
# from the cycle's copies, with the control's words for <control>, and the
# copy of the requirement description refers to the legal statement of each
# requirement the control answers (WQ-RSC-provide_interpreted_requirement.rq, once
# per requirement). The runner instantiates the branch through the mechanism
# Start registered for <control>; the first two queries do the same in
# OntoGSN alone.
files['WQ-RSC-provide_interpreted_requirement_branch.rq'] = q(P + '''
INSERT {
  ?instantiation gsn:contains ?copy .
  ?copy a ?type ;
    schema:identifier ?id ;
    gsn:statement ?statement ;
    gsn:uninstantiated ?uninstantiated .
}
WHERE {
  ?argument gsn:contains ?element , ?level .
  ?element schema:identifier ?eid .
  ?level gsn:inContextOf? ?element .
  FILTER NOT EXISTS { ?element a gsn:Justification }
  FILTER EXISTS {
    ?parent gsn:supportedBy ?controlGoal ;
      gsn:statement ?ps .
    ?controlGoal gsn:supportedBy* ?level ;
      gsn:statement ?cs .
    FILTER(CONTAINS(?cs, "<control>") && !CONTAINS(?ps, "<control>"))
  }
  FILTER(@BT@ && BOUND(?control_label))
@AUDIT@
  BIND(IRI(CONCAT(STR(?element), "_", @KC@)) AS ?source)
  ?instantiation gsn:contains ?source .
  ?source a ?type ;
    gsn:statement ?pattern .
  BIND(REPLACE(?pattern, "<control>", ?control_label) AS ?statement)
  BIND(REGEX(?statement, "<[^>]+>") AS ?uninstantiated)
  BIND(CONCAT(?eid, ".", @KT@) AS ?id)
  BIND(IRI(CONCAT(STR(?element), "_", @KT@)) AS ?copy)
}
''')
files['WQ-RSC-provide_interpreted_requirement_link.rq'] = q(P + '''
INSERT {
  ?parent ?relation ?child .
}
WHERE {
  ?argument gsn:contains ?p , ?c .
  ?p ?relation ?c .
  FILTER(?relation IN (gsn:supportedBy, gsn:inContextOf))
  FILTER(@BT@)
@AUDIT@
  BIND(IRI(CONCAT(STR(?c), "_", @KT@)) AS ?child)
  BIND(IRI(CONCAT(STR(?p), "_", @KT@)) AS ?branch)
  BIND(IF(EXISTS { ?instantiation gsn:contains ?branch }, ?branch, IRI(CONCAT(STR(?p), "_", @KC@))) AS ?parent)
  FILTER EXISTS { ?instantiation gsn:contains ?parent , ?child }
}
''')
files['WQ-RSC-provide_interpreted_requirement.rq'] = q(PE + '''
INSERT {
  ?context gsn:refersTo ?artefact .
}
WHERE {
  ?argument gsn:contains ?element .
''' + REQUIREMENT_CONTEXT + '''  FILTER(@BT@ && BOUND(?requirement))
@AUDIT@
  BIND(IRI(CONCAT(STR(?element), "_", @KT@)) AS ?context)
  BIND(IRI(CONCAT(STR(?element), "_", @KR@, "-statement")) AS ?artefact)
  ?instantiation gsn:contains ?context .
  ?artefact a gsn:Artefact .
}
''')
files['WQ-RSC-define_control.rq'] = q(P + '''
INSERT {
  ?instantiation gsn:contains ?copy .
  ?copy a ?type ;
    schema:identifier ?id ;
    gsn:statement ?statement ;
    gsn:uninstantiated ?uninstantiated .
}
WHERE {
  ?argument gsn:contains ?element .
  ?element schema:identifier ?eid .
  FILTER EXISTS {
    ?level gsn:inContextOf? ?element ;
      gsn:supportedBy+ ?controlGoal .
    ?controlGoal gsn:statement ?cs .
    FILTER(CONTAINS(?cs, "<control>"))
  }
  FILTER(@BS@ && BOUND(?software_label))
@AUDIT@
  BIND(IRI(CONCAT(STR(?element), "_", @KC@)) AS ?source)
  ?instantiation gsn:contains ?source .
  ?source a ?type ;
    gsn:statement ?pattern .
  FILTER(CONTAINS(?pattern, "<software>"))
  BIND(REPLACE(?pattern, "<software>", ?software_label) AS ?statement)
  BIND(REGEX(?statement, "<[^>]+>") AS ?uninstantiated)
  BIND(CONCAT(?eid, ".", @KS@) AS ?id)
  BIND(IRI(CONCAT(STR(?element), "_", @KS@)) AS ?copy)
}
''')
files['WQ-RSC-define_control_branch.rq'] = q(P + '''
INSERT {
  ?instantiation gsn:contains ?copy .
  ?copy a ?type ;
    schema:identifier ?id ;
    gsn:statement ?statement ;
    gsn:uninstantiated ?uninstantiated .
}
WHERE {
  ?argument gsn:contains ?element .
  ?element schema:identifier ?eid .
  FILTER EXISTS {
    ?above gsn:supportedBy* ?element ;
      gsn:statement ?words .
    FILTER(CONTAINS(?words, "<software>"))
  }
  FILTER(@BST@ && BOUND(?software_label))
@AUDIT@
  BIND(IRI(CONCAT(STR(?element), "_", @KT@)) AS ?source)
  ?instantiation gsn:contains ?source .
  ?source a ?type ;
    gsn:statement ?pattern .
  BIND(REPLACE(?pattern, "<software>", ?software_label) AS ?statement)
  BIND(REGEX(?statement, "<[^>]+>") AS ?uninstantiated)
  BIND(CONCAT(?eid, ".", @KST@) AS ?id)
  BIND(IRI(CONCAT(STR(?element), "_", @KST@)) AS ?copy)
}
''')
files['WQ-RSC-define_control_link.rq'] = q(P + '''
INSERT {
  ?parent ?relation ?child .
}
WHERE {
  ?argument gsn:contains ?p , ?c .
  ?p ?relation ?c .
  FILTER(?relation IN (gsn:supportedBy, gsn:inContextOf))
  FILTER(@BST@)
@AUDIT@
  BIND(IRI(CONCAT(STR(?p), "_", @KST@)) AS ?p1)
  BIND(IRI(CONCAT(STR(?p), "_", @KS@)) AS ?p2)
  BIND(IRI(CONCAT(STR(?p), "_", @KC@)) AS ?p3)
  BIND(IRI(CONCAT(STR(?c), "_", @KST@)) AS ?c1)
  BIND(IRI(CONCAT(STR(?c), "_", @KS@)) AS ?c2)
  BIND(IRI(CONCAT(STR(?c), "_", @KT@)) AS ?c3)
  BIND(IF(EXISTS { ?instantiation gsn:contains ?p1 }, ?p1,
       IF(EXISTS { ?instantiation gsn:contains ?p2 }, ?p2,
       IF(EXISTS { ?instantiation gsn:contains ?p3 }, ?p3, ?none))) AS ?parent)
  BIND(IF(EXISTS { ?instantiation gsn:contains ?c1 }, ?c1,
       IF(EXISTS { ?instantiation gsn:contains ?c2 }, ?c2,
       IF(?relation = gsn:inContextOf && EXISTS { ?instantiation gsn:contains ?c3 }, ?c3, ?none))) AS ?child)
  FILTER(BOUND(?parent) && BOUND(?child))
  FILTER(?parent IN (?p1, ?p2) || ?child IN (?c1, ?c2))
}
''')
files['WQ-RSC-interpret_evidence_request.rq'] = q(P + '''
INSERT {
  ?instantiation gsn:contains ?copy .
  ?copy a ?type ;
    schema:identifier ?id ;
    gsn:statement ?statement ;
    gsn:uninstantiated ?uninstantiated .
}
WHERE {
  ?argument gsn:contains ?element .
  ?element schema:identifier ?eid .
  FILTER(@BSTE@ && BOUND(?evidence_label))
@AUDIT@
  BIND(IRI(CONCAT(STR(?element), "_", @KST@)) AS ?source)
  ?instantiation gsn:contains ?source .
  ?source a ?type ;
    gsn:statement ?pattern .
  FILTER(CONTAINS(?pattern, "<evidence>"))
  BIND(REPLACE(?pattern, "<evidence>", ?evidence_label) AS ?statement)
  BIND(REGEX(?statement, "<[^>]+>") AS ?uninstantiated)
  BIND(CONCAT(?eid, ".", @KSTE@) AS ?id)
  BIND(IRI(CONCAT(STR(?element), "_", @KSTE@)) AS ?copy)
}
''')
files['WQ-RSC-interpret_evidence_request_link.rq'] = q(P + '''
INSERT {
  ?parent ?relation ?child .
}
WHERE {
  ?argument gsn:contains ?p , ?c .
  ?p ?relation ?c .
  FILTER(?relation IN (gsn:supportedBy, gsn:inContextOf))
  FILTER(@BSTE@)
@AUDIT@
  BIND(IRI(CONCAT(STR(?p), "_", @KST@)) AS ?parent)
  BIND(IRI(CONCAT(STR(?c), "_", @KSTE@)) AS ?child)
  FILTER EXISTS { ?instantiation gsn:contains ?parent , ?child }
}
''')
files['WQ-RSC-retrieve_evidence.rq'] = q(PE + '''
INSERT {
  ?case gsn:contains ?artefact .
  ?artefact a gsn:Artefact ;
    schema:identifier ?id ;
    rdfs:label ?label ;
    schema:url ?evidence_location .
}
WHERE {
  ?argument gsn:contains ?element .
  ?element a gsn:Solution .
  FILTER(@BSTE@ && BOUND(?evidence_label))
@AUDIT@
@CASE@
  BIND(IRI(CONCAT(STR(?element), "_", @KSTE@)) AS ?solution)
  ?instantiation gsn:contains ?solution .
''' + NAMED + '''  BIND(EXISTS {
    ?case gsn:contains ?retrieved .
    ?retrieved a gsn:Artefact ;
      rdfs:label ?evidence_label .
    FILTER(STRSTARTS(STR(?retrieved), CONCAT(@NS@, "Artefact_")))
    FILTER(NOT EXISTS { ?anyReference gsn:refersTo ?retrieved } || EXISTS { ?solution gsn:refersTo ?retrieved })
  } AS ?known)
  FILTER(!?fallback || !?known)
  BIND(IF(?fallback, CONCAT("Artefact_", SUBSTR(STRUUID(), 1, 8)), ?name) AS ?id)
  BIND(IF(?fallback, IRI(CONCAT(@NS@, ?id)), ?named) AS ?artefact)
  BIND(IF(EXISTS { ?artefact rdfs:label ?any }, ?none,
       IF(?fallback, ?evidence_label, COALESCE(?evidence_file, ?evidence_label))) AS ?label)
}
''')
# What waits to be provided: an artefact that nothing refers to yet, or one
# that a revision withdrew and that its issue still waits for. A file that
# several claims share is referred to by the others already, so after a
# withdrawal only the waiting issue says it is to be provided again.
files['WQ-RSC-provide_evidence.rq'] = q(PE + '''
INSERT {
  ?solution gsn:refersTo ?artefact .
}
WHERE {
  ?argument gsn:contains ?element .
  ?element a gsn:Solution .
  FILTER(@BSTE@ && BOUND(?evidence_label))
@AUDIT@
@CASE@
  BIND(IRI(CONCAT(STR(?element), "_", @KSTE@)) AS ?solution)
  FILTER EXISTS {
    ?instantiation gsn:contains ?solution .
    ?claim gsn:supportedBy ?solution ;
      gsn:inContextOf ?description .
    ?description gsn:refersTo ?legalStatement .
  }
''' + delivered('?solution') + '''}
''')
files['WQ-RSC-check_evidence_correctness.rq'] = q(P + '''
DELETE {
  ?solution gsn:true ?old .
}
INSERT {
  ?solution gsn:true ?correct .
}
WHERE {
  ?argument gsn:contains ?element .
  ?element a gsn:Solution .
  FILTER(@BSTE@ && BOUND(?correct))
@AUDIT@
  BIND(IRI(CONCAT(STR(?element), "_", @KSTE@)) AS ?solution)
  FILTER EXISTS { ?instantiation gsn:contains ?solution . ?solution gsn:refersTo ?artefact }
  OPTIONAL { ?solution gsn:true ?old }
}
''')
files['WQ-RSC-check_evidence_correctness_issue.rq'] = q(P + '''
INSERT {
  ?issueSolution gsn:true ?open .
}
WHERE {
  ?argument gsn:contains ?element .
  ?element a gsn:Solution .
  FILTER(@BSTE@ && BOUND(?correct))
@AUDIT@
  BIND(IRI(CONCAT(STR(?element), "_", @KSTE@)) AS ?solution)
  ?instantiation gsn:contains ?solution .
  { ?challenger gsn:challenges ?solution }
    UNION
    { ?challenger gsn:challenges ?relation . ?relation rdf:object ?solution }
  ?challenger gsn:supportedBy ?issueSolution .
  ?instantiation gsn:contains ?issueSolution .
  ?issueSolution a gsn:Solution .
  FILTER NOT EXISTS { ?issueSolution gsn:true ?any }
  BIND(!?correct AS ?open)
}
''')
files['WQ-RSC-check_evidence_correctness_response.rq'] = q(P + '''
INSERT {
  ?responseSolution gsn:true ?correct .
}
WHERE {
  ?argument gsn:contains ?element .
  ?element a gsn:Solution .
  FILTER(@BSTE@ && BOUND(?correct))
@AUDIT@
  BIND(IRI(CONCAT(STR(?element), "_", @KSTE@)) AS ?solution)
  ?instantiation gsn:contains ?solution .
  { ?challenger gsn:challenges ?solution }
    UNION
    { ?challenger gsn:challenges ?relation . ?relation rdf:object ?solution }
  ?responder gsn:challenges ?challenger ;
    gsn:supportedBy ?responseSolution .
  ?responseSolution a gsn:Solution .
  ?instantiation gsn:contains ?responseSolution .
  FILTER NOT EXISTS { ?responseSolution gsn:true ?any }
}
''')
files['WQ-RSC-check_control_compliance.rq'] = q(RAISE_ISSUE, GUARD=NONCOMPLIANT, TARGET='Goal', LABEL='?control_label', ISSUE='@KSTI@')
files['WQ-RSC-check_control_compliance_link.rq'] = q(LINK_CONTROL_ISSUE, GUARD=NONCOMPLIANT)
files['WQ-RSC-check_control_compliance_raise.rq'] = q(ISSUE_TRUE, GUARD=NONCOMPLIANT, ISSUE='@KSTI@')
files['WQ-RSC-check_control_compliance_finding.rq'] = q(FINDING, GUARD=NONCOMPLIANT, ISSUE='@KSTI@')
files['WQ-RSC-check_control_compliance_issue.rq'] = q(P + '''
INSERT {
  ?issueSolution gsn:true ?open .
}
WHERE {
  ?argument gsn:contains ?element .
  ?element a gsn:Goal .
  FILTER(@BST@ && BOUND(?compliant))
@AUDIT@
  BIND(IRI(CONCAT(STR(?element), "_", @KST@)) AS ?target)
  ?instantiation gsn:contains ?target , ?issueSolution .
  ?challenger gsn:challenges ?target ;
    gsn:supportedBy ?issueSolution .
  ?issueSolution a gsn:Solution .
  FILTER NOT EXISTS { ?issueSolution gsn:true ?any }
  BIND(!?compliant AS ?open)
}
''')
files['WQ-RSC-check_control_compliance_response.rq'] = q(P + '''
INSERT {
  ?responseSolution gsn:true ?compliant .
}
WHERE {
  ?argument gsn:contains ?element .
  ?element a gsn:Goal .
  FILTER(@BST@ && BOUND(?compliant))
@AUDIT@
  BIND(IRI(CONCAT(STR(?element), "_", @KST@)) AS ?claim)
  ?instantiation gsn:contains ?claim .
  ?challenger gsn:challenges ?claim .
  ?responder gsn:challenges ?challenger ;
    gsn:supportedBy ?responseSolution .
  ?responseSolution a gsn:Solution .
  ?instantiation gsn:contains ?responseSolution .
  FILTER NOT EXISTS { ?responseSolution gsn:true ?any }
}
''')
# A claim the report lists, and whether it is compliant: no solution false,
# no open control issue, not false itself, not defeated.
REPORTED = '''  FILTER(EXISTS { ?claim gsn:supportedBy ?decided . ?decided a gsn:Solution ; gsn:true ?any }
         || EXISTS { ?claim gsn:true ?own } || EXISTS { ?claim gsn:defeated true })
  FILTER NOT EXISTS { ?claim gsn:challenges ?challenged }
  BIND(NOT EXISTS { ?claim gsn:supportedBy ?rejected . ?rejected a gsn:Solution ; gsn:true false }
       && NOT EXISTS {
    ?issueGoal gsn:challenges ?claim ;
      gsn:supportedBy ?issueSolution .
    ?issueSolution gsn:true true .
  }
       && NOT EXISTS { ?claim gsn:true false }
       && NOT EXISTS { ?claim gsn:defeated true } AS ?compliant)
'''
# End removes the copies of the cycle that stayed uninstantiated, of each
# template the cycle instantiated at least once.
files['WQ-RSC-end.rq'] = q(P + '''
DELETE {
  ?element ?p ?o .
  ?s ?q ?element .
''' + gone('?element')[0] + '''}
WHERE {
  {
    SELECT DISTINCT ?element
    WHERE {
      {
        ?element gsn:uninstantiated true ;
          gsn:instantiationOf ?template .
        FILTER(@BC@)
      }
    @AUDIT@
      ?instantiation gsn:contains ?element .
      FILTER EXISTS {
        ?instantiation gsn:contains ?instance .
        ?instance gsn:uninstantiated false ;
          gsn:instantiationOf ?template .
      }
    }
  }
  { ?element ?p ?o } UNION { ?s ?q ?element }''' + gone('?element')[1] + '''
}
''')
files['WQ-RSC-end_optional.rq'] = q(P + '''
DELETE {
  ?copy ?p ?o .
  ?s ?q ?copy .
''' + gone('?copy')[0] + '''}
WHERE {
  {
    SELECT DISTINCT ?copy
    WHERE {
      {
        SELECT DISTINCT ?from ?root
        WHERE {
          {
            ?relationship rdf:subject ?from ;
              rdf:predicate ?link ;
              rdf:object ?root ;
              gsn:optional true .
            FILTER(?link IN (gsn:supportedBy, gsn:inContextOf))
            ?argument gsn:contains ?from , ?root .
            FILTER(@BC@)
          }
        @AUDIT@
          BIND(IRI(CONCAT(STR(?root), "_", @KC@)) AS ?rootCopy)
          ?instantiation gsn:contains ?rootCopy .
          ?rootCopy gsn:uninstantiated true .
          FILTER NOT EXISTS {
            ?root (gsn:supportedBy|gsn:challenges)* ?partLevel .
            ?partLevel gsn:inContextOf? ?part .
            FILTER NOT EXISTS {
        ?main rdf:subject ?from ;
          rdf:predicate gsn:supportedBy ;
          rdf:object ?child .
        FILTER NOT EXISTS { ?main gsn:optional true }
        ?child gsn:supportedBy* ?mainLevel .
        ?mainLevel gsn:inContextOf? ?part .
            }
            ?instantiation gsn:contains ?instance .
            ?instance gsn:instantiationOf ?part .
            FILTER(?instance != IRI(CONCAT(STR(?part), "_", @KC@)))
          }
        }
      }
    @AUDIT@
      ?root (gsn:supportedBy|gsn:challenges)* ?level .
      ?level gsn:inContextOf? ?element .
      FILTER NOT EXISTS {
        ?main rdf:subject ?from ;
          rdf:predicate gsn:supportedBy ;
          rdf:object ?child .
        FILTER NOT EXISTS { ?main gsn:optional true }
        ?child gsn:supportedBy* ?mainLevel .
        ?mainLevel gsn:inContextOf? ?element .
      }
      BIND(IRI(CONCAT(STR(?element), "_", @KC@)) AS ?copy)
      ?instantiation gsn:contains ?copy .
    }
  }
  { ?copy ?p ?o } UNION { ?s ?q ?copy }''' + gone('?copy')[1] + '''
}
''')

# ---- The revision: Request Revision, Revise Controls, Revise Evidence Generation

files['WQ-RSC-request_revision.rq'] = q(RAISE_ISSUE, GUARD=EVIDENCE_FAULT, TARGET='Solution', LABEL='?evidence_label', ISSUE='@KSTEI@')
files['WQ-RSC-request_revision_link.rq'] = q(P + '''
INSERT {
  ?parent ?relation ?child .
}
WHERE {
  {
    ?argument gsn:contains ?p , ?c .
    ?p ?relation ?c .
    FILTER(?relation IN (gsn:supportedBy, gsn:inContextOf))
    FILTER(@BSTE@ && BOUND(?at_fault) && (?at_fault = "evidence" || ?at_fault = "relation") && BOUND(?issue))
  }
@AUDIT@
  BIND(IRI(CONCAT(STR(?p), "_", @KSTEI@)) AS ?parent)
  BIND(IRI(CONCAT(STR(?c), "_", @KSTEI@)) AS ?child)
  FILTER EXISTS { ?instantiation gsn:contains ?parent , ?child }
}
''')
files['WQ-RSC-request_revision_challenge.rq'] = q(P + '''
INSERT {
  ?challenger gsn:challenges ?solution .
}
WHERE {
  ?argument gsn:contains ?element , ?issueTemplate .
  ?issueTemplate gsn:challenges ?element .
  ?element a gsn:Solution .
  FILTER(@BSTE@ && BOUND(?at_fault) && ?at_fault = "evidence" && BOUND(?issue))
@AUDIT@
  BIND(IRI(CONCAT(STR(?element), "_", @KSTE@)) AS ?solution)
  BIND(IRI(CONCAT(STR(?issueTemplate), "_", @KSTEI@)) AS ?challenger)
  FILTER EXISTS { ?instantiation gsn:contains ?challenger , ?solution }
}
''')
# A fault in the link between the claim and its evidence: the pattern's issue
# goal challenges the reified link from the control goal to its solution, and
# the copy challenges the copy of that link, reified for this claim and this
# solution, with the IRI of the pattern's relationship and the key. The
# predicate is named, not a variable: rdflib matches the patterns after a
# BIND in an update with nothing bound (process/README.md), and `?claim
# ?predicate ?solution` then matches every triple.
# Each pattern that tests a copy follows the BIND that names the copy
# ("Two copies in one container", in the Augmentation below).
files['WQ-RSC-request_revision_challenge_relation.rq'] = q(P + '''
INSERT {
  ?relation a gsn:Relationship ;
    schema:identifier ?id ;
    rdf:subject ?claim ;
    rdf:predicate gsn:supportedBy ;
    rdf:object ?solution ;
    gsn:relationshipType ?type .
  ?challenger gsn:challenges ?relation .
}
WHERE {
  ?argument gsn:contains ?issueTemplate .
  ?issueTemplate gsn:challenges ?link .
  ?link a gsn:Relationship ;
    rdf:subject ?goal ;
    rdf:predicate gsn:supportedBy ;
    rdf:object ?element .
  ?element a gsn:Solution .
  FILTER(@BSTE@ && BOUND(?at_fault) && ?at_fault = "relation" && BOUND(?issue))
@AUDIT@
  BIND(IRI(CONCAT(STR(?element), "_", @KSTE@)) AS ?solution)
  ?instantiation gsn:contains ?solution .
  BIND(IRI(CONCAT(STR(?issueTemplate), "_", @KSTEI@)) AS ?challenger)
  ?instantiation gsn:contains ?challenger .
  BIND(IRI(CONCAT(STR(?goal), "_", @KST@)) AS ?claim)
  ?claim gsn:supportedBy ?solution ;
    schema:identifier ?cid .
  ?solution schema:identifier ?sid .
  OPTIONAL { ?link gsn:relationshipType ?type }
  BIND(CONCAT("R-", ?cid, "-supportedBy-", ?sid) AS ?id)
  BIND(''' + id_iri('REPLACE(STR(?link), "[^#/]*$", "")', '?id') + ''' AS ?relation)
}
''')
files['WQ-RSC-request_revision_raise.rq'] = q(ISSUE_TRUE, GUARD=EVIDENCE_FAULT, ISSUE='@KSTEI@')
files['WQ-RSC-request_revision_finding.rq'] = q(FINDING, GUARD=EVIDENCE_FAULT, ISSUE='@KSTEI@')
files['WQ-RSC-request_revision_control.rq'] = q(RAISE_ISSUE, GUARD=CLAIM_FAULT, TARGET='Goal', LABEL='?control_label', ISSUE='@KSTI@')
files['WQ-RSC-request_revision_control_link.rq'] = q(LINK_CONTROL_ISSUE, GUARD=CLAIM_FAULT)
files['WQ-RSC-request_revision_control_raise.rq'] = q(ISSUE_TRUE, GUARD=CLAIM_FAULT, ISSUE='@KSTI@')
files['WQ-RSC-request_revision_control_finding.rq'] = q(FINDING, GUARD=CLAIM_FAULT, ISSUE='@KSTI@')
files['WQ-RSC-revise_controls.rq'] = q(P + '''
DELETE {
  ?claim gsn:statement ?old .
}
INSERT {
  ?claim gsn:statement ?revised_statement .
  ?archive a ?type ;
    schema:identifier ?archiveId ;
    gsn:statement ?old ;
    gsn:uninstantiated false ;
    gsn:instantiationOf ?element .
}
WHERE {
  ?argument gsn:contains ?element , ?issueTemplate .
  ?issueTemplate gsn:challenges ?element .
  ?element a gsn:Goal .
  FILTER(@BST@ && BOUND(?issue) && BOUND(?revised_statement))
@AUDIT@
  BIND(IRI(CONCAT(STR(?element), "_", @KST@)) AS ?claim)
  BIND(IRI(CONCAT(STR(?issueTemplate), "_", @KSTI@)) AS ?challenger)
  ?instantiation gsn:contains ?challenger .
  ?challenger gsn:challenges ?claim .
  ?claim gsn:statement ?old ;
    a ?type ;
    schema:identifier ?cid .
  FILTER(?old != ?revised_statement)
  BIND(IRI(CONCAT(STR(?claim), "-", ?issue)) AS ?archive)
  BIND(CONCAT(?cid, "-", ?issue) AS ?archiveId)
}
''')
files['WQ-RSC-revise_controls_sever.rq'] = q(P + '''
DELETE {
  ?claim gsn:supportedBy ?solution .
  ?instantiation gsn:contains ?solution .
}
INSERT {
  ?archive gsn:supportedBy ?solution .
}
WHERE {
  ?argument gsn:contains ?element , ?issueTemplate .
  ?issueTemplate gsn:challenges ?element .
  ?element a gsn:Goal .
  FILTER(@BST@ && BOUND(?issue))
@AUDIT@
  BIND(IRI(CONCAT(STR(?element), "_", @KST@)) AS ?claim)
  BIND(IRI(CONCAT(STR(?issueTemplate), "_", @KSTI@)) AS ?challenger)
  ?instantiation gsn:contains ?challenger .
  ?challenger gsn:challenges ?claim .
  BIND(IRI(CONCAT(STR(?claim), "-", ?issue)) AS ?archive)
  ?archive gsn:statement ?archived .
  ?claim gsn:supportedBy ?solution .
  ?solution a gsn:Solution ;
    gsn:uninstantiated false .
}
''')
# A revision of the control that keeps the claim's words (the control works
# otherwise now, it reads the same) archives nothing. Its evidence is still
# to be shown again: the solutions of the control goal give up their
# artefacts, which the issue's context refers to, as a withdrawal does. So
# the evidence items are retrieved, provided and checked again.
files['WQ-RSC-revise_controls_withdraw.rq'] = q(P + '''
DELETE {
  ?solution gsn:refersTo ?artefact .
}
INSERT {
  ?issueContext gsn:refersTo ?artefact .
}
WHERE {
  ?argument gsn:contains ?element , ?issueTemplate .
  ?issueTemplate gsn:challenges ?element .
  ?element a gsn:Goal .
  FILTER(@BST@ && BOUND(?issue))
@AUDIT@
  BIND(IRI(CONCAT(STR(?element), "_", @KST@)) AS ?claim)
  BIND(IRI(CONCAT(STR(?issueTemplate), "_", @KSTI@)) AS ?challenger)
  ?instantiation gsn:contains ?challenger .
  ?challenger gsn:challenges ?claim ;
    gsn:inContextOf ?issueContext .
  ?issueContext a gsn:Context .
  BIND(IRI(CONCAT(STR(?claim), "-", ?issue)) AS ?archive)
  FILTER NOT EXISTS { ?archive gsn:statement ?archived }
  ?claim gsn:supportedBy ?solution .
  ?solution a gsn:Solution ;
    gsn:refersTo ?artefact .
}
''')
# The archived copy of a control goal, with the solutions under it, belongs
# to the archive argument of the audit, as its top goal, in the context of
# the control goal. Revise Controls and Implement Resolution both archive.
files['WQ-RSC-archive_control.rq'] = q(P + '''
INSERT {
  ?archiveArgument a gsn:Argument ;
    schema:identifier ?archiveId ;
    gsn:contains ?archive , ?archived .
  ?case gsn:contains ?archiveArgument .
  ?archive gsn:top true ;
    gsn:inContextOf ?context .
}
WHERE {
  ?argument gsn:contains ?element , ?issueTemplate ;
    schema:identifier ?tid .
  ?issueTemplate gsn:challenges ?element .
  ?element a gsn:Goal .
  FILTER(@BST@ && BOUND(?issue))
@AUDIT@
@CASE@
@ARCHIVE@
  BIND(IRI(CONCAT(STR(?element), "_", @KST@)) AS ?claim)
  BIND(IRI(CONCAT(STR(?issueTemplate), "_", @KSTI@)) AS ?challenger)
  ?instantiation gsn:contains ?challenger .
  ?challenger gsn:challenges ?claim .
  BIND(IRI(CONCAT(STR(?claim), "-", ?issue)) AS ?archive)
  ?archive gsn:statement ?words .
  BIND(CONCAT(?tid, ".", ?audit, "-archive") AS ?archiveId)
  OPTIONAL { ?claim gsn:inContextOf ?context }
  OPTIONAL { ?archive gsn:supportedBy ?archived }
}
''')
files['WQ-RSC-revise_controls_issue.rq'] = q(ISSUE_WAITS, BOUND='@BST@', ISSUE='@KSTI@')
files['WQ-RSC-control_response.rq'] = q(RESPONSE, BOUND='@BST@', ISSUE='@KSTI@', RESPONSE='@KSTIR@')
files['WQ-RSC-control_response_link.rq'] = q(RESPONSE_LINK, BOUND='@BST@', ISSUE='@KSTI@', RESPONSE='@KSTIR@')
files['WQ-RSC-control_response_artefact.rq'] = q(RESPONSE_ARTEFACT, BOUND='@BST@', RESPONSE='@KSTIR@')
files['WQ-RSC-control_response_justification.rq'] = q(RESPONSE_JUSTIFICATION, BOUND='@BST@', RESPONSE='@KSTIR@')
files['WQ-RSC-response_addressed.rq'] = q(P + '''
DELETE {
  ?copy gsn:uninstantiated true .
}
INSERT {
  ?copy gsn:uninstantiated false .
}
WHERE {
  ?argument gsn:contains ?element .
  FILTER(@BC@)
@AUDIT@
  BIND(IRI(CONCAT(STR(?element), "_", @KC@)) AS ?copy)
  ?instantiation gsn:contains ?copy .
  ?copy gsn:uninstantiated true ;
    gsn:statement ?words .
  FILTER(!REGEX(?words, "<[^>]+>"))
  FILTER EXISTS {
    ?copy gsn:supportedBy ?part .
    ?part gsn:uninstantiated false .
    ?instantiation gsn:contains ?part .
  }
}
''')
files['WQ-RSC-revise_evidence_generation.rq'] = q(ISSUE_WAITS, BOUND='@BSTE@', ISSUE='@KSTEI@')
files['WQ-RSC-revise_evidence_generation_withdraw.rq'] = q(P + '''
DELETE {
  ?solution gsn:refersTo ?artefact .
}
INSERT {
  ?issueContext gsn:refersTo ?artefact .
}
WHERE {
  ?argument gsn:contains ?element , ?issueTemplate .
  ?issueTemplate gsn:challenges ?element .
  ?element a gsn:Solution .
  FILTER(@BSTE@ && BOUND(?issue))
@AUDIT@
  BIND(IRI(CONCAT(STR(?element), "_", @KSTE@)) AS ?solution)
  BIND(IRI(CONCAT(STR(?issueTemplate), "_", @KSTEI@)) AS ?challenger)
  ?instantiation gsn:contains ?challenger .
  { ?challenger gsn:challenges ?solution }
  UNION
  { ?challenger gsn:challenges ?relation . ?relation rdf:object ?solution }
  ?challenger gsn:inContextOf ?issueContext .
  ?issueContext a gsn:Context .
  ?solution gsn:refersTo ?artefact .
}
''')
files['WQ-RSC-evidence_response.rq'] = q(RESPONSE, BOUND='@BSTE@', ISSUE='@KSTEI@', RESPONSE='@KSTEIR@')
files['WQ-RSC-evidence_response_link.rq'] = q(RESPONSE_LINK, BOUND='@BSTE@', ISSUE='@KSTEI@', RESPONSE='@KSTEIR@')
files['WQ-RSC-evidence_response_artefact.rq'] = q(RESPONSE_ARTEFACT, BOUND='@BSTE@', RESPONSE='@KSTEIR@')
files['WQ-RSC-evidence_response_justification.rq'] = q(RESPONSE_JUSTIFICATION, BOUND='@BSTE@', RESPONSE='@KSTEIR@')

# ---- The resolution: Request Resolution to Implement Resolution

files['WQ-RSC-implement_resolution.rq'] = q(ISSUE_WAITS, BOUND='@BST@', ISSUE='@KSTI@')
files['WQ-RSC-implement_resolution_archive.rq'] = q(P + '''
INSERT {
  ?archive a ?type ;
    schema:identifier ?archiveId ;
    gsn:statement ?words ;
    gsn:uninstantiated false ;
    gsn:supportedBy ?copy ;
    gsn:instantiationOf ?element .
  ?copy a gsn:Solution ;
    schema:identifier ?copyId ;
    gsn:statement ?evidenceWords ;
    gsn:uninstantiated false ;
    gsn:refersTo ?artefact ;
    gsn:true ?verdict ;
    gsn:instantiationOf ?solutionTemplate .
}
WHERE {
  ?argument gsn:contains ?element , ?issueTemplate .
  ?issueTemplate gsn:challenges ?element .
  ?element a gsn:Goal .
  FILTER(@BST@ && BOUND(?issue))
@AUDIT@
  BIND(IRI(CONCAT(STR(?element), "_", @KST@)) AS ?claim)
  BIND(IRI(CONCAT(STR(?issueTemplate), "_", @KSTI@)) AS ?challenger)
  ?instantiation gsn:contains ?challenger .
  ?challenger gsn:challenges ?claim .
  ?claim a ?type ;
    schema:identifier ?cid ;
    gsn:statement ?words ;
    gsn:supportedBy ?solution .
  ?solution a gsn:Solution ;
    schema:identifier ?sid ;
    gsn:statement ?evidenceWords ;
    gsn:refersTo ?artefact .
  OPTIONAL { ?solution gsn:true ?verdict }
  OPTIONAL { ?solution gsn:instantiationOf ?solutionTemplate }
  BIND(IRI(CONCAT(STR(?claim), "-", ?issue)) AS ?archive)
  BIND(CONCAT(?cid, "-", ?issue) AS ?archiveId)
  BIND(IRI(CONCAT(STR(?solution), "-", ?issue)) AS ?copy)
  BIND(CONCAT(?sid, "-", ?issue) AS ?copyId)
}
''')
files['WQ-RSC-implement_resolution_withdraw.rq'] = q(P + '''
DELETE {
  ?solution gsn:refersTo ?artefact .
}
WHERE {
  ?argument gsn:contains ?element , ?issueTemplate .
  ?issueTemplate gsn:challenges ?element .
  ?element a gsn:Goal .
  FILTER(@BST@ && BOUND(?issue))
@AUDIT@
  BIND(IRI(CONCAT(STR(?element), "_", @KST@)) AS ?claim)
  BIND(IRI(CONCAT(STR(?issueTemplate), "_", @KSTI@)) AS ?challenger)
  ?instantiation gsn:contains ?challenger .
  ?challenger gsn:challenges ?claim .
  ?claim gsn:supportedBy ?solution .
  ?solution a gsn:Solution ;
    gsn:refersTo ?artefact .
  BIND(IRI(CONCAT(STR(?solution), "-", ?issue)) AS ?copy)
  ?copy gsn:refersTo ?artefact .
}
''')

# ---- The fail ends

files['WQ-RSC-fail_missing_evidence.rq'] = q(P + '''
INSERT {
  ?claim gsn:undeveloped true ;
    gsn:true false .
}
WHERE {
  ?argument gsn:contains ?element .
  ?element a gsn:Goal .
  FILTER(@BST@)
@AUDIT@
  BIND(IRI(CONCAT(STR(?element), "_", @KST@)) AS ?claim)
  ?instantiation gsn:contains ?claim .
}
''')
# An evidence solution of the control goal that never got an artefact goes
# away. The others are only cut off from the goal.
files['WQ-RSC-fail_missing_evidence_remove.rq'] = q(P + '''
DELETE {
  ?solution ?p ?o .
  ?s ?q ?solution .
''' + gone('?solution')[0] + '''}
WHERE {
  {
    SELECT DISTINCT ?solution
    WHERE {
      ?argument gsn:contains ?element .
      ?element a gsn:Goal .
      FILTER(@BST@)
    @AUDIT@
      BIND(IRI(CONCAT(STR(?element), "_", @KST@)) AS ?claim)
      ?instantiation gsn:contains ?claim .
      ?claim gsn:supportedBy ?solution .
      ?solution a gsn:Solution ;
        gsn:uninstantiated false .
      FILTER NOT EXISTS { ?solution gsn:refersTo ?artefact }
    }
  }
  { ?solution ?p ?o } UNION { ?s ?q ?solution }''' + gone('?solution')[1] + '''
}
''')
files['WQ-RSC-fail_missing_evidence_sever.rq'] = q(P + '''
DELETE {
  ?claim gsn:supportedBy ?solution .
}
WHERE {
  ?argument gsn:contains ?element .
  ?element a gsn:Goal .
  FILTER(@BST@)
@AUDIT@
  BIND(IRI(CONCAT(STR(?element), "_", @KST@)) AS ?claim)
  ?instantiation gsn:contains ?claim .
  ?claim gsn:supportedBy ?solution .
}
''')
files['WQ-RSC-fail_cannot_resolve.rq'] = q(P + '''
INSERT {
  ?claim gsn:defeated true .
}
WHERE {
  ?argument gsn:contains ?element , ?issueTemplate .
  ?issueTemplate gsn:challenges ?element .
  ?element a gsn:Goal .
  FILTER(@BST@ && BOUND(?issue))
@AUDIT@
  BIND(IRI(CONCAT(STR(?element), "_", @KST@)) AS ?claim)
  BIND(IRI(CONCAT(STR(?issueTemplate), "_", @KSTI@)) AS ?challenger)
  ?instantiation gsn:contains ?claim , ?challenger .
  ?challenger gsn:challenges ?claim .
}
''')

# ---- The clarification

EVIDENCE_REFER = RULE.refer('evidence', '?copy')
files['WQ-RSC-request_clarification.rq'] = q(PE + '''
INSERT {
  ?instantiation gsn:contains ?copy .
  ?copy a ?type ;
    schema:identifier ?id ;
    gsn:statement ?statement ;
    gsn:uninstantiated ?uninstantiated .
''' + EVIDENCE_REFER[0] + '''}
WHERE {
  ?argument gsn:contains ?goal , ?element .
  ?goal gsn:inContextOf ?element .
  ?element a gsn:Justification ;
    schema:identifier ?eid .
  FILTER(@BST@ && BOUND(?clarification))
@AUDIT@
  BIND(IRI(CONCAT(STR(?goal), "_", @KST@)) AS ?claim)
  FILTER EXISTS { ?instantiation gsn:contains ?claim }
  BIND(IRI(CONCAT(STR(?element), "_", @KC@)) AS ?source)
  ?instantiation gsn:contains ?source .
  ?source a ?type ;
    gsn:statement ?pattern .
  BIND(?pattern AS ?statement)
  BIND(REGEX(?statement, "<[^>]+>") AS ?uninstantiated)
  BIND(CONCAT(?eid, ".", @KSTC@) AS ?id)
  BIND(IRI(CONCAT(STR(?element), "_", @KSTC@)) AS ?copy)
  FILTER NOT EXISTS { ?instantiation gsn:contains ?copy }
''' + EVIDENCE_REFER[1] + '''}
''')
files['WQ-RSC-request_clarification_link.rq'] = q(P + '''
INSERT {
  ?claim gsn:inContextOf ?justification .
}
WHERE {
  ?argument gsn:contains ?goal , ?element .
  ?goal gsn:inContextOf ?element .
  ?element a gsn:Justification .
  FILTER(@BST@ && BOUND(?clarification))
@AUDIT@
  BIND(IRI(CONCAT(STR(?goal), "_", @KST@)) AS ?claim)
  BIND(IRI(CONCAT(STR(?element), "_", @KSTC@)) AS ?justification)
  FILTER EXISTS { ?instantiation gsn:contains ?claim , ?justification }
}
''')
files['WQ-RSC-generate_clarification.rq'] = q(P + '''
DELETE {
  ?justification gsn:statement ?pattern ;
    gsn:uninstantiated ?was .
}
INSERT {
  ?justification gsn:statement ?statement ;
    gsn:uninstantiated ?uninstantiated .
}
WHERE {
  ?argument gsn:contains ?element .
  ?element a gsn:Justification .
  FILTER(@BST@ && BOUND(?clarification) && BOUND(?response_label))
@AUDIT@
  BIND(IRI(CONCAT(STR(?element), "_", @KSTC@)) AS ?justification)
  ?instantiation gsn:contains ?justification .
  ?justification gsn:statement ?pattern .
  FILTER(CONTAINS(?pattern, "<response>"))
  OPTIONAL { ?justification gsn:uninstantiated ?was }
  BIND(REPLACE(?pattern, "<response>", ?response_label) AS ?statement)
  BIND(REGEX(?statement, "<[^>]+>") AS ?uninstantiated)
}
''')

# ---- The reads on the arrows
#
# An arrow's read gets the item at hand as its input, and returns one row per
# item that goes on, with the keys of that item as its columns. The runner
# makes one task per row and knows no key by name. So the read decides which
# items go on:
#
# - It takes the keys that it tests with BOUND (`takes`). A key that its
#   pattern also matches narrows the read to the item at hand. A key that
#   it only tests passes through: the issue of a question is no triple of
#   the case.
# - It returns the keys of the box that the arrow enters (`out`). A read
#   that enters a box of the control returns no evidence item, so every
#   evidence item of the control makes the same task.
# - A column that is no key is a value that the arrow hands over
#   (`columns`, and `run.hand` of the arrow in the spec).
#
# Several arrows share a pattern and differ in what they take or return:
# each has its own file, made from the one pattern. A read sorts its rows by
# its own variables (`order`) and then by the keys, so the order of the tasks
# is fixed.

def keyed(element, *keys):
    """The pattern that reads the keys of an element of the case: one data
    reference per key (`RULE.read_key`)."""
    return ''.join(RULE.read_key(element, k) for k in keys)


def read(name, where, out, takes=(), order='', columns='', prefixes=PE):
    """The read `name` of an arrow. `where` is its pattern, `out` the keys of
    the items it returns beside the audit and the cycle, `takes` the keys it
    takes from the item at hand, `columns` the values it hands over, and
    `order` the variables it sorts by before the keys."""
    cols = ' '.join('?' + k for k in ('audit', 'cycle') + tuple(out))
    bound = ''.join(' && BOUND(?%s)' % k for k in takes)
    files[name] = q(prefixes + """
SELECT DISTINCT %s%s
WHERE {
%s  FILTER(BOUND(?argument) && BOUND(?audit) && BOUND(?cycle)%s && ?instantiation = IRI(CONCAT(STR(?argument), "_", ?audit)))
}
ORDER BY %s
""" % (cols, columns, where, bound, ' '.join(filter(None, [order, cols]))))


ST, STE = ('software', 'control'), ('software', 'control', 'evidence')
STI, STEI = ST + ('issue',), STE + ('issue',)
STC, STCI = ST + ('clarification',), ST + ('clarification', 'issue')

# The happy path.
read('RQ-RSC-started_audit.rq', """  ?instantiation gsn:contains ?element .
  ?element gsn:uninstantiated true ;
    gsn:statement ?statement .
""", out=(), order='?element')
read('RQ-RSC-interpreted_law.rq', """  ?instantiation gsn:contains ?requirementDescription .
  ?requirementDescription a gsn:Context ;
    gsn:uninstantiated true ;
    gsn:refersTo ?statement .
  ?statement rdfs:label ?legalStatement .
""", out=(), order='?statement', prefixes=PE)
read('RQ-RSC-interpreted_requirements.rq', """  ?instantiation gsn:contains ?requirementDescription .
  ?requirementDescription gsn:refersTo ?artefact ;
    gsn:uninstantiated false .
  ?artefact rdfs:label ?legalStatement .
  ?claim gsn:inContextOf ?requirementDescription ;
    a gsn:Goal ;
    gsn:statement ?statement .
""" + keyed('?claim', 'control'), out=('control',), takes=('control',), order='?claim', prefixes=PE)

DEFINED = """  ?instantiation gsn:contains ?requirementDescription .
  ?requirementDescription gsn:refersTo ?artefact .
  ?artefact rdfs:label ?legalStatement .
  ?claim gsn:inContextOf ?requirementDescription ;
    a gsn:Goal ;
    gsn:statement ?statement .
  FILTER(!REGEX(?statement, "<[^>]+>"))
  FILTER NOT EXISTS { ?claim gsn:challenges ?challenged }
""" + keyed('?claim', *ST)
read('RQ-RSC-defined_controls.rq', DEFINED, out=ST, takes=ST, order='?claim', prefixes=PE)
# A question about an evidence item is asked of its control: the item is
# handed over as a value, and the question records it.
read('RQ-RSC-defined_controls_evidence.rq', DEFINED, out=ST, takes=STE, columns=' ?evidence', order='?claim', prefixes=PE)

read('RQ-RSC-requested_evidence.rq', """  ?instantiation gsn:contains ?solution .
  ?solution a gsn:Solution ;
    gsn:uninstantiated true ;
    gsn:statement ?statement .
  ?claim gsn:supportedBy ?solution ;
    gsn:uninstantiated false .
""" + keyed('?claim', *ST), out=ST, takes=ST, order='?claim')

AWAITING = """  ?instantiation gsn:contains ?solution .
  ?solution a gsn:Solution ;
    gsn:uninstantiated false ;
    gsn:statement ?statement .
  ?claim gsn:supportedBy ?solution .
  FILTER NOT EXISTS { ?solution gsn:refersTo ?artefact }
  FILTER NOT EXISTS { ?claim gsn:challenges ?challenged }
"""
read('RQ-RSC-claims_awaiting_evidence.rq', AWAITING + keyed('?solution', *STE), out=STE, takes=STE, order='?claim ?solution')
# The control lacks evidence while one of its evidence items has no artefact.
read('RQ-RSC-claims_awaiting_evidence_control.rq', AWAITING + keyed('?solution', *ST), out=ST, takes=ST, order='?claim ?solution')

# The retrieved artefacts name no evidence item: the read returns the item
# at hand while any artefact waits for its solution.
files['RQ-RSC-retrieved_evidence.rq'] = q(PE + """
SELECT ?audit ?cycle ?software ?control ?evidence
WHERE {
  FILTER(BOUND(?argument) && BOUND(?audit) && BOUND(?cycle) && BOUND(?software) && BOUND(?control) && BOUND(?evidence))
  FILTER EXISTS {
    {
      ?case gsn:contains ?artefact .
      ?artefact a gsn:Artefact ;
        rdfs:label ?label .
      FILTER NOT EXISTS { ?reference gsn:refersTo ?artefact }
      FILTER(?case = IRI(CONCAT(STR(?argument), "_", ?audit, "-case")))
    }
    UNION
    {
      ?instantiation gsn:contains ?issueGoal .
      ?issueGoal gsn:challenges ?challenged ;
        gsn:supportedBy ?issueSolution ;
        gsn:inContextOf ?issueContext .
      FILTER NOT EXISTS { ?issueSolution gsn:true ?decided }
      ?issueContext a gsn:Context ;
        gsn:refersTo ?artefact .
      ?artefact a gsn:Artefact ;
        rdfs:label ?label .
      FILTER(?instantiation = IRI(CONCAT(STR(?argument), "_", ?audit)))
    }
  }
}
""")

DELIVERED = """  ?instantiation gsn:contains ?solution .
  ?solution a gsn:Solution ;
    gsn:refersTo ?artefact@VERDICT@ .
  ?claim gsn:supportedBy ?solution .
  FILTER NOT EXISTS { ?claim gsn:challenges ?challenged }
"""
read('RQ-RSC-provided_evidence.rq', DELIVERED.replace('@VERDICT@', '') + keyed('?solution', *STE),
     out=STE, takes=STE, order='?claim ?solution')
read('RQ-RSC-checked_evidence.rq', DELIVERED.replace('@VERDICT@', ' ;\n    gsn:true true') + keyed('?solution', *STE),
     out=STE, takes=STE, order='?claim ?solution')
# The control is ready for its check when one of its evidence items is correct.
read('RQ-RSC-checked_evidence_control.rq', DELIVERED.replace('@VERDICT@', ' ;\n    gsn:true true') + keyed('?solution', *ST),
     out=ST, takes=ST, order='?claim ?solution')
read('RQ-RSC-rejected_evidence.rq', DELIVERED.replace('@VERDICT@', ' ;\n    gsn:true false') + keyed('?solution', *STE),
     out=STE, takes=STE, order='?claim ?solution')
read('RQ-RSC-checked_controls.rq', """  ?instantiation gsn:contains ?claim .
  ?claim gsn:supportedBy ?solution .
  ?solution a gsn:Solution ;
    gsn:true ?correct .
  FILTER NOT EXISTS { ?claim gsn:challenges ?challenged }
""", out=(), order='?claim ?solution')
read('RQ-RSC-report_entries.rq', """  ?instantiation gsn:contains ?claim .
  ?claim a gsn:Goal ;
    gsn:statement ?statement .
  FILTER(EXISTS { ?claim gsn:supportedBy ?decided . ?decided a gsn:Solution ; gsn:true ?any }
         || EXISTS { ?claim gsn:true ?own } || EXISTS { ?claim gsn:defeated true })
  FILTER NOT EXISTS { ?claim gsn:challenges ?challenged }
""", out=(), order='?claim')

# The revision. An evidence issue challenges a solution, or the link to it.
EVIDENCE_ISSUES = """  ?instantiation gsn:contains ?challenger .
  ?challenger gsn:challenges ?challenged ;
    gsn:supportedBy ?issueSolution ;
    gsn:uninstantiated false .
  { ?challenged a gsn:Solution . BIND(?challenged AS ?solution) }
  UNION
  { ?challenged a gsn:Relationship ; rdf:object ?solution }
  ?issueSolution gsn:statement ?issueStatement .
@STATE@
"""
read('RQ-RSC-requested_revisions.rq', EVIDENCE_ISSUES.replace('@STATE@', OPEN) + keyed('?challenger', *STEI),
     out=STEI, takes=STEI, order='?challenger')
# The evidence item of a solution whose issue waits for revised evidence.
read('RQ-RSC-pending_revisions.rq', EVIDENCE_ISSUES.replace('@STATE@', WAITING) + keyed('?solution', *STE),
     out=STE, takes=STE, order='?challenger')

# The resolution. A control issue challenges the control goal. Its keys hold
# no evidence item, also when it was raised over one. A read that takes the
# issue returns that issue. For an item without one (the report), it
# returns every issue.
CONTROL_ISSUES = """  ?instantiation gsn:contains ?issueGoal .
  ?issueGoal gsn:challenges ?target ;
    gsn:supportedBy ?issueSolution ;
    gsn:uninstantiated false .
  ?target a gsn:Goal .
  FILTER NOT EXISTS { ?target gsn:challenges ?challenged }
  ?issueSolution gsn:statement ?issueStatement .
@STATE@
""" + keyed('?issueGoal', *STI)
read('RQ-RSC-challenged_controls.rq', CONTROL_ISSUES.replace('@STATE@', OPEN), out=STI, takes=STI, order='?issueGoal')
read('RQ-RSC-requested_resolutions.rq', CONTROL_ISSUES.replace('@STATE@', OPEN), out=STI, takes=STI, order='?issueGoal')
read('RQ-RSC-pending_resolutions.rq', CONTROL_ISSUES.replace('@STATE@', WAITING), out=STI, takes=STI, order='?issueGoal')
# The evidence items of the control whose issue waits: each needs new evidence.
read('RQ-RSC-pending_resolutions_evidence.rq', CONTROL_ISSUES.replace('@STATE@', WAITING) + """  ?target gsn:supportedBy ?solution .
  ?solution a gsn:Solution ;
    gsn:uninstantiated false .
""" + keyed('?solution', 'evidence'), out=STE, takes=STI, order='?issueGoal')

# The clarification. The question is the justification of its control goal,
# open until it is filled in. Its issue is no triple of the case, so a read
# passes it through.
QUESTION = """  ?instantiation gsn:contains ?justification .
  ?justification a gsn:Justification ;
    gsn:uninstantiated true .
  ?claim gsn:inContextOf ?justification ;
    gsn:uninstantiated false ;
    gsn:statement ?statement .
""" + keyed('?justification', *STC)
ANSWER = """  ?instantiation gsn:contains ?justification .
  ?justification a gsn:Justification ;
    gsn:uninstantiated false ;
    gsn:statement ?answer .
  FILTER NOT EXISTS { ?answered gsn:attachedTo ?justification ; rdfs:label "<response>" }
  ?claim gsn:inContextOf ?justification .
""" + keyed('?justification', *STC)
read('RQ-RSC-requested_clarifications.rq', QUESTION, out=STCI, takes=STCI, order='?claim ?justification')
read('RQ-RSC-generated_clarifications.rq', ANSWER, out=STCI, takes=STCI, order='?claim ?justification')
# The answer goes back to the box that asked: of the control, or of the
# evidence item that the question records.
read('RQ-RSC-generated_clarifications_control.rq', ANSWER, out=ST, takes=STC, order='?claim ?justification')
read('RQ-RSC-generated_clarifications_evidence.rq', ANSWER + """  OPTIONAL {
""" + keyed('?justification', 'evidence') + """  }
""", out=STE, takes=STC, order='?claim ?justification')
# The answer reveals a defect: each evidence item of the control is revised.
# The new issue supersedes the question, which is handed over with its issue.
read('RQ-RSC-generated_clarifications_revision.rq', ANSWER + """  ?claim gsn:supportedBy ?solution .
  ?solution a gsn:Solution ;
    gsn:uninstantiated false .
""" + keyed('?solution', 'evidence') + """  BIND(?issue AS ?superseded)
""", out=STE, takes=STCI, columns=' ?superseded ?clarification', order='?claim ?justification')


# ==== The OntoGSN Augmentation (gsnaug:), written beside the queries above
# into process/augmentation/. A step's "augmentation" list in rsc-audit.json runs
# the OntoGSN queries it reuses and these. An activity writes the agent of
# its own lane: the runner binds ?role to the lane's gsnaug:Role
# (process/audit-roles.ttl), and @AGENT@ finds the agent with that role who
# owns or reviews ?X, the element at hand, or a claim above it. Who holds
# which role for which software is the case's: Start and Define Control
# write it, each in a query of its own, from the people a domain read
# (process/domain/) returns, and the owner of a control goal is the person
# responsible for its procedure. ?time stamps what a query records, and
# defaults to now.

AUG = 'augmentation/'
PA = PE + '''PREFIX gsnaug: <https://w3id.org/OntoGSN/augmentation#>
PREFIX prov: <http://www.w3.org/ns/prov#>
PREFIX dcterms: <http://purl.org/dc/terms/>
PREFIX sh: <http://www.w3.org/ns/shacl#>
'''
TOKENS.update({
    '@AGENT@': '''  ?responsible gsn:supportedBy* ?X ;
    gsnaug:ownedBy|gsnaug:reviewedBy ?agent .
  ?agent gsnaug:hasRole ?role .''',
    '@AT@': '  BIND(COALESCE(?time, NOW()) AS ?at)',
    '@CYCLE@': '  BIND(IRI(CONCAT(STR(?argument), "_", ' + TOKENS['@KC@'] + ')) AS ?auditCycle)',
})
# The element an issue is about: its target, or the solution behind a
# challenged relationship.
TARGET_X = '''  ?issueNode gsnaug:raisedAgainst ?target .
  OPTIONAL { ?target rdf:object ?object }
  BIND(COALESCE(?object, ?target) AS ?X)
'''


# ---- who stands behind the audit and its software: from the domain

# A person of the domain (?agent, named ?agent_name), with their role, and
# the claim they own or review (?responsibility).
RESPONSIBLE = PA + '''
INSERT {
  ?agent a prov:Agent ;
    rdfs:label ?agent_name ;
    gsnaug:hasRole ?role .
  ?claim ?responsibility ?agent .
}
WHERE {
  {
    ?argument gsn:contains ?element .
@FIND@
    FILTER(@BOUND@ && BOUND(?agent) && BOUND(?agent_name) && BOUND(?role)
           && BOUND(?responsibility) && ?responsibility IN (gsnaug:ownedBy, gsnaug:reviewedBy))
  }
@AUDIT@
  BIND(IRI(CONCAT(STR(?element), "_", @KEY@)) AS ?claim)
  ?instantiation gsn:contains ?claim .
}
'''

files[AUG + 'WQ-RSC-start_cycle.rq'] = q(PA + '''
INSERT {
  ?auditCycle a gsnaug:AuditCycle ;
    schema:identifier ?id ;
    prov:startedAtTime ?at .
  ?case gsnaug:coveredIn ?auditCycle .
}
WHERE {
  ?argument schema:identifier ?aid .
  FILTER(@BC@)
@AUDIT@
@CASE@
  ?case gsn:contains ?instantiation .
@CYCLE@
  FILTER NOT EXISTS { ?auditCycle prov:startedAtTime ?started }
  BIND(CONCAT(?aid, ".", @KC@) AS ?id)
@AT@
}
''')
files[AUG + 'WQ-RSC-start_responsible.rq'] = q(RESPONSIBLE, FIND='    ?element gsn:top true .', BOUND='BOUND(?audit)', KEY='?audit')
files[AUG + 'WQ-RSC-define_control_responsible.rq'] = q(RESPONSIBLE, FIND='    ?element a gsn:Goal .', BOUND='@BS@', KEY='@KS@')

# The owner of a control goal: the person responsible for its procedure
# (?agent, named ?agent_name, as the domain read RQ-RSC-responsible_person.rq
# returns them), in the role of ?owner_role.
files[AUG + 'WQ-RSC-define_control_responsible_person.rq'] = q(PA + '''
INSERT {
  ?agent a prov:Agent ;
    rdfs:label ?agent_name ;
    gsnaug:hasRole ?owner_role .
  ?claim gsnaug:ownedBy ?agent .
}
WHERE {
  {
    ?argument gsn:contains ?element .
    ?element a gsn:Goal .
    FILTER(@BST@ && BOUND(?agent) && BOUND(?agent_name) && BOUND(?owner_role))
  }
@AUDIT@
  BIND(IRI(CONCAT(STR(?element), "_", @KST@)) AS ?claim)
  ?instantiation gsn:contains ?claim .
}
''')

# What a software claim assures: the software system of the knowledge
# graph (?system), named ?system_label. RQ-AUG-who_retrieves_evidence reads it.
files[AUG + 'WQ-RSC-define_control_system.rq'] = q(PA + '''
INSERT {
  ?system a gsnaug:System ;
    rdfs:label ?system_label .
  ?claim gsnaug:assures ?system .
}
WHERE {
  {
    ?argument gsn:contains ?element .
    ?element a gsn:Goal .
    FILTER(@BS@ && BOUND(?system))
  }
@AUDIT@
  BIND(IRI(CONCAT(STR(?element), "_", @KS@)) AS ?claim)
  ?instantiation gsn:contains ?claim .
}
''')

# The regulation behind each legal statement the control answers: a
# requirement of the knowledge graph (?regulation), named ?regulation_label.
# The control goal answers to it. Provide Interpreted Requirement runs it
# once per requirement of the control.
files[AUG + 'WQ-RSC-control_requirement.rq'] = q(PA + '''
INSERT {
  ?regulation a gsnaug:Requirement ;
    rdfs:label ?regulation_label .
  ?goal gsnaug:requiredBy ?regulation .
}
WHERE {
  {
    ?argument gsn:contains ?element .
    ?element a gsn:Goal .
    FILTER(@BT@ && BOUND(?regulation))
  }
@AUDIT@
  BIND(IRI(CONCAT(STR(?element), "_", @KT@)) AS ?goal)
  ?instantiation gsn:contains ?goal .
}
''')

# The control goal of a software system answers to what the control goal of
# its legal statement answers to.
files[AUG + 'WQ-RSC-define_control_requirement.rq'] = q(PA + '''
INSERT {
  ?claim gsnaug:requiredBy ?required .
}
WHERE {
  {
    ?argument gsn:contains ?element .
    ?element a gsn:Goal .
    FILTER(@BST@)
  }
@AUDIT@
  BIND(IRI(CONCAT(STR(?element), "_", @KT@)) AS ?branch)
  BIND(IRI(CONCAT(STR(?element), "_", @KST@)) AS ?claim)
  ?instantiation gsn:contains ?claim .
  ?branch gsnaug:requiredBy ?required .
}
''')


# ---- an activity writes the agent of its lane on what it works on

# The legal statement and the requirement context: the Auditor's. Interpret
# Law writes the statement before the control is known, so the agent is
# found from the cycle's copy of the control goal.
files[AUG + 'WQ-RSC-interpret_law_author.rq'] = q(PA + '''
INSERT {
  ?statement gsnaug:generatedBy ?agent .
}
WHERE {
  {
    ?argument gsn:contains ?element .
''' + ''.join('  ' + line for line in REQUIREMENT_CONTEXT.splitlines(True)) + '''    FILTER(@BR@ && BOUND(?role))
  }
@AUDIT@
  BIND(IRI(CONCAT(STR(?element), "_", @KR@, "-statement")) AS ?statement)
  BIND(IRI(CONCAT(STR(?controlGoal), "_", @KC@)) AS ?X)
  ?instantiation gsn:contains ?X .
  ?statement a gsn:Artefact .
@AGENT@
}
''')
files[AUG + 'WQ-RSC-provide_interpreted_requirement_owner.rq'] = q(PA + '''
INSERT {
  ?context gsnaug:ownedBy ?agent .
}
WHERE {
  {
    ?argument gsn:contains ?element .
''' + ''.join('  ' + line for line in REQUIREMENT_CONTEXT.splitlines(True)) + '''    FILTER(@BT@ && BOUND(?role))
  }
@AUDIT@
  BIND(IRI(CONCAT(STR(?element), "_", @KT@)) AS ?context)
  BIND(IRI(CONCAT(STR(?controlGoal), "_", @KT@)) AS ?X)
  ?instantiation gsn:contains ?context , ?X .
@AGENT@
}
''')

# The software's control goal: the Compliance Officer owns it, the Auditor
# reviews it.
CONTROL_AGENT = PA + '''
INSERT {
  ?X @PROPERTY@ ?agent .
}
WHERE {
  {
    ?argument gsn:contains ?element .
    ?element a gsn:Goal .
    FILTER(@BST@ && BOUND(?role))
  }
@AUDIT@
  BIND(IRI(CONCAT(STR(?element), "_", @KST@)) AS ?X)
  ?instantiation gsn:contains ?X .
@AGENT@
}
'''
files[AUG + 'WQ-RSC-define_control_owner.rq'] = q(CONTROL_AGENT, PROPERTY='gsnaug:ownedBy')
files[AUG + 'WQ-RSC-check_control_review.rq'] = q(CONTROL_AGENT, PROPERTY='gsnaug:reviewedBy')

# Two copies in one container. Each pattern `?instantiation gsn:contains`
# follows the BIND that names its copy, so a BIND stands between two such
# patterns. With both patterns in one group after the BINDs, Oxigraph joins
# the two with each other first: every pair of elements of the audit, which
# grows with the square of the world. A BIND that moves behind a pattern
# reads no variable of that pattern, so each row gets the same value. The
# patterns of one copy stay together: rdflib matches the patterns between
# two BINDs alone, and a pattern with no variable of the others there
# multiplies their rows.

# The request for evidence, the solution that still reads <evidence>.
files[AUG + 'WQ-RSC-request_evidence_owner.rq'] = q(PA + '''
INSERT {
  ?request gsnaug:ownedBy ?agent .
}
WHERE {
  {
    ?argument gsn:contains ?goal , ?element .
    ?goal gsn:supportedBy ?element .
    ?element a gsn:Solution .
    FILTER(@BST@ && BOUND(?role))
  }
@AUDIT@
  BIND(IRI(CONCAT(STR(?element), "_", @KST@)) AS ?request)
  ?instantiation gsn:contains ?request .
  ?request gsn:statement ?words .
  FILTER(CONTAINS(?words, "<evidence>"))
  BIND(IRI(CONCAT(STR(?goal), "_", @KST@)) AS ?X)
  ?instantiation gsn:contains ?X .
@AGENT@
}
''')

# An evidence item's solution: whoever interprets the request or provides
# the evidence stands behind it.
files[AUG + 'WQ-RSC-evidence_owner.rq'] = q(PA + '''
INSERT {
  ?X gsnaug:ownedBy ?agent .
}
WHERE {
  {
    ?argument gsn:contains ?element .
    ?element a gsn:Solution .
    FILTER(@BSTE@ && BOUND(?role))
  }
@AUDIT@
  BIND(IRI(CONCAT(STR(?element), "_", @KSTE@)) AS ?X)
  ?instantiation gsn:contains ?X .
@AGENT@
}
''')


# The test an evidence item is for (?test, with its words ?test_label):
# the solution's tag, as Design & Implementation or Test of Effectiveness.
files[AUG + 'WQ-RSC-evidence_test.rq'] = q(PA + '''
INSERT {
  ?X gsnaug:tag ?test_label .
}
WHERE {
  {
    ?argument gsn:contains ?element .
    ?element a gsn:Solution .
    FILTER(@BSTE@ && BOUND(?test) && BOUND(?test_label))
  }
@AUDIT@
  BIND(IRI(CONCAT(STR(?element), "_", @KSTE@)) AS ?X)
  ?instantiation gsn:contains ?X .
}
''')


# ---- the mechanisms behind the evidence: retrieved, generated, checked

# The mechanism of one kind (@KIND@) for an evidence item's artefact, with
# what it is linked by; its label and script come from the bindings. The
# artefact is the delivery's for retrieval and generation, and the one the
# solution refers to for the check.
MECHANISM = PA + '''
INSERT {
  ?mechanism a gsnaug:Mechanism ;
    schema:identifier ?mid ;
    rdfs:label ?mechanism_label ;
    gsnaug:script ?script@EXTRA@ .
  ?artefact @LINKS@ ?mechanism@AUTHOR@ .
}
WHERE {
  {
    ?argument gsn:contains ?element .
    ?element a gsn:Solution .
    FILTER(@BSTE@ && BOUND(?role)@BOUND@)
  }
@AUDIT@
  BIND(IRI(CONCAT(STR(?element), "_", @KSTE@)) AS ?X)
  ?instantiation gsn:contains ?X .
@ARTEFACT@  ?artefact schema:identifier ?aid .
  BIND(IRI(CONCAT(STR(?artefact), "-@KIND@")) AS ?mechanism)
  BIND(CONCAT(?aid, "-@KIND@") AS ?mid)
@FIND@@AGENT@
}
'''
DELIVERED = '@CASE@\n' + delivered('?X')
# The delivery also dates the artefact, one time: dcterms:created is the time
# at which the artefact came into the case.
DATED = '  BIND(IF(EXISTS { ?artefact dcterms:created ?dated }, ?undated, COALESCE(?time, NOW())) AS ?at)\n'
files[AUG + 'WQ-RSC-retrieve_evidence_mechanism.rq'] = q(
    MECHANISM, KIND='retrieval', EXTRA='', LINKS='gsnaug:retrievableWith ?mechanism ;\n    gsnaug:retrievedWith',
    AUTHOR=' ;\n    gsnaug:generatedBy ?agent ;\n    dcterms:created ?at', BOUND=' && BOUND(?evidence_label)',
    ARTEFACT=DELIVERED, FIND=DATED)
files[AUG + 'WQ-RSC-generate_evidence_mechanism.rq'] = q(
    MECHANISM, KIND='generation', EXTRA=' ;\n    gsnaug:automated ?manual',
    LINKS='gsnaug:generableWith ?mechanism ;\n    gsnaug:generatedWith', AUTHOR=' ;\n    gsnaug:generatedBy ?agent',
    BOUND=' && BOUND(?evidence_label)', ARTEFACT=DELIVERED,
    FIND='  BIND(IF(EXISTS { ?mechanism gsnaug:automated ?known }, ?unknown, false) AS ?manual)\n')
# The check is over the whole artefact. Its parts inherit the mechanism by
# rule RL-AUG-part_inherits_checkable_with. It decides truth: whether the evidence matches what the solution
# claims, so the rules of the group truth_from_report set gsn:true from its report.
WHOLE = '  ?X gsn:refersTo ?artefact .\n  FILTER NOT EXISTS { ?artefact a gsnaug:ArtefactPart }\n'
files[AUG + 'WQ-RSC-check_evidence_review.rq'] = q(
    MECHANISM, KIND='check', EXTRA=' ;\n    gsnaug:decides "truth"', LINKS='gsnaug:checkableWith ?mechanism ;\n    gsnaug:checkedWith',
    AUTHOR=' ;\n    gsnaug:reviewedBy ?agent', BOUND='', ARTEFACT=WHOLE, FIND='')

# Where the delivered artefact is kept: a system of the knowledge graph
# (?store), named ?store_label.
files[AUG + 'WQ-RSC-retrieve_evidence_store.rq'] = q(PA + '''
INSERT {
  ?store a gsnaug:System ;
    rdfs:label ?store_label .
  ?artefact gsnaug:storedIn ?store .
}
WHERE {
  {
    ?argument gsn:contains ?element .
    ?element a gsn:Solution .
    FILTER(@BSTE@ && BOUND(?evidence_label) && BOUND(?store))
  }
@AUDIT@
  BIND(IRI(CONCAT(STR(?element), "_", @KSTE@)) AS ?X)
  ?instantiation gsn:contains ?X .
''' + DELIVERED + '''}
''')

# What the delivered artefact is drawn from: the system its software claim
# assures, or the system of the knowledge graph that ?source names, with
# ?source_label.
files[AUG + 'WQ-RSC-retrieve_evidence_source.rq'] = q(PA + '''
INSERT {
  ?source a gsnaug:System ;
    rdfs:label ?source_label .
  ?artefact gsnaug:generatedFrom ?origin .
}
WHERE {
  {
    ?argument gsn:contains ?element .
    ?element a gsn:Solution .
    FILTER(@BSTE@ && BOUND(?evidence_label))
  }
@AUDIT@
  BIND(IRI(CONCAT(STR(?element), "_", @KSTE@)) AS ?X)
  ?instantiation gsn:contains ?X .
''' + DELIVERED + '''  OPTIONAL {
    ?claim gsnaug:assures ?assured .
    ?claim gsn:supportedBy* ?X .
  }
  BIND(COALESCE(?source, ?assured) AS ?origin)
  FILTER(BOUND(?origin))
}
''')

files[AUG + 'WQ-RSC-automate_evidence_generation.rq'] = q(PA + '''
DELETE {
  ?mechanism gsnaug:automated ?was ;
    gsnaug:script ?old .
}
INSERT {
  ?mechanism gsnaug:automated true ;
    gsnaug:script ?script .
}
WHERE {
  {
    ?argument gsn:contains ?element .
    ?element a gsn:Solution .
    FILTER(@BSTE@ && BOUND(?evidence_label))
  }
@AUDIT@
  BIND(IRI(CONCAT(STR(?element), "_", @KSTE@)) AS ?X)
  ?instantiation gsn:contains ?X .
''' + DELIVERED + '''  ?artefact gsnaug:generatedWith ?mechanism .
  OPTIONAL { ?mechanism gsnaug:automated ?was }
  OPTIONAL { ?mechanism gsnaug:script ?old FILTER(BOUND(?script)) }
}
''')

# What the check found, in the form a SHACL engine leaves: the rules of the group truth_from_report
# read the newest one and set the solution's truth value. SWRL cannot
# find the newest report, so the artefact points to it: one current report
# per mechanism. The report before stays, without the pointer.
files[AUG + 'WQ-RSC-check_evidence_report.rq'] = q(PA + '''
DELETE {
  ?artefact gsnaug:currentReport ?before .
}
INSERT {
  ?report a sh:ValidationReport ;
    sh:conforms ?correct ;
    prov:wasGeneratedBy ?mechanism ;
    prov:used ?artefact ;
    prov:generatedAtTime ?at .
  ?artefact gsnaug:currentReport ?report .
}
WHERE {
  {
    ?argument gsn:contains ?element .
    ?element a gsn:Solution .
    FILTER(@BSTE@ && BOUND(?correct))
  }
@AUDIT@
  BIND(IRI(CONCAT(STR(?element), "_", @KSTE@)) AS ?X)
  ?instantiation gsn:contains ?X .
''' + WHOLE + '''  BIND(IRI(CONCAT(STR(?artefact), "-check")) AS ?mechanism)
  ?artefact gsnaug:checkedWith ?mechanism .
@AT@
  BIND(IRI(CONCAT(STR(?artefact), "-report-", STRUUID())) AS ?report)
  OPTIONAL { ?artefact gsnaug:currentReport ?before . ?before prov:wasGeneratedBy ?mechanism }
}
''')


# ---- revised evidence: the old artefact stays, out of use, and the new one replaces it

# A withdrawn artefact is invalidated when it leaves the argument: the
# context of an evidence issue refers to it (Revise Evidence Generation), or
# a solution under the archived control goal does (Revise Controls and
# Implement Resolution), and no solution of the audit still refers to it.
INVALIDATE = PA + '''
INSERT {
  ?artefact prov:invalidatedAtTime ?at .
}
WHERE {
  {
    ?argument gsn:contains ?issueTemplate .
    ?issueTemplate gsn:challenges ?challenged .
    FILTER(@BOUND@ && BOUND(?issue))
  }
@AUDIT@
@HOLDER@
  ?artefact a gsn:Artefact .
  FILTER NOT EXISTS { ?artefact prov:invalidatedAtTime ?earlier }
  FILTER NOT EXISTS {
    ?current a gsn:Solution ;
      gsn:refersTo ?artefact .
    ?instantiation gsn:contains ?current .
  }
@AT@
}
'''
files[AUG + 'WQ-RSC-evidence_artefact_invalidate.rq'] = q(INVALIDATE, BOUND='@BSTE@', HOLDER='''  BIND(IRI(CONCAT(STR(?issueTemplate), "_", @KSTEI@)) AS ?issueGoal)
  ?instantiation gsn:contains ?issueGoal .
  ?issueGoal gsn:inContextOf ?issueContext .
  ?issueContext gsn:refersTo ?artefact .''')
files[AUG + 'WQ-RSC-control_artefact_invalidate.rq'] = q(INVALIDATE, BOUND='@BST@', HOLDER='''  BIND(IRI(CONCAT(STR(?issueTemplate), "_", @KSTI@)) AS ?issueGoal)
  ?instantiation gsn:contains ?issueGoal .
  ?issueGoal gsn:challenges ?claim .
  BIND(IRI(CONCAT(STR(?claim), "-", ?issue)) AS ?archive)
  ?archive gsn:supportedBy ?archived .
  ?archived gsn:refersTo ?artefact .''')

# The control goal after Revise Controls or Implement Resolution is a
# revision of its archived copy, and so is each solution that Implement
# Resolution archived.
files[AUG + 'WQ-RSC-control_revision.rq'] = q(PA + '''
INSERT {
  ?claim prov:wasRevisionOf ?archive .
  ?solution prov:wasRevisionOf ?copy .
}
WHERE {
  {
    ?argument gsn:contains ?element , ?issueTemplate .
    ?issueTemplate gsn:challenges ?element .
    ?element a gsn:Goal .
    FILTER(@BST@ && BOUND(?issue))
  }
@AUDIT@
  BIND(IRI(CONCAT(STR(?element), "_", @KST@)) AS ?claim)
  ?instantiation gsn:contains ?claim .
  BIND(IRI(CONCAT(STR(?claim), "-", ?issue)) AS ?archive)
  ?archive gsn:statement ?words .
  OPTIONAL {
    ?claim gsn:supportedBy ?solution .
    BIND(IRI(CONCAT(STR(?solution), "-", ?issue)) AS ?copy)
    ?archive gsn:supportedBy ?copy .
  }
}
''')

# A resolve issue is raised against the control goal as it was: once
# Implement Resolution archives that version, the issue is raised against
# the archived copy, which stays defeated (the rules of the group resolve_issue_defeats), and the control goal is
# free, unless another resolve issue still stands against it. The challenge
# stays on the control goal, which is in doubt until the issue is answered.
files[AUG + 'WQ-RSC-control_issue_archive.rq'] = q(PA + '''
DELETE {
  ?issueNode gsnaug:raisedAgainst ?claim .
  ?claim gsn:defeated ?defeated .
}
INSERT {
  ?issueNode gsnaug:raisedAgainst ?archive .
  ?archive gsn:defeated true .
}
WHERE {
  ?argument gsn:contains ?issueTemplate .
  ?issueTemplate gsn:challenges ?challenged .
  FILTER(@BST@ && BOUND(?issue))
@AUDIT@
  BIND(IRI(CONCAT(STR(?issueTemplate), "_", @KSTI@)) AS ?issueNode)
  ?instantiation gsn:contains ?issueNode .
  ?issueNode a gsnaug:Issue ;
    gsnaug:issueType gsnaug:resolve ;
    gsnaug:raisedAgainst ?claim .
  BIND(IRI(CONCAT(STR(?claim), "-", ?issue)) AS ?archive)
  ?archive gsn:statement ?words .
  OPTIONAL {
    ?claim gsn:defeated ?defeated .
    FILTER NOT EXISTS {
      ?other a gsnaug:Issue ;
        gsnaug:issueType gsnaug:resolve ;
        gsnaug:raisedAgainst ?claim .
      FILTER(?other != ?issueNode)
    }
  }
}
''')

# The artefact Provide Evidence attaches replaces the one the solution had:
# the one the context of an issue against it refers to, or the one its
# archived copy refers to.
files[AUG + 'WQ-RSC-provide_evidence_replaces.rq'] = q(PA + '''
INSERT {
  ?artefact gsnaug:replaces ?older .
}
WHERE {
  {
    ?argument gsn:contains ?element .
    ?element a gsn:Solution .
    FILTER(@BSTE@)
  }
@AUDIT@
  BIND(IRI(CONCAT(STR(?element), "_", @KSTE@)) AS ?X)
  ?instantiation gsn:contains ?X .
''' + WHOLE + '''  {
    { ?issueGoal gsn:challenges ?X }
    UNION
    { ?issueGoal gsn:challenges ?relation . ?relation rdf:object ?X }
    ?issueGoal gsn:inContextOf ?issueContext .
    ?issueContext gsn:refersTo ?older .
  }
  UNION
  {
    ?X prov:wasRevisionOf ?copy .
    ?copy gsn:refersTo ?older .
  }
  ?older a gsn:Artefact .
  FILTER NOT EXISTS { ?older a gsnaug:ArtefactPart }
  FILTER(?older != ?artefact)
  FILTER NOT EXISTS { ?newer gsnaug:replaces ?older }
  FILTER NOT EXISTS { ?artefact gsnaug:replaces ?replaced }
}
''')


# ---- the parts of an artefact that are the actual evidence

# Optional: the one who delivers an artefact can name the part of it that
# is the evidence (?artefact_part, with ?artefact_part_label). The part is a
# gsnaug:ArtefactPart of the artefact, and the element that refers to the
# artefact also refers to the part. Because gsn:refersTo points at
# artefacts, the part is a gsn:Artefact too, so withdrawal, archive and
# invalidation carry it along with its artefact.
PART = PA + '''
INSERT {
  ?case gsn:contains ?partNode .
  ?partNode a gsn:Artefact , gsnaug:ArtefactPart ;
    schema:identifier ?pid ;
    rdfs:label ?label ;
    gsnaug:partOf ?artefact .
  ?X gsn:refersTo ?partNode .
}
WHERE {
  {
    ?argument gsn:contains ?element .
    ?element a gsn:@CLASS@ .
    FILTER(@BOUND@ && BOUND(?artefact_part))
  }
@AUDIT@
@CASE@
  BIND(IRI(CONCAT(STR(?element), "_", @KEY@)) AS ?X)
  ?instantiation gsn:contains ?X .
''' + WHOLE + '''  ?artefact schema:identifier ?aid .
  BIND(REPLACE(REPLACE(STR(?artefact_part), "[^A-Za-z0-9._-]+", "_"), "^_+|_+$", "") AS ?partName)
  FILTER(?partName != "")
  BIND(IRI(CONCAT(@NS@, "Part_", REPLACE(STR(?artefact), "^.*[#/]", ""), "-", ?partName)) AS ?partNode)
  BIND(CONCAT("Part_", ?aid, "-", ?partName) AS ?pid)
  BIND(IF(EXISTS { ?partNode rdfs:label ?any }, ?none, COALESCE(?artefact_part_label, ?artefact_part)) AS ?label)
}
'''
# A finding's part is named when the box gives no response, a response's
# part when it does.
FINDING_PART = ' && BOUND(?issue) && !BOUND(?response)'
RESPONSE_PART = ' && BOUND(?issue) && BOUND(?response)'
files[AUG + 'WQ-RSC-interpret_law_part.rq'] = q(PA + '''
INSERT {
  ?case gsn:contains ?partNode .
  ?partNode a gsn:Artefact , gsnaug:ArtefactPart ;
    schema:identifier ?pid ;
    rdfs:label ?label ;
    gsnaug:partOf ?artefact .
  ?context gsn:refersTo ?partNode .
}
WHERE {
  {
    ?argument gsn:contains ?element .
''' + ''.join('  ' + line for line in REQUIREMENT_CONTEXT.splitlines(True)) + '''    FILTER(@BR@ && BOUND(?artefact_part))
  }
@AUDIT@
@CASE@
  BIND(IRI(CONCAT(STR(?element), "_", @KC@)) AS ?context)
  BIND(IRI(CONCAT(STR(?element), "_", @KR@, "-statement")) AS ?artefact)
  ?instantiation gsn:contains ?context .
  ?artefact schema:identifier ?aid .
  BIND(REPLACE(REPLACE(STR(?artefact_part), "[^A-Za-z0-9._-]+", "_"), "^_+|_+$", "") AS ?partName)
  FILTER(?partName != "")
  BIND(IRI(CONCAT(@NS@, "Part_", REPLACE(STR(?artefact), "^.*[#/]", ""), "-", ?partName)) AS ?partNode)
  BIND(CONCAT("Part_", ?aid, "-", ?partName) AS ?pid)
  BIND(IF(EXISTS { ?partNode rdfs:label ?any }, ?none, COALESCE(?artefact_part_label, ?artefact_part)) AS ?label)
}
''')
files[AUG + 'WQ-RSC-provide_interpreted_requirement_part.rq'] = q(PA + '''
INSERT {
  ?context gsn:refersTo ?part .
}
WHERE {
  {
    ?argument gsn:contains ?element .
''' + ''.join('  ' + line for line in REQUIREMENT_CONTEXT.splitlines(True)) + '''    FILTER(@BT@ && BOUND(?requirement))
  }
@AUDIT@
  BIND(IRI(CONCAT(STR(?element), "_", @KT@)) AS ?context)
  BIND(IRI(CONCAT(STR(?element), "_", @KR@, "-statement")) AS ?artefact)
  ?instantiation gsn:contains ?context .
  ?part gsnaug:partOf ?artefact .
}
''')
files[AUG + 'WQ-RSC-provide_evidence_part.rq'] = q(PART, CLASS='Solution', BOUND='@BSTE@', KEY='@KSTE@')
files[AUG + 'WQ-RSC-evidence_finding_part.rq'] = q(PART, CLASS='Solution', BOUND='@BSTE@' + FINDING_PART, KEY='@KSTEI@')
files[AUG + 'WQ-RSC-control_finding_part.rq'] = q(PART, CLASS='Solution', BOUND='@BST@' + FINDING_PART, KEY='@KSTI@')
files[AUG + 'WQ-RSC-evidence_response_part.rq'] = q(PART, CLASS='Solution', BOUND='@BSTE@' + RESPONSE_PART, KEY='@KSTEIR@')
files[AUG + 'WQ-RSC-control_response_part.rq'] = q(PART, CLASS='Solution', BOUND='@BST@' + RESPONSE_PART, KEY='@KSTIR@')


# ---- issues: an ask, of a type the asker gives and the reader may change

# The issue goal of OntoGSN proper becomes the gsnaug:Issue, so the rules of the groups revise_issue_challenges
# and resolve_issue_defeats find its challenge already there. The asker raises and first holds it.
RAISE = PA + '''
INSERT {
  ?issueNode a gsnaug:Issue ;
    gsnaug:raisedAgainst ?target ;
    gsnaug:issueType ?type ;
    gsnaug:raisedBy ?agent ;
    gsnaug:heldBy ?agent ;
    gsnaug:raisedIn ?auditCycle ;
    schema:description ?issue_label ;
    dcterms:created ?at .
}
WHERE {
  {
    ?argument gsn:contains ?issueTemplate .
    ?issueTemplate gsn:challenges ?challenged .
    FILTER(@GUARD@ && BOUND(?issue) && BOUND(?issue_label) && BOUND(?role))
  }
@AUDIT@
  BIND(IRI(CONCAT(STR(?issueTemplate), "_", @ISSUE@)) AS ?issueNode)
  ?instantiation gsn:contains ?issueNode .
  ?issueNode gsn:challenges ?target .
  FILTER NOT EXISTS { ?issueNode a gsnaug:Issue }
  OPTIONAL { ?target rdf:object ?object }
  BIND(COALESCE(?object, ?target) AS ?X)
@AGENT@
@CYCLE@
@AT@
  BIND(COALESCE(?issue_type, @TYPE@) AS ?type)
}
'''
files[AUG + 'WQ-RSC-request_revision_issue.rq'] = q(RAISE, GUARD=EVIDENCE_FAULT, ISSUE='@KSTEI@', TYPE='gsnaug:revise')
files[AUG + 'WQ-RSC-request_revision_control_issue.rq'] = q(RAISE, GUARD=CLAIM_FAULT, ISSUE='@KSTI@', TYPE='gsnaug:revise')
files[AUG + 'WQ-RSC-request_resolution_issue.rq'] = q(RAISE, GUARD='@BST@', ISSUE='@KSTI@', TYPE='gsnaug:resolve')

# The one who receives an ask holds it now, in place of the holder before
# (?holder).
HOLD = PA + '''
DELETE {
  ?issueNode gsnaug:heldBy ?holder .
}
INSERT {
  ?issueNode gsnaug:heldBy ?agent .
}
WHERE {
  {
    ?argument gsn:contains ?issueTemplate .
    ?issueTemplate gsn:challenges ?challenged .
    FILTER(@BOUND@ && BOUND(?issue) && BOUND(?role))
  }
@AUDIT@
  BIND(IRI(CONCAT(STR(?issueTemplate), "_", @ISSUE@)) AS ?issueNode)
  ?issueNode a gsnaug:Issue .
''' + TARGET_X + '''@AGENT@
  OPTIONAL { ?issueNode gsnaug:heldBy ?holder }
}
'''
files[AUG + 'WQ-RSC-evidence_issue_hold.rq'] = q(HOLD, BOUND='@BSTE@', ISSUE='@KSTEI@')
files[AUG + 'WQ-RSC-control_issue_hold.rq'] = q(HOLD, BOUND='@BST@', ISSUE='@KSTI@')

# The reader of an ask may decide it is another type of ask (?issue_type).
TYPE = PA + '''
DELETE {
  ?issueNode gsnaug:issueType ?was .
}
INSERT {
  ?issueNode gsnaug:issueType ?issue_type .
}
WHERE {
  {
@FIND@
    FILTER(@BOUND@ && BOUND(?issue) && BOUND(?issue_type)
           && ?issue_type IN (gsnaug:clarify, gsnaug:revise, gsnaug:resolve))
  }
@AUDIT@
@ISSUE@
  ?issueNode a gsnaug:Issue ;
    gsnaug:issueType ?was .
  FILTER(?was != ?issue_type)
}
'''
ISSUE_GOAL = ('    ?argument gsn:contains ?issueTemplate .\n    ?issueTemplate gsn:challenges ?challenged .',
              '  BIND(IRI(CONCAT(STR(?issueTemplate), "_", @KEY@)) AS ?issueNode)')
files[AUG + 'WQ-RSC-evidence_issue_type.rq'] = q(TYPE, FIND=ISSUE_GOAL[0], BOUND='@BSTE@', ISSUE=ISSUE_GOAL[1].replace('@KEY@', '@KSTEI@'))
files[AUG + 'WQ-RSC-control_issue_type.rq'] = q(TYPE, FIND=ISSUE_GOAL[0], BOUND='@BST@', ISSUE=ISSUE_GOAL[1].replace('@KEY@', '@KSTI@'))

# The response goal of OntoGSN proper is the gsnaug:Response to the issue.
RESPONSE_AUG = PA + '''
INSERT {
  ?responseNode a gsnaug:Response ;
    gsnaug:respondsTo ?issueNode ;
    schema:description ?response_label .
}
WHERE {
  {
    ?argument gsn:contains ?responder , ?issueTemplate .
    ?responder gsn:challenges ?issueTemplate .
    ?issueTemplate gsn:challenges ?challenged .
    FILTER(@BOUND@ && BOUND(?issue) && BOUND(?response) && BOUND(?response_label))
  }
@AUDIT@
  BIND(IRI(CONCAT(STR(?responder), "_", @RESPONSE@)) AS ?responseNode)
  BIND(IRI(CONCAT(STR(?issueTemplate), "_", @ISSUE@)) AS ?issueNode)
  ?instantiation gsn:contains ?responseNode .
  ?issueNode a gsnaug:Issue .
  ?responseNode gsn:challenges ?issueNode .
}
'''
files[AUG + 'WQ-RSC-evidence_response_issue.rq'] = q(RESPONSE_AUG, BOUND='@BSTE@', ISSUE='@KSTEI@', RESPONSE='@KSTEIR@')
files[AUG + 'WQ-RSC-control_response_issue.rq'] = q(RESPONSE_AUG, BOUND='@BST@', ISSUE='@KSTI@', RESPONSE='@KSTIR@')

# The agent of the lane that gives the response stands behind it, found as
# for the issue it answers.
RESPONSE_OWNER = PA + '''
INSERT {
  ?responseNode gsnaug:ownedBy ?agent .
}
WHERE {
  {
    ?argument gsn:contains ?responder , ?issueTemplate .
    ?responder gsn:challenges ?issueTemplate .
    ?issueTemplate gsn:challenges ?challenged .
    FILTER(@BOUND@ && BOUND(?issue) && BOUND(?response) && BOUND(?role))
  }
@AUDIT@
  BIND(IRI(CONCAT(STR(?responder), "_", @RESPONSE@)) AS ?responseNode)
  BIND(IRI(CONCAT(STR(?issueTemplate), "_", @ISSUE@)) AS ?issueNode)
  ?responseNode a gsnaug:Response ;
    gsnaug:respondsTo ?issueNode .
''' + TARGET_X + '''@AGENT@
}
'''
files[AUG + 'WQ-RSC-evidence_response_owner.rq'] = q(RESPONSE_OWNER, BOUND='@BSTE@', ISSUE='@KSTEI@', RESPONSE='@KSTEIR@')
files[AUG + 'WQ-RSC-control_response_owner.rq'] = q(RESPONSE_OWNER, BOUND='@BST@', ISSUE='@KSTI@', RESPONSE='@KSTIR@')

# The closing verdict ends an answered issue as resolved, and takes that
# back when the verdict reopens it.
CLOSURE = PA + '''
DELETE {
  ?issueNode gsnaug:issueOutcome ?was .
}
INSERT {
  ?issueNode gsnaug:issueOutcome ?ending .
}
WHERE {
  {
    ?argument gsn:contains ?element .
    ?element a gsn:@CLASS@ .
    FILTER(@BOUND@)
  }
@AUDIT@
  BIND(IRI(CONCAT(STR(?element), "_", @KEY@)) AS ?challenged)
  ?instantiation gsn:contains ?challenged .
@CHALLENGE@
  ?issueNode a gsnaug:Issue ;
    gsn:supportedBy ?issueSolution .
  ?issueSolution gsn:true ?open .
  OPTIONAL { ?issueNode gsnaug:issueOutcome ?was FILTER(STR(?was) = "resolved") }
  BIND(IF(!?open && EXISTS { ?answer gsnaug:respondsTo ?issueNode }, "resolved", ?unknown) AS ?ending)
}
'''
files[AUG + 'WQ-RSC-evidence_issue_closure.rq'] = q(
    CLOSURE, CLASS='Solution', BOUND='@BSTE@ && BOUND(?correct)', KEY='@KSTE@',
    CHALLENGE='''  { ?issueNode gsn:challenges ?challenged }
    UNION
    { ?issueNode gsn:challenges ?relation . ?relation rdf:object ?challenged }''')
files[AUG + 'WQ-RSC-control_issue_closure.rq'] = q(
    CLOSURE, CLASS='Goal', BOUND='@BST@ && BOUND(?compliant)', KEY='@KST@',
    CHALLENGE='  ?issueNode gsn:challenges ?challenged .')

# A revision that replaces an open question supersedes it (13.4.1, 13.7.1).
files[AUG + 'WQ-RSC-revision_supersedes_clarification.rq'] = q(PA + '''
INSERT {
  ?issueNode gsnaug:supersedes ?asked .
}
WHERE {
  {
    ?argument gsn:contains ?issueTemplate , ?element .
    ?issueTemplate gsn:challenges ?challenged .
    ?element a gsn:Justification .
    FILTER(@BSTE@ && BOUND(?issue) && BOUND(?clarification) && BOUND(?superseded))
  }
@AUDIT@
  BIND(IRI(CONCAT(STR(?issueTemplate), "_", @KSTEI@)) AS ?issueNode)
  BIND(IRI(CONCAT(STR(?element), "_", @KSTC@, "-", ?superseded)) AS ?asked)
  ?issueNode a gsnaug:Issue .
  ?asked a gsnaug:Issue .
}
''')


# ---- a clarification: the question is an issue of its own, the answer is
# the justification that holds it

# The justification of the clarification and the control goal it is about.
JUSTIFICATION = '''    ?argument gsn:contains ?goal , ?element .
    ?goal gsn:inContextOf ?element .
    ?element a gsn:Justification .'''
JUSTIFICATION_COPY = '''  BIND(IRI(CONCAT(STR(?element), "_", @KSTC@)) AS ?justification)
  BIND(IRI(CONCAT(STR(?goal), "_", @KST@)) AS ?X)
  ?instantiation gsn:contains ?justification , ?X .
  BIND(IRI(CONCAT(STR(?justification), "-", ?issue)) AS ?asked)
'''

files[AUG + 'WQ-RSC-clarification_issue.rq'] = q(PA + '''
INSERT {
  ?asked a gsnaug:Issue ;
    schema:identifier ?id ;
    gsnaug:raisedAgainst ?X ;
    gsnaug:issueType ?type ;
    gsnaug:raisedBy ?agent ;
    gsnaug:heldBy ?agent ;
    gsnaug:raisedIn ?auditCycle ;
    schema:description ?issue_label ;
    dcterms:created ?at .
}
WHERE {
  {
''' + JUSTIFICATION + '''
    FILTER(@BST@ && BOUND(?clarification) && BOUND(?issue) && BOUND(?issue_label) && BOUND(?role) && !BOUND(?new_issue))
  }
@AUDIT@
''' + JUSTIFICATION_COPY + '''  FILTER NOT EXISTS { ?asked a gsnaug:Issue }
  ?justification schema:identifier ?jid .
  BIND(CONCAT(?jid, "-", ?issue) AS ?id)
@AGENT@
@CYCLE@
@AT@
  BIND(COALESCE(?issue_type, gsnaug:clarify) AS ?type)
}
''')

# One who cannot answer passes the question on: the issue ends as "cannot
# answer", and a new one (?new_issue) supersedes it, held by this lane.
files[AUG + 'WQ-RSC-clarification_escalate.rq'] = q(PA + '''
INSERT {
  ?asked gsnaug:issueOutcome "cannot answer" .
  ?next a gsnaug:Issue ;
    schema:identifier ?id ;
    gsnaug:raisedAgainst ?against ;
    gsnaug:issueType ?type ;
    gsnaug:raisedBy ?raiser ;
    gsnaug:heldBy ?agent ;
    gsnaug:raisedIn ?raisedIn ;
    schema:description ?description ;
    dcterms:created ?at ;
    gsnaug:supersedes ?asked .
}
WHERE {
  {
''' + JUSTIFICATION + '''
    FILTER(@BST@ && BOUND(?clarification) && BOUND(?issue) && BOUND(?new_issue) && BOUND(?role))
  }
@AUDIT@
''' + JUSTIFICATION_COPY + '''  ?asked a gsnaug:Issue ;
    gsnaug:raisedAgainst ?against ;
    gsnaug:issueType ?type ;
    gsnaug:raisedBy ?raiser ;
    gsnaug:raisedIn ?raisedIn ;
    schema:description ?description .
  FILTER NOT EXISTS { ?asked gsnaug:issueOutcome ?ended }
  FILTER NOT EXISTS { ?answer gsnaug:respondsTo ?asked }
  ?justification schema:identifier ?jid .
  BIND(IRI(CONCAT(STR(?justification), "-", ?new_issue)) AS ?next)
  BIND(CONCAT(?jid, "-", ?new_issue) AS ?id)
@AGENT@
@AT@
}
''')

# The one who receives an open question holds it now, in place of the
# holder before (?holder, as in HOLD).
files[AUG + 'WQ-RSC-clarification_hold.rq'] = q(PA + '''
DELETE {
  ?asked gsnaug:heldBy ?holder .
}
INSERT {
  ?asked gsnaug:heldBy ?agent .
}
WHERE {
  {
''' + JUSTIFICATION + '''
    FILTER(@BST@ && BOUND(?clarification) && BOUND(?issue) && !BOUND(?new_issue) && BOUND(?role))
  }
@AUDIT@
''' + JUSTIFICATION_COPY + '''  ?asked a gsnaug:Issue .
  FILTER NOT EXISTS { ?asked gsnaug:issueOutcome ?ended }
  FILTER NOT EXISTS { ?answer gsnaug:respondsTo ?asked }
@AGENT@
  OPTIONAL { ?asked gsnaug:heldBy ?holder }
}
''')

files[AUG + 'WQ-RSC-clarification_type.rq'] = q(
    TYPE, FIND=JUSTIFICATION, BOUND='@BST@ && BOUND(?clarification)',
    ISSUE=JUSTIFICATION_COPY.rstrip('\n') + '\n  BIND(?asked AS ?issueNode)')

# The filled-in justification is the response to the question it answers,
# and ends that question as resolved.
files[AUG + 'WQ-RSC-clarification_answer.rq'] = q(PA + '''
INSERT {
  ?justification a gsnaug:Response ;
    gsnaug:respondsTo ?current .
  ?current gsnaug:issueOutcome "resolved" .
}
WHERE {
  {
''' + JUSTIFICATION + '''
    FILTER(@BST@ && BOUND(?clarification) && BOUND(?issue))
  }
@AUDIT@
''' + JUSTIFICATION_COPY + '''  ?justification gsn:uninstantiated false .
  BIND(IRI(CONCAT(STR(?justification), "-", COALESCE(?new_issue, ?issue))) AS ?current)
  ?current a gsnaug:Issue .
  FILTER NOT EXISTS { ?current gsnaug:issueOutcome ?ended }
  FILTER NOT EXISTS { ?justification gsnaug:respondsTo ?other }
}
''')

# The agent of the lane that answers stands behind the answer.
files[AUG + 'WQ-RSC-clarification_answer_owner.rq'] = q(PA + '''
INSERT {
  ?justification gsnaug:ownedBy ?agent .
}
WHERE {
  {
''' + JUSTIFICATION + '''
    FILTER(@BST@ && BOUND(?clarification) && BOUND(?issue) && BOUND(?role))
  }
@AUDIT@
''' + JUSTIFICATION_COPY + '''  BIND(IRI(CONCAT(STR(?justification), "-", COALESCE(?new_issue, ?issue))) AS ?current)
  ?justification gsnaug:respondsTo ?current .
@AGENT@
}
''')


# ---- the ends

# Missing evidence: a resolve issue against the control goal, ended as
# "infeasible", the evidence that cannot be produced (RQ-AUG-evidence_cannot_be_produced). The rules of the group resolve_issue_defeats then
# mark the goal defeated.
files[AUG + 'WQ-RSC-fail_missing_evidence_issue.rq'] = q(PA + '''
INSERT {
  ?issueNode a gsnaug:Issue ;
    schema:identifier ?id ;
    gsnaug:raisedAgainst ?X ;
    gsnaug:issueType gsnaug:resolve ;
    gsnaug:raisedBy ?agent ;
    gsnaug:heldBy ?agent ;
    gsnaug:raisedIn ?auditCycle ;
    gsnaug:issueOutcome "infeasible" ;
    schema:description ?issue_label ;
    dcterms:created ?at .
}
WHERE {
  {
    ?argument gsn:contains ?element .
    ?element a gsn:Goal .
    FILTER(@BST@ && BOUND(?issue) && BOUND(?issue_label) && BOUND(?role))
  }
@AUDIT@
  BIND(IRI(CONCAT(STR(?element), "_", @KST@)) AS ?X)
  ?instantiation gsn:contains ?X .
  ?X schema:identifier ?cid .
  BIND(IRI(CONCAT(STR(?X), "-", ?issue)) AS ?issueNode)
  BIND(CONCAT(?cid, "-", ?issue) AS ?id)
@AGENT@
@CYCLE@
@AT@
}
''')

# Cannot Resolve: the resolution was declined, or it is infeasible (?outcome).
files[AUG + 'WQ-RSC-fail_cannot_resolve_outcome.rq'] = q(PA + '''
INSERT {
  ?issueNode gsnaug:issueOutcome ?outcome .
}
WHERE {
  {
    ?argument gsn:contains ?issueTemplate .
    ?issueTemplate gsn:challenges ?challenged .
    FILTER(@BST@ && BOUND(?issue) && BOUND(?outcome) && ?outcome IN ("declined", "infeasible"))
  }
@AUDIT@
  BIND(IRI(CONCAT(STR(?issueTemplate), "_", @KSTI@)) AS ?issueNode)
  ?issueNode a gsnaug:Issue .
  FILTER NOT EXISTS { ?issueNode gsnaug:issueOutcome ?ended }
}
''')

# The Auditor reviews the cycle's claim when the report entry is made.
files[AUG + 'WQ-RSC-report_entry_review.rq'] = q(PA + '''
INSERT {
  ?X gsnaug:reviewedBy ?agent .
}
WHERE {
  {
    ?argument gsn:contains ?element , ?parent .
    ?parent gsn:supportedBy ?element .
    ?element a gsn:Goal .
    FILTER(@BC@ && BOUND(?role))
  }
@AUDIT@
  BIND(IRI(CONCAT(STR(?element), "_", @KC@)) AS ?X)
  ?instantiation gsn:contains ?X .
  BIND(IRI(CONCAT(STR(?parent), "_", ?audit)) AS ?above)
  ?instantiation gsn:contains ?above .
  ?above gsn:supportedBy ?X .
@AGENT@
}
''')

# The audit report of the cycle is an artefact of the case, and each claim
# the report lists is a part of it, its entry: the claim's words, and
# whether it is compliant (schema:description), as the read into End works
# it out. The Auditor generates both. A later run replaces the verdict.
# The pattern elements below the goal of the cycle are a subquery, which a
# store evaluates once. As a FILTER EXISTS, Oxigraph evaluates the test once
# for each claim, each time over the whole graph.
# Each pattern that tests a copy follows the BIND that names the copy
# ("Two copies in one container", below).
ENTRY = ('BIND(IRI(CONCAT(@NS@, "Part_", REPLACE(STR(?report), "^.*[#/]", ""), "-", '
         'REPLACE(?cid, "[^A-Za-z0-9._-]+", "_"))) AS ?entry)')
files[AUG + 'WQ-RSC-report_entry.rq'] = q(PA + '''
DELETE {
  ?entry schema:description ?was .
}
INSERT {
  ?case gsn:contains ?report , ?entry .
  ?report a gsn:Artefact ;
    schema:identifier ?rid ;
    rdfs:label ?reportLabel ;
    gsnaug:generatedBy ?agent .
  ?entry a gsn:Artefact , gsnaug:ArtefactPart ;
    schema:identifier ?eid ;
    rdfs:label ?statement ;
    schema:description ?verdict ;
    gsnaug:partOf ?report ;
    gsnaug:generatedBy ?agent .
}
WHERE {
  {
    ?argument gsn:contains ?element , ?parent .
    ?parent gsn:supportedBy ?element .
    ?element a gsn:Goal .
    FILTER(@BC@ && BOUND(?role))
  }
@AUDIT@
@CASE@
  BIND(IRI(CONCAT(STR(?element), "_", @KC@)) AS ?X)
  ?instantiation gsn:contains ?X .
  BIND(IRI(CONCAT(STR(?parent), "_", ?audit)) AS ?above)
  ?instantiation gsn:contains ?above .
  ?above gsn:supportedBy ?X .
  ?responsible gsn:supportedBy* ?X ;
    gsnaug:ownedBy|gsnaug:reviewedBy ?agent .
  ?agent gsnaug:hasRole ?role .
  ?argument schema:identifier ?aid .
  BIND(IRI(CONCAT(STR(?argument), "_", @KC@, "-report")) AS ?report)
  BIND(CONCAT(?aid, ".", @KC@, "-report") AS ?rid)
  BIND(IF(EXISTS { ?report rdfs:label ?named }, ?none,
          COALESCE(?report_label, CONCAT("Audit report ", ?audit, " ", STR(?cycle)))) AS ?reportLabel)
  ?instantiation gsn:contains ?claim .
  ?claim a gsn:Goal ;
    gsn:statement ?statement ;
    schema:identifier ?cid ;
    gsn:instantiationOf ?claimTemplate .
  FILTER(?claim != IRI(CONCAT(STR(?claimTemplate), "_", @KC@)))
  {
    SELECT DISTINCT ?argument ?claimTemplate
    WHERE {
      ?argument gsn:contains ?cycleGoal .
      ?cycleGoal gsn:statement ?cycleWords .
      FILTER(CONTAINS(?cycleWords, "<cycle>"))
      ?cycleGoal (gsn:supportedBy|gsn:challenges)* ?claimLevel .
      ?claimLevel gsn:inContextOf? ?claimTemplate .
    }
  }
''' + REPORTED + '''  BIND(IF(?compliant, "compliant", "not compliant") AS ?verdict)
  ''' + ENTRY + '''
  BIND(CONCAT("Part_", ?rid, "-", REPLACE(?cid, "[^A-Za-z0-9._-]+", "_")) AS ?eid)
  OPTIONAL { ?entry schema:description ?was FILTER(?was != ?verdict) }
}
''')

# An open control issue arose from the entry of its claim: the issue's
# context refers to the report and to that entry.
files[AUG + 'WQ-RSC-report_entry_issue.rq'] = q(PA + '''
INSERT {
  ?issueContext gsn:refersTo ?report , ?entry .
}
WHERE {
  {
    ?argument schema:identifier ?aid .
    FILTER(@BC@)
  }
@AUDIT@
  BIND(IRI(CONCAT(STR(?argument), "_", @KC@, "-report")) AS ?report)
  ?instantiation gsn:contains ?issueGoal , ?claim .
  ?issueGoal gsn:challenges ?claim ;
    gsn:supportedBy ?issueSolution ;
    gsn:inContextOf ?issueContext .
  ?issueSolution gsn:true true .
  ?issueContext a gsn:Context .
  ?claim a gsn:Goal ;
    schema:identifier ?cid .
  FILTER NOT EXISTS { ?claim gsn:challenges ?challenged }
  ''' + ENTRY + '''
  ?entry gsnaug:partOf ?report .
}
''')

files[AUG + 'WQ-RSC-end_cycle.rq'] = q(PA + '''
INSERT {
  ?auditCycle prov:endedAtTime ?at .
}
WHERE {
  FILTER(@BC@)
@CYCLE@
  ?auditCycle a gsnaug:AuditCycle .
  FILTER NOT EXISTS { ?auditCycle prov:endedAtTime ?ended }
@AT@
}
''')


# ==== Instantiation through a registered mechanism
# (gsnaug:instantiableWith, gsnaug:instantiatedWith). However the template is
# instantiated, from data entered for the run or from an existing domain
# ontology, the cycle names the query that does it.
#
# Query 3, at Start: for each main-branch variable of the audit, a data
# reference on the template element that introduces the variable (labelled
# with its placeholder, <software>), as the pattern's own IDR1 hangs on G1.
# Its IRI names the cycle, since End removes the cycle's placeholder copies.
# It refers to the variable's data, an artefact generable with the selection
# that decides which domain elements the cycle covers (the spec's
# `instantiation.select`, a SELECT of ?row, sh:select), and is instantiable
# with a mechanism that reads the class (gsnaug:readsTerm). The text of each
# query is on a definition of its own (sh:select, sh:construct or sh:update)
# that gsnaug:implements the mechanism, as the Augmentation asks: a
# mechanism is not its own query.
files[AUG + 'WQ-RSC-register_instantiation.rq'] = q(PA + '''
INSERT {
  ?reference a gsn:InstantiationDataReference ;
    schema:identifier ?rid ;
    rdfs:label ?placeholder ;
    gsn:attachedTo ?element ;
    gsn:refersTo ?data ;
    gsnaug:instantiableWith ?mechanism .
  ?case gsn:contains ?data .
  ?data a gsn:Artefact ;
    schema:identifier ?did ;
    rdfs:label ?dataLabel ;
    gsnaug:linksTo ?ontology ;
    gsnaug:generableWith ?selection .
  ?selection a gsnaug:Mechanism ;
    schema:identifier ?selid ;
    rdfs:label ?selection_label ;
    gsnaug:automated true ;
    gsnaug:readsTerm ?class .
  ?selectionDefinition a sh:SPARQLSelectExecutable ;
    sh:select ?selection_script ;
    gsnaug:implements ?selection .
  ?mechanism a gsnaug:Mechanism ;
    schema:identifier ?mid ;
    rdfs:label ?mechanism_label ;
    gsnaug:automated true ;
    gsnaug:readsTerm ?class .
  ?definition a ?executable ;
    sh:construct ?construct ;
    sh:update ?update ;
    gsnaug:implements ?mechanism .
}
WHERE {
  {
    ?argument gsn:contains ?element .
    ?element schema:identifier ?target_id .
    FILTER(@BC@ && BOUND(?variable) && BOUND(?target_id) && BOUND(?class) && BOUND(?script))
  }
@AUDIT@
@CASE@
  BIND(IRI(CONCAT(STR(?element), "_", @KC@)) AS ?target)
  ?instantiation gsn:contains ?target .
  BIND(CONCAT("<", ?variable, ">") AS ?placeholder)
  BIND(IRI(CONCAT(STR(?argument), "_", @KC@, "-IDR-", ?variable)) AS ?reference)
  BIND(IRI(CONCAT(STR(?reference), "-instantiation")) AS ?mechanism)
  BIND(CONCAT("IDR-", ?variable, ".", @KC@) AS ?rid)
  BIND(CONCAT(?rid, "-instantiation") AS ?mid)
  BIND(IRI(CONCAT(STR(?argument), "_", @KC@, "-data-", ?variable)) AS ?data)
  BIND(CONCAT("Data-", ?variable, ".", @KC@) AS ?did)
  BIND(CONCAT(?variable, " in ", COALESCE(?domain_ontology, "the domain ontology")) AS ?dataLabel)
  BIND(IF(BOUND(?selection_script), IRI(CONCAT(STR(?data), "-selection")), ?none) AS ?selection)
  BIND(CONCAT(?did, "-selection") AS ?selid)
  BIND(IF(BOUND(?selection_script), IRI(CONCAT(STR(?data), "-selection-definition")), ?none) AS ?selectionDefinition)
  BIND(IRI(CONCAT(STR(?mechanism), "-definition")) AS ?definition)
  BIND(IF(BOUND(?domain_ontology) && REGEX(?domain_ontology, "^https?://"), IRI(?domain_ontology), ?none) AS ?ontology)
  BIND(CONTAINS(?script, "CONSTRUCT {") AS ?isConstruct)
  BIND(IF(?isConstruct, sh:SPARQLConstructExecutable, sh:SPARQLUpdateExecutable) AS ?executable)
  BIND(IF(?isConstruct, ?script, ?none) AS ?construct)
  BIND(IF(?isConstruct, ?none, ?script) AS ?update)
}
''')


def cycle_copy(var):
    """`var` is a copy the cycle made at Start: the cycle's copy of its template."""
    return '''%(v)s gsn:instantiationOf %(v)sTemplate .
FILTER(%(v)s = IRI(CONCAT(STR(%(v)sTemplate), "_", @KC@)))''' % {'v': var}


def subtree(level, node, pad='    '):
    """The cycle's copies a reference governs: its element and what that
    supports, with their contexts, down to where another registered reference
    takes over; no justification (that is the response's)."""
    text = '''?target gsn:supportedBy* %(l)s .
%(lc)s
FILTER NOT EXISTS {
  ?target gsn:supportedBy+ ?stop .
  ?stop gsn:supportedBy* %(l)s ;
    gsn:instantiationOf ?stopElement .
  ?other gsn:attachedTo ?stopElement ;
    gsnaug:instantiableWith ?otherMechanism .
  FILTER(STRSTARTS(STR(?other), CONCAT(STR(?argument), "_", @KC@, "-IDR-")))
}
%(l)s gsn:inContextOf? %(n)s .
%(nc)s
FILTER NOT EXISTS { %(n)s a gsn:Justification }''' % {'l': level, 'n': node,
                                                      'lc': cycle_copy(level), 'nc': cycle_copy(node)}
    return ''.join(pad + line + '\n' for line in text.split('\n'))


# The placeholder of a variable in a template id (?mark), from its name.
MARK = '?none'
for _key, _name in reversed(list(PLACEHOLDER.items())):
    MARK = 'IF(?variable = "%s", "<%s>", %s)' % (_key, _name, MARK)


def with_code(var):
    """The id `var` of a cycle's copy with the element's identifier (?code)
    in the variable's placeholder, or after it when the id names none."""
    return 'IF(CONTAINS(%(v)s, ?mark), REPLACE(%(v)s, ?mark, ?code), CONCAT(%(v)s, ".", ?code))' % {'v': var}


def ns(var):
    """The namespace of the IRI `var`, as a string."""
    return 'REPLACE(STR(%s), "[^#/]*$", "")' % var


# Query 2, the mechanism Start registers for <software> and <requirement>:
# from a source class and a target template element, both read from the
# registration, it instantiates the target (the cycle's copy of the element
# the reference hangs on) once per element of the class; the runner binds
# ?row to each element the selection returned, and the data records that it
# was generated with the selection.
# Each copy is a cycle's copy with the element's identifier in place of the
# variable's placeholder in its id (RSC.2025.G1.1.<s> makes
# RSC.2025.G1.1.Ledgerline), and its IRI by the id rule. Its words have the
# placeholder replaced by the element's label. It is linked as the cycle's
# copies are, and names the element it came from (gsnaug:instantiatedFrom)
# and its template (gsn:instantiationOf). The data reference of the item
# (`RULE.refer`) is attached to it and refers to the element, which is the
# artefact that gives the key. The element becomes a part of the
# reference's data (a gsnaug:ArtefactPart, as the rows of the Augmentation's
# example are), and the reference was instantiated with the mechanism. A
# CONSTRUCT, as in the Augmentation's own example: the runner runs it over
# the case and the domain together, once before the box fans out, and adds
# what it builds to the case. The domain is read through the class alone;
# the identifier comes from the element's IRI and the words from its
# rdfs:label, so any domain ontology will do.
# rdflib evaluates a nested group without the bindings around it, so each
# branch of the UNION finds the reference, its class and the element itself.
# Below a registered element the pattern is a tree: only the element itself
# hangs from a parent outside what is copied, so its copy hangs from that
# parent, and every other copy from the copy of its parent.
# An element the cycle instantiated already is left alone: the mechanism runs
# again with every box that instantiates, and must not put back the words a
# later box filled in (Provide Interpreted Requirement's control).
INSTANCE = '''    FILTER(@BC@)
    BIND(IRI(CONCAT(STR(?argument), "_", ?audit)) AS ?instantiation)
    BIND(IRI(CONCAT(STR(?argument), "_", @KC@, "-IDR-", ?variable)) AS ?reference)
    ?reference a gsn:InstantiationDataReference ;
      rdfs:label ?placeholder ;
      gsn:attachedTo ?element ;
      gsnaug:instantiableWith ?mechanism .
    FILTER(?placeholder = CONCAT("<", ?variable, ">"))
    BIND(IRI(CONCAT(STR(?element), "_", @KC@)) AS ?target)
    ?instantiation gsn:contains ?target .
    ?target schema:identifier ?targetId .
    ?mechanism gsnaug:readsTerm ?class .
    ?row a ?class .
    BIND(REPLACE(REPLACE(REPLACE(STR(?row), "^.*[#/]", ""), "^[^_]*_", ""), "[^A-Za-z0-9.]", "") AS ?code)
    FILTER(?code != "")
    BIND(''' + MARK + ''' AS ?mark)
    BIND(''' + id_iri(ns('?target'), with_code('?targetId')) + ''' AS ?done)
    FILTER NOT EXISTS { ?instantiation gsn:contains ?done }
'''
files[AUG + 'WQ-RSC-instantiate.rq'] = q(PA + '''
CONSTRUCT {
  ?instantiation gsn:contains ?copy .
  ?copy a ?type ;
    schema:identifier ?id ;
    gsn:statement ?statement ;
    gsn:uninstantiated ?uninstantiated ;
    gsnaug:instantiatedFrom ?row ;
    gsn:instantiationOf ?sourceTemplate .
  ?kref a gsn:InstantiationDataReference ;
    schema:identifier ?kid ;
    rdfs:label ?placeholder ;
    gsn:refersTo ?row ;
    gsn:attachedTo ?copy .
  ?row a gsn:Artefact , gsnaug:ArtefactPart ;
    schema:identifier ?code ;
    gsnaug:partOf ?data .
  ?data gsnaug:generatedWith ?selection .
  ?parent ?relation ?child .
  ?reference gsnaug:instantiatedWith ?mechanism .
}
WHERE {
  {
''' + INSTANCE + '''    OPTIONAL {
      ?reference gsn:refersTo ?data .
      OPTIONAL { ?data gsnaug:generableWith ?selection }
    }
    OPTIONAL { ?row rdfs:label ?rowLabel }
    BIND(COALESCE(?rowLabel, ?code) AS ?words)
''' + subtree('?level', '?source') + '''    ?source a ?type ;
      schema:identifier ?sid ;
      gsn:statement ?pattern .
    BIND(''' + with_code('?sid') + ''' AS ?id)
    BIND(''' + id_iri(ns('?source'), '?id') + ''' AS ?copy)
    BIND(IRI(CONCAT(''' + ns('?argument') + ''', "IDR-", ?variable, "-", REPLACE(?code, "[^A-Za-z0-9_-]", "_"))) AS ?kref)
    BIND(CONCAT("IDR.", ?variable, ".", ?code) AS ?kid)
    BIND(REPLACE(?pattern, ?placeholder, ?words) AS ?statement)
    BIND(REGEX(?statement, "<[^>]+>") AS ?uninstantiated)
  }
  UNION
  {
''' + INSTANCE + subtree('?under', '?below') + '''    ?above ?relation ?below .
    FILTER(?relation IN (gsn:supportedBy, gsn:inContextOf))
    ?below schema:identifier ?belowId .
    OPTIONAL { ?above schema:identifier ?aboveId }
    BIND(''' + id_iri(ns('?below'), with_code('?belowId')) + ''' AS ?child)
    BIND(IF(?below = ?target, ?above, ''' + id_iri(ns('?above'), with_code('?aboveId')) + ''') AS ?parent)
  }
}
''')
# What the cycle instantiated already: the elements a copy of the cycle
# came from. The runner leaves them out of the next run of the mechanism,
# which would change nothing for them but take its time.
files[AUG + 'RQ-RSC-instantiated_rows.rq'] = q(PA + '''
SELECT DISTINCT ?row
WHERE {
  ?copy gsnaug:instantiatedFrom ?row .
  FILTER(@BC@)
}
''')
# The mechanism Start registers for <requirement> is Interpret Law's own
# statement query, which writes an artefact, not an element, so nothing
# names the row with gsnaug:instantiatedFrom. This records the rest: the row
# is a part of the reference's data, the statement was derived from it, and
# the reference was instantiated with its mechanism.
files[AUG + 'WQ-RSC-interpret_law_instantiated.rq'] = q(PA + '''
INSERT {
  ?legal a gsnaug:ArtefactPart ;
    gsnaug:partOf ?data .
  ?statement prov:wasDerivedFrom ?legal .
  ?reference gsnaug:instantiatedWith ?mechanism .
}
WHERE {
  {
    ?argument gsn:contains ?element .
''' + ''.join('  ' + line for line in REQUIREMENT_CONTEXT.splitlines(True)) + '''    FILTER(@BR@ && BOUND(?legal))
  }
@AUDIT@
  BIND(IRI(CONCAT(STR(?element), "_", @KR@, "-statement")) AS ?statement)
  ?statement a gsn:Artefact .
  BIND(IRI(CONCAT(STR(?argument), "_", @KC@, "-IDR-requirement")) AS ?reference)
  ?reference a gsn:InstantiationDataReference ;
    gsnaug:instantiableWith ?mechanism .
  OPTIONAL { ?reference gsn:refersTo ?data }
}
''')


# The keys every element of the case records (the families of the spec's
# `keys`): the runner matches the elements an arrow's read names to its work
# items by them. The template a copy is made from is no key.


# The runner's own reads over the case (the spec's `runner`). The template
# arguments with their identifiers: a run takes the one that the spec names
# (`template`). And the lanes, in the order of the roles file
# (schema:position), each with the role that a query binds for it: the
# choices of a value that names a lane.
files['RQ-RSC-template.rq'] = q(P + '''
SELECT ?argument ?id
WHERE {
  ?argument a gsn:Template ;
    schema:identifier ?id .
}
ORDER BY ?id
''')
files[AUG + 'RQ-RSC-lanes.rq'] = q(PA + '''
SELECT ?role ?name
WHERE {
  ?role a gsnaug:Role ;
    rdfs:label ?name .
  OPTIONAL { ?role schema:position ?position }
}
ORDER BY ?position ?name
''')


# ==== The domain ontology of a run (process/domain/domain.ttl), simulated:
# the facts a compliance department enters before an audit, written by the
# data-entry queries (enter-*.rq) into the run's own domain graph, and read
# back by the domain reads, whose rows become the bindings of the process
# queries above. The process queries never read the domain themselves.
# An identifier (?software, ?requirement, ...) is letters, digits and dots,
# because it goes into the ids of the case elements it instantiates. The
# runner makes it (from the label, or as the next number after a class
# prefix) and binds ?namespace, the run's own namespace, in which every
# entry gets its IRI. The vocabulary stays in dom:.

DOMAIN = 'domain/'
PD = '''PREFIX dom: <https://w3id.org/OntoGSN/example/audit-domain#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
'''
def code(var):
    return 'BOUND(%s) && REGEX(STR(%s), "^[A-Za-z0-9.]+$")' % (var, var)


def iri(kind, var):
    return 'IRI(CONCAT(?namespace, "%s_", %s))' % (kind, var)


# An entry replaces what was entered before under the same identifier.
# The audit names the template variables it instantiates, one row per
# variable: ?branch (main, side or stable) picks the property.
files[DOMAIN + 'WQ-RSC-enter_audit.rq'] = q(PD + '''
DELETE {
  ?exam rdfs:label ?oldLabel .
}
INSERT {
  ?exam a dom:Audit ;
    dom:code ?audit ;
    rdfs:label ?audit_label ;
    ?holds ?variable .
}
WHERE {
  {
    FILTER(BOUND(?namespace) && ''' + code('?audit') + ''' && BOUND(?audit_label))
    BIND(''' + iri('Audit', '?audit') + ''' AS ?exam)
    BIND(IF(BOUND(?variable) && BOUND(?branch), IRI(CONCAT(STR(dom:), ?branch, "Variable")), ?none) AS ?holds)
    FILTER(BOUND(?exam))
  }
  OPTIONAL { ?exam rdfs:label ?oldLabel }
}
''')
files[DOMAIN + 'WQ-RSC-enter_software.rq'] = q(PD + '''
DELETE {
  ?product rdfs:label ?oldLabel .
}
INSERT {
  ?product a dom:SoftwareProduct ;
    dom:code ?software ;
    rdfs:label ?software_label .
}
WHERE {
  {
    FILTER(BOUND(?namespace) && ''' + code('?software') + ''' && BOUND(?software_label))
    BIND(''' + iri('Software', '?software') + ''' AS ?product)
    FILTER(BOUND(?product))
  }
  OPTIONAL { ?product rdfs:label ?oldLabel }
}
''')
files[DOMAIN + 'WQ-RSC-enter_requirement.rq'] = q(PD + '''
DELETE {
  ?legal dom:text ?oldText ;
    dom:part ?oldPart .
}
INSERT {
  ?legal a dom:LegalRequirement ;
    dom:code ?requirement ;
    dom:text ?requirement_label ;
    dom:part ?artefact_part ;
    dom:partOf ?law .
  ?law a dom:Regulation ;
    dom:code ?regulation ;
    rdfs:label ?regulation_label .
}
WHERE {
  {
    FILTER(BOUND(?namespace) && ''' + code('?requirement') + ''' && BOUND(?requirement_label))
    BIND(''' + iri('Requirement', '?requirement') + ''' AS ?legal)
    BIND(IF(''' + code('?regulation') + ''', ''' + iri('Regulation', '?regulation') + ''', ?none) AS ?law)
    FILTER(BOUND(?legal))
  }
  OPTIONAL { ?legal dom:text ?oldText }
  OPTIONAL { ?legal dom:part ?oldPart FILTER(BOUND(?artefact_part)) }
}
''')
files[DOMAIN + 'WQ-RSC-enter_control.rq'] = q(PD + '''
DELETE {
  ?measure rdfs:label ?oldLabel .
}
INSERT {
  ?measure a dom:Control ;
    dom:code ?control ;
    rdfs:label ?control_label ;
    dom:implements ?legal .
}
WHERE {
  {
    FILTER(BOUND(?namespace) && ''' + code('?control') + ''' && BOUND(?control_label) && BOUND(?requirement))
    BIND(''' + iri('Control', '?control') + ''' AS ?measure)
    BIND(''' + iri('Requirement', '?requirement') + ''' AS ?legal)
    FILTER(BOUND(?measure) && BOUND(?legal))
  }
  ?legal a dom:LegalRequirement .
  OPTIONAL { ?measure rdfs:label ?oldLabel }
}
''')
files[DOMAIN + 'WQ-RSC-enter_procedure.rq'] = q(PD + '''
DELETE {
  ?procedure dom:hasResponsiblePerson ?oldPerson .
}
INSERT {
  ?procedure a dom:Procedure ;
    dom:applies ?measure ;
    dom:controls ?product ;
    dom:hasResponsiblePerson ?responsible .
}
WHERE {
  {
    FILTER(BOUND(?namespace) && BOUND(?control) && BOUND(?software) && BOUND(?person))
    BIND(''' + iri('Control', '?control') + ''' AS ?measure)
    BIND(''' + iri('Software', '?software') + ''' AS ?product)
    BIND(''' + iri('Person', '?person') + ''' AS ?responsible)
    BIND(IRI(CONCAT(?namespace, "Procedure_", ?control, "_", ?software)) AS ?procedure)
    FILTER(BOUND(?measure) && BOUND(?product) && BOUND(?responsible) && BOUND(?procedure))
  }
  ?measure a dom:Control .
  ?product a dom:SoftwareProduct .
  ?responsible a dom:Person .
  OPTIONAL { ?procedure dom:hasResponsiblePerson ?oldPerson }
}
''')
files[DOMAIN + 'WQ-RSC-enter_person.rq'] = q(PD + '''
DELETE {
  ?someone rdfs:label ?oldName ;
    dom:role ?oldRole .
}
INSERT {
  ?someone a dom:Person ;
    dom:code ?person ;
    rdfs:label ?person_name ;
    dom:role ?role ;
    dom:develops ?product .
}
WHERE {
  {
    FILTER(BOUND(?namespace) && ''' + code('?person') + ''' && BOUND(?person_name) && BOUND(?role)
           && ?role IN ("Developer", "Process/Software Owner", "Compliance Officer", "Auditor"))
    BIND(''' + iri('Person', '?person') + ''' AS ?someone)
    BIND(IF(BOUND(?software), ''' + iri('Software', '?software') + ''', ?none) AS ?product)
    FILTER(BOUND(?someone) && BOUND(?product) = BOUND(?software))
  }
  FILTER(!BOUND(?software) || EXISTS { ?product a dom:SoftwareProduct })
  OPTIONAL { ?someone rdfs:label ?oldName }
  OPTIONAL { ?someone dom:role ?oldRole }
}
''')
# A test of a control that evidence can be for, such as Design &
# Implementation or Test of Effectiveness.
files[DOMAIN + 'WQ-RSC-enter_test.rq'] = q(PD + '''
DELETE {
  ?kind rdfs:label ?oldLabel .
}
INSERT {
  ?kind a dom:Test ;
    dom:code ?test ;
    rdfs:label ?test_label .
}
WHERE {
  {
    FILTER(BOUND(?namespace) && ''' + code('?test') + ''' && BOUND(?test_label))
    BIND(''' + iri('Test', '?test') + ''' AS ?kind)
    FILTER(BOUND(?kind))
  }
  OPTIONAL { ?kind rdfs:label ?oldLabel }
}
''')
files[DOMAIN + 'WQ-RSC-enter_store.rq'] = q(PD + '''
DELETE {
  ?keeper rdfs:label ?oldLabel .
}
INSERT {
  ?keeper a dom:StorageSystem ;
    dom:code ?store ;
    rdfs:label ?store_label .
}
WHERE {
  {
    FILTER(BOUND(?namespace) && ''' + code('?store') + ''' && BOUND(?store_label))
    BIND(''' + iri('Store', '?store') + ''' AS ?keeper)
    FILTER(BOUND(?keeper))
  }
  OPTIONAL { ?keeper rdfs:label ?oldLabel }
}
''')

# Evidence: a file uploaded into the run, or a link. Its label is what the
# evidence is called, often the file name, and it names the artefact the
# evidence becomes (?evidence_file in the process queries). It may concern a
# software product and support a control.
files[DOMAIN + 'WQ-RSC-enter_evidence.rq'] = q(PD + '''
DELETE {
  ?doc rdfs:label ?oldLabel ;
    dom:location ?oldLocation .
}
INSERT {
  ?doc a dom:EvidenceFile ;
    dom:code ?file ;
    rdfs:label ?file_label ;
    dom:location ?location ;
    dom:concerns ?product ;
    dom:supports ?measure .
}
WHERE {
  {
    FILTER(BOUND(?namespace) && ''' + code('?file') + ''' && BOUND(?file_label))
    BIND(''' + iri('File', '?file') + ''' AS ?doc)
    BIND(IF(BOUND(?software), ''' + iri('Software', '?software') + ''', ?none) AS ?product)
    BIND(IF(BOUND(?control), ''' + iri('Control', '?control') + ''', ?none) AS ?measure)
    FILTER(BOUND(?doc) && BOUND(?product) = BOUND(?software) && BOUND(?measure) = BOUND(?control))
  }
  FILTER(!BOUND(?software) || EXISTS { ?product a dom:SoftwareProduct })
  FILTER(!BOUND(?control) || EXISTS { ?measure a dom:Control })
  OPTIONAL { ?doc rdfs:label ?oldLabel }
  OPTIONAL { ?doc dom:location ?oldLocation FILTER(BOUND(?location)) }
}
''')
# A mechanism retrieves, generates or checks evidence (gsnaug:Mechanism in
# the case): its words, its script, and whether it runs by itself. It may
# concern a software product and a control.
files[DOMAIN + 'WQ-RSC-enter_mechanism.rq'] = q(PD + '''
DELETE {
  ?tool rdfs:label ?oldLabel ;
    dom:purpose ?oldPurpose ;
    dom:automated ?oldAutomated ;
    dom:script ?oldScript .
}
INSERT {
  ?tool a dom:Mechanism ;
    dom:code ?mechanism ;
    rdfs:label ?mechanism_label ;
    dom:purpose ?purpose ;
    dom:automated ?isAutomated ;
    dom:script ?script ;
    dom:concerns ?product ;
    dom:supports ?measure .
}
WHERE {
  {
    FILTER(BOUND(?namespace) && ''' + code('?mechanism') + ''' && BOUND(?mechanism_label) && BOUND(?purpose)
           && ?purpose IN ("retrieval", "generation", "check"))
    BIND(''' + iri('Mechanism', '?mechanism') + ''' AS ?tool)
    BIND(COALESCE(STR(?automated) = "true", false) AS ?isAutomated)
    BIND(IF(BOUND(?software), ''' + iri('Software', '?software') + ''', ?none) AS ?product)
    BIND(IF(BOUND(?control), ''' + iri('Control', '?control') + ''', ?none) AS ?measure)
    FILTER(BOUND(?tool) && BOUND(?product) = BOUND(?software) && BOUND(?measure) = BOUND(?control))
  }
  FILTER(!BOUND(?software) || EXISTS { ?product a dom:SoftwareProduct })
  FILTER(!BOUND(?control) || EXISTS { ?measure a dom:Control })
  OPTIONAL { ?tool rdfs:label ?oldLabel }
  OPTIONAL { ?tool dom:purpose ?oldPurpose }
  OPTIONAL { ?tool dom:automated ?oldAutomated }
  OPTIONAL { ?tool dom:script ?oldScript FILTER(BOUND(?script)) }
}
''')

# An entry entered from an existing ontology (tools/ac/loader.py) names the
# fact it came from, ?source, an IRI: what a run's case is drawn with joins
# that ontology through it, as the example's connections do.
SOURCE_OF = {'WQ-RSC-enter_audit.rq': '?exam', 'WQ-RSC-enter_software.rq': '?product', 'WQ-RSC-enter_requirement.rq': '?legal',
             'WQ-RSC-enter_control.rq': '?measure', 'WQ-RSC-enter_procedure.rq': '?procedure', 'WQ-RSC-enter_person.rq': '?someone',
             'WQ-RSC-enter_test.rq': '?kind', 'WQ-RSC-enter_store.rq': '?keeper', 'WQ-RSC-enter_evidence.rq': '?doc',
             'WQ-RSC-enter_mechanism.rq': '?tool'}
for _name, _subject in SOURCE_OF.items():
    _head, _where = files[DOMAIN + _name].split('\nWHERE', 1)
    _head = _head.rstrip()[:-1].rstrip() + '\n  %s dom:source ?origin .\n}' % _subject
    assert _where.count(' AS %s)\n' % _subject) == 1, _name
    _where = _where.replace(' AS %s)\n' % _subject,
                            ' AS %s)\n    BIND(IF(BOUND(?source), IRI(?source), ?none) AS ?origin)\n' % _subject)
    files[DOMAIN + _name] = _head + '\nWHERE' + _where

# What a box offers to pick from (run.suggest in the spec): the evidence and
# the mechanisms of the item's software and control, or of none in
# particular. The row picked binds its columns: a file its name, its
# location and its identifier (?file), which names its artefact.
CONCERNS = '''  OPTIONAL { ?%s dom:concerns ?product . ?product dom:code ?forSoftware }
  OPTIONAL { ?%s dom:supports ?measure . ?measure dom:code ?forControl }
  FILTER(!BOUND(?forSoftware) || !BOUND(?software) || ?forSoftware = ?software)
  FILTER(!BOUND(?forControl) || !BOUND(?control) || ?forControl = ?control)
'''
files[DOMAIN + 'RQ-RSC-evidence_files.rq'] = q(PD + '''
SELECT ?evidence_label ?evidence_file ?evidence_location ?file
WHERE {
  ?doc a dom:EvidenceFile ;
    rdfs:label ?evidence_label .
  OPTIONAL { ?doc dom:location ?evidence_location }
  OPTIONAL { ?doc dom:code ?file }
''' + CONCERNS % ('doc', 'doc') + '''  BIND(?evidence_label AS ?evidence_file)
}
ORDER BY ?evidence_label
''')
for purpose in ('retrieval', 'generation', 'check'):
    files[DOMAIN + 'RQ-RSC-mechanisms_%s.rq' % purpose] = q(PD + '''
SELECT ?mechanism_label ?script ?manual
WHERE {
  ?tool a dom:Mechanism ;
    rdfs:label ?mechanism_label ;
    dom:purpose "%s" .
  OPTIONAL { ?tool dom:script ?script }
  OPTIONAL { ?tool dom:automated ?manual }
''' % purpose + CONCERNS % ('tool', 'tool') + '''}
ORDER BY ?mechanism_label
''')

# The reads. A role comes back as its title, the title of a lane of the
# drawing; the runner binds the gsnaug:Role of that name
# (process/audit-roles.ttl). Every software product entered is in scope.
# Query 4: the domain elements the cycle registered. An element counts once
# the cycle instantiated something from it: a copy of the cycle names it
# (gsnaug:instantiatedFrom), through a data reference of the cycle that a
# mechanism reading its class instantiated (gsnaug:instantiatedWith). So a
# domain that grows over cycles, or holds more than the audit covers, gives
# each cycle its own elements. The reads run over the case and the domain
# together: Provide Interpreted Requirement fans out over the registered
# controls, Define Control over the registered software with a procedure
# for the control. Interpret Law comes first, and fans out over the
# selection of requirements itself: what it writes is an artefact, which
# names no row.
PDA = PD + '''PREFIX gsn: <https://w3id.org/OntoGSN/ontology#>
PREFIX gsnaug: <https://w3id.org/OntoGSN/augmentation#>
'''


def registered(var):
    return '''  ?reference a gsn:InstantiationDataReference ;
    gsnaug:instantiatedWith ?mechanism .
  FILTER(@BC@ && CONTAINS(STR(?reference), CONCAT("_", @KC@, "-IDR-")))
  ?mechanism gsnaug:readsTerm ?class .
  ?copy gsnaug:instantiatedFrom %(v)s .
  %(v)s a ?class .
''' % {'v': var}


files[DOMAIN + 'RQ-RSC-selected_requirements.rq'] = q(PD + '''
SELECT DISTINCT ?requirement ?requirement_label ?artefact_part ?legal
WHERE {
  ?legal a dom:LegalRequirement ;
    dom:code ?requirement ;
    dom:text ?requirement_label .
  FILTER EXISTS { ?measure dom:implements ?legal }
  OPTIONAL { ?legal dom:part ?artefact_part }
}
ORDER BY ?requirement
''')
files[DOMAIN + 'RQ-RSC-registered_controls.rq'] = q(PDA + '''
SELECT DISTINCT ?control ?control_label ?measure
WHERE {
''' + registered('?measure') + '''  ?measure a dom:Control ;
    dom:code ?control ;
    rdfs:label ?control_label .
}
ORDER BY ?control
''')
# The requirements a control answers, with their regulation: Provide
# Interpreted Requirement runs its per-requirement queries once per row.
files[DOMAIN + 'RQ-RSC-control_requirements.rq'] = q(PD + '''
SELECT DISTINCT ?requirement ?regulation ?regulation_label
WHERE {
  ?measure a dom:Control ;
    dom:code ?control ;
    dom:implements ?legal .
  FILTER(BOUND(?control))
  ?legal dom:code ?requirement .
  OPTIONAL {
    ?legal dom:partOf ?regulation .
    OPTIONAL { ?regulation rdfs:label ?regulation_label }
  }
}
ORDER BY ?requirement
''')
files[DOMAIN + 'RQ-RSC-registered_software.rq'] = q(PDA + '''
SELECT DISTINCT ?software ?software_label ?system ?system_label ?procedure
WHERE {
''' + registered('?system') + '''  ?system a dom:SoftwareProduct ;
    dom:code ?software ;
    rdfs:label ?software_label .
  ?measure a dom:Control ;
    dom:code ?control .
  ?procedure dom:applies ?measure ;
    dom:controls ?system .
  FILTER(BOUND(?control) && BOUND(?software) && BOUND(?procedure))
  BIND(?software_label AS ?system_label)
}
ORDER BY ?software
''')
# The selections, Query 2's input: which domain elements of a class the
# cycle covers. With data entry, every software product entered, every
# requirement that a control implements, and every control that implements
# one; a requirement without a control gets no statement. With an existing
# domain ontology, a selection of its own.
files[DOMAIN + 'RQ-RSC-select_software.rq'] = q(PD + '''
SELECT ?row
WHERE {
  ?row a dom:SoftwareProduct .
}
ORDER BY ?row
''')
files[DOMAIN + 'RQ-RSC-select_requirements.rq'] = q(PD + '''
SELECT ?row
WHERE {
  ?row a dom:LegalRequirement .
  FILTER EXISTS { ?measure dom:implements ?row }
}
ORDER BY ?row
''')
files[DOMAIN + 'RQ-RSC-select_controls.rq'] = q(PD + '''
SELECT ?row
WHERE {
  ?row a dom:Control .
  FILTER EXISTS { ?row dom:implements ?legal }
}
ORDER BY ?row
''')
# The variables of the main branch of the audit, which Start registers a
# mechanism for (the spec's `instantiation` says the element and the class).
files[DOMAIN + 'RQ-RSC-audit_variables.rq'] = q(PD + '''
SELECT ?variable
WHERE {
  ?exam a dom:Audit ;
    dom:code ?audit ;
    dom:mainVariable ?variable .
  FILTER(BOUND(?audit))
}
ORDER BY ?variable
''')
files[DOMAIN + 'RQ-RSC-audit_people.rq'] = q(PD + '''PREFIX gsnaug: <https://w3id.org/OntoGSN/augmentation#>

SELECT ?agent ?agent_name ?role ?responsibility
WHERE {
  ?agent a dom:Person ;
    rdfs:label ?agent_name ;
    dom:role ?role .
  FILTER(?role IN ("Compliance Officer", "Auditor"))
  BIND(IF(?role = "Auditor", gsnaug:reviewedBy, gsnaug:ownedBy) AS ?responsibility)
}
ORDER BY ?agent
''')
files[DOMAIN + 'RQ-RSC-developers.rq'] = q(PD + '''PREFIX gsnaug: <https://w3id.org/OntoGSN/augmentation#>

SELECT ?agent ?agent_name ?role ?responsibility
WHERE {
  ?agent a dom:Person ;
    rdfs:label ?agent_name ;
    dom:develops ?product .
  ?product dom:code ?software .
  FILTER(BOUND(?software))
  BIND("Developer" AS ?role)
  BIND(gsnaug:ownedBy AS ?responsibility)
}
ORDER BY ?agent
''')
files[DOMAIN + 'RQ-RSC-responsible_person.rq'] = q(PD + '''
SELECT ?agent ?agent_name ?owner_role
WHERE {
  ?procedure dom:hasResponsiblePerson ?agent .
  FILTER(BOUND(?procedure))
  ?agent rdfs:label ?agent_name .
  OPTIONAL { ?agent dom:role ?role }
  BIND(COALESCE(?role, "Process/Software Owner") AS ?owner_role)
}
ORDER BY ?agent
''')
files[DOMAIN + 'RQ-RSC-stores.rq'] = q(PD + '''
SELECT ?store ?store_label
WHERE {
  ?store a dom:StorageSystem ;
    rdfs:label ?store_label .
}
ORDER BY ?store_label
''')
files[DOMAIN + 'RQ-RSC-systems.rq'] = q(PD + '''
SELECT ?source ?source_label
WHERE {
  ?source a dom:SoftwareProduct ;
    rdfs:label ?source_label .
}
ORDER BY ?source_label
''')
# The data references of a run that is drawn as a case (the builder of the OntoGSN Workbench,
# the spec's `domain.draw`): for each copy of the case, the facts that its
# keys name, as (placeholder, fact). The fact is the IRI that the run's
# domain entry came from (dom:source, written by the loader). A copy with a
# software, a control, a test or an evidence key gets the entry of that
# identifier. A copy of a control claim, with no evidence key, also gets the
# requirements that its control implements and the procedures that apply the
# control to its software, as the hub's instantiation collects them. The
# read runs over the case and the domain together.
def _keyed(key, cls):
    return '''  {
''' + RULE.read_key('?copy', key, '?code') + '''    ?entry a dom:%(c)s ;
      dom:code ?entryCode ;
      dom:source ?item .
    FILTER(STR(?entryCode) = STR(?code))
    BIND("%(k)s" AS ?placeholder)
  }
''' % {'k': key, 'c': cls}


CONTROL_CLAIM = RULE.read_key('?copy', 'software') + RULE.read_key('?copy', 'control') + '''    FILTER NOT EXISTS { ?anyEvidence gsn:attachedTo ?copy ; rdfs:label "<evidence>" }
    ?measure a dom:Control ;
      dom:code ?controlCode .
    FILTER(STR(?controlCode) = STR(?control))
'''
files[DOMAIN + 'RQ-RSC-references.rq'] = q(PD + '''PREFIX gsn: <https://w3id.org/OntoGSN/ontology#>
PREFIX schema: <http://schema.org/>
SELECT DISTINCT ?copy ?placeholder ?item
WHERE {
''' + '  UNION\n'.join(_keyed(k, c) for k, c in (('software', 'SoftwareProduct'), ('control', 'Control'),
                                                 ('test', 'Test'), ('evidence', 'EvidenceFile'))) + '''  UNION
  {
''' + CONTROL_CLAIM + '''    ?measure dom:implements ?legal .
    ?legal dom:source ?item .
    BIND("requirement" AS ?placeholder)
  }
  UNION
  {
''' + CONTROL_CLAIM + '''    ?procedure dom:applies ?measure ;
      dom:controls ?product ;
      dom:source ?item .
    ?product dom:code ?productCode .
    FILTER(STR(?productCode) = STR(?software))
    BIND("procedure" AS ?placeholder)
  }
}
ORDER BY ?placeholder ?item ?copy
''')
# Every entry, with its identifier and its words: a requirement's words are
# its text.
files[DOMAIN + 'RQ-RSC-entries.rq'] = q(PD + '''
SELECT ?entry ?class ?code ?label
WHERE {
  ?entry a ?class .
  OPTIONAL { ?entry dom:code ?code }
  OPTIONAL { ?entry rdfs:label ?name }
  OPTIONAL { ?entry dom:text ?text }
  BIND(COALESCE(?name, ?text) AS ?label)
  FILTER(STRSTARTS(STR(?class), STR(dom:)))
}
ORDER BY ?class ?code
''')

# A write builds the IRI of a domain entry as the data entry does
# (`keys.refer.domain` of the spec): each prefix must be one of the entries.
for _key, _prefix in RULE.domain.items():
    assert any('"%s"' % _prefix in text for name, text in files.items()
               if name.startswith(DOMAIN + 'WQ-RSC-enter_')), \
        'keys.refer.domain names %s for %s, which no data entry query uses' % (_prefix, _key)

# The registration of a mechanism writes the text of its query and of its
# selection into the graph of a run (`instantiation` of the spec). So these
# queries keep their text: another text is another graph at the end of a run.
# Every other query gets the flags of REPLACE.
STATED = {part[kind] for part in SPEC['instantiation'].values() for kind in ('mechanism', 'select') if part.get(kind)}
assert STATED <= set(files), 'the spec names a mechanism or a selection that this script does not write'
for _name in files:
    if _name not in STATED:
        dict.__setitem__(files, _name, flags(files[_name]))


def main(argv=None):
    ap = argparse.ArgumentParser(description='Write the queries of the software auditing process.')
    ap.add_argument('--check', action='store_true', help='say which files differ, write nothing')
    ap.add_argument('--out', default=os.path.join(ROOT, 'process'), help='the folder to write (default: process/)')
    ap.add_argument('--where', metavar='FILE', help='say which line of this script defines the file, write nothing')
    a = ap.parse_args(argv)
    here = os.path.relpath(os.path.abspath(__file__), ROOT).replace(os.sep, '/')
    if a.where:
        name = a.where.replace(os.sep, '/')
        found = [n for n in files if n == name or n.endswith('/' + name)]
        if not found:
            print('%s is not written by this script' % a.where)
            return 1
        for n in found:
            print('%s: %s:%d' % (n, here, files.line[n]))
        return 0
    on_disk = set()
    for sub in ('', AUG, DOMAIN):
        folder = os.path.join(a.out, sub)
        if os.path.isdir(folder):
            on_disk |= {sub + n for n in os.listdir(folder) if n.endswith('.rq')}
    differ = []
    for name, text in files.items():
        path = os.path.join(a.out, name)
        old = open(path, encoding='utf-8').read() if name in on_disk else None
        if old != text:
            differ.append(name)
            if not a.check:
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, 'w', encoding='utf-8', newline='\n') as fh:
                    fh.write(text)
    stale = sorted(on_disk - set(files))
    if a.check:
        for name in differ:
            print('differs: %s (%s:%d)' % (name, here, files.line[name]))
        for name in stale:
            print('not written by this script: %s' % name)
        print('%d queries, %d differ, %d not written by this script' % (len(files), len(differ), len(stale)))
        return 1 if differ or stale else 0
    print('wrote %d of %d queries to %s' % (len(differ), len(files), a.out))
    for name in stale:
        print('not written by this script: %s' % name)
    return 0


if __name__ == '__main__':
    sys.exit(main())
