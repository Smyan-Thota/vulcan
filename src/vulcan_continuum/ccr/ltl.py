"""LTLf (linear temporal logic over finite traces) evaluator.

Context: Certified Causal Replay (CCR) packet P4.1. This module is CCR's
formal oracle: it checks whether a temporal formula holds at a given
position of a finite event trace. Formulas are built programmatically as
frozen dataclasses (no string parser) — parsers are where small agents sink
time, and CCR only ever needs the in-process AST.

Trace model: a trace is a sequence of instants; each instant is the set of
propositions true at that instant (a ``frozenset[str]``). Semantics follow
the standard LTLf strong interpretation: ``Next`` requires a successor
instant, and ``Always`` is vacuously true on a (suffix of) empty trace.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Union

__all__ = [
    "Atom",
    "Not",
    "And",
    "Or",
    "Next",
    "Until",
    "Eventually",
    "Always",
    "Formula",
    "evaluate",
]


@dataclass(frozen=True)
class Atom:
    name: str


@dataclass(frozen=True)
class Not:
    f: "Formula"


@dataclass(frozen=True)
class And:
    left: "Formula"
    right: "Formula"


@dataclass(frozen=True)
class Or:
    left: "Formula"
    right: "Formula"


@dataclass(frozen=True)
class Next:
    f: "Formula"


@dataclass(frozen=True)
class Until:
    left: "Formula"
    right: "Formula"


@dataclass(frozen=True)
class Eventually:
    f: "Formula"


@dataclass(frozen=True)
class Always:
    f: "Formula"


Formula = Union[Atom, Not, And, Or, Next, Until, Eventually, Always]


def evaluate(formula: Formula, trace: Sequence[frozenset[str]], position: int = 0) -> bool:
    """Return whether ``formula`` holds at ``position`` in ``trace``.

    Implements LTLf strong semantics directly (see module docstring).
    """
    n = len(trace)

    if isinstance(formula, Atom):
        return position < n and formula.name in trace[position]

    if isinstance(formula, Not):
        return not evaluate(formula.f, trace, position)

    if isinstance(formula, And):
        return evaluate(formula.left, trace, position) and evaluate(
            formula.right, trace, position
        )

    if isinstance(formula, Or):
        return evaluate(formula.left, trace, position) or evaluate(
            formula.right, trace, position
        )

    if isinstance(formula, Next):
        return position + 1 < n and evaluate(formula.f, trace, position + 1)

    if isinstance(formula, Until):
        # exists j in [position, n) with b@j and for all i in [position, j): a@i.
        for j in range(position, n):
            if evaluate(formula.right, trace, j):
                if all(
                    evaluate(formula.left, trace, i) for i in range(position, j)
                ):
                    return True
        return False

    if isinstance(formula, Eventually):
        # Eventually f == Until(TRUE, f): exists j in [position, n) with f@j.
        for j in range(position, n):
            if evaluate(formula.f, trace, j):
                return True
        return False

    if isinstance(formula, Always):
        # Always f == Not(Eventually(Not(f))): for all i in [position, n): f@i.
        for i in range(position, n):
            if not evaluate(formula.f, trace, i):
                return False
        return True

    raise TypeError(f"Unknown formula type: {type(formula).__name__}")
