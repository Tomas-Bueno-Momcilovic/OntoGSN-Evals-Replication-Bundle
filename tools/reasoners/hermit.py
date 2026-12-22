"""HermiT: an OWL 2 DL reasoner with DL-safe rules.

HermiT applies the OWL semantics of the ontology and the SWRL rules together.
It runs no SWRL built-in at all, so every rule with a built-in goes to
`result.skipped`. A rule binds named individuals only (the preparation gives
each blank node an IRI for that). When the graph holds a contradiction,
`result.consistent` is False and nothing is inferred.

HermiT answers a question for data values with the stated values only. So the
bridge asks, for each individual, whether HermiT entails each data value that
a rule head can set. That is one test per individual, property and value, and
its time is in `ms['extract']`.

Two defects, found by test. HermiT does not apply a rule whose body and head
hold the same data property with the same constant, for example
`true(?s, true) -> true(?g, true)`. And next to a rule that tests a derived
data property with one constant and sets a data value with another constant,
for example `true(?b, true) ... -> valid(?b, false)`, HermiT no longer
entails the values of that data property. Such rules go to `result.skipped`.

Both defects have one cause. The rule normalizer of
HermiT 1.4.5.519 gives an atom `p(?x, c)` with a literal `c` one internal class
for all rules, and it states only the direction of the first use
(`OWLNormalization.java`, lines 1199, 1210 and 1282). After a first use in a
body, a rule head does not entail the value. After a first use in a head, a
rule body does not match a stated value. HermiT takes the rules from a hash
set, and the hash of a rule holds its annotations (line 417). So even the text
of an annotation decides which values HermiT loses. This module gives HermiT
each body atom `p(?x, c)` as `p(?x, ?v), {c}(?v)`: the same rule, without the
shared class (`body_constants`). The module refuses the rules of the two
defects also with this change, so rule set B has 14 rules.
`Hermit(rewrite=False)` gives HermiT the rules as they are.

Needs a JDK 11 or newer. Maven fetches the library on the first pass.
"""

from __future__ import annotations

import urllib.parse

from rdflib import BNode, Graph, Literal, URIRef
from rdflib.collection import Collection
from rdflib.namespace import OWL, RDF, RDFS

from ._owlapi import OwlapiReasoner
from .prepare import SWRL

#: The namespace of the variables that `body_constants` adds.
VALUE = 'urn:fincomp:hermit:value#'


def body_constants(graph):
    """A copy of the graph in which each body atom `p(?x, c)` of a rule, with
    a literal `c`, is `p(?x, ?v), {c}(?v)`. The new variable `?v` takes its
    name from the label of the rule and the place of the atom, so the file is
    the same in each session. Returns (the copy, the number of atoms)."""
    g = Graph()
    g += graph
    count = 0
    for imp in list(g.subjects(RDF.type, SWRL.Imp)):
        body = g.value(imp, SWRL.body)
        if body is None:
            continue
        label = g.value(imp, RDFS.label)
        added = []
        for place, atom in enumerate(list(Collection(g, body))):
            value = g.value(atom, SWRL.argument2)
            if g.value(atom, RDF.type) != SWRL.DatavaluedPropertyAtom or not isinstance(value, Literal):
                continue
            variable = URIRef(VALUE + urllib.parse.quote('%s-%d' % (label, place), safe=''))
            g.add((variable, RDF.type, SWRL.Variable))
            g.set((atom, SWRL.argument2, variable))
            one, datatype, atom_range = BNode(), BNode(), BNode()
            Collection(g, one, [value])
            g.add((datatype, RDF.type, RDFS.Datatype))
            g.add((datatype, OWL.oneOf, one))
            g.add((atom_range, RDF.type, SWRL.DataRangeAtom))
            g.add((atom_range, SWRL.dataRange, datatype))
            g.add((atom_range, SWRL.argument1, variable))
            added.append(atom_range)
        if not added:
            continue
        typed = (body, RDF.type, SWRL.AtomList) in g
        cells = Collection(g, body)
        for atom_range in added:
            cells.append(atom_range)
        node = body
        while typed and node != RDF.nil:
            g.add((node, RDF.type, SWRL.AtomList))
            node = g.value(node, RDF.rest)
        count += len(added)
    return g, count


class Hermit(OwlapiReasoner):
    name = 'hermit'
    factory = 'org.semanticweb.HermiT.ReasonerFactory'
    data_values = 'test'

    def __init__(self, memory=None, ask='rules', rewrite=True):
        super().__init__(memory, ask)
        #: True gives HermiT each body atom `p(?x, c)` as `p(?x, ?v), {c}(?v)`
        #: (`body_constants`). False gives the rules as they are, with the defect.
        self.rewrite = rewrite

    def ontology_graph(self, session):
        if not self.rewrite:
            return session.static.graph
        graph, count = body_constants(session.static.graph)
        session.state['body_constants'] = count
        return graph

    def _pass(self, session, part, work, result, timeout):
        derived = super()._pass(session, part, work, result, timeout)
        if session.state.get('body_constants'):
            result.notes.append('HermiT got %d body atoms p(?x, c) with a literal c as p(?x, ?v), {c}(?v)'
                                % session.state['body_constants'])
        return derived

    def builtin(self, iri):
        return False

    @staticmethod
    def _constants(atoms):
        """(property, constant) of each data atom with a constant."""
        return {(pred, args[1][1]) for kind, pred, args in atoms
                if kind == 'prop' and args[1][0] == 'const' and isinstance(args[1][1], Literal)}

    def refuses(self, rule, rules=()):
        # HermiT 1.4.5.519: such a rule adds
        # nothing, also not its other head atoms.
        body, head = self._constants(rule.body), self._constants(rule.head)
        if body & head:
            return ('HermiT does not apply a rule whose body and head hold the same data property '
                    'with the same constant')
        # Found by test: next to such a rule, HermiT no longer entails the
        # value that the other rule sets. The test rule
        # `lifted(?b, true) -> flag(?b, false)` takes `lifted(g, true)` away,
        # and `lifted(?b, true) -> flag(?b, true)` does not. Rule
        # RL-GSN-defeated_invalidation of OntoGSN has this form.
        derived = {pred for other in rules for pred, _value in self._constants(other.head)}
        tested = {value for pred, value in body if pred in derived}
        if tested and any(value not in tested for _pred, value in head):
            return ('HermiT loses a data value that another rule sets, next to a rule that tests that data '
                    'property with one constant and sets a data value with another constant')
        # Found by test, with rule RL-GSN-contradictory_goal_truth of OntoGSN: next to a
        # rule whose body tests one derived data property with two constants,
        # HermiT loses the values of that property too.
        twice = {pred for pred, _value in body if pred in derived
                 and len({value for p, value in body if p == pred}) > 1}
        if twice:
            return ('HermiT loses a data value that another rule sets, next to a rule whose body tests that '
                    'data property with two constants')
        return None
