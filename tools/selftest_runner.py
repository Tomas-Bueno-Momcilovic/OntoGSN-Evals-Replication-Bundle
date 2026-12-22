#!/usr/bin/env python3
"""Selftest for the runner of the auditing process (tools/ac/runner.py).

Runs one invented audit cycle in a throwaway root, from the simulated data
entry to its end: the happy path for one control, an evidence revision, a
clarification, a resolution and a fail end for missing evidence. A second
cycle takes every other path, so that every box and arrow of the drawing
runs. It checks the identifiers the runner makes, which arrows the reads
opened, what the Augmentation's queries and rules wrote (who holds an ask,
what replaces what, what is archived and defeated), the competency reads,
the shapes, and that the run replays from its log. Every name in it is made
up. Nothing outside the throwaway root changes.

    python tools/selftest_runner.py
"""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)

import rdflib  # noqa: E402

from ac import rules as rulebook  # noqa: E402
from ac import runner  # noqa: E402
from ac.sparql_order import greedy_order  # noqa: E402

PASS = FAIL = 0
GSN = rdflib.Namespace('https://w3id.org/OntoGSN/ontology#')
GA = rdflib.Namespace('https://w3id.org/OntoGSN/augmentation#')
DOM = rdflib.Namespace('https://w3id.org/OntoGSN/example/audit-domain#')
NS = rdflib.Namespace('https://w3id.org/OntoGSN/example/audit-domain/2025#')
SI = rdflib.URIRef('http://schema.org/identifier')
SH = rdflib.Namespace('http://www.w3.org/ns/shacl#')
AUD = rdflib.Namespace('https://w3id.org/OntoGSN/example/rsc-audit#')
PROV = rdflib.Namespace('http://www.w3.org/ns/prov#')
STORE = str(NS.Store_Store1)


def ok(cond, label):
    global PASS, FAIL
    if cond:
        PASS += 1
        print('  ok    %s' % label)
    else:
        FAIL += 1
        print('  FAIL  %s' % label)


def refused(fn, *args, **kw):
    try:
        fn(*args, **kw)
    except runner.RunError as exc:
        return str(exc)
    return None


TMP = tempfile.mkdtemp(prefix='hubrun-')
try:
    print('Identifiers')
    ok(runner.identifier_of('Quillmark 30') == 'Quillmark30' and runner.identifier_of('Pay-Desk (new)') == 'PayDesknew'
       and runner.identifier_of('Söhne & Co.') == 'SohneCo' and runner.identifier_of('!!') == '',
       'an identifier is the label without spaces, accents or signs')
    ok(runner.labels_of('Ledger, Portal\nKiosk\n\nLedger') == ['Ledger', 'Portal', 'Kiosk'],
       'labels come one per line or between commas, each once')

    print('\nA run, and its simulated data entry')
    run = runner.Run.create(TMP, '2025')
    ok(os.path.isfile(os.path.join(TMP, 'assurance', 'runs', '2025', 'steps.json')) and runner.list_runs(TMP) == ['2025'],
       'a new run is a folder of its own under assurance/runs/')
    ok(run.namespace == str(NS) and (rdflib.URIRef(str(NS).rstrip('#')), rdflib.RDF.type, rdflib.OWL.Ontology) in run.domain,
       "the run's domain is an ontology of its own, in a namespace named after the run")
    ok(refused(runner.Run.create, TMP, '2025') and refused(runner.Run.create, TMP, 'no good')
       and refused(runner.Run.create, TMP, 'X1', namespace='not an iri'),
       'a second run of the same name, a name that is no identifier, or a namespace that is no IRI, is refused')
    E = run.enter
    made = E('audit', {'audit_label': 'Something else', 'main': 'x'})
    ok(made[0]['audit'] == 'Audit1' and made[0]['audit_label'] == 'Regulatory Software Controls'
       and sorted(map(str, run.domain.objects(NS.Audit_Audit1, DOM.mainVariable))) == ['control', 'requirement', 'software']
       and sorted(map(str, run.domain.objects(NS.Audit_Audit1, DOM.sideVariable))) == ['issue', 'response']
       and sorted(map(str, run.domain.objects(NS.Audit_Audit1, DOM.stableVariable))) == ['cycle', 'evidence'],
       'the audit entry is fixed by the spec: Regulatory Software Controls and its template variables, whatever is sent')
    made = E('software', {'software_label': 'Ledger, Portal\nKiosk'})
    ok([r['software'] for r in made] == ['Ledger', 'Portal', 'Kiosk'],
       'one entry takes a list of labels, and each software product gets its identifier from its label')
    made = E('requirement', {'requirement_label': 'Access rights follow the need to know.',
                             'regulation': 'IT rules for banks'})
    ok(made[0]['requirement'] == 'Req1' and made[0]['regulation'] == 'Reg1',
       'a requirement gets the next number after its class prefix, and a new regulation is made with it')
    E('requirement', {'requirement_label': 'Changes are approved before release.', 'regulation': 'IT rules for banks'})
    ok((NS.Requirement_Req2, DOM.partOf, NS.Regulation_Reg1) in run.domain,
       'a regulation named again by its label is the one entered before')
    made = E('control', {'control_label': 'A1', 'requirement': 'Access rights follow the need to know.'})
    E('control', {'control_label': 'B1', 'requirement': 'Req2'})
    ok(made[0]['control'] == 'Ctrl1' and (NS.Control_Ctrl1, DOM.implements, NS.Requirement_Req1) in run.domain
       and (NS.Control_Ctrl2, DOM.implements, NS.Requirement_Req2) in run.domain,
       'a control names its requirement by the label or by the identifier')
    for name, role, sw in (('Cora Comply', 'Compliance Officer', ''), ('Abe Audit', 'Auditor', ''),
                           ('Dee Dev', 'Developer', 'Ledger'), ('Dan Dev', 'Developer', 'Portal'),
                           ('Olly Owner', 'Process/Software Owner', '')):
        E('person', {'person_name': name, 'role': role, 'software': sw})
    for control, sw in (('A1', 'Ledger'), ('A1', 'Portal'), ('B1', 'Ledger')):
        E('procedure', {'control': control, 'software': sw, 'person': 'Olly Owner'})
    E('store', {'store_label': 'Document store'})
    ok(len(run.entries()) == 18,
       "eighteen entries in the run's own domain, with the audit, the procedures and the regulation (%d)"
       % len(run.entries()))
    ok((NS.Person_DeeDev, DOM.role, rdflib.Literal('Developer')) in run.domain
       and list(run.domain.objects(NS.Person_DeeDev, DOM.develops)) == [NS.Software_Ledger]
       and not list(run.domain.objects(NS.Person_CoraComply, DOM.develops)),
       'a person gets the identifier from the name, plays a role, and develops the product named, or none')
    ok(refused(E, 'software', {'software_label': '!!'})
       and refused(E, 'software', {'software_label': 'Pay Desk, Pay-Desk'})
       and refused(E, 'software', {'software_label': 'Ledger'})
       and refused(E, 'procedure', {'control': 'A1', 'software': 'Nowhere', 'person': 'Olly Owner'})
       and refused(E, 'control', {'control_label': 'C1'})
       and refused(E, 'person', {'person_name': 'Nora Nobody'})
       and refused(E, 'nothing', {}),
       'a label with no letter, two labels with one identifier, an entry made already, a product nobody '
       'entered, a missing requirement or role, or an unknown kind are refused')
    E('evidence', {'link': 'https://example.org/reviews/ledger.xlsx', 'software': 'Ledger', 'control': 'A1',
                   'file_label': 'access-review-ledger.xlsx'})
    made = E('evidence', {'software': 'Portal', 'control': 'A1', 'upload': 'access review portal.xlsx'},
             files=[{'name': 'access review portal.xlsx', 'data': 'data:text/plain;base64,aW52ZW50ZWQ='}])
    ok(made[0]['file'] == 'File2' and made[0]['location'] == 'files/access_review_portal.xlsx'
       and open(os.path.join(run.dir, 'files', 'access_review_portal.xlsx')).read() == 'invented'
       and (NS.File_File1, DOM.location, rdflib.Literal('https://example.org/reviews/ledger.xlsx')) in run.domain,
       'evidence is a link or a file uploaded into the run, labelled by its file name')
    E('mechanism', {'mechanism_label': 'Export the access reviews', 'purpose': 'retrieval', 'automated': 'true',
                    'script': 'Export-Reviews.ps1'})
    E('mechanism', {'mechanism_label': 'Check a reviewer signed', 'purpose': 'check', 'software': 'Ledger'})

    def find(step, **keys):
        for t in run.open_tasks():
            if t['step'] == step and all(t['keys'].get(k) == v for k, v in keys.items()):
                return t['id']
        raise AssertionError('no open task %s %s; open: %s' % (step, keys, [(t['step'], t['keys']) for t in run.open_tasks()]))

    def at(step, **keys):
        return [t for t in run.open_tasks() if t['step'] == step and all(t['keys'].get(k) == v for k, v in keys.items())]

    def node(i):
        return next((s for s, o in run.graph.subject_objects(SI) if str(o) == i), None)

    print('\nStart, Interpret Law, Provide Interpreted Requirement, Define Control: the domain instantiates the case')
    ok(refused(run.do, find('start'), {'audit': 'Nowhere'}), 'Start refuses an audit nobody entered')
    run.do(find('start'))
    ok(not at('start') and at('interpret-law', cycle='2025', audit='Audit1'),
       'Start runs once, for the run\'s cycle, and Interpret Law waits')
    ok(str(run.graph.value(node('Audit1.G1'), GSN.statement)) == "<organization>'s system is compliant with the "
       'Regulatory Software Controls requirements.', 'the statements name the audit by its words, the ids by its identifier')
    refs = {str(run.graph.value(r, rdflib.RDFS.label)): r for r in run.graph.subjects(GA.instantiableWith, None)}
    mech = {k: run.graph.value(r, GA.instantiableWith) for k, r in refs.items()}
    defn = {k: run.graph.value(None, GA.implements, m) for k, m in mech.items()}
    ok(sorted(refs) == ['<control>', '<requirement>', '<software>']
       and run.graph.value(refs['<software>'], GSN.attachedTo) == node('<a>.<cy>.G1.1.<s>')
       and run.graph.value(refs['<control>'], GSN.attachedTo) == node('<a>.<cy>.G1.1.<s>.<ct>')
       and run.graph.value(refs['<requirement>'], GSN.attachedTo) == node('<a>.<cy>.C1.1.<ct>')
       and run.graph.value(mech['<software>'], GA.readsTerm) == DOM.SoftwareProduct
       and (defn['<software>'], rdflib.RDF.type, SH.SPARQLConstructExecutable) in run.graph
       and (defn['<requirement>'], rdflib.RDF.type, SH.SPARQLUpdateExecutable) in run.graph
       and 'CONSTRUCT {' in str(run.graph.value(defn['<control>'], SH.construct))
       and not any((m, rdflib.RDF.type, t) in run.graph for m in mech.values()
                   for t in (SH.SPARQLConstructExecutable, SH.SPARQLUpdateExecutable)),
       'Start registers one data reference per main-branch variable, instantiable with a mechanism '
       'whose query is a definition that implements it (Query 3)')
    fan = {'audit': 'Audit1', 'cycle': '2025'}
    ok(not run._rows(run._both(), 'domain/RQ-RSC-registered_controls.rq', fan),
       'before Provide Interpreted Requirement no control is registered in the cycle, though the domain holds two')
    run.do(find('interpret-law'))
    STATEMENT = node('Audit1.2025.C1.1.<ct>.Req1-statement')
    ok((refs['<requirement>'], GA.instantiatedWith, mech['<requirement>']) in run.graph
       and STATEMENT is not None
       and str(run.graph.value(STATEMENT, rdflib.RDFS.label)) == 'Access rights follow the need to know.'
       and (STATEMENT, PROV.wasDerivedFrom, NS.Requirement_Req1) in run.graph
       and (node('Audit1.2025.C1.1.<ct>'), GSN.refersTo, STATEMENT) in run.graph,
       'Interpret Law writes each legal statement as an artefact, through the mechanism registered for <requirement>')
    ok(len(at('provide-interpreted-requirement')) == 1,
       'Interpret Law fans out over the two legal requirements, which wait together for their controls')
    run.do(find('provide-interpreted-requirement'))
    ok((refs['<control>'], GA.instantiatedWith, mech['<control>']) in run.graph
       and (node('Audit1.2025.G1.1.<s>.Ctrl1'), GA.instantiatedFrom, NS.Control_Ctrl1) in run.graph
       and len(run._rows(run._both(), 'domain/RQ-RSC-registered_controls.rq', fan)) == 2
       and run.graph.value(node('Audit1.2025.G1.1.<s>.Ctrl1'), GSN.statement)
       == rdflib.Literal('<software> adequately implements A1.')
       and (node('Audit1.2025.C1.1.Ctrl1'), GSN.refersTo, STATEMENT) in run.graph
       and (node('Audit1.2025.G1.1.<s>.Ctrl1'), GA.requiredBy, NS.Regulation_Reg1) in run.graph,
       'Provide Interpreted Requirement instantiates one branch per control through the registered mechanism (Query 2, 4): '
       'its context refers to the legal statement, and the control goal answers to its regulation')
    ok(sorted(t['keys'].get('control') for t in at('define-control')) == ['Ctrl1', 'Ctrl2'],
       'one Define Control per control')
    for ctl in ('Ctrl1', 'Ctrl2'):
        run.do(find('define-control', control=ctl))
    controls = sorted((t['keys']['software'], t['keys']['control']) for t in at('define-control'))
    ok(controls == [('Ledger', 'Ctrl1'), ('Ledger', 'Ctrl2'), ('Portal', 'Ctrl1')],
       'Define Control fans out over the registered software with a procedure: not Kiosk (%s)' % controls)
    ok(node('Audit1.2025.G1.1.Kiosk') is not None
       and (node('Audit1.2025.G1.1'), GSN.supportedBy, node('Audit1.2025.G1.1.Kiosk')) in run.graph
       and not list(run.graph.objects(node('Audit1.2025.S1.1.Kiosk'), GSN.supportedBy)),
       'but every software entered gets its claim: Kiosk, with no control, stays undeveloped')
    ok(run.graph.value(node('Audit1.2025.G1.1.Ledger.Ctrl1'), GSN.statement) == rdflib.Literal('Ledger adequately implements A1.'),
       'the control goal names the product and the control the domain holds')
    ok((node('Audit1.2025.G1.1.Ledger'), GA.assures, NS.Software_Ledger) in run.graph
       and (node('Audit1.2025.G1.1.Ledger'), GA.ownedBy, NS.Person_DeeDev) in run.graph
       and (node('Audit1.2025.G1.1.Ledger.Ctrl1'), GA.ownedBy, NS.Person_OllyOwner) in run.graph
       and (node('Audit1.2025.G1.1.Ledger.Ctrl1'), GA.ownedBy, NS.Person_CoraComply) in run.graph
       and (node('Audit1.G1'), GA.reviewedBy, NS.Person_AbeAudit) in run.graph,
       'the people of the domain stand behind the claims: the developer, the responsible person, the Officer, the Auditor')
    ok(all(t['kind'] == 'choice' and [o['to'] for o in t['options']] == ['request-evidence', 'request-clarification-2']
           for t in at('define-control')),
       'after Define Control the Officer chooses: request evidence, or ask for a clarification')
    for sw, ctl in (('Ledger', 'Ctrl1'), ('Portal', 'Ctrl1'), ('Ledger', 'Ctrl2')):
        run.choose(find('define-control', software=sw, control=ctl), 'happy')
        run.do(find('request-evidence', software=sw, control=ctl))

    print('\nEvidence: retrieved, provided, checked three times')
    ITEMS = {('Ledger', 'Ctrl1'): ('Ev1', 'Access review Ledger'), ('Portal', 'Ctrl1'): ('Ev2', 'Access review Portal'),
             ('Ledger', 'Ctrl2'): ('Ev3', 'Release approvals Ledger')}
    for (sw, ctl), (ev, label) in ITEMS.items():
        tid = find('interpret-evidence-request', software=sw, control=ctl)
        run.do(tid, {'evidence_label': label})
        run.close(tid)
        run.choose(find('interpret-evidence-request', evidence=ev), 'retrieve-evidence')
    opts = [o['to'] for o in run.task(find('retrieve-evidence', evidence='Ev1')).get('options', [])] if \
        run.task(find('retrieve-evidence', evidence='Ev1'))['kind'] == 'choice' else None
    ok(opts is None, 'Retrieve Evidence is a box task first, for the items Ev1, Ev2, Ev3 the runner numbered')
    for ev in ('Ev1', 'Ev2', 'Ev3'):
        run.do(find('retrieve-evidence', evidence=ev),
               dict({'store': STORE}, **({'mechanism_label': 'Export the access reviews'} if ev == 'Ev1' else {})))
    retrieval = next(run.graph.objects(rdflib.URIRef('https://w3id.org/OntoGSN/example/rsc-audit#Access_review_Ledger'),
                                       GA.retrievedWith), None)
    ok(str(run.graph.value(retrieval, GA.script)) == 'Export-Reviews.ps1',
       'the mechanism picked brings its script to the artefact\'s retrieval')
    choice = run.task(find('retrieve-evidence', evidence='Ev1'))
    ok(choice['kind'] == 'choice' and sorted(o['to'] for o in choice['options'])
       == ['fail-missing-evidence', 'generate-evidence', 'provide-evidence', 'request-clarification-4'],
       'after Retrieve Evidence the developer chooses among four arrows')
    ok((rdflib.URIRef('https://w3id.org/OntoGSN/example/rsc-audit#Access_review_Ledger'), GA.storedIn, NS.Store_Store1) in run.graph,
       'the artefact is stored in the system chosen')
    for ev in ('Ev1', 'Ev2'):
        run.choose(find('retrieve-evidence', evidence=ev), 'provide-evidence')

    def deliver(ev, verdicts):
        for n, (prov, ver) in enumerate((('provide-evidence', 'check-1'), ('provide-evidence-2', 'check-2'),
                                         ('provide-evidence-3', 'check-3'))):
            if n >= len(verdicts):
                return
            run.do(find(prov, evidence=ev))
            run.do(find(ver, evidence=ev), {'correct': verdicts[n]})

    deliver('Ev1', ['true', 'true', 'true'])
    ok(at('check-control-compliance', software='Ledger', control='Ctrl1') and not at('request-revision-1'),
       'three correct verdicts lead Ev1 to Check Control Compliance, of its control')
    deliver('Ev2', ['true', 'false'])
    ok(at('request-revision-2', evidence='Ev2') and not at('provide-evidence-3', evidence='Ev2')
       and not at('request-revision-2', software='Portal', evidence=None),
       'an incorrect verdict leads Ev2, and only Ev2, into revision: the read of the case decides')

    print('\nA revision: relayed down to the developer, answered with new evidence')
    I1 = {'issue_label': 'Two reviews have no reviewer', 'at_fault': 'evidence'}
    ISSUE1 = 'Audit1.2025.G1.1.Portal.Ctrl1_Issue1'

    def held(i):
        return sorted(str(o).rsplit('#', 1)[-1] for o in run.graph.objects(node(i), GA.heldBy))

    holders = []
    out = run.do(find('request-revision-2', evidence='Ev2'), I1)
    ok(out[0]['issue'] == 'Issue1', 'the issue raised gets its identifier from the runner (%s)' % out[0].get('issue'))
    holders.append(held(ISSUE1))
    run.do(find('request-revision-1', evidence='Ev2', issue='Issue1'), I1)
    holders.append(held(ISSUE1))
    out = run.do(find('revise-evidence-generation', evidence='Ev2', issue='Issue1'),
                 {'response_label': 'Exported again, with reviewers'})
    holders.append(held(ISSUE1))
    ok(out[0].get('response') == 'Resp1', 'and so does the response, made with its words (%s)' % out[0].get('response'))
    ok(holders == [['Person_CoraComply'], ['Person_OllyOwner'], ['Person_DanDev']],
       'each lane that receives the ask holds it: the Officer, the owner, the developer of Portal (%s)' % holders)
    ok(at('generate-evidence', evidence='Ev2') and not at('revise-evidence-generation'),
       'the revision goes on to Generate Evidence, for the evidence item')
    run.do(find('generate-evidence', evidence='Ev2'), {'evidence_label': 'Access review Portal, with reviewers'})
    run.choose(find('generate-evidence', evidence='Ev2'), 'retrieve-evidence')
    run.do(find('retrieve-evidence', evidence='Ev2'), {'evidence_label': 'Access review Portal, with reviewers', 'store': STORE})
    run.choose(find('retrieve-evidence', evidence='Ev2'), 'provide-evidence')
    deliver('Ev2', ['true', 'true', 'true'])
    ok(len(at('check-control-compliance', software='Portal')) == 1,
       'after the revision one task checks the control of Portal, not one per issue or response')
    OLD, NEW = AUD['Access_review_Portal'], AUD['Access_review_Portal_with_reviewers']
    ok((NEW, GA.replaces, OLD) in run.graph and run.graph.value(OLD, PROV.invalidatedAtTime) is not None
       and list(run.graph.objects(node('Audit1.2025.Sn1.1.Portal.Ctrl1.Ev2'), GSN.refersTo)) == [NEW],
       'the revised artefact replaces the withdrawn one, which is out of use, and the solution refers to the new one')

    print('\nMissing evidence: a fail end')
    run.choose(find('retrieve-evidence', evidence='Ev3'), 'fail-missing-evidence')
    run.do(find('fail-missing-evidence', software='Ledger', control='Ctrl2'),
           {'issue_label': 'No release approvals exist for 2025'})
    ok(not at('fail-missing-evidence') and not [t for t in run.open_tasks() if t['keys'].get('control') == 'Ctrl2'],
       'the fail end leaves nothing open for the control')
    ok((node('Audit1.2025.G1.1.Ledger.Ctrl2-Issue2'), GA.issueOutcome, rdflib.Literal('infeasible')) in run.graph,
       'its issue, Issue2, ends as infeasible')
    ok((node('Audit1.2025.G1.1.Ledger.Ctrl2'), GSN.defeated, rdflib.Literal(True)) in run.graph
       and (node('Audit1.2025.G1.1.Ledger.Ctrl2-Issue2'), GSN.challenges, node('Audit1.2025.G1.1.Ledger.Ctrl2')) in run.graph,
       'resolve_issue_defeats: the resolve issue of the missing evidence challenges and defeats the control goal')
    ok([v.toPython() for v in run.graph.objects(node('Audit1.2025.Sn1.1.Ledger.Ctrl1.Ev1'), GSN['true'])] == [True],
       'truth_from_report: the conforming reports of the three checks make the solution of Ev1 true')

    print('\nA clarification the Auditor asks, answered by the developer')
    run.do(find('check-control-compliance', software='Ledger', control='Ctrl1'), {'compliant': 'true'})
    run.choose(find('check-control-compliance', software='Ledger', control='Ctrl1'), 'request-clarification-1')
    run.do(find('request-clarification-1', software='Ledger'), {'issue_label': 'Which accounts does the review cover?'})
    run.do(find('interpret-clarification-1', clarification='Clar1'))
    run.do(find('interpret-clarification-2', clarification='Clar1'), {'new_issue': 'true'})
    passed_on = [(str(run.graph.value(a, SI)), str(run.graph.value(b, SI)))
                 for a, b in run.graph.subject_objects(GA.supersedes)]
    ok(len(passed_on) == 1 and passed_on[0][0].startswith('Audit1.2025.J1.1.Ledger.')
       and run.graph.value(node(passed_on[0][1]), GA.issueOutcome) == rdflib.Literal('cannot answer')
       and held(passed_on[0][0]) == ['Person_OllyOwner'],
       'the Officer cannot answer: the question goes on to the owner as a new issue that supersedes '
       'the one asked (%s, held by %s)' % (passed_on, passed_on and held(passed_on[0][0])))
    run.do(find('generate-clarification-1', clarification='Clar1'), {'response_label': 'Every account, service accounts too'})
    answered = run.task(find('generate-clarification-1', clarification='Clar1'))
    ok(answered['kind'] == 'choice' and sorted(o['to'] for o in answered['options'])
       == ['interpret-clarification-2', 'revise-evidence-generation'],
       'the answer goes back up, or the developer finds the evidence incomplete')
    run.choose(answered['id'], 'interpret-clarification-2')
    run.do(find('interpret-clarification-2', clarification='Clar1'))
    run.do(find('interpret-clarification-1', clarification='Clar1'))
    run.do(find('request-clarification-1', clarification='Clar1'))
    back = run.task(find('request-clarification-1', clarification='Clar1'))
    ok(back['kind'] == 'choice' and 'check-control-compliance' in [o['to'] for o in back['options']]
       and 'interpret-clarification-1' not in [o['to'] for o in back['options']],
       'with the answer in, the Auditor goes back to Check Control Compliance or into revision; the question is no longer open')
    run.choose(back['id'], 'check-control-compliance')
    run.do(find('check-control-compliance', software='Ledger', control='Ctrl1'), {'compliant': 'true'})
    run.choose(find('check-control-compliance', software='Ledger', control='Ctrl1'), 'happy')

    print('\nA resolution: the control of Portal is not compliant')
    run.do(find('check-control-compliance', software='Portal'),
           {'compliant': 'false', 'issue_label': 'Merges need a second reviewer'})
    run.choose(find('check-control-compliance', software='Portal'), 'happy')
    run.do(find('generate-report-entry'))
    report = run.task(find('generate-report-entry'))
    ok(report['kind'] == 'choice' and sorted(o['to'] for o in report['options']) == ['end', 'request-resolution']
       and [o['items'] for o in report['options'] if o['to'] == 'request-resolution'][0][0]['issue'] == 'Issue5',
       'with a finding recorded, the Auditor ends the cycle or requests its resolution, for the issue Issue5')
    run.choose(report['id'], 'request-resolution')
    run.do(find('request-resolution', issue='Issue5'))
    run.do(find('interpret-resolution-request-1', issue='Issue5'))
    run.choose(find('interpret-resolution-request-1', issue='Issue5'), 'interpret-resolution-request-2')
    run.do(find('interpret-resolution-request-2', issue='Issue5'))
    run.choose(find('interpret-resolution-request-2', issue='Issue5'), 'implement-resolution')
    run.do(find('implement-resolution', issue='Issue5'), {'response_label': 'A second reviewer is now required'})
    impl = run.task(find('implement-resolution', issue='Issue5'))
    ok(impl['kind'] == 'choice' and sorted(o['to'] for o in impl['options']) == ['fail-cannot-resolve', 'generate-evidence'],
       'after Implement Resolution: new evidence, or it cannot be resolved')
    PORTAL = node('Audit1.2025.G1.1.Portal.Ctrl1')
    ARCHIVE = node('Audit1.2025.G1.1.Portal.Ctrl1-Issue5')
    ok(ARCHIVE is not None and (PORTAL, PROV.wasRevisionOf, ARCHIVE) in run.graph
       and list(run.graph.objects(node('Audit1.2025.G1.1.Portal.Ctrl1_Issue5'), GA.raisedAgainst)) == [ARCHIVE]
       and not list(run.graph.objects(PORTAL, GSN.defeated)),
       'Implement Resolution archives the control goal as it was: the issue now stands against the copy, '
       'and the control goal is not defeated')
    run.choose(impl['id'], 'generate-evidence')
    ok(at('generate-evidence', evidence='Ev2') and not at('generate-evidence', evidence=None),
       'the resolution asks for new evidence for Ev2, the item of the control')
    run.do(find('generate-evidence', evidence='Ev2'), {'evidence_label': 'Access review Portal, two reviewers'})
    run.choose(find('generate-evidence', evidence='Ev2'), 'retrieve-evidence')
    run.do(find('retrieve-evidence', evidence='Ev2'), {'evidence_label': 'Access review Portal, two reviewers', 'store': STORE})
    run.choose(find('retrieve-evidence', evidence='Ev2'), 'provide-evidence')
    deliver('Ev2', ['true', 'true', 'true'])
    run.do(find('check-control-compliance', software='Portal'), {'compliant': 'true'})
    run.choose(find('check-control-compliance', software='Portal'), 'happy')
    run.do(find('generate-report-entry'))
    ok(at('end') and not at('generate-report-entry'),
       'with the issue resolved, nothing is open: the report leads straight to End')
    run.do(find('end'))
    ok(not run.open_tasks(), 'at End no task is open (%s)' % [(t['step'], t['keys']) for t in run.open_tasks()])
    entries = {str(o) for s in run.graph.subjects(GA.partOf, rdflib.URIRef('https://w3id.org/OntoGSN/example/rsc-audit#Arg_Audit_Audit1-2025-report'))
               for o in run.graph.objects(s, rdflib.URIRef('http://schema.org/description'))}
    ok(entries == {'compliant', 'not compliant'}, 'the report lists A1 on Ledger and Portal compliant, B1 on Ledger not (%s)' % entries)

    print('\nThe rest of the drawing: a second cycle, one software product per path')
    rest = runner.Run.create(TMP, '2026')
    R = rest.enter
    R('audit', {})
    SW = ['Alpha', 'Beta', 'Gamma', 'Delta', 'Epsilon', 'Zeta', 'Eta', 'Theta', 'Iota', 'Kappa']
    R('software', {'software_label': ', '.join(SW)})
    R('requirement', {'requirement_label': 'Changes are reviewed before release.'})
    R('requirement', {'requirement_label': 'Logs are kept for ten years.'})
    R('control', {'control_label': 'C1', 'requirement': 'Req1'})
    R('person', {'person_name': 'Olly Owner', 'role': 'Process/Software Owner'})
    R('person', {'person_name': 'Cleo Comply', 'role': 'Compliance Officer'})
    R('person', {'person_name': 'Abel Audit', 'role': 'Auditor'})
    for sw in SW:
        R('person', {'person_name': 'Dev ' + sw, 'role': 'Developer', 'software': sw})
    for sw in SW:
        R('procedure', {'control': 'C1', 'software': sw, 'person': 'Olly Owner'})
    R('store', {'store_label': 'Archive'})
    ARCHIVE = str(rdflib.Namespace(rest.namespace).Store_Store1)

    def rtasks(step, **keys):
        return [t for t in rest.open_tasks() if t['step'] == step and all(t['keys'].get(k) == v for k, v in keys.items())]

    def rfind(step, **keys):
        found = rtasks(step, **keys)
        if not found:
            raise AssertionError('no open task %s %s; open: %s' % (step, keys, sorted(
                {(t['step'], t['keys'].get('software')) for t in rest.open_tasks()})))
        return found[0]['id']

    def ropen(sw):
        return sorted(t['step'] for t in rest.open_tasks() if t['keys'].get('software') == sw)

    def to_evidence(sw, label):
        rest.choose(rfind('define-control', software=sw), 'request-evidence')
        rest.do(rfind('request-evidence', software=sw))
        tid = rfind('interpret-evidence-request', software=sw)
        ev = rest.do(tid, {'evidence_label': label})[0]['evidence']
        rest.close(tid)
        return ev

    def rprovide(sw, verdicts):
        ev = to_evidence(sw, 'Release reviews ' + sw)
        rest.choose(rfind('interpret-evidence-request', evidence=ev), 'retrieve-evidence')
        rest.do(rfind('retrieve-evidence', evidence=ev), {'store': ARCHIVE})
        rest.choose(rfind('retrieve-evidence', evidence=ev), 'provide-evidence')
        for n, verdict in enumerate(verdicts):
            rest.do(rfind(('provide-evidence', 'provide-evidence-2', 'provide-evidence-3')[n], evidence=ev))
            rest.do(rfind(('check-1', 'check-2', 'check-3')[n], evidence=ev), {'correct': verdict})
        return ev

    for step in ('start', 'interpret-law', 'provide-interpreted-requirement'):
        rest.do(rfind(step))
    ok(not [t for t in rest.state['tasks'] if t['keys'].get('control') == 'Ctrl2'],
       'a requirement no control implements gets no branch: the selection leaves it out')
    rest.do(rfind('define-control', control='Ctrl1'))
    ok(len(rtasks('define-control')) == 10, 'Define Control fans out over the ten registered products')

    # Alpha: every question that comes back to its box, generation, automation.
    rest.choose(rfind('define-control', software='Alpha'), 'request-clarification-2')
    rest.do(rfind('request-clarification-2', software='Alpha'), {'issue_label': 'Which branches does C1 cover?'})
    rest.do(rfind('generate-clarification-2', software='Alpha'), {'response_label': 'The main branch only.'})
    ok(ropen('Alpha') == ['define-control'], 'a question about the control comes back to Define Control')
    rest.do(rfind('define-control', software='Alpha'))
    ev = to_evidence('Alpha', 'Release reviews Alpha')
    rest.choose(rfind('interpret-evidence-request', evidence=ev), 'request-clarification-3')
    rest.do(rfind('request-clarification-3', software='Alpha'), {'issue_label': 'Which releases count?'})
    rest.do(rfind('generate-clarification-3', software='Alpha'), {'response_label': 'The releases of 2026.'})
    ok(rtasks('interpret-evidence-request', software='Alpha', evidence=ev),
       'a question about the request comes back to Interpret Evidence Request, for the same evidence item')
    tid = rfind('interpret-evidence-request', software='Alpha')
    rest.do(tid, {'evidence_label': 'Release reviews Alpha, 2026'})
    rest.close(tid)
    rest.choose(rfind('interpret-evidence-request', evidence=ev), 'retrieve-evidence')
    rest.do(rfind('retrieve-evidence', evidence=ev), {'store': ARCHIVE})
    rest.choose(rfind('retrieve-evidence', evidence=ev), 'request-clarification-4')
    rest.do(rfind('request-clarification-4', software='Alpha'), {'issue_label': 'Which store holds the reviews?'})
    rest.do(rfind('generate-clarification-4', software='Alpha'), {'response_label': 'The archive.'})
    ok(rtasks('retrieve-evidence', evidence=ev), 'a question about the retrieval comes back to Retrieve Evidence, for the same item')
    rest.do(rfind('retrieve-evidence', evidence=ev), {'store': ARCHIVE})
    rest.choose(rfind('retrieve-evidence', evidence=ev), 'generate-evidence')
    rest.do(rfind('generate-evidence', evidence=ev), {'evidence_label': 'Release reviews Alpha, generated'})
    rest.choose(rfind('generate-evidence', evidence=ev), 'automate-evidence-generation')
    ok(refused(rest.do, rfind('automate-evidence-generation', evidence=ev), {}),
       'a box run without a value every one of its queries needs is refused: Automate Evidence Generation needs its script')
    rest.do(rfind('automate-evidence-generation', evidence=ev), {'script': 'Export-Reviews.ps1'})
    rest.do(rfind('generate-evidence', evidence=ev), {'evidence_label': 'Release reviews Alpha, generated'})
    rest.choose(rfind('generate-evidence', evidence=ev), 'retrieve-evidence')
    rest.do(rfind('retrieve-evidence', evidence=ev), {'store': ARCHIVE})
    rest.choose(rfind('retrieve-evidence', evidence=ev), 'provide-evidence')
    rest.do(rfind('provide-evidence', evidence=ev))
    rest.do(rfind('check-1', evidence=ev), {'correct': 'false'})
    ok(rtasks('request-revision-1', evidence=ev), 'automated generation goes on to the check, and a failed first one into revision')

    # Beta and Gamma: who cannot answer passes the question on.
    ev = to_evidence('Beta', 'Release reviews Beta')
    rest.choose(rfind('interpret-evidence-request', evidence=ev), 'request-clarification-3')
    rest.do(rfind('request-clarification-3', software='Beta'), {'issue_label': 'Which reviews?'})
    rest.do(rfind('generate-clarification-3', software='Beta'), {'new_issue': 'true'})
    ok(ropen('Beta') == ['request-clarification-2'], 'the Officer cannot answer: the question goes on to the Define Control request')
    rest.do(rfind('request-clarification-2', software='Beta'))
    rest.do(rfind('generate-clarification-2', software='Beta'), {'response_label': 'All reviews of 2026.'})
    ev = to_evidence('Gamma', 'Release reviews Gamma')
    rest.choose(rfind('interpret-evidence-request', evidence=ev), 'retrieve-evidence')
    rest.do(rfind('retrieve-evidence', evidence=ev), {'store': ARCHIVE})
    rest.choose(rfind('retrieve-evidence', evidence=ev), 'request-clarification-4')
    rest.do(rfind('request-clarification-4', software='Gamma'), {'issue_label': 'Where are the reviews kept?'})
    rest.do(rfind('generate-clarification-4', software='Gamma'), {'new_issue': 'true'})
    ok(ropen('Gamma') == ['request-clarification-3'], 'the Owner cannot answer: the question goes on to the evidence request')
    rest.do(rfind('request-clarification-3', software='Gamma'))
    rest.do(rfind('generate-clarification-3', software='Gamma'), {'response_label': 'In the archive.'})

    # Delta and Epsilon: the third check fails.
    ev = rprovide('Delta', ['true', 'true', 'false'])
    rest.do(rfind('request-revision-3', evidence=ev), {'issue_label': 'A review is unsigned', 'at_fault': 'evidence'})
    ok(ropen('Delta') == ['request-revision-2'], 'the evidence at fault: the Auditor relays the revision down')
    ev = rprovide('Epsilon', ['true', 'true', 'false'])
    rest.do(rfind('request-revision-3', evidence=ev), {'issue_label': 'The control misses hotfixes', 'at_fault': 'claim'})
    ok(ropen('Epsilon') == ['revise-controls']
       and 'issue' not in [f['name'] for f in rest.form(rest.task(rfind('revise-controls', software='Epsilon')))],
       'the claim at fault: Revise Controls, for the control issue just raised')
    rest.do(rfind('revise-controls', software='Epsilon'), {'response_label': 'Hotfixes are reviewed too'})
    ok(ropen('Epsilon') == ['request-evidence'], 'revised controls ask for evidence again')

    # Zeta and Eta: an answer that leads into a revision.
    def ask_auditor(sw):
        rprovide(sw, ['true', 'true', 'true'])
        rest.do(rfind('check-control-compliance', software=sw), {'compliant': 'true'})
        rest.choose(rfind('check-control-compliance', software=sw), 'request-clarification-1')
        rest.do(rfind('request-clarification-1', software=sw), {'issue_label': 'Which releases are in scope?'})
        rest.do(rfind('interpret-clarification-1', software=sw))
        rest.do(rfind('interpret-clarification-2', software=sw))
        rest.do(rfind('generate-clarification-1', software=sw), {'response_label': 'The releases of 2026.'})

    ask_auditor('Zeta')
    rest.choose(rfind('generate-clarification-1', software='Zeta'), 'interpret-clarification-2')
    rest.do(rfind('interpret-clarification-2', software='Zeta'))
    rest.do(rfind('interpret-clarification-1', software='Zeta'))
    rest.do(rfind('request-clarification-1', software='Zeta'))
    rest.choose(rfind('request-clarification-1', software='Zeta'), 'request-revision-3')
    item = rest.task(rfind('request-revision-3', software='Zeta'))['item']
    ok('issue' not in item and 'clarification' not in item and set(item['with']) == {'superseded', 'clarification'},
       'the answered question goes into the revision as what its issue supersedes, not as its issue')
    out = rest.do(rfind('request-revision-3', software='Zeta'), {'issue_label': 'A release has no review', 'at_fault': 'evidence'})
    ok(ropen('Zeta') == ['request-revision-2'] and 'clarification' not in out[0],
       'the answer reveals a defect: a new issue, relayed down')
    ask_auditor('Eta')
    rest.choose(rfind('generate-clarification-1', software='Eta'), 'revise-evidence-generation')
    rest.do(rfind('revise-evidence-generation', software='Eta'),
            {'issue_label': 'The export leaves out hotfixes', 'at_fault': 'evidence', 'response_label': 'Exported again'})
    ok(ropen('Eta') == ['generate-evidence'], 'answering, the developer finds the evidence incomplete and revises it')

    # Theta, Iota, Kappa: a resolution that cannot be made.
    for sw in ('Theta', 'Iota', 'Kappa'):
        rprovide(sw, ['true', 'true', 'true'])
        rest.do(rfind('check-control-compliance', software=sw), {'compliant': 'false', 'issue_label': sw + ' misses a reviewer'})
        if rtasks('check-control-compliance', software=sw):
            rest.choose(rfind('check-control-compliance', software=sw), 'happy')
    rest.do(rfind('generate-report-entry'))
    rest.choose(rfind('generate-report-entry'), 'request-resolution')
    for sw in ('Theta', 'Iota', 'Kappa'):
        rest.do(rfind('request-resolution', software=sw))
        rest.do(rfind('interpret-resolution-request-1', software=sw))
    rest.choose(rfind('interpret-resolution-request-1', software='Theta'), 'fail-cannot-resolve')
    rest.do(rfind('fail-cannot-resolve', software='Theta'), {'outcome': 'declined'})
    for sw in ('Iota', 'Kappa'):
        rest.choose(rfind('interpret-resolution-request-1', software=sw), 'interpret-resolution-request-2')
        rest.do(rfind('interpret-resolution-request-2', software=sw))
    rest.choose(rfind('interpret-resolution-request-2', software='Iota'), 'fail-cannot-resolve')
    rest.do(rfind('fail-cannot-resolve', software='Iota'), {'outcome': 'declined'})
    rest.choose(rfind('interpret-resolution-request-2', software='Kappa'), 'implement-resolution')
    rest.do(rfind('implement-resolution', software='Kappa'), {'response_label': 'No second reviewer can be found'})
    rest.choose(rfind('implement-resolution', software='Kappa'), 'fail-cannot-resolve')
    rest.do(rfind('fail-cannot-resolve', software='Kappa'), {'outcome': 'infeasible'})
    ok(not ropen('Theta') and not ropen('Iota') and not ropen('Kappa'),
       'a resolution the Officer or the Owner declines, or that is infeasible, ends in Fail: Cannot Resolve')

    passed = sorted(str(rest.graph.value(a, SI)) for a in rest.graph.subjects(GA.supersedes, None))
    ok(any('.Beta.' in i for i in passed) and any('.Gamma.' in i for i in passed),
       'the escalations of Beta and Gamma each leave an issue that supersedes the question asked (%s)' % passed)
    declined = sorted(str(rest.graph.value(i, SI)) for i in rest.graph.subjects(GA.issueOutcome, rdflib.Literal('declined')))
    ok(len(declined) == 2 and '.Iota.' in declined[0] and '.Theta.' in declined[1],
       'the resolutions that the Officer and the Owner declined leave their issues, ended as declined (%s)' % declined)

    print('\nThe whole drawing')
    runs = (run, rest)
    ran = {e['step'] for r in runs for e in r.state['log'] if e['do'] == 'run'}
    taken = {t['from'] for r in runs for t in r.state['tasks'] if t.get('from')} | \
            {t['chose'] for r in runs for t in r.state['tasks'] if t.get('chose')}
    arrows = {s['step'] for s in run.flow.data['steps'] if 'transfer' in s}
    ok(not set(run.flow.boxes) - ran, 'every box of the drawing runs (not: %s)' % ', '.join(sorted(set(run.flow.boxes) - ran)))
    ok(not arrows - taken, 'every arrow of the drawing is taken (not: %s)' % ', '.join(sorted(arrows - taken)))

    print('\nThe OntoGSN rules, as SPARQL and as SWRL')
    chosen = run.flow.selection()
    ok(chosen and [r.id for r in run.flow.rules('sparql')] == chosen == [r.id for r in run.flow.rules('swrl')]
       and {r.engine for r in run.flow.rules('swrl')} == {'swrl'},
       'every rule the spec selects has both twins, SPARQL and SWRL (%d rules)' % len(chosen))
    ok(rulebook.sparql_rules() and set(rulebook.sparql_rules()) == set(rulebook.swrl_rules()),
       'every rule of OntoGSN has both twins (%d)' % len(rulebook.sparql_rules()))
    fired = {k for r in runs for e in r.state['log'] for k, v in (e.get('rules') or {}).items() if v['added'] or v['removed']}
    ran_rules = {k for r in runs for e in r.state['log'] for k in (e.get('rules') or {})}
    boxes = [e for r in runs for e in r.state['log'] if e['do'] == 'run']
    quiet = [e['step'] for e in boxes if not e.get('rules')]
    ok(run.engine == 'sparql' and ran_rules == set(chosen)
       and {'RL-AUG-resolve_issue_defeats_goal', 'RL-GSN-solution_propagation_true', 'RL-GSN-solution_propagation_false', 'RL-GSN-defeated_invalidation', 'RL-GSN-challenge_doubt', 'RL-GSN-defeater_declaration'} <= fired
       and boxes and not quiet,
       'after every box, all the selected rules run, whatever the box wrote (%d boxes, fired: %s)'
       % (len(boxes), ', '.join(sorted(fired))))
    rounds = [e for e in boxes if e.get('derived')]
    ok(len(rounds) == len(boxes)
       and all(len(e['rules']) == len(chosen) and {s['runs'] for s in e['rules'].values()} == {e['derived']['rounds']}
               and e['derived']['rounds'] >= 1 for e in rounds)
       and all(e['derived']['added'] or e['derived']['removed'] for e in rounds if e['derived']['rounds'] > 1)
       and any(e['derived']['rounds'] == 1 for e in rounds),
       'a round runs every selected rule once, and the last round of a box changes nothing: a box whose rules '
       'derive nothing has one round (at most %d rounds)' % max(e['derived']['rounds'] for e in rounds))
    toy = '''@prefix gsn: <https://w3id.org/OntoGSN/ontology#> . @prefix ex: <urn:ex:> .
@prefix gsnaug: <https://w3id.org/OntoGSN/augmentation#> .
ex:G a gsn:Goal ; gsn:supportedBy ex:S1 . ex:S1 a gsn:Solution ; gsn:true true .
ex:H a gsn:Goal ; gsn:supportedBy ex:S2 , ex:S3 . ex:S2 a gsn:Solution ; gsn:true true .
ex:S3 a gsn:Solution ; gsn:true false .
ex:I a gsnaug:Issue ; gsnaug:issueType gsnaug:revise ; gsnaug:raisedAgainst ex:G .'''
    seen = {}
    ex = rdflib.Namespace('urn:ex:')
    absent = None
    for engine in rulebook.ENGINES:
        tg = rdflib.Graph()
        tg.parse(data=toy, format='turtle')
        try:
            stats = rulebook.apply(tg, rulebook.select(['RL-AUG-revise_issue_challenges_goal', 'RL-GSN-solution_propagation_true', 'RL-GSN-solution_propagation_false', 'RL-GSN-challenge_doubt', 'RL-GSN-defeater_declaration'], engine), counts=True)
        except rulebook.RuleError as exc:
            # The SWRL twins run in a reasoner, which needs a JDK.
            if engine != 'swrl':
                raise
            absent = str(exc)
            continue
        seen[engine] = ({str(o) for o in tg.objects(ex.G, GSN['true'])}, {str(o) for o in tg.objects(ex.H, GSN['true'])},
                        (ex.G, GSN.inDoubt, rdflib.Literal(True)) in tg, (ex.I, GSN.challenges, ex.G) in tg,
                        sum(v['removed'] for v in stats.values()))
    if absent:
        print('  --  the SWRL twins are not tested: %s' % absent[:300])
        ok(seen['sparql'][:4] == ({'true'}, {'false'}, True, True),
           'the SPARQL twins: a true solution makes its claim true, one false solution makes its claim false, '
           'a revise issue challenges, and the claim it challenges is in doubt')
    else:
        ok(seen['sparql'][0] == seen['swrl'][0] == {'true'} and seen['sparql'][2:4] == seen['swrl'][2:4] == (True, True),
           'the twins agree where the case agrees: a true solution makes its claim true, a revise issue challenges, '
           'and the claim it challenges is in doubt')
        ok(seen['sparql'][1] == {'false'} and seen['swrl'][1] == {'true', 'false'} and seen['swrl'][4] == 0,
           'they differ where SWRL cannot say "no other": with one solution false, SPARQL makes the claim false, '
           'the reasoner makes it both, and the reasoner removes nothing')
    # The loop of the SPARQL twins: every rule in each round, and one
    # comparison of the graph per round, or one per rule with `counts`.
    picked = rulebook.select(['RL-AUG-revise_issue_challenges_goal', 'RL-GSN-solution_propagation_true', 'RL-GSN-solution_propagation_false', 'RL-GSN-challenge_doubt', 'RL-GSN-defeater_declaration'], 'sparql')
    forms = {}
    for counts in (False, True):
        tg = rdflib.Graph()
        tg.parse(data=toy, format='turtle')
        forms[counts] = (rulebook.apply(tg, picked, counts=counts), set(tg))
    plain, counted = forms[False][0], forms[True][0]
    ok(forms[False][1] == forms[True][1] and plain.rounds == counted.rounds >= 2
       and set(plain) == set(counted) == {r.id for r in picked}
       and all(s['runs'] == plain.rounds for s in list(plain.values()) + list(counted.values())),
       'the rules run in rounds: every rule once per round, until a round changes nothing (%d rounds), and the '
       'graph is the same with one comparison per round and with one per rule' % plain.rounds)
    ok(all('added' not in s for s in plain.values()) and (plain.added, plain.removed) == (counted.added, counted.removed)
       and plain.added > 0 and sum(s['added'] for s in counted.values()) >= counted.added,
       'one comparison per round says what the rounds changed as a whole (+%d -%d), and one per rule says it per '
       'rule' % (plain.added, plain.removed))
    # No gate: the rules run also over a graph that they are done with.
    again = rulebook.apply(tg, picked)
    ok(again.rounds == 1 and set(again) == {r.id for r in picked} and not again.added and not again.removed
       and all(s['runs'] == 1 for s in again.values()) and set(tg) == forms[True][1]
       and not hasattr(rulebook, 'due') and 'everywhere' not in (run.flow.data.get('rules') or {}),
       'no test decides whether the rules run: over a graph that they are done with, every rule runs once and '
       'the round changes nothing, and the spec names no terms for such a test')
    from ac import stores as storebook
    for name in storebook.NAMES[:2]:
        try:
            store = storebook.get(name)
        except storebook.StoreError as exc:
            print('  --  a write without the read of its changes is not tested on %s: %s' % (name, str(exc)[:200]))
            continue
        part = store.part('run', main=True)
        tg = rdflib.Graph()
        tg.parse(data=toy, format='turtle')
        part.add(set(tg))
        before = set(part.triples())
        part.write(rulebook.sparql_rules()['RL-GSN-solution_propagation_true'].text)
        new = set(part.triples()) - before
        again = part.update(rulebook.sparql_rules()['RL-GSN-solution_propagation_true'].text)
        ok({(str(s), str(p)) for s, p, _o in new} == {(str(ex.G), str(GSN['true']))} and len(part) == len(before) + 1
           and again == (set(), set()),
           'on %s, a write without the read of its changes changes the graph, and the next read of the part '
           'holds the change' % name)
        store.close()

    print('\nWhat a write of a box states')
    # The DELETE and the INSERT of the write name the same triples: the graph keeps them.
    restate = ('PREFIX gsn: <https://w3id.org/OntoGSN/ontology#>\n'
               'DELETE { ?s gsn:true ?v }\nINSERT { ?s gsn:true ?v . ?s <urn:ex:seen> ?v }\n'
               'WHERE { ?s a gsn:Solution ; gsn:true ?v }')
    truths = {(ex[s], GSN['true'], rdflib.Literal(v)) for s, v in (('S1', True), ('S2', True), ('S3', False))}
    for name in ('rdflib', 'oxigraph+stage'):
        try:
            store, plain = storebook.get(name), storebook.get(name.split('+')[0])
        except storebook.StoreError as exc:
            print('  --  what a write states is not tested on %s: %s' % (name, str(exc)[:200]))
            continue
        part, twin = store.part('run', main=True), plain.part('run', main=True)
        for p in (part, twin):
            p.add(set(rdflib.Graph().parse(data=toy, format='turtle')))
        stages = getattr(store, '_stages', 0)
        found, added, removed = part.write_stated(restate, counts=True)
        left = list(store.db.named_graphs()) if hasattr(store, 'db') else []
        # On a store with the option stage, the staged form ran, and not the form of Store.
        staged = '+' not in name or getattr(store, '_stages', 0) == stages + 1
        ok(found == truths | {(s, ex.seen, o) for s, _p, o in truths} and (added, removed) == twin.update(restate)
           and set(part.triples()) == set(twin.triples()) and not left and staged,
           'on %s, a write says what it states, also the triples that the graph held already, and the graph is '
           'the one of the write as written' % name)
        store.close()
        plain.close()
    # Under swrl, a rule challenges the goals of two issues of the kind revise. A write of a box states
    # one challenge, and then both issues lose their kind: the stated challenge stays, and the other goes.
    exs = rdflib.Namespace('urn:selftest:stated#')
    stating = os.path.join(TMP, 'WQ-TEST-state_challenge.rq')
    with open(stating, 'w', encoding='utf-8') as fh:
        fh.write('PREFIX gsn: <https://w3id.org/OntoGSN/ontology#>\n'
                 'DELETE { ?issue gsn:challenges ?goal }\nINSERT { ?issue gsn:challenges ?goal }\n'
                 'WHERE { ?issue gsn:challenges ?goal . FILTER(BOUND(?issue)) }\n')
    kinds = {(exs['I%d' % n], GA.issueType, GA.revise) for n in (1, 2)}
    premise = kinds | {t for n in (1, 2) for t in (
        (exs['I%d' % n], rdflib.RDF.type, GA.Issue), (exs['I%d' % n], GA.raisedAgainst, exs['G%d' % n]),
        (exs['G%d' % n], rdflib.RDF.type, GSN.Goal))}
    challenge = {n: (exs['I%d' % n], GSN.challenges, exs['G%d' % n]) for n in (1, 2)}
    for name, counts in (('rdflib', True), ('oxigraph+stage', True), ('oxigraph+stage', False)):
        try:
            s6 = runner.Run.create(TMP, 'Stated%d%s' % (counts, name.split('+')[-1]), rules='swrl', store=name)
        except runner.RunError as exc:
            print('  --  a stated triple under swrl is not tested: %s' % str(exc)[:300])
            break
        try:
            s6.counts = counts
            # One rule, so that the reasoner starts fast: the runner gives it the session of the run.
            s6._reasoning = rulebook.Reasoners(rulebook.select(['RL-AUG-revise_issue_challenges_goal'], 'swrl'))
            s6.case.add(premise)
            s6._stated = set()
            s6._rules()
            inferred = {challenge[1], challenge[2]} <= s6._inferred().triples
            s6._update(stating, {'issue': exs.I1})
            stated = challenge[1] in s6._stated and challenge[2] not in s6._stated
            s6._rules()
            s6.case.change(set(), kinds)
            s6._stated = set()
            s6._rules()
            now = set(s6.case.triples())
        finally:
            s6._stated = None
            s6.release()
        ok(inferred and stated and challenge[1] in now and challenge[2] not in now,
           'on %s%s, under swrl, a triple that a rule inferred and a write of a box stated stays when its premise '
           'goes, and an inferred triple that no write stated goes' % (name, '' if counts else ', measured'))

    # A rule with swrlx:makeOWLThing makes a node, and the reasoner names it
    # from a random number. The engine gives the node the name of the SPARQL twin.
    link = '''@prefix gsn: <https://w3id.org/OntoGSN/ontology#> . @prefix ex: <http://example.org/t#> .
@prefix schema: <http://schema.org/> .
ex:G a gsn:Goal ; schema:identifier "G" ; gsn:supportedBy ex:S . ex:S a gsn:Solution ; schema:identifier "S" .'''
    ext = rdflib.Namespace('http://example.org/t#')
    relation = ext['R-G-supportedBy-S']
    tg = rdflib.Graph()
    tg.parse(data=link, format='turtle')
    creation = rulebook.swrl_rules()['RL-GSN-support_relation_creation']
    random_node = rdflib.URIRef('http://www.semanticweb.org/owl/owlapi/turtle##0a1b')
    one_pass = [(random_node, rdflib.RDF.type, GSN.Relationship), (random_node, rdflib.RDF.subject, ext.G),
                (random_node, rdflib.RDF.object, ext.S)]
    named = rulebook.name_nodes(one_pass, tg, rulebook.makers([creation]))
    ok({s for s, _p, _o in named} == {relation} and rulebook.name_nodes(one_pass, tg, []) == one_pass,
       'a node that a SWRL rule makes gets the name that the SPARQL twin gives it, from the arguments of '
       'swrlx:makeOWLThing')
    # A link with a node under another name, as in the file of the pattern.
    tg.add((ext.Old, rdflib.RDF.type, GSN.Relationship))
    tg.add((ext.Old, rdflib.RDF.subject, ext.G))
    tg.add((ext.Old, rdflib.RDF.object, ext.S))
    tg.add((ext.Old, rdflib.RDF.predicate, GSN.supportedBy))
    same = {s for s, _p, _o in rulebook.name_nodes(one_pass, tg, rulebook.makers([creation]))}
    tg.set((ext.Old, rdflib.RDF.predicate, GSN.inContextOf))
    other = {s for s, _p, _o in rulebook.name_nodes(one_pass, tg, rulebook.makers([creation]))}
    ok(same == {ext.Old} and other == {relation},
       'a link that has a node already gets no second node, and a node of a context link is not the node of a '
       'support link')
    made = {}
    for engine in rulebook.ENGINES:
        tg = rdflib.Graph()
        tg.parse(data=link, format='turtle')
        try:
            for _call in range(2):
                rulebook.apply(tg, rulebook.select(['RL-GSN-support_relation_creation'], engine))
        except rulebook.RuleError as exc:
            if engine != 'swrl':
                raise
            print('  --  the node rule is not tested under swrl: %s' % str(exc)[:300])
            continue
        made[engine] = set(tg.subjects(rdflib.RDF.subject, ext.G))
    ok(all(nodes == {relation} for nodes in made.values()),
       'a rule that makes a node makes one node for a link, with one name under %s, also when it runs twice'
       % ' and '.join(sorted(made)))

    print('\nA synthetic world, and the world as a run: its domain loaded, its audit read for the play')
    import contextlib
    import io
    import json
    import gen_world
    from ac import loader, play as player
    world = tempfile.mkdtemp(prefix='hubworld-')
    try:
        said = io.StringIO()
        with contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
            code = gen_world.main(['--out', world, '--n', '2', '--issues', '4', '--check'])
        ok(code == 0, 'a generated world gives every read of the loader and the play its rows: each issue has '
           'a response, and each control is compliant'
           + ('' if code == 0 else ': ' + said.getvalue().strip().splitlines()[-1]))
        with open(os.path.join(world, 'process', 'play.json'), encoding='utf-8') as fh:
            probe = runner.Run.create(world, 'Selftest%d' % os.getpid(), namespace=json.load(fh)['namespace'])
        made = loader.load(probe)
        sources = list(probe.domain.subject_objects(DOM.source))
        ok({'requirement', 'control', 'evidence'} <= {what for what, _v in made} and len(sources) >= len(probe.entries()),
           'the loader enters the requirements, controls and files of the world, with the facts they came from '
           '(%d entries, %d sources)' % (len(probe.entries()), len(sources)))
        script = player.Play(probe)
        faults = sorted(i['at_fault'] for i in script.rows['issues'])
        ok(any(r['round'] == '2' for r in script.rows['evidence']) and {'claim', 'evidence', 'relation'} <= set(faults)
           and all(i['box'].startswith('check-') for i in script.rows['issues']),
           'the play reads the evidence, some of it late, and an issue of each fault at the check box of its raiser (%s)'
           % faults)
    finally:
        shutil.rmtree(world, ignore_errors=True)

    print('\nThe reads on the arrows, and the shapes')
    reads = sorted({q for st in run.flow.data['steps'] if 'transfer' in st for q in st.get('augmentation') or []})
    answers, failed = {}, []
    for name in reads:
        with open(os.path.join(ROOT, 'process', name), encoding='utf-8') as fh:
            text = fh.read()
        for r in (run, rest):
            try:
                with greedy_order():
                    answers[(r.name, os.path.basename(name))] = list(r.graph.query(text))
            except Exception as exc:  # noqa: BLE001
                failed.append('%s: %s' % (name, exc))
    ok(reads and not failed, 'every read on the arrows runs over both cycles (%d files)' % len(reads)
       + ('; ' + '; '.join(failed[:3]) if failed else ''))
    cannot_produce = {(str(row[0]), str(row[1])) for row in answers.get(('2025', 'RQ-AUG-evidence_cannot_be_produced.rq'), [])}
    ok(cannot_produce == {('Audit1.2025.G1.1.Ledger.Ctrl2', 'Audit1.2025.G1.1.Ledger.Ctrl2-Issue2')},
       'RQ-AUG-evidence_cannot_be_produced: the release approvals of Ledger are the evidence that cannot be produced (%s)'
       % cannot_produce)
    cannot_resolve = {(str(row[0]), str(row[2])) for row in answers.get(('2025', 'RQ-AUG-cannot_resolve.rq'), [])}
    ok(cannot_resolve == {('Audit1.2025.G1.1.Ledger.Ctrl2-Issue2', 'infeasible')},
       'RQ-AUG-cannot_resolve: the evidence that cannot be produced cannot be resolved; the implemented resolution of Portal can (%s)'
       % cannot_resolve)
    cannot_resolve = sorted((str(row[0]), str(row[2])) for row in answers.get(('2026', 'RQ-AUG-cannot_resolve.rq'), []))
    ok(sum(1 for i, outcome in cannot_resolve if outcome == 'declined' and ('.Theta.' in i or '.Iota.' in i)) == 2,
       'RQ-AUG-cannot_resolve lists the declined resolutions of Theta and Iota (%s)' % cannot_resolve)
    import pyshacl
    vendor = os.path.join(ROOT, 'vendor', 'ontogsn')
    from ac.checks import ontogsn_shapes
    shapes = ontogsn_shapes(rdflib)
    ontology = rdflib.Graph().parse(os.path.join(vendor, 'ontology', 'ontogsn-main.ttl'))
    ontology.parse(os.path.join(vendor, 'augmentation', 'ontogsn-augmentation.ttl'))
    ontology.parse(os.path.join(ROOT, 'process', 'domain', 'domain.ttl'))
    _conforms, report, _ = pyshacl.validate(run.graph, shacl_graph=shapes, ont_graph=ontology,
                                            inference='none', advanced=True)
    violations = [(str(run.graph.value(report.value(r, SH.focusNode), SI) or report.value(r, SH.focusNode)),
                   str(report.value(r, SH.resultMessage)))
                  for r in report.subjects(rdflib.RDF.type, SH.ValidationResult)
                  if report.value(r, SH.resultSeverity) == SH.Violation]
    ok(not violations, 'the 2025 cycle has no violation of the OntoGSN and Augmentation shapes (%d)' % len(violations))
    for v in violations[:10]:
        print('     %s: %s' % v)

    print('\nThe runner holds no name of the audit')
    import ast
    import re
    with open(os.path.join(HERE, 'ac', 'runner.py'), encoding='utf-8') as fh:
        literals = {n.value for n in ast.walk(ast.parse(fh.read()))
                    if isinstance(n, ast.Constant) and isinstance(n.value, str)}
    spec = run.flow.data

    def strings(value):
        if isinstance(value, str):
            yield value
        elif isinstance(value, dict):
            for v in value.values():
                yield from strings(v)
        elif isinstance(value, list):
            for v in value:
                yield from strings(v)

    names = set(spec['keys']['order']) | set(spec['variables']) | {s['step'] for s in spec['steps']}
    names |= {v for values in spec['keys']['values'].values() for v in values}
    names |= set(spec['domain']['identifiers']) | set(spec['domain']['classes'])
    names |= {s for s in strings(spec) if s.endswith(('.rq', '.ttl', '.json'))}
    for folder, _dirs, found in os.walk(os.path.join(ROOT, 'process')):
        for name in found:
            if name.endswith('.rq'):
                with open(os.path.join(folder, name), encoding='utf-8') as fh:
                    names |= set(re.findall(r'BOUND\(\?(\w+)\)', fh.read()))
    # The runner's own words, which the spec also uses as names: the slots
    # of the spec's `runner` section, a column of the entries read (class),
    # two fields of the run's state (kind, namespace), and a field of the
    # machine record (system).
    own = {slot for part in ('binds', 'register', 'instantiate') for slot in spec['runner'][part]}
    own |= {'class', 'kind', 'namespace', 'system'}
    named = sorted((literals & names) - own)
    ok(not named, 'no string of runner.py is a key, a variable, a box, an arrow or a file of the spec (%s)'
       % ', '.join(named))

    print('\nThe run on disk')
    again = runner.Run.load(TMP, '2025')
    ok(len(again.graph) == len(run.graph) and again.state == run.state and len(again.domain) == len(run.domain),
       'a reload holds the same graph, domain and steps')
    t0 = time.time()
    other = tempfile.mkdtemp(prefix='hubreplay-')
    try:
        # A data source names a task by its box and the keys of its item,
        # not by the runner's id: the log replays in that form.
        def by_box(entry):
            if 'task' not in entry:
                return entry
            task = run.task(entry['task'])
            return dict({k: v for k, v in entry.items() if k != 'task'}, step=task['step'], keys=task['keys'])
        # The replay is a play that is measured: the store reads no change
        # of a write of a box or of a rule (`Run.counts`).
        replayed = runner.replay(other, '2025', [by_box(e) for e in run.state['log']], namespace=run.namespace,
                                 rules=run.engine, counts=False)
        same = [(t['id'], t['kind'], t['step'], t['keys'], t['state']) for t in run.state['tasks']] == \
               [(t['id'], t['kind'], t['step'], t['keys'], t['state']) for t in replayed.state['tasks']]
        ok(same and len(replayed.graph) == len(run.graph) and replayed.state['items'].keys() == run.state['items'].keys()
           and replayed.state['counters'] == run.state['counters'],
           'the log replays, with each task named by its box and keys, to the same tasks, items, identifiers and graph size (%.0fs)' % (time.time() - t0))

        def writes(log):
            return [s for e in log for s in (e.get('queries') or {}).values() if s['kind'] == 'box']

        def fired(log):
            return [s for e in log for s in (e.get('rules') or {}).values()]
        measured, counted = replayed.state['log'], run.state['log']
        ok(writes(measured) and len(writes(measured)) == len(writes(counted))
           and not any('added' in s or 'removed' in s for s in writes(measured) + fired(measured))
           and all('added' in s and 'removed' in s for s in writes(counted) + fired(counted))
           and [e.get('derived') for e in measured if e['do'] == 'run'] == [e.get('derived') for e in counted if e['do'] == 'run'],
           'a measured replay derives in each box what the run derived, and its log holds no count of triples for '
           'a write of a box or for a rule: the store did not read what they changed')
    finally:
        shutil.rmtree(other, ignore_errors=True)
    ok(refused(runner.Run.create, TMP, 'X2', rules='owl'), 'an engine other than sparql or swrl is refused')
finally:
    shutil.rmtree(TMP, ignore_errors=True)

print('\n%d passed, %d failed' % (PASS, FAIL))
raise SystemExit(1 if FAIL else 0)
