"""Checks of the aggregation operator. Run: python3 -m pytest tests  (or python3 tests/test_aggstrategy.py)"""
import itertools
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from aggstrategy import aggregate_outcomes, combine  # noqa: E402

VALUES = ["all", "some", "none"]


def expected(values):
    if all(v == "all" for v in values):
        return "all"
    if all(v == "none" for v in values):
        return "none"
    return "some"


def test_combine_table():
    for a, b in itertools.product(VALUES, repeat=2):
        assert combine(a, b) == expected([a, b])


def test_commutative_and_associative():
    for a, b, c in itertools.product(VALUES, repeat=3):
        assert combine(a, b) == combine(b, a)
        assert combine(combine(a, b), c) == combine(a, combine(b, c))


def test_order_independent_aggregation():
    for n in (1, 2, 3, 4):
        for pos in itertools.product(VALUES, repeat=n):
            for neg in itertools.product(["some", "none"], repeat=n):
                pairs = list(zip(pos, neg))
                for perm in itertools.permutations(pairs):
                    assert aggregate_outcomes(list(perm)) == (expected(pos), expected(neg))


if __name__ == "__main__":
    test_combine_table()
    test_commutative_and_associative()
    test_order_independent_aggregation()
    print("all aggregation tests passed")
