"""Openllet: an OWL 2 DL reasoner, the maintained fork of Pellet.

Openllet applies the OWL semantics of the ontology and the SWRL rules together.
It runs the `swrlb:` built-ins and no `swrlx:` built-in, so a rule with
`swrlx:makeOWLThing` goes to `result.skipped`. It applies a rule to named
individuals only (the preparation gives each blank node an IRI for that). When
the graph holds a contradiction, `result.consistent` is False and nothing is
inferred.

It applies a property atom with one variable twice, `p(?x, ?x)`, to every
pair, when another rule of the session reads `p` with two variables. Such a
rule goes to `result.skipped` (`refuses`). Alone it runs.

Needs a JDK 11 or newer. Maven fetches the library on the first pass.
"""

from __future__ import annotations

from ._owlapi import OwlapiReasoner
from .prepare import SWRLB


class Openllet(OwlapiReasoner):
    name = 'openllet'
    factory = 'openllet.owlapi.OpenlletReasonerFactory'

    def builtin(self, iri):
        return iri.startswith(SWRLB)

    def refuses(self, rule, rules=()):
        # Openllet 2.6.5, on the rules RL-GSN-support_cycle_invalidation and RL-GSN-support_cycle_relationship_invalidation of OntoGSN. The rules
        # share one node of the rule network per kind of atom. `AlphaEdgeNode.matches` accepts every
        # atom of its property with two variables, also `p(?x, ?x)`. So
        # when the node of `p(?a, ?b)` is there first, the atom `p(?x, ?x)`
        # takes it, and the rule fires for every pair. Which atom comes
        # first is not ours to set, so the rule is refused for each order.
        twice = {pred for kind, pred, args in rule.body if kind == 'prop' and self._variables(args) == 1}
        plain = {pred for other in rules for kind, pred, args in other.body
                 if kind == 'prop' and self._variables(args) == 2}
        if twice & plain:
            return ('Openllet applies an atom with one variable twice to every pair, next to a rule that '
                    'reads the same property with two variables')
        return None

    @staticmethod
    def _variables(args):
        """The number of different variables of a property atom with two
        variables, or 0 when an argument is a constant."""
        if len(args) != 2 or any(what != 'var' for what, _name in args):
            return 0
        return len({name for _what, name in args})
