"""GraphDB as a reasoner: a connector over HTTP, and a translation of SWRL
rules to a GraphDB rule set.

GraphDB reasons inside the store, with a rule set that it compiles. It does
not read SWRL. So this module translates each selected `swrl:Imp` rule to the
rule format of GraphDB (a `.pie` text), and then works only over HTTP:

A session opens once (the warm-up):

1. Open the dedicated repository `fincomp_ac_reasoner`, and create it when it
   is not there. Remove its triples.
2. Make the translated rule set the default. GraphDB compiles a rule set in 6
   to 20 seconds. The repository keeps up to four compiled rule sets, so a
   session with rules that the repository already saw does not compile.
3. Load the ontology into the named graph `urn:reasoners:ontology`.

Then each pass:

4. Remove the data of the pass before (the named graph `urn:reasoners:data`).
   GraphDB withdraws its inferences.
5. Load the data. GraphDB infers while it loads.
6. Read the inferred triples from the graph `http://www.ontotext.com/implicit`.

A pass with changes (`session.change(added, removed)`) replaces steps 4 and
5 by one update that deletes and inserts in the data graph. GraphDB
withdraws the inferences of a deleted triple itself. Step 6 still reads all
inferred triples.

The graph and its inferences stay in the repository until the next pass, so
that you can look at them in the GraphDB Workbench. Two sessions at the same
time need two repositories. `get('graphdb', repository=None)` uses a temporary
repository per session and deletes it after.

The module clears or deletes a repository only when it created it: such a
repository carries the label `MARK`. The lower functions (`ensure`, `clear`,
`add_rules`, `load`, `inferred`, `drop`) are public, so that a caller can add
to one repository over many passes.

What the translation covers: class atoms, property atoms, constants,
DifferentIndividualsAtom and `swrlb:notEqual` (as a `Constraint`), and
`swrlx:makeOWLThing` (the head variable stays unbound, and GraphDB makes a
blank node for it). Only the translated rules infer: the rule set holds no
RDFS or OWL rule.
"""

from __future__ import annotations

import hashlib
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

from rdflib import Literal, URIRef
from rdflib.namespace import RDF, RDFS, XSD

from . import prepare as prep
from .base import Reasoner, ReasonerError, ReasonerTimeout, _ms
from .prepare import MAKE_THING, SWRLB

IMPLICIT = 'http://www.ontotext.com/implicit'
SYS = 'http://www.ontotext.com/owlim/system#'
#: The start of the name of a rule set of this module. A hash of its text follows.
RULESET = 'swrl'
#: How many compiled rule sets of this module a repository keeps by default.
#: `get('graphdb', keep=...)` sets another number.
KEEP = 4
#: The dedicated repository. `get('graphdb', repository=...)` names another.
REPOSITORY = 'fincomp_ac_reasoner'
#: The named graphs of a session: the ontology stays for the session, and
#: the data of a pass is replaced in the next pass.
ONTOLOGY_GRAPH = 'urn:reasoners:ontology'
DATA_GRAPH = 'urn:reasoners:data'
#: The label of every repository that this module creates. The module clears
#: or deletes a repository only when it carries this label.
MARK = 'Owned by tools/reasoners: cleared before each reasoning pass. Safe to delete.'

CONFIG = '''@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#>.
@prefix rep: <http://www.openrdf.org/config/repository#>.
@prefix sr: <http://www.openrdf.org/config/repository/sail#>.
@prefix sail: <http://www.openrdf.org/config/sail#>.
@prefix graphdb: <http://www.ontotext.com/config/graphdb#>.

[] a rep:Repository ;
    rep:repositoryID "%s" ;
    rdfs:label "%s" ;
    rep:repositoryImpl [
        rep:repositoryType "graphdb:SailRepository" ;
        sr:sailImpl [
            sail:sailType "graphdb:Sail" ;
            graphdb:ruleset "empty" ;
            graphdb:disable-sameAs "true" ;
            graphdb:check-for-inconsistencies "false" ;
            graphdb:repository-type "file-repository" ;
            graphdb:storage-folder "storage" ;
        ]
    ].
'''


# ---------------------------------------------------------- the translation

class _Prefixes:
    """Short names for the rule file: one prefix per namespace."""

    def __init__(self):
        self.by_ns = {str(RDF): 'rdf', str(XSD): 'xsd'}

    def short(self, iri):
        iri = str(iri)
        cut = max(iri.rfind('#'), iri.rfind('/')) + 1
        ns, local = iri[:cut], iri[cut:]
        if not ns or not re.fullmatch(r'[A-Za-z0-9_.\-]+', local):
            raise ValueError('the IRI %s has no short name' % iri)
        if ns not in self.by_ns:
            self.by_ns[ns] = 'n%d' % len(self.by_ns)
        return '%s:%s' % (self.by_ns[ns], local)

    def term(self, t):
        if isinstance(t, Literal):
            if t.language or '"' in str(t) or '\n' in str(t):
                raise ValueError('the literal %r has no form in a rule file' % t)
            return '"%s"^^%s' % (str(t), self.short(t.datatype or XSD.string))
        if isinstance(t, URIRef):
            return '<%s>' % self.short(t)
        raise ValueError('a blank node as a constant')


def _pie_rule(rule, number, prefixes):
    """The text of one rule, or a ValueError that says what has no form."""
    names = {}

    def term(arg):
        kind, x = arg
        if kind == 'var':
            return names.setdefault(x, 'v%d' % (len(names) + 1))
        return prefixes.term(x)

    def lines(atoms):
        out, unequal = [], []
        for kind, pred, args in atoms:
            if kind == 'class':
                out.append('%s <rdf:type> %s' % (term(args[0]), prefixes.term(pred)))
            elif kind == 'prop':
                out.append('%s %s %s' % (term(args[0]), prefixes.term(pred), term(args[1])))
            elif kind == 'different' or (kind == 'builtin' and str(pred) == SWRLB + 'notEqual'):
                a, b = args
                if a[0] != 'var':
                    a, b = b, a
                if a[0] != 'var':
                    raise ValueError('an inequality of two constants')
                unequal.append('%s != %s' % (term(a), term(b)))
            elif kind == 'builtin' and str(pred) == MAKE_THING:
                if args[0][0] != 'var':
                    raise ValueError('swrlx:makeOWLThing with a constant as its first argument')
                made.add(args[0][1])
            else:
                raise ValueError('an atom that has no form in a rule file: %s %s' % (kind, pred or ''))
        return out, unequal

    made = set()
    body, unequal = lines(rule.body)
    if not body:
        raise ValueError('a body without a class atom or a property atom')
    bound = set(names)
    if made & bound:
        raise ValueError('swrlx:makeOWLThing makes a variable that another atom of the body binds')
    head, bad = lines(rule.head)
    if bad:
        raise ValueError('an inequality in the head')
    free = set(names) - bound - made
    if free:
        raise ValueError('the head has a variable that the body does not bind')
    if unequal:
        # A constraint applies when its variables are bound: the last premise.
        body[-1] += '   [Constraint %s]' % ', '.join(unequal)
    name = re.sub(r'[^A-Za-z0-9]+', '_', rule.label).strip('_') or 'rule'
    return 'Id: r%d_%s\n  %s\n  -------------------------------\n  %s\n' % (
        number, name, '\n  '.join(body), '\n  '.join(head))


def translate(rules):
    """(the text of a GraphDB rule set, [(label, reason)] of the rules that
    have no translation)."""
    prefixes, texts, skipped = _Prefixes(), [], []
    for rule in rules:
        try:
            texts.append(_pie_rule(rule, len(texts) + 1, prefixes))
        except ValueError as e:
            skipped.append((rule.label, 'no GraphDB form: %s' % e))
    head = 'Prefices\n{\n%s\n}\n\nAxioms\n{\n}\n\nRules\n{\n' % '\n'.join(
        '  %s : %s' % (short, ns) for ns, short in prefixes.by_ns.items())
    return head + '\n'.join(texts) + '}\n', skipped


def change_text(plus, minus):
    """One SPARQL update that deletes the triples `minus` from the data
    graph and inserts the triples `plus`. The triples hold no blank node. The
    terms are written as `load` writes them, so that a delete finds its
    triple."""
    def block(verb, triples):
        return '%s DATA { GRAPH <%s> {\n%s} }' % (verb, DATA_GRAPH, prep.ntriples(triples))

    return ' ;\n'.join(block(verb, triples) for verb, triples in (('DELETE', minus), ('INSERT', plus))
                       if triples)


# ------------------------------------------------------------ the connector

class GraphDB(Reasoner):
    name = 'graphdb'
    #: A triple store takes undeclared terms as they are, and it compares
    #: terms, so it needs no statement that individuals differ. It gives a
    #: blank node a new label, so the blank nodes of the data get an IRI.
    declare = False
    states_difference = False
    #: `session.change` sends only the changes of a pass.
    incremental = True

    def __init__(self, url='http://127.0.0.1:7200', user=None, password=None, repository=REPOSITORY,
                 keep=KEEP, rules=True):
        self.url = url.rstrip('/')
        #: How many compiled rule sets of this module the repository keeps.
        self.keep = keep
        #: False loads the graphs under the rule set `empty` of GraphDB: no
        #: rule runs, and a pass infers nothing. The time of such a pass is
        #: the load alone, so its difference to a pass with rules is the
        #: reasoning.
        self.rules = rules
        #: The id of the dedicated repository, or None for a temporary
        #: repository per pass.
        self.repository = repository
        self._auth = None
        self._version = None
        if user is not None:
            import base64
            self._auth = 'Basic ' + base64.b64encode(('%s:%s' % (user, password or '')).encode()).decode()
        # No proxy: the store is on this machine or in this network.
        self._opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def builtin(self, iri):
        return iri in (MAKE_THING, SWRLB + 'notEqual')

    # -- HTTP

    def _http(self, method, path, body=None, headers=None, timeout=None, absent=False):
        """The body of the answer. With `absent`, None for the answer 404."""
        req = urllib.request.Request(self.url + path, data=body, method=method, headers=dict(headers or {}))
        if self._auth:
            req.add_header('Authorization', self._auth)
        try:
            with self._opener.open(req, timeout=timeout or 60) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if absent and e.code == 404:
                return None
            raise ReasonerError('GraphDB answered %d to %s %s: %s'
                                % (e.code, method, path, e.read().decode('utf-8', 'replace')[:800]))
        except TimeoutError:
            raise ReasonerTimeout('GraphDB did not answer %s %s in %s seconds'
                                  % (method, path.split('?')[0], timeout or 60))
        except OSError as e:
            if isinstance(getattr(e, 'reason', None), TimeoutError):
                raise ReasonerTimeout('GraphDB did not answer %s %s in %s seconds'
                                      % (method, path.split('?')[0], timeout or 60))
            raise ReasonerError('GraphDB does not answer at %s (%s). Start GraphDB, or pass its address: '
                                "get('graphdb', url=...)." % (self.url, e))

    def _form(self, **fields):
        return (urllib.parse.urlencode(fields).encode(),
                {'Content-Type': 'application/x-www-form-urlencoded'})

    def check(self):
        self._http('GET', '/protocol', timeout=20)

    def version(self):
        """The version of the GraphDB server, read once."""
        if self._version is None:
            try:
                info = json.loads(self._http('GET', '/rest/info/version', headers={'Accept': 'application/json'},
                                             timeout=20))
                self._version = str(info.get('productVersion', ''))
            except (ReasonerError, ValueError):
                self._version = ''
        return self._version

    # -- one repository

    def repositories(self):
        """The ids of all repositories. GraphDB asks each repository for its
        state, so this call can take seconds. A pass does not use it."""
        return [r['id'] for r in json.loads(
            self._http('GET', '/rest/repositories', headers={'Accept': 'application/json'}))]

    def _title(self, rid):
        """The label of a repository, or None when it is not there."""
        found = self._http('GET', '/rest/repositories/' + rid, headers={'Accept': 'application/json'},
                           absent=True)
        return json.loads(found).get('title', '') if found else None

    def owns(self, rid):
        """True when this module created the repository: it carries the mark."""
        return self._title(rid) == MARK

    def _own(self, rid):
        if not self.owns(rid):
            raise ReasonerError("this module did not create the repository %s, so it does not clear or "
                                "delete it. Name another repository: get('graphdb', repository=...)." % rid)

    def create(self, rid=None):
        """Create a repository without rules, and return its id. Without an
        id, the repository is a temporary one."""
        rid = rid or 'reasoner-tmp-' + uuid.uuid4().hex[:10]
        edge = '----reasoners' + uuid.uuid4().hex
        body = ('--%s\r\nContent-Disposition: form-data; name="config"; filename="config.ttl"\r\n'
                'Content-Type: text/turtle\r\n\r\n%s\r\n--%s--\r\n' % (edge, CONFIG % (rid, MARK), edge)).encode()
        self._http('POST', '/rest/repositories', body,
                   {'Content-Type': 'multipart/form-data; boundary=' + edge})
        return rid

    def ensure(self, rid):
        """Make sure that the dedicated repository is there. Returns True when
        this call created it. Refuses a repository of someone else."""
        title = self._title(rid)
        if title is None:
            self.create(rid)
            return True
        if title != MARK:
            self._own(rid)
        return False

    def drop(self, rid):
        """Delete a repository that this module created. Refuses any other."""
        self._own(rid)
        self._http('DELETE', '/rest/repositories/' + rid)

    def clear(self, rid):
        """Remove every triple of a repository that this module created. The
        rule sets stay. GraphDB then withdraws every inference. The update is
        about ten times faster here than the HTTP DELETE of all statements."""
        self._own(rid)
        self.update(rid, 'DELETE WHERE { ?s ?p ?o }', 600)

    def update(self, rid, text, timeout=None):
        body, headers = self._form(update=text)
        self._http('POST', '/repositories/%s/statements' % rid, body, headers, timeout)

    def _rulesets(self, rid):
        """(the default rule set, the names of all rule sets) of a repository.
        GraphDB marks the row of the default rule set and of the current one,
        so a name can come more than once."""
        body, headers = self._form(query='SELECT ?state ?name { ?state <%slistRulesets> ?name }' % SYS)
        headers['Accept'] = 'application/sparql-results+json'
        rows = json.loads(self._http('POST', '/repositories/' + rid, body, headers))['results']['bindings']
        default = [row['name']['value'] for row in rows
                   if row.get('state', {}).get('value') == SYS + 'defaultRuleset']
        return (default[0] if default else None), list(dict.fromkeys(row['name']['value'] for row in rows))

    def add_rules(self, rid, pie, reinfer=False, keep=None):
        """Make a rule set the default of a repository. Returns True when
        GraphDB had to compile it, which takes 6 to 20 seconds. The name of a
        rule set holds a hash of its text, so the same rules compile once per
        repository. The repository keeps up to `keep` rule sets of this module
        (by default the `keep` of the reasoner), so that a caller can switch
        between selections of rules. With more, all but the new default are
        removed. `reinfer` infers again over the
        triples that the repository already holds."""
        name = RULESET + hashlib.sha1(pie.encode('utf-8')).hexdigest()[:12]
        default, there = self._rulesets(rid)
        compiled = name not in there
        if compiled:
            text = pie.replace('\\', '\\\\').replace("'", "\\'")
            self.update(rid, "INSERT DATA { <_:%s> <%saddRuleset> '''%s''' }" % (name, SYS, text), 300)
        if compiled or default != name:
            self.update(rid, 'INSERT DATA { _:b <%sdefaultRuleset> "%s" }' % (SYS, name))
        older = [old for old in there if old.startswith(RULESET) and old != name]
        if len(older) >= (self.keep if keep is None else keep):
            for old in older:
                self.update(rid, 'INSERT DATA { _:b <%sremoveRuleset> "%s" }' % (SYS, old))
        if reinfer:
            self.update(rid, 'INSERT DATA { [] <%sreinfer> [] }' % SYS, 300)
        return compiled

    def load(self, rid, graph, timeout=None, context=None):
        """Add the triples of a graph, of a set or of a `prepare.Part`, into
        the named graph `context` when it is given. GraphDB infers while it
        loads. A part sends the lines that `prepare` made."""
        path = '/repositories/%s/statements' % rid
        if context:
            path += '?' + urllib.parse.urlencode({'context': '<%s>' % context})
        text = graph.ntriples() if isinstance(graph, prep.Part) else prep.ntriples(graph)
        self._http('POST', path, text.encode('utf-8'), {'Content-Type': 'application/n-triples'}, timeout)

    def inferred(self, rid, timeout=None):
        """The triples that the rules added, as a graph."""
        import rdflib
        body, headers = self._form(query='CONSTRUCT { ?s ?p ?o } FROM <%s> WHERE { ?s ?p ?o }' % IMPLICIT)
        headers['Accept'] = 'application/n-triples'
        g = rdflib.Graph()
        text = self._http('POST', '/repositories/' + rid, body, headers, timeout)
        if text.strip():
            g.parse(data=text, format='nt')
        # GraphDB itself states of every property that it is an rdf:Property
        # and a sub-property of itself. No rule of the rule set derived that.
        for s, p, o in list(g):
            if (p == RDF.type and o == RDF.Property) or (p == RDFS.subPropertyOf and s == o):
                g.remove((s, p, o))
        return g

    # -- a session

    def _open(self, session, timeout=None):
        """The warm-up: the repository, without triples, with the rule set of
        the session as its default, and with the ontology in its own graph.
        GraphDB compiles a rule set that the repository did not see before."""
        state = session.state
        if self.rules:
            pie, untranslated = translate(session.static.rules)
            session.skipped.extend(untranslated)
            gone = {label for label, _reason in untranslated}
            session.rules = [label for label in session.rules if label not in gone]
        else:
            pie = ''
            session.skipped.extend((label, 'the reasoner loads without rules') for label in session.rules)
            session.rules = []
        state['pie'] = pie
        t0 = time.perf_counter()
        if self.repository:
            rid = self.repository
            created = self.ensure(rid)
            session.warmup['open'] = _ms(t0)
            if not created:
                t0 = time.perf_counter()
                self.clear(rid)
                session.warmup['clear'] = _ms(t0)
        else:
            rid = self.create()
            session.warmup['open'] = _ms(t0)
        state['rid'] = rid
        t0 = time.perf_counter()
        if self.rules:
            state['compiled'] = self.add_rules(rid, pie)
        else:
            state['compiled'] = False
            if self._rulesets(rid)[0] != 'empty':
                self.update(rid, 'INSERT DATA { _:b <%sdefaultRuleset> "empty" }' % SYS)
        session.warmup['rules'] = _ms(t0)
        t0 = time.perf_counter()
        self.load(rid, session.static.graph, timeout, ONTOLOGY_GRAPH)
        session.warmup['load_ontology'] = _ms(t0)
        state['passes'] = 0
        state['current'] = False

    def _pass(self, session, part, work, result, timeout):
        state = session.state
        rid = state['rid']
        with open(work + '/rules.pie', 'w', encoding='utf-8') as fh:
            fh.write(state['pie'])
        # Until the pass ends, the data graph is not known to hold the data.
        state['current'] = False
        if state['passes']:
            # The data of the pass before. The first pass finds none.
            t0 = time.perf_counter()
            self.update(rid, 'CLEAR SILENT GRAPH <%s>' % DATA_GRAPH, timeout or 600)
            result.ms['clear'] = _ms(t0)
        state['passes'] += 1
        t0 = time.perf_counter()
        self.load(rid, part, timeout, DATA_GRAPH)
        result.ms['load_and_reason'] = _ms(t0)
        return self._read(session, result, timeout)

    def _change(self, session, part, plus, minus, work, result, timeout):
        """A pass with changes: one update deletes and inserts in the data
        graph. GraphDB withdraws the inferences of a deleted triple, and
        infers from an inserted one. After a pass that did not finish, the
        data graph is not known, so the whole data is loaded again."""
        state = session.state
        if not state.get('current'):
            result.notes.append('the pass before did not finish, so this pass loaded the whole data')
            return self._pass(session, part, work, result, timeout)
        rid = state['rid']
        with open(work + '/rules.pie', 'w', encoding='utf-8') as fh:
            fh.write(state['pie'])
        state['current'] = False
        state['passes'] += 1
        if plus or minus:
            t0 = time.perf_counter()
            self.update(rid, change_text(plus, minus), timeout or 600)
            result.ms['change'] = _ms(t0)
        result.notes.append('a pass with changes: GraphDB got %d triples to insert and %d to delete, '
                            'not the whole data' % (len(plus), len(minus)))
        return self._read(session, result, timeout)

    def _read(self, session, result, timeout):
        """The end of a pass: read the inferred triples, and fill the result."""
        state = session.state
        rid = state['rid']
        t0 = time.perf_counter()
        derived = self.inferred(rid, timeout)
        result.ms['read'] = _ms(t0)
        state['current'] = True
        result.engine = 'GraphDB ' + self.version()
        result.engine_ms = round(sum(result.ms.get(k, 0)
                                     for k in ('clear', 'load_and_reason', 'change', 'read')), 1)
        result.counts['entailed'] = len(derived)
        if self.rules:
            result.notes.append('GraphDB ran a translation of the rules, not the SWRL text. '
                                'Only these rules inferred: no RDFS or OWL rule ran.')
            result.notes.append('the rule set was ' + (
                'compiled when the session opened' if state['compiled'] else
                'already in the repository, so GraphDB did not compile it'))
        else:
            result.notes.append('GraphDB loaded the graph under its rule set `empty`: no rule ran')
        if self.repository:
            result.notes.append('the graph and its inferences stay in the repository %s until the next pass' % rid)
        return derived

    def _close(self, session):
        rid = session.state.pop('rid', None)
        if rid and not self.repository:
            self.drop(rid)
