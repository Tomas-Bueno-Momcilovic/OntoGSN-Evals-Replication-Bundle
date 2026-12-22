"""A join order for rdflib's SPARQL engine that follows the shared variables.

rdflib evaluates the triple patterns of a group in the order of how many of
their terms are unbound (`evaluate.evalPart`, which sorts each group again
when it runs). So every pattern of the form `?x a <Class>` comes first,
before any pattern that joins two of them, and the engine forms their cross
product. The augmentation's rule group truth_from_report has five such patterns (solution,
artefact, part, mechanism, report). Over a case with tens of reports and
parts, that product has millions of rows. Under that order, the rule group
truth_from_report takes many minutes over one audit.

`greedy_order()` registers an evaluation of a group, through rdflib's own
hook for that (`CUSTOM_EVALS`), that takes one pattern at a time: a pattern
that shares a variable with what is bound already, if there is one, and
among those the one with the fewest unbound terms. What is bound already
includes the bindings the group is evaluated with (the outer solution, for a
group inside FILTER EXISTS). The order changes how long a query takes, never
what it answers.

The builder of the OntoGSN Workbench enters it around the augmentation's
rules (`connect.apply_issue_rules` there). The store rdflib enters it around
each query, unless the option `plain` is given (`tools/ac/stores.py`).
"""

from __future__ import annotations

import contextlib
import threading

_lock = threading.Lock()
_KEY = 'fincomp-ac-greedy-bgp'


def _is_var(term):
    from rdflib import BNode, Variable
    return isinstance(term, (Variable, BNode))


def reorder(triples, bound=None):
    """The triple patterns of one group, in the order to evaluate them.
    `bound(term)` says whether a variable is bound already."""
    from rdflib import Literal
    bound = bound or (lambda term: False)
    rest = list(triples)
    count = {}
    for t in rest:
        for c in t:
            if _is_var(c):
                count[c] = count.get(c, 0) + 1
    known = {c for t in rest for c in t if _is_var(c) and bound(c)}
    out = []
    while rest:
        def key(item):
            i, t = item
            unbound = sum(1 for c in t if _is_var(c) and c not in known)
            joined = any(_is_var(c) and c in known for c in t)
            return (
                0 if (joined or not known or unbound == 0) else 1,   # stay with what is bound
                unbound,                                              # the fewest terms unbound
                -sum(count.get(c, 0) for c in t if _is_var(c)),       # the most joins
                isinstance(t[2], Literal) is False,                   # a literal object narrows most
                i,                                                    # else as written
            )
        i, best = min(enumerate(rest), key=key)
        out.append(best)
        known.update(c for c in best if _is_var(c))
        rest.pop(i)
    return out


def _eval_bgp(ctx, part):
    """rdflib's custom evaluation of one part: a group of triple patterns,
    in the greedy order. Anything else is left to rdflib."""
    if part.name != 'BGP':
        raise NotImplementedError
    from rdflib.plugins.sparql.evaluate import evalBGP
    return evalBGP(ctx, reorder(part.triples, lambda term: ctx[term] is not None))


@contextlib.contextmanager
def greedy_order():
    """rdflib evaluates every group of triple patterns in the greedy order
    while this is entered."""
    from rdflib.plugins.sparql import CUSTOM_EVALS
    with _lock:
        CUSTOM_EVALS[_KEY] = _eval_bgp
        try:
            yield
        finally:
            CUSTOM_EVALS.pop(_KEY, None)
