"""The part that the two OWL 2 DL modules share: a session over
`java/OwlBridge.java`, which works with any reasoner of the OWL API.

The bridge stays for the session. It reads the ontology once. For each pass
it reads the data file, creates a new reasoner, asks its questions, and
removes the data again. The file `questions.txt` of the session says what the
bridge asks (see the bridge). By default it asks only for the classes and the
properties that a head of the rules can produce.

With `keep_data`, the bridge keeps the data from one pass to the next. A
pass then writes and reads only the lines that are new and the lines that
left, with the declarations of their terms. The reasoner gets the same
axioms. The first pass gives the bridge the whole data. So does each pass
over data with a statement of OWL or RDFS beside the plain facts, for example
that two individuals differ: then the bridge keeps nothing.
"""

from __future__ import annotations

import os
import shutil
import tempfile
import time

from rdflib import BNode, Literal
from rdflib.namespace import OWL, RDF, RDFS, XSD

from . import javabridge
from . import prepare as prep
from .base import Reasoner, ReasonerError, _ms, read_ntriples, write_ntriples

SOURCES = ('Triples.java', 'OwlBridge.java')


#: The terms of RDF and RDFS that a fact can have as its property with kept
#: data, beside `rdf:type` and the properties that a rule names: an axiom of
#: such a line depends on this line and on the declarations of its terms.
_PLAIN = {RDFS.label, RDFS.comment, RDFS.seeAlso, RDF.subject, RDF.predicate, RDF.object}


def _write(path, text):
    with open(path, 'wb') as fh:
        fh.write(text.encode('utf-8'))
    return path


def _field(text):
    return str(text).replace('\\', '\\\\').replace('\t', '\\t').replace('\n', '\\n')


class OwlapiReasoner(Reasoner):
    """A reasoner with the OWLReasoner interface. A module sets `name`,
    `factory` (the class name of the reasoner factory) and `data_values`."""

    factory = ''
    #: 'ask' takes the data values from getDataPropertyValues. 'test' asks
    #: the reasoner whether it entails each value that a rule head can set.
    data_values = 'ask'

    def __init__(self, memory=None, ask='rules', keep_data=False):
        #: The heap limit of the Java process, for example '8g'.
        self.memory = memory
        #: True lets the bridge keep the data from one pass to the next. A
        #: measurement of single passes leaves it False, so that each pass
        #: holds the transfer of its whole input.
        self.keep_data = keep_data
        #: A path, for a test of `keep_data`: each pass with kept data then
        #: also gives the bridge the whole data, the bridge compares its
        #: axioms with it, and the pass adds one line to this file. The line
        #: holds the session, the mode, the lines of the data, the lines that
        #: the pass sent, the lines that left, the axioms that the bridge
        #: lacks, the axioms that it has too many, and some of both.
        self.compare = None
        #: 'rules' asks the reasoner only for the classes and the properties
        #: that a head of the rules can produce. 'all' asks for every class
        #: and every property of the ontology, for each individual: the
        #: whole answer of the reasoner, and much slower.
        if ask not in ('rules', 'all'):
            raise ReasonerError("ask is 'rules' or 'all', not %r" % (ask,))
        self.ask = ask

    def options(self):
        return {'data_values': self.data_values}

    def check(self):
        javabridge.jdk()

    def _install(self):
        javabridge.classes(self.name, SOURCES)

    def questions(self, static):
        """The lines of the questions file for the rules of a session."""
        lines = ['all'] if self.ask == 'all' else []
        if self.ask == 'rules':
            props, classes = prep.head_terms(static.rules)
            lines += ['class\t%s' % c for c in sorted(classes)]
            for p in sorted(props):
                kind = self._kind(static, p)
                if kind != 'data':
                    lines.append('object\t%s' % p)
                if kind != 'object' and self.data_values == 'ask':
                    lines.append('data\t%s' % p)
        if self.data_values == 'test':
            lines += self.tests(static)
        return lines

    @staticmethod
    def _kind(static, prop):
        """'object' or 'data' for a property of a rule head, or None when
        neither the ontology nor a rule says which."""
        declared = static.kinds.get(prop)
        if declared == OWL.DatatypeProperty:
            return 'data'
        if declared == OWL.ObjectProperty:
            return 'object'
        for rule in static.rules:
            for kind, pred, args in rule.body + rule.head:
                if kind == 'prop' and pred == prop and args[1][0] == 'const':
                    return 'data' if isinstance(args[1][1], Literal) else 'object'
        return None

    def tests(self, static):
        """The "test" lines: one per data value that a rule head can set.

        The individuals of a line are those of the classes that the body of
        the rule states for the subject of the head atom. The value is the
        constant of the head atom. For a variable, the values are the stated
        values of the body properties that bind the variable. When a rule
        derives such a body property too, its constants and its own sources
        count as well."""
        def data_atom(pred, value):
            if value[0] == 'const':
                return isinstance(value[1], Literal)
            return self._kind(static, pred) != 'object'

        # What each derived data property can hold: constants and sources.
        constants, sources = {}, {}
        for rule in static.rules:
            for kind, pred, args in rule.head:
                if kind != 'prop' or not data_atom(pred, args[1]):
                    continue
                if args[1][0] == 'const':
                    constants.setdefault(pred, set()).add(args[1][1])
                else:
                    sources.setdefault(pred, set()).update(self._binders(rule, args[1]))

        def values(pred, seen):
            """(the constants, the source properties) of a property, through
            the properties that the rules derive."""
            if pred in seen:
                return set(), set()
            seen.add(pred)
            found, props = set(constants.get(pred, ())), {pred}
            for source in sources.get(pred, ()):
                more, others = values(source, seen)
                found |= more
                props |= others
            return found, props

        seen, lines = set(), []

        def line(*fields):
            if fields not in seen:
                seen.add(fields)
                lines.append('\t'.join(str(x) for x in fields))

        def constant(pred, subjects, lit):
            line('test', pred, subjects, 'const',
                 '@' + lit.language if lit.language else lit.datatype or XSD.string, _field(lit))

        for rule in static.rules:
            for kind, pred, args in rule.head:
                if kind != 'prop' or not data_atom(pred, args[1]):
                    continue
                subjects = ' '.join(sorted(
                    str(c) for k, c, a in rule.body if k == 'class' and a[0] == args[0] and args[0][0] == 'var'))
                if args[1][0] == 'const':
                    constant(pred, subjects, args[1][1])
                    continue
                binders = self._binders(rule, args[1])
                if not binders:
                    line('test', pred, subjects, 'source', '*')
                    continue
                found, props = set(), set()
                for source in binders:
                    more, others = values(source, set())
                    found |= more
                    props |= others
                line('test', pred, subjects, 'source', ' '.join(sorted(str(p) for p in props)))
                for lit in sorted(found):
                    constant(pred, subjects, lit)
        return lines

    @staticmethod
    def _binders(rule, variable):
        """The properties of the body atoms whose value is this variable."""
        return {pred for kind, pred, args in rule.body if kind == 'prop' and args[1] == variable}

    def ontology_graph(self, session):
        """The graph that the bridge reads as the ontology. A module can give
        the reasoner another form of the same rules here (HermiT does)."""
        return session.static.graph

    def _open(self, session, timeout=None):
        t0 = time.perf_counter()
        work = tempfile.mkdtemp(prefix='reasoner-%s-session-' % self.name)
        session.state['work'] = work
        ontology = write_ntriples(self.ontology_graph(session), os.path.join(work, 'ontology.nt'))
        questions = os.path.join(work, 'questions.txt')
        with open(questions, 'w', encoding='utf-8', newline='\n') as fh:
            fh.write('\n'.join(self.questions(session.static)) + '\n')
        session.warmup['write'] = _ms(t0)
        t0 = time.perf_counter()
        bridge = javabridge.Bridge(self.name, SOURCES, 'OwlBridge', [self.factory, ontology, questions],
                                   javabridge.heap(self.memory), timeout)
        session.warmup['process'] = _ms(t0)
        session.warmup['load'] = bridge.ready['load_ms']
        session.warmup['first'] = bridge.ready['first_ms']
        session.state['bridge'] = bridge
        session.state.pop('kept', None)

    def _alive(self, session):
        bridge = session.state.get('bridge')
        return bridge is not None and bridge.alive

    def _request(self, session, part):
        """(the mode of the request, the text of the data file, the text of
        the file of the lines that left, what the bridge keeps after the
        pass) of a pass with `keep_data`. The bridge keeps the data and its
        declarations, or nothing: then each pass gives it the whole data."""
        facts = set(part.facts)
        # A fact that types a term with a term of OWL also declares it.
        typed, plain = set(), {}
        props, meta, same, rdf_type = part.static.props, prep._meta, prep._same, prep._TYPE
        for t in facts:
            p = t[1]
            if same(p, rdf_type):
                if meta(t[2]):
                    typed.add(t)
            elif p not in plain:
                plain[p] = not meta(p) or p in props or p in _PLAIN
        if not all(plain.values()):
            # A statement of OWL or RDFS, for example that two individuals
            # differ or that a property has a super-property: its axiom can
            # depend on other lines, and one axiom can have two lines.
            return 'first', part.ntriples(), None, None
        # The statement of difference hangs on blank nodes.
        differ = [t for t in part.extra if isinstance(t[0], BNode)]
        declared = {t for t in part.extra if not isinstance(t[0], BNode)} | typed
        state = {'facts': facts, 'declared': declared}
        kept = session.state.get('kept')
        if kept is None:
            return 'first', part.ntriples(), None, state
        minus, plus = kept['facts'] - facts, facts - kept['facts']
        # The axiom of a line depends on the declarations of its terms. So
        # each line of a term whose declarations changed leaves and comes back.
        moved = {t[0] for t in kept['declared'] ^ declared}
        if moved:
            minus |= {t for t in kept['facts'] if t[0] in moved or t[1] in moved or t[2] in moved}
            plus |= {t for t in facts if t[0] in moved or t[1] in moved or t[2] in moved}
        if minus:
            # Two lines can give one axiom, for example a string with and
            # without its datatype. So each value that stays comes back.
            pairs = {(t[0], t[1]) for t in minus}
            plus |= {t for t in facts if (t[0], t[1]) in pairs}

        def about(triples, declarations):
            """The declarations of the terms of some triples."""
            if not triples:
                return set()
            by_term = {}
            for t in declarations:
                by_term.setdefault(t[0], []).append(t)
            out = set()
            for t in triples:
                for term in t:
                    out.update(by_term.get(term, ()))
            return out

        old = about(minus, kept['declared'])
        # The bridge also removes a declaration of the file `gone` that
        # still holds. So the file of the new lines states it again.
        new = (declared - kept['declared']) | about(plus, declared) | (old & declared)
        stale = (kept['declared'] - declared) | old
        # The facts stand before the declarations, as in the file of the
        # whole data: the parser reads some lines by their order.
        text = prep.ntriples(plus) + prep.ntriples(new - plus) + prep.ntriples(differ)
        gone = prep.ntriples(minus) + prep.ntriples(stale - minus)
        return 'next', text, gone or None, state

    def _pass(self, session, part, work, result, timeout):
        bridge = session.state['bridge']
        t0 = time.perf_counter()
        source = os.path.join(work, 'data.nt')
        fields = ['pass', source, os.path.join(work, 'entailed.nt')]
        state = None
        if not self.keep_data:
            write_ntriples(part, source)
        else:
            mode, text, gone, state = self._request(session, part)
            _write(source, text)
            fields = ['keep'] + fields[1:] + [mode, '']
            if gone:
                fields[4] = _write(os.path.join(work, 'gone.nt'), gone)
            if self.compare:
                fields.append(write_ntriples(part, os.path.join(work, 'whole.nt')))
        target = fields[2]
        result.ms['write'] = _ms(t0)
        try:
            info = bridge.ask(*fields, timeout=timeout)
        except BaseException:
            # The bridge keeps nothing after a failure, or nobody knows what it keeps.
            session.state.pop('kept', None)
            raise
        session.state['kept'] = state
        if self.keep_data and self.compare:
            with open(self.compare, 'a', encoding='utf-8') as fh:
                fh.write('%s\t%s\t%d\t%d\t%d\t%d\t%d\t%s\n' % (
                    session.id, fields[3], len(part.facts), len(text.splitlines()),
                    len(gone.splitlines()) if gone else 0, info['kept_missing'], info['kept_extra'],
                    ' | '.join(info['kept_other'])))
        result.engine = bridge.ready['reasoner']
        result.engine_ms = info['ms']
        result.consistent = info['consistent']
        for key in ('parse_ms', 'add_ms', 'consistency_ms', 'reason_ms', 'extract_ms', 'remove_ms'):
            result.ms[key[:-3]] = info[key]
        result.counts.update(entailed=info['entailed'], peak_heap_mb=info['peak_heap_mb'])
        if self.data_values == 'test':
            result.counts['tests'] = info['tests']
        result.notes.extend(info['notes'])
        result.notes.append('%s read %d rules and %d individuals, and entailed %d assertions'
                            % (bridge.ready['reasoner'], bridge.ready['rules'], info['individuals'],
                               info['entailed']))
        if bridge.ready['rules'] != len(session.static.rules):
            result.notes.append('the reasoner read %d rules, not the %d that it got'
                                % (bridge.ready['rules'], len(session.static.rules)))
        t0 = time.perf_counter()
        derived = read_ntriples(target)
        result.ms['read'] = _ms(t0)
        return derived

    def _close(self, session):
        bridge = session.state.pop('bridge', None)
        if bridge is not None:
            bridge.close()
        shutil.rmtree(session.state.pop('work', ''), ignore_errors=True)
