"""Tests for the LTLf (linear temporal logic over finite traces) evaluator.

Context: Certified Causal Replay (CCR) packet P4.1. These tests pin down the
finite-trace semantics implemented in ``vulcan_continuum.ccr.ltl``.

Hand-computed truth tables use 3-state traces over atoms ``p``, ``q``.
Property tests use Hypothesis with bounded settings to keep the suite fast.
"""

from __future__ import annotations

import pytest
from hypothesis import given, settings, strategies as st

from vulcan_continuum.ccr.ltl import (
    Always,
    And,
    Atom,
    Eventually,
    Next,
    Not,
    Or,
    Until,
    evaluate,
)

ATOM_NAMES = ["p", "q", "r"]


def state(*names: str) -> frozenset[str]:
    return frozenset(names)


# ---------------------------------------------------------------------------
# Hand-computed truth tables over 3-state traces.
# ---------------------------------------------------------------------------


class TestHandComputed:
    def test_atom_present(self):
        trace = [state("p"), state(), state("q")]
        assert evaluate(Atom("p"), trace, 0) is True
        assert evaluate(Atom("q"), trace, 0) is False
        assert evaluate(Atom("q"), trace, 2) is True

    def test_atom_out_of_range_is_false(self):
        trace = [state("p")]
        assert evaluate(Atom("p"), trace, 1) is False
        assert evaluate(Atom("p"), trace, 5) is False

    def test_not(self):
        trace = [state("p"), state(), state("q")]
        assert evaluate(Not(Atom("p")), trace, 0) is False
        assert evaluate(Not(Atom("p")), trace, 1) is True

    def test_and(self):
        trace = [state("p", "q"), state("p"), state()]
        assert evaluate(And(Atom("p"), Atom("q")), trace, 0) is True
        assert evaluate(And(Atom("p"), Atom("q")), trace, 1) is False
        assert evaluate(And(Atom("p"), Atom("q")), trace, 2) is False

    def test_or(self):
        trace = [state("p"), state("q"), state()]
        assert evaluate(Or(Atom("p"), Atom("q")), trace, 0) is True
        assert evaluate(Or(Atom("p"), Atom("q")), trace, 1) is True
        assert evaluate(Or(Atom("p"), Atom("q")), trace, 2) is False

    def test_next_strong_at_last_instant_is_false(self):
        trace = [state("p"), state("q"), state("r")]
        # Next at the last instant: position+1 == len(trace) -> False.
        assert evaluate(Next(Atom("r")), trace, 2) is False
        # Next in the middle: looks one step ahead.
        assert evaluate(Next(Atom("r")), trace, 1) is True
        assert evaluate(Next(Atom("q")), trace, 0) is True

    def test_next_beyond_end_is_false(self):
        trace = [state("p"), state("q")]
        assert evaluate(Next(Atom("p")), trace, 5) is False

    def test_until_b_holds_at_position_zero(self):
        # Until(a, b): b holds at position 0 -> True regardless of a.
        trace = [state("b"), state(), state()]
        assert evaluate(Until(Atom("a"), Atom("b")), trace, 0) is True

    def test_until_requires_a_to_hold_until_b(self):
        # a holds at 0,1; b holds at 2 -> True.
        trace = [state("a"), state("a"), state("b")]
        assert evaluate(Until(Atom("a"), Atom("b")), trace, 0) is True

    def test_until_fails_when_a_breaks_before_b(self):
        # a holds at 0, fails at 1, b never holds -> False.
        trace = [state("a"), state(), state()]
        assert evaluate(Until(Atom("a"), Atom("b")), trace, 0) is False

    def test_until_fails_when_b_never_holds(self):
        trace = [state("a"), state("a"), state("a")]
        assert evaluate(Until(Atom("a"), Atom("b")), trace, 0) is False

    def test_until_at_position_beyond_end_is_false(self):
        trace = [state("a"), state("b")]
        assert evaluate(Until(Atom("a"), Atom("b")), trace, 5) is False

    def test_eventually_basic(self):
        trace = [state(), state(), state("p")]
        assert evaluate(Eventually(Atom("p")), trace, 0) is True
        assert evaluate(Eventually(Atom("q")), trace, 0) is False

    def test_eventually_at_position_beyond_end_is_false(self):
        trace = [state("p")]
        assert evaluate(Eventually(Atom("p")), trace, 5) is False

    def test_always_basic(self):
        trace = [state("p"), state("p"), state("p")]
        assert evaluate(Always(Atom("p")), trace, 0) is True
        trace2 = [state("p"), state(), state("p")]
        assert evaluate(Always(Atom("p")), trace2, 0) is False

    def test_always_at_position_beyond_end_is_true(self):
        # No instants to violate the formula -> vacuously True.
        trace = [state("p")]
        assert evaluate(Always(Atom("p")), trace, 5) is True


# ---------------------------------------------------------------------------
# Empty-trace semantics (explicitly required by the spec).
# ---------------------------------------------------------------------------


class TestEmptyTrace:
    def test_always_on_empty_trace_is_true(self):
        assert evaluate(Always(Atom("p")), [], 0) is True

    def test_eventually_on_empty_trace_is_false(self):
        assert evaluate(Eventually(Atom("p")), [], 0) is False

    def test_atom_on_empty_trace_is_false(self):
        assert evaluate(Atom("p"), [], 0) is False

    def test_next_on_empty_trace_is_false(self):
        assert evaluate(Next(Atom("p")), [], 0) is False

    def test_until_on_empty_trace_is_false(self):
        assert evaluate(Until(Atom("p"), Atom("q")), [], 0) is False

    def test_not_eventually_on_empty_trace_is_true(self):
        assert evaluate(Not(Eventually(Atom("p"))), [], 0) is True


# ---------------------------------------------------------------------------
# Semantic identities the spec asks us to assert.
# ---------------------------------------------------------------------------


class TestIdentities:
    def test_eventually_is_until_true(self):
        trace = [state(), state("p"), state()]
        # Eventually f == Until(TRUE, f). TRUE is represented by Or(p, Not(p)).
        true_formula = Or(Atom("p"), Not(Atom("p")))
        f = Atom("p")
        assert evaluate(Eventually(f), trace, 0) == evaluate(
            Until(true_formula, f), trace, 0
        )

    def test_always_is_not_eventually_not(self):
        trace = [state("p"), state("p"), state()]
        f = Atom("p")
        assert evaluate(Always(f), trace, 0) == evaluate(
            Not(Eventually(Not(f))), trace, 0
        )

    def test_nested_not_eventually(self):
        trace = [state("p"), state(), state("q")]
        # Not(Eventually(Not(p))) == Always(p).
        assert evaluate(Not(Eventually(Not(Atom("p")))), trace, 0) == evaluate(
            Always(Atom("p")), trace, 0
        )
        # Double negation: Not(Not(f)) == f.
        assert evaluate(Not(Not(Atom("p"))), trace, 0) == evaluate(
            Atom("p"), trace, 0
        )


# ---------------------------------------------------------------------------
# Hypothesis property tests.
# ---------------------------------------------------------------------------


# Strategy: generate random formulas of bounded depth over ATOM_NAMES.
def _formula_strategy(depth: int) -> st.SearchStrategy[object]:
    if depth <= 0:
        return st.builds(Atom, st.sampled_from(ATOM_NAMES))
    atom = st.builds(Atom, st.sampled_from(ATOM_NAMES))
    rec = _formula_strategy(depth - 1)
    return st.one_of(
        atom,
        st.builds(Not, rec),
        st.builds(And, rec, rec),
        st.builds(Or, rec, rec),
        st.builds(Next, rec),
        st.builds(Until, rec, rec),
        st.builds(Eventually, rec),
        st.builds(Always, rec),
    )


formula = _formula_strategy(4)


@st.composite
def trace(draw):
    size = draw(st.integers(min_value=0, max_value=6))
    instants = []
    for _ in range(size):
        names = draw(
            st.lists(st.sampled_from(ATOM_NAMES), max_size=3, unique=True)
        )
        instants.append(frozenset(names))
    return instants


class TestProperties:
    @given(f=formula, trace=trace())
    @settings(max_examples=200, deadline=None)
    def test_not_is_negation(self, f, trace):
        assert evaluate(Not(f), trace, 0) is (not evaluate(f, trace, 0))

    @given(f=formula, trace=trace())
    @settings(max_examples=200, deadline=None)
    def test_eventually_is_not_always_not(self, f, trace):
        assert evaluate(Eventually(f), trace, 0) == evaluate(
            Not(Always(Not(f))), trace, 0
        )

    @given(f=formula, trace=trace())
    @settings(max_examples=200, deadline=None)
    def test_always_iff_all_positions(self, f, trace):
        expected = all(evaluate(f, trace, i) for i in range(len(trace)))
        assert evaluate(Always(f), trace, 0) is expected

    @given(f=formula, trace=trace())
    @settings(max_examples=200, deadline=None)
    def test_eventually_iff_any_position(self, f, trace):
        expected = any(evaluate(f, trace, i) for i in range(len(trace)))
        assert evaluate(Eventually(f), trace, 0) is expected

    @given(f=formula, trace=trace())
    @settings(max_examples=200, deadline=None)
    def test_next_advances_one_strong(self, f, trace):
        if len(trace) <= 1:
            # Strong next needs a successor instant.
            assert evaluate(Next(f), trace, 0) is False
        else:
            assert evaluate(Next(f), trace, 0) == evaluate(f, trace, 1)
