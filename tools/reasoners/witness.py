"""Data that makes a SWRL rule fire: witnesses of its body.

    from reasoners import prepare, witness

    st = prepare.static(ontology)
    rule = st.rules[0]
    plan = witness.plan(rule.body, rule.head, st.kinds)
    data = witness.data(plan, 'RL-GSN-solution_propagation_true', 100)          # 100 matches of the body, as a set of triples
    want = witness.expected(plan, 'RL-GSN-solution_propagation_true', 100)      # what the head gives for them
    lost = witness.missing(want, result.rule_triples, lambda term: term in nodes)

A witness is one match of the body of a rule. Each variable gets a name of
its own, and each atom of the body becomes one triple. So one witness makes
the rule fire once, and k witnesses make it fire k times. The witnesses of a
rule share no name, only the constants of the rule.

| A variable | What it gets |
| --- | --- |
| The second argument of a data property (`kinds` says which property is one) | A literal: `"<name> <number> <variable>"` |
| The first argument of `swrlx:makeOWLThing`, or a variable of the head that the body does not bind | Nothing in the data. The rule makes this node, and the expected triples hold `NEW` in its place |
| Every other variable | An IRI: `<BASE><name>/<number>#<variable>` |

| An atom of the body | What it gives |
| --- | --- |
| A class atom | `x rdf:type C` |
| A property atom | `x p y` |
| A DifferentIndividualsAtom | No triple: two variables have two names. `plan.different` is True, because an OWL reasoner needs the statement that the individuals differ |
| `swrlx:makeOWLThing` | No triple |
| Another built-in, or a SameIndividualAtom | A `WitnessError`: this module cannot make data for it |

`extra` adds triples to each witness that no atom of the body gives, for a
second form of the rule that reads more than the SWRL form does. A term of
such a triple is an IRI, a literal, or the name of a variable with a
question mark: `('?A', SCHEMA.identifier, '?idA')`. A variable that only
`extra` names gets a name by the same rules.

The expected triples are the atoms of the head with the same names. They
are the least that an engine must derive. An engine can derive more, for
example when the result of the rule is a match of the rule again.

This module knows no vocabulary but RDF, OWL and SWRL.
"""

from __future__ import annotations

import re

from rdflib import Literal, URIRef
from rdflib.namespace import OWL, RDF

from .prepare import MAKE_THING

#: The start of the name of an individual of a witness.
BASE = 'https://example.org/witness/'
#: What stands for a node that the rule makes, in the expected triples.
NEW = URIRef(BASE + 'new')


class WitnessError(Exception):
    """A rule that this module cannot make data for. The text says why."""


class Plan:
    """What the witnesses of one rule are made of."""

    def __init__(self):
        #: The triples of one witness and of its result, as (subject,
        #: predicate, object). A subject or an object is a term, or the name
        #: of a variable with a question mark.
        self.body, self.head = [], []
        #: The variables that get a literal, and those that the rule makes.
        self.literals, self.new = set(), set()
        #: True when the body holds a DifferentIndividualsAtom.
        self.different = False


def _term(arg):
    what, name = arg
    return '?' + re.split('[#/]', name)[-1] if what == 'var' else name


def _variable(term):
    return type(term) is str


def plan(body, head, kinds=None, extra=()):
    """The plan of the witnesses of a rule, from the atoms of its body and
    its head (see `prepare.Rule`). `kinds` gives the kind of a declared
    property (`prepare.Static.kinds`). `extra` holds more triples of a
    witness (see the module docstring)."""
    kinds = kinds or {}
    out = Plan()
    for kind, pred, args in body:
        if kind == 'builtin':
            if str(pred) != MAKE_THING:
                raise WitnessError('no data for the built-in %s' % pred)
            if args and args[0][0] == 'var':
                out.new.add(_term(args[0]))
        elif kind == 'different':
            out.different = True
        elif kind not in ('class', 'prop'):
            raise WitnessError('no data for an atom of the kind %s' % kind)

    def triples(atoms):
        return [(_term(args[0]), RDF.type, pred) if kind == 'class' else (_term(args[0]), pred, _term(args[1]))
                for kind, pred, args in atoms if kind in ('class', 'prop')]

    out.body = triples(body)
    out.body += [t for t in extra if t not in out.body]
    bound = set()
    for s, p, o in out.body:
        if _variable(o) and kinds.get(p) == OWL.DatatypeProperty:
            out.literals.add(o)
        bound |= {x for x in (s, o) if _variable(x)}
    if out.new & bound:
        raise WitnessError('a triple of the data reads a node that the rule makes: %s'
                           % ', '.join(sorted(out.new & bound)))
    lost = sorted(s for s, _p, _o in out.body if s in out.literals)
    if lost:
        raise WitnessError('a variable is a data value and a subject: %s' % ', '.join(lost))
    # A head triple that the body holds is no result.
    out.head = [t for t in triples(head) if t not in out.body]
    for s, _p, o in out.head:
        out.new |= {x for x in (s, o) if _variable(x) and x not in bound}
    return out


def _fill(found, triples, name, numbers):
    def term(x, number):
        if not _variable(x):
            return x
        if x in found.new:
            return NEW
        if x in found.literals:
            return Literal('%s %d %s' % (name, number, x[1:]))
        return URIRef('%s%s/%d#%s' % (BASE, name, number, x[1:]))

    return {(term(s, n), p, term(o, n)) for n in numbers for s, p, o in triples}


def data(found, name, k, first=1):
    """The triples of k witnesses of a plan. `name` is part of every name of
    an individual, so the witnesses of two rules share none."""
    return _fill(found, found.body, name, range(first, first + k))


def expected(found, name, k, first=1):
    """The triples that the head gives for the same k witnesses. A node that
    the rule makes is `NEW`."""
    return _fill(found, found.head, name, range(first, first + k))


def missing(want, derived, known):
    """The expected triples that the derived triples lack. `known(term)` says
    whether the data holds a term. A subject of a derived triple that the
    data does not hold is a node that the rule made, and it counts as `NEW`.
    So two new nodes are not told apart."""
    made = {t[0] for t in derived if not known(t[0])}
    got = {tuple(NEW if x in made else x for x in t) for t in derived} if made else set(derived)
    return {t for t in want if t not in got}
