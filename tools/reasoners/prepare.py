"""What every reasoner gets: the ontology with the selected SWRL rules, and
the data.

The preparation has two parts, because a session opens once and then takes
many graphs.

`static` runs once, when a session opens. It depends only on the ontology
and the rules:

1. Read the ontology files into one graph. Drop `owl:imports`, so that no
   reasoner fetches a file from the network.
2. Keep the selected `swrl:Imp` rules and remove the others. A rule that is
   disabled (`swrla:isRuleEnabled false`), or that uses a built-in that the
   engine does not run, goes to the list `skipped` with the reason.
3. With `profile='rules'`, keep only the declarations and the selected rules
   and leave out every other axiom of the ontology. `profile='full'` keeps
   the ontology as it is.

`data_part` runs in each pass. It reads the data as a `Data`, which holds
what the steps 4 to 6 found. A caller with several passes over data that only
grows makes one `Data`, gives it to each pass, and adds the new triples to
it (`Data.add`). Then a pass prepares only the new triples. A pass over a
graph makes its own `Data`.

4. Give each blank node of the data an IRI (`skolemize`). An OWL reasoner
   applies a rule to named individuals only. `Part.new` turns the IRIs back
   into blank nodes.
5. Declare what the data uses (`declare`): a class, an object property, a
   data property, a named individual. An OWL reasoner ignores a triple whose
   property it does not know. The data part repeats a declaration of the
   ontology, so that an engine can read the data file alone. A property of
   RDF, RDFS, OWL or SWRL is declared only when a selected rule names it,
   as the OntoGSN rules name `rdf:subject` and `rdf:object`.
6. On request, state that all named individuals of the data differ
   (`unique_names`).

`change_part` runs in a pass with changes (`session.change`) of an engine
that takes changes. It prepares only the triples that a caller added and
removed, and changes the part of the pass before in place.

The files of a pass are N-Triples. `ntriples` writes the lines and
`parse_ntriples` reads them, both without the serializer and the parser of
rdflib. A line is the line that rdflib writes, and a term that is read is
the term that rdflib reads.

This module knows no vocabulary but RDF, RDFS, OWL and SWRL.
"""

from __future__ import annotations

import hashlib
import os
import re

import rdflib
from rdflib import BNode, Literal, URIRef
from rdflib.collection import Collection
from rdflib.namespace import OWL, RDF, RDFS

SWRL = rdflib.Namespace('http://www.w3.org/2003/11/swrl#')
SWRLB = 'http://www.w3.org/2003/11/swrlb#'
SWRLX = 'http://swrl.stanford.edu/ontologies/built-ins/3.3/swrlx.owl#'
SWRLA = 'http://swrl.stanford.edu/ontologies/3.3/swrla.owl#'
ENABLED = URIRef(SWRLA + 'isRuleEnabled')
MAKE_THING = SWRLX + 'makeOWLThing'
SKOLEM = 'urn:reasoners:bnode:'
PROFILES = ('full', 'rules')

#: The namespaces whose terms are never declared as a class, a property or an
#: individual of the data.
META = (str(RDF), str(RDFS), str(OWL), str(SWRL), SWRLA, 'http://www.w3.org/2001/XMLSchema#')
#: The declarations that the profile `rules` keeps.
DECLARATIONS = (OWL.Class, OWL.ObjectProperty, OWL.DatatypeProperty, OWL.AnnotationProperty)


class Rule:
    """One `swrl:Imp`: its node, its label, its atoms, and its triples."""

    def __init__(self, node, label, enabled, body, head, triples):
        self.node, self.label, self.enabled = node, label, enabled
        #: Atoms as (kind, predicate, args). kind is 'class', 'prop', 'builtin',
        #: 'same' or 'different'. An argument is ('var', name) or ('const', term).
        self.body, self.head = body, head
        self.triples = triples

    @property
    def builtins(self):
        return {str(pred) for kind, pred, _args in self.body + self.head if kind == 'builtin'}

    def text(self):
        """The rule as one line that is the same in every process: the label,
        the body and the head. The node of a rule is a blank node, so it is
        not part of the text."""
        def arg(a):
            kind, x = a
            return '?' + re.split('[#/]', x)[-1] if kind == 'var' else x.n3()

        def atoms(items):
            return ' ^ '.join('%s %s(%s)' % (kind, pred.n3() if pred is not None else '',
                                             ', '.join(arg(a) for a in args)) for kind, pred, args in items)

        return '%s: %s -> %s' % (self.label, atoms(self.body), atoms(self.head))

    def __repr__(self):
        return '<rule %s>' % self.label


class Static:
    """The part of the input that depends only on the ontology and the
    rules: what a session keeps."""

    def __init__(self):
        #: The ontology, by its profile, with the selected rules.
        self.graph = rdflib.Graph()
        self.profile = 'full'
        self.rules = []
        self.skipped = []
        self.notes = []
        #: The kind of each declared property, and the declared classes.
        self.kinds = {}
        self.classes = set()
        #: The properties that an atom of a selected rule names. Such a
        #: property is a property of the data, also when its namespace is
        #: RDF: `rdf:subject` and `rdf:object` of a reified relationship.
        self.props = set()
        self._held = None

    def held(self):
        """The triples of `graph` as a set, made at the first call. The
        graph does not change after `static` returned."""
        if self._held is None:
            self._held = frozenset(self.graph)
        return self._held


class Part:
    """The data of one pass, as an engine gets it."""

    def __init__(self, static):
        self.static = static
        #: The data, with an IRI for each blank node: a set of triples. A
        #: part of `data_part` shares the set with its `Data`.
        self.facts = set()
        #: The declarations and the statement of difference that the data
        #: does not hold: a set of triples.
        self.extra = set()
        self.notes = []
        #: The size of the data: its triples, and its individuals (each
        #: subject with a class, and each end of a property triple).
        self.triples_in = 0
        self.individuals = 0
        self._names = {}
        #: The lines of `facts` and the text of `extra`, when `data_part`
        #: has them from the `Data`.
        self._text = None
        self._shared = False

    def triples(self):
        """The data with its declarations, triple by triple."""
        yield from self.facts
        yield from self.extra

    def ntriples(self):
        """The data with its declarations as N-Triples: a file that an
        engine can read alone."""
        if self._text is not None:
            lines, extra = self._text
            return ''.join(lines) + extra
        return ntriples(self.triples())

    @property
    def graph(self):
        """The data with its declarations as a new rdflib graph."""
        g = rdflib.Graph()
        for t in self.triples():
            g.add(t)
        return g

    def whole(self):
        """The ontology, the rules and the data as one set of triples, for
        an engine that takes one file per pass."""
        return set(self.static.held()) | self.facts | self.extra

    def new(self, derived):
        """The derived triples that neither the ontology nor the data holds,
        with the blank nodes of the data in place of their IRIs."""
        out = rdflib.Graph()
        facts, extra, stated, names = self.facts, self.extra, self.static.held(), self._names
        for t in derived:
            if t not in facts and t not in extra and t not in stated:
                out.add(tuple(names.get(x, x) for x in t) if names else t)
        return out


def load(source):
    """A graph from a graph, a path, or several of them. A `Data` stays
    as it is."""
    if isinstance(source, (rdflib.Graph, Data)):
        return source
    g = rdflib.Graph()
    for one in ([source] if isinstance(source, (str, bytes)) or hasattr(source, '__fspath__') else source):
        if isinstance(one, rdflib.Graph):
            for t in one:
                g.add(t)
        else:
            g.parse(str(one))
    return g


# ------------------------------------------------------------- N-Triples

_ESCAPE = re.compile(r'[\\"\n\r]')
_ECHAR = {'\\': '\\\\', '"': '\\"', '\n': '\\n', '\r': '\\r'}
#: The characters that an IRI of N-Triples holds only as \uXXXX.
_NO_IRI = re.compile(r'[\x00-\x20<>"{}|^`\\]')
#: A label of a blank node that every reader takes as it is.
_LABEL = re.compile(r'[A-Za-z0-9_](?:[A-Za-z0-9_.-]*[A-Za-z0-9_-])?\Z')
_CODED = 'nt0x'


def _echar(m):
    return _ECHAR[m.group()]


def _uchar(m):
    return '\\u%04X' % ord(m.group())


def term_text(term):
    """A term in the syntax of N-Triples, as rdflib writes it.

    A literal escapes the backslash, the quote, the line feed and the
    carriage return. A tab and a character outside ASCII stand as they are,
    in UTF-8. A literal keeps its type, also `xsd:string`. A blank node
    keeps its label, so it has one label in every file. A label that is no
    label of N-Triples is written as `nt0x` and the hexadecimal form of its
    UTF-8 bytes. A character that an IRI cannot hold is written as \\uXXXX:
    rdflib refuses such an IRI."""
    if isinstance(term, URIRef):
        return '<%s>' % (_NO_IRI.sub(_uchar, term) if _NO_IRI.search(term) else term)
    if isinstance(term, Literal):
        text = '"%s"' % (_ESCAPE.sub(_echar, term) if _ESCAPE.search(term) else term)
        if term.language:
            return '%s@%s' % (text, term.language)
        if term.datatype is not None:
            return '%s^^%s' % (text, term_text(URIRef(term.datatype)))
        return text
    if isinstance(term, BNode):
        if _LABEL.match(term) and not term.startswith(_CODED):
            return '_:%s' % term
        return '_:%s%s' % (_CODED, term.encode('utf-8').hex())
    from .base import ReasonerError
    raise ReasonerError('%r is no term of a triple' % (term,))


def line(triple):
    """One triple as one line of N-Triples, with its line end."""
    s, p, o = triple
    return '%s %s %s .\n' % (term_text(s), term_text(p), term_text(o))


def ntriples(triples):
    """The triples of a graph, or of any iterable, as N-Triples text."""
    return ''.join([line(t) for t in triples])


_IRI = r'<[^<>"\s]*>'
_NT_LINE = re.compile(
    r'[ \t]*(%(iri)s|_:[^\s<"]+)[ \t]*(%(iri)s)[ \t]*'
    r'(%(iri)s|_:[^\s<"]*[^\s<".]|"(?:[^"\\]|\\.)*"(?:@[A-Za-z]+(?:-[A-Za-z0-9]+)*|\^\^%(iri)s)?)'
    r'[ \t]*\.[ \t\r]*(?:#.*)?\Z' % {'iri': _IRI}, re.S)
_UNESCAPE = re.compile(r'\\(?:([tbnrf"\'\\])|u([0-9A-Fa-f]{4})|U([0-9A-Fa-f]{8})|(.))', re.S)
_CHARS = {'t': '\t', 'b': '\b', 'n': '\n', 'r': '\r', 'f': '\f', '"': '"', "'": "'", '\\': '\\'}
#: The term of each IRI and each literal that was read, by its text in a file.
_TERMS = {}
_TERMS_MAX = 200000


class _Unread(Exception):
    """A line that the reader of this module leaves to rdflib."""


def _unescape(text):
    if '\\' not in text:
        return text

    def one(m):
        if m.group(1):
            return _CHARS[m.group(1)]
        if m.group(4) is not None:
            raise _Unread(text)
        code = int(m.group(2) or m.group(3), 16)
        if code > 0x10FFFF or 0xD800 <= code <= 0xDFFF:
            raise _Unread(text)
        return chr(code)

    return _UNESCAPE.sub(one, text)


def _read_term(token):
    """The term of an IRI or a literal of a file, as the parser of rdflib
    makes it. `Literal` gives a typed literal the text that rdflib keeps."""
    if token[0] == '<':
        return URIRef(_unescape(token[1:-1]))
    end = token.rindex('"')
    value, tail = _unescape(token[1:end]), token[end + 1:]
    if not tail:
        return Literal(value)
    if tail[0] == '@':
        return Literal(value, lang=tail[1:])
    return Literal(value, datatype=URIRef(_unescape(tail[3:-1])))


def parse_ntriples(data):
    """The triples of N-Triples text (a string, or bytes in UTF-8), as a set.

    Every term of N-Triples is read: an IRI, a blank node, a plain literal,
    a literal with a language or a type, and the escapes \\t \\b \\n \\r \\f
    \\" \\' \\\\ \\uXXXX and \\UXXXXXXXX. A blank node of the text is one new
    blank node in every triple of the text, as with rdflib. A text with a
    line that this reader does not know goes to the parser of rdflib as a
    whole, which reads it or raises its error."""
    text = data.decode('utf-8') if isinstance(data, (bytes, bytearray)) else data
    if len(_TERMS) > _TERMS_MAX:
        _TERMS.clear()
    terms, match = _TERMS, _NT_LINE.match
    nodes, out = {}, set()

    def term(token):
        if token[0] == '_':
            found = nodes.get(token)
            if found is None:
                found = nodes[token] = BNode()
            return found
        found = terms.get(token)
        if found is None:
            found = terms[token] = _read_term(token)
        return found

    try:
        for row in text.split('\n'):
            m = match(row)
            if m is None:
                rest = row.strip()
                if not rest or rest[0] == '#':
                    continue
                raise _Unread(row)
            s, p, o = m.groups()
            out.add((term(s), term(p), term(o)))
    except (_Unread, ValueError):
        g = rdflib.Graph()
        g.parse(data=data, format='nt')
        return set(g)
    return out


# ----------------------------------------------------------------- the sums

_BNODE = re.compile(r'(^|\s)_:\S+')


def digest(graph):
    """The SHA-256 sum of a graph: of its N-Triples lines, sorted, with a new
    line after each. The label of a blank node is left out, because it
    changes with each read. For a graph without a blank node, this is the sum
    of the file that `write_sorted` writes."""
    text = graph.serialize(format='nt')
    lines = sorted(_BNODE.sub(r'\1_:b', line) for line in text.splitlines() if line.strip())
    return hashlib.sha256(('\n'.join(lines) + '\n').encode('utf-8')).hexdigest()


def write_sorted(graph, path):
    """Write a graph as sorted N-Triples lines."""
    lines = sorted(line for line in graph.serialize(format='nt').splitlines() if line.strip())
    with open(path, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write('\n'.join(lines) + '\n')
    return path


def rules_hash(rules):
    """The SHA-256 sum of a rule set: of the texts of its rules, in their order."""
    return hashlib.sha256('\n'.join(r.text() for r in rules).encode('utf-8')).hexdigest()


def source_hash(source):
    """The SHA-256 sum of an ontology source: of the bytes of its files in
    their order, and of `digest` for a graph."""
    if isinstance(source, (rdflib.Graph, str, bytes)) or hasattr(source, '__fspath__'):
        source = [source]
    h = hashlib.sha256()
    for one in source:
        if isinstance(one, rdflib.Graph):
            h.update(digest(one).encode('ascii'))
        else:
            with open(os.fspath(one), 'rb') as fh:
                h.update(fh.read())
    return h.hexdigest()


# ---------------------------------------------------------------- the rules

def _atoms(graph, lst, variables):
    def arg(term):
        return ('var', str(term)) if term in variables else ('const', term)

    out = []
    for atom in Collection(graph, lst):
        kind = graph.value(atom, RDF.type)
        if kind == SWRL.ClassAtom:
            out.append(('class', graph.value(atom, SWRL.classPredicate), [arg(graph.value(atom, SWRL.argument1))]))
        elif kind in (SWRL.IndividualPropertyAtom, SWRL.DatavaluedPropertyAtom):
            out.append(('prop', graph.value(atom, SWRL.propertyPredicate),
                        [arg(graph.value(atom, SWRL.argument1)), arg(graph.value(atom, SWRL.argument2))]))
        elif kind == SWRL.BuiltinAtom:
            args = Collection(graph, graph.value(atom, SWRL.arguments))
            out.append(('builtin', graph.value(atom, SWRL.builtin), [arg(a) for a in args]))
        elif kind in (SWRL.SameIndividualAtom, SWRL.DifferentIndividualsAtom):
            out.append(('same' if kind == SWRL.SameIndividualAtom else 'different', None,
                        [arg(graph.value(atom, SWRL.argument1)), arg(graph.value(atom, SWRL.argument2))]))
        else:
            out.append(('other', kind, []))
    return out


def _closure(graph, node):
    """The triples of a rule: from its node through every blank node."""
    seen, todo, out = {node}, [node], set()
    while todo:
        s = todo.pop()
        for p, o in graph.predicate_objects(s):
            out.add((s, p, o))
            if isinstance(o, BNode) and o not in seen:
                seen.add(o)
                todo.append(o)
    return out


def rules(graph):
    """Every `swrl:Imp` of a graph, sorted by label."""
    variables = set(graph.subjects(RDF.type, SWRL.Variable))
    out = []
    for imp in graph.subjects(RDF.type, SWRL.Imp):
        label = str(graph.value(imp, RDFS.label) or (imp if isinstance(imp, URIRef) else ''))
        flag = graph.value(imp, ENABLED)
        out.append(Rule(imp, label, flag is None or str(flag).lower() != 'false',
                        _atoms(graph, graph.value(imp, SWRL.body), variables),
                        _atoms(graph, graph.value(imp, SWRL.head), variables),
                        _closure(graph, imp)))
    return sorted(out, key=lambda r: r.label)


def head_terms(rules):
    """(the properties, the classes) that a head of these rules produces: a
    rule triple has one of them."""
    props, classes = set(), set()
    for rule in rules:
        for kind, pred, _args in rule.head:
            if kind == 'class':
                classes.add(pred)
            elif kind == 'prop':
                props.add(pred)
    return props, classes


def rule_triples(triples, terms):
    """The triples that a rule can produce, as a graph: those with a property
    or a class of `terms` (see head_terms)."""
    props, classes = terms
    out = rdflib.Graph()
    for t in triples:
        if t[1] in props or (t[1] == RDF.type and t[2] in classes):
            out.add(t)
    return out


# ---------------------------------------------------------- the static part

def static(ontology=(), select=None, builtin=None, refuse=None, profile='full'):
    """The ontology and the selected rules, as a `Static`.

    select: the labels of the rules to keep, or None for every enabled rule.
        A label that no rule has raises a ReasonerError.
    builtin: a function that says whether the engine runs a built-in IRI.
    refuse: a function of a rule and of all selected rules. It gives the
        reason why the engine cannot run the rule, or None when it can.
    profile: 'full' keeps the ontology. 'rules' keeps its declarations and
        the selected rules, and leaves out every other axiom.
    """
    from .base import ReasonerError
    if profile not in PROFILES:
        raise ReasonerError('the profile is one of %s, not %r' % (', '.join(PROFILES), profile))
    st = Static()
    st.profile = profile
    g = st.graph
    for t in load(ontology):
        g.add(t)

    imports = list(g.triples((None, OWL.imports, None)))
    for t in imports:
        g.remove(t)
    if imports:
        st.notes.append('%d owl:imports left out: pass every needed file in `ontology`' % len(imports))

    found = rules(g)
    by_label = {}
    for r in found:
        by_label.setdefault(r.label, []).append(r)
    if select is not None:
        select = list(select)
        missing = [s for s in select if s not in by_label]
        if missing:
            raise ReasonerError('no swrl:Imp has the label: %s' % ', '.join(missing))
        twice = [s for s in select if len(by_label[s]) > 1]
        if twice:
            raise ReasonerError('more than one swrl:Imp has the label: %s' % ', '.join(twice))
    wanted = set(select) if select is not None else None
    #: The enabled rules of the selection: what an engine can refuse a rule for.
    candidates = [r for r in found if r.enabled and (wanted is None or r.label in wanted)]
    keep = []
    for r in found:
        if wanted is not None and r.label not in wanted:
            reason = None
        elif not r.enabled:
            reason = 'the rule is disabled (swrla:isRuleEnabled false)'
        elif any(kind == 'other' for kind, _p, _a in r.body + r.head):
            reason = 'an atom of a kind that this package does not read'
        else:
            lacking = sorted(b for b in r.builtins if not (builtin and builtin(b)))
            reason = ('the engine does not run the built-in ' + ', '.join(lacking)) if lacking else ''
            if not reason and refuse:
                reason = refuse(r, candidates) or ''
        if reason == '':
            keep.append(r)
            continue
        for t in r.triples:
            g.remove(t)
        if reason:
            st.skipped.append((r.label, reason))
    if select is not None:
        order = {s: i for i, s in enumerate(select)}
        keep.sort(key=lambda r: order[r.label])
    st.rules = keep

    if profile == 'rules':
        kept = rdflib.Graph()
        for kind in DECLARATIONS:
            for s in g.subjects(RDF.type, kind):
                kept.add((s, RDF.type, kind))
        for t in g.triples((None, RDF.type, SWRL.Variable)):
            kept.add(t)
        for r in keep:
            for t in r.triples:
                kept.add(t)
        st.notes.append('the profile `rules` keeps %d of the %d triples of the ontology: the declarations '
                        'and the selected rules' % (len(kept), len(g)))
        st.graph = g = kept

    for kind in (OWL.AnnotationProperty, OWL.ObjectProperty, OWL.DatatypeProperty):
        for s in g.subjects(RDF.type, kind):
            st.kinds[s] = kind
    st.classes = set(g.subjects(RDF.type, OWL.Class)) | set(g.subjects(RDF.type, RDFS.Class))
    st.props = {pred for r in keep for kind, pred, _args in r.body + r.head if kind == 'prop'}
    return st


# ------------------------------------------------------------ the data part

def _meta(term):
    return isinstance(term, URIRef) and str(term).startswith(META)


def _no_property(st, pred):
    """True for a predicate that is no property of the data: a term of RDF,
    RDFS, OWL or SWRL that no selected rule names. Without its declaration,
    a parser of the OWL API drops a triple with `rdf:subject`, and a rule
    that reads the property matches nothing."""
    return _meta(pred) and pred not in st.props


def individuals(st, data):
    """The individuals of the data: each subject with a class, and each end
    of a triple with a property that is no annotation property."""
    out = set()
    for s, p, o in data:
        if p == RDF.type:
            if not _meta(o):
                out.add(s)
        elif not _no_property(st, p) and st.kinds.get(p) != OWL.AnnotationProperty:
            out.add(s)
            if not isinstance(o, Literal):
                out.add(o)
    return out


def _namer(names, skolemize):
    """A function that gives a term its name for the engine: an IRI for a
    blank node. The IRI holds the label of the blank node, so a blank node
    has the same name in each pass. `names` keeps the way back."""
    def name(term):
        if skolemize and isinstance(term, BNode):
            iri = URIRef(SKOLEM + str(term))
            names[iri] = term
            return iri
        return term

    return name


#: The text of three IRIs. A loop over the data compares the text of a term
#: with `str.__eq__`, which is faster than the comparison of two rdflib terms.
_TYPE, _IMPORTS, _IMP = str(RDF.type), str(OWL.imports), str(SWRL.Imp)
_same = str.__eq__


class _Declared:
    """What the data of a `Data` uses, for one static part: the properties
    with a literal and with a resource as value, the classes, the
    individuals, and the IRIs with a type. `take` reads only new triples."""

    def __init__(self, st, form):
        self.st, self.form = st, form
        self.literal, self.resource, self.used = set(), set(), set()
        self.individuals, self.typed = set(), set()
        self._no_property = {}
        self._made = {}
        self.take(form.facts)

    def take(self, facts):
        st = self.st
        kinds, no_property = st.kinds, self._no_property
        literal, resource, used = self.literal, self.resource, self.used
        individuals, typed = self.individuals, self.typed
        for s, p, o in facts:
            if _same(p, _TYPE):
                if isinstance(s, URIRef):
                    typed.add(s)
                if not _meta(o):
                    used.add(o)
                    individuals.add(s)
                continue
            skip = no_property.get(p)
            if skip is None:
                skip = no_property[p] = _no_property(st, p)
            if skip:
                continue
            if isinstance(o, Literal):
                literal.add(p)
                if kinds.get(p) != OWL.AnnotationProperty:
                    individuals.add(s)
            else:
                resource.add(p)
                if kinds.get(p) != OWL.AnnotationProperty:
                    individuals.add(s)
                    individuals.add(o)
        self._made.clear()

    def declared(self):
        """Type what the data uses. Returns (the declarations, the number
        of them that the ontology does not hold, the properties with both
        kinds of value, the named individuals)."""
        found = self._made.get('declared')
        if found is None:
            st, facts = self.st, self.form.facts
            literal, resource = self.literal, self.resource
            out, added = set(), 0
            mixed = sorted(str(p) for p in (literal & resource) if p not in st.kinds)
            for p in literal | resource:
                kind = st.kinds.get(p)
                if kind is None:
                    kind = OWL.DatatypeProperty if p in literal and p not in resource else OWL.ObjectProperty
                    added += 1
                out.add((p, RDF.type, kind))
            for c in self.used:
                if isinstance(c, URIRef):
                    out.add((c, RDF.type, OWL.Class))
                    added += c not in st.classes
            named = {i for i in self.individuals
                     if isinstance(i, URIRef) and i not in st.classes and i not in st.kinds}
            stated = st.held()
            for i in named:
                t = (i, RDF.type, OWL.NamedIndividual)
                out.add(t)
                added += t not in stated and t not in facts
            found = self._made['declared'] = (out, added, mixed, named)
        return found

    def extra(self, declare, unique_names):
        """(the triples that a pass adds to the data, their N-Triples text,
        the notes). The result stays until the data grows."""
        key = (bool(declare), bool(unique_names))
        found = self._made.get(key)
        if found is None:
            facts = self.form.facts
            triples, notes, named = set(), [], set()
            if declare:
                out, added, mixed, named = self.declared()
                triples.update(t for t in out if t not in facts)
                if added:
                    notes.append('%d declarations added for terms that the ontology does not declare' % added)
                if mixed:
                    notes.append('declared as object properties, but the data also gives them literals: '
                                 + ', '.join(mixed))
            if unique_names:
                if not named:
                    named = self.typed
                if len(named) > 1:
                    # An owl:AllDifferent over an RDF list of the individuals.
                    members = sorted(named)
                    node, cells = BNode(), [BNode() for _ in members]
                    triples.add((node, RDF.type, OWL.AllDifferent))
                    triples.add((node, OWL.distinctMembers, cells[0]))
                    for i, member in enumerate(members):
                        triples.add((cells[i], RDF.first, member))
                        triples.add((cells[i], RDF.rest, cells[i + 1] if i + 1 < len(cells) else RDF.nil))
                    notes.append('all %d named individuals of the data are stated to differ' % len(named))
            found = self._made[key] = (triples, ntriples(triples), notes)
        return found


class _Form:
    """The triples of a `Data` under the names of an engine, with their
    lines of N-Triples."""

    def __init__(self, skolemize):
        self.skolemize = skolemize
        self.facts = set()
        self.names = {}
        self.lines = []
        self.states = {}

    def take(self, triples):
        facts, lines = self.facts, self.lines
        name = _namer(self.names, self.skolemize)
        blank = self.skolemize
        new = []
        size = len(facts)
        for t in triples:
            s, p, o = t
            if _same(p, _IMPORTS):
                continue
            if blank and (isinstance(s, BNode) or isinstance(o, BNode)):
                t = (name(s), p, name(o))
            facts.add(t)
            if len(facts) != size:
                size += 1
                lines.append(line(t))
                new.append(t)
        if new:
            for state in self.states.values():
                state.take(new)

    def state(self, st):
        found = self.states.get(st)
        if found is None:
            found = self.states[st] = _Declared(st, self)
        return found


class Data:
    """The data of some passes, prepared once: the triples, and what
    `data_part` makes of them for each engine and each static part.

    A box of a run has several passes over almost the same data, in more
    than one session. The caller makes one `Data` for them, gives it to
    `session.reason` in place of a graph, and adds the triples that a pass
    derived (`add`). The data only grows. Then a pass prepares the new
    triples alone, and writes the lines that are there already."""

    def __init__(self, triples=()):
        #: The triples, as the caller gave them.
        self.triples = set()
        #: True when the data holds a swrl:Imp, which a session does not take.
        self.rules = False
        self._forms = {}
        self.add(triples)

    def add(self, triples):
        """Put triples into the data. Returns the triples that are new."""
        held = self.triples
        size = len(held)
        new = []
        for t in triples:
            held.add(t)
            if len(held) != size:
                size += 1
                new.append(t)
                if _same(t[2], _IMP) and t[1] == RDF.type and isinstance(t[2], URIRef):
                    self.rules = True
        if new:
            for form in self._forms.values():
                form.take(new)
        return new

    def form(self, skolemize):
        key = bool(skolemize)
        found = self._forms.get(key)
        if found is None:
            found = self._forms[key] = _Form(key)
            found.take(self.triples)
        return found

    def __iter__(self):
        return iter(self.triples)

    def __len__(self):
        return len(self.triples)

    def __contains__(self, triple):
        return triple in self.triples


def change_part(part, added=(), removed=(), skolemize=True):
    """Change the data of a `Part` in place: take out the triples `removed`,
    then put in the triples `added`. Returns (the triples that the data
    gained, the triples that it lost), as sets with the names of the engine.
    A triple that the data already holds is not gained, and a triple that it
    does not hold is not lost.

    Only the changed triples are prepared. So the part must be one without
    declarations and without a statement of difference (`declare=False`,
    `unique_names=False` of `data_part`). The number of individuals is not
    counted again: `part.individuals` is None after a change. A part that
    shares its triples with a `Data` gets its own copy first."""
    from .base import ReasonerError
    if part._shared:
        part.facts, part._names, part._shared = set(part.facts), dict(part._names), False
    part._text = None
    facts = part.facts
    name = _namer(part._names, skolemize)

    def named(triples):
        out = set()
        for s, pr, o in triples:
            if pr == RDF.type and o == SWRL.Imp:
                raise ReasonerError('the changes hold a swrl:Imp. Pass the rules in `ontology`: a session '
                                    'reads them once, when it opens.')
            if pr != OWL.imports:
                out.add((name(s), pr, name(o)))
        return out

    gone = {t for t in named(removed) if t in facts}
    new = named(added)
    minus = gone - new
    plus = {t for t in new if t not in facts}
    facts.difference_update(minus)
    facts.update(plus)
    part.triples_in = len(facts)
    part.individuals = None
    part.notes = []
    return plus, minus


def data_part(st, data, declare=True, skolemize=True, unique_names=False):
    """The data of one pass for the static part `st`, as a `Part`. `data`
    is a graph, a path, or a `Data`. With a `Data`, the part shares the
    triples of the data: prepare the next pass after the pass is read."""
    from .base import ReasonerError
    if not isinstance(data, Data):
        data = Data(load(data))
    if data.rules:
        raise ReasonerError('the data holds a swrl:Imp. Pass the rules in `ontology`: a session reads them '
                            'once, when it opens.')
    form = data.form(skolemize)
    state = form.state(st)
    part = Part(st)
    part.facts, part._names, part._shared = form.facts, form.names, True
    if form.names:
        part.notes.append('%d blank nodes of the data got an IRI for the pass' % len(form.names))
    part.triples_in = len(form.facts)
    part.individuals = len(state.individuals)
    text = ''
    if declare or unique_names:
        part.extra, text, notes = state.extra(declare, unique_names)
        part.notes += notes
    part._text = (form.lines, text)
    return part
