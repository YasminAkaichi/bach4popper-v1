"""Symbolic aggregation of the local evaluations returned by the clients.

Each client returns, for the current hypothesis, a pair of outcomes
(positive outcome, negative outcome) with values in {"all", "some", "none"},
and a score (TP + TN on its local data).

The server combines them with the commutative and associative operator
"oplus" (Definition 25 of the Bach4Popper paper):

    o1 (+) o2 = all   if o1 = o2 = all
              = none  if o1 = o2 = none
              = some  otherwise

and sums the local scores. Under the federated-partition assumption, the
aggregated outcome and score are exactly those that centralized Popper
would compute on the union of the local data.
"""

from functools import reduce

ALL, SOME, NONE = "all", "some", "none"
VALID = (ALL, SOME, NONE)


def combine(o1, o2):
    """The oplus operator on single outcomes."""
    if o1 not in VALID or o2 not in VALID:
        raise ValueError(f"invalid outcome: {o1!r}, {o2!r}")
    return o1 if o1 == o2 else SOME


def aggregate_outcomes(outcomes):
    """Aggregate a non-empty list of (positive, negative) outcome pairs.

    The result does not depend on the order of the clients.
    """
    if not outcomes:
        raise ValueError("no client outcome to aggregate")
    pos = reduce(combine, (p for p, _ in outcomes))
    neg = reduce(combine, (n for _, n in outcomes))
    return (pos, neg)


def aggregate_scores(scores):
    """Global score = sum of the local scores (TP + TN)."""
    return sum(scores)
