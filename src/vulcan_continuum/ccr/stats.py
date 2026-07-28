"""Anytime-valid certification gate for CCR (P6.1).

A claim about attribution accuracy may only be emitted once a sequential
lower bound crosses the threshold at some prefix. The crossing stands for all
later outcomes (anytime-validity) -- later failures cannot un-certify a run.

The bound is an anytime-valid Hoeffding radius obtained by a union bound over
all prefixes; no derivation is needed here, only the closed form.

Context: src/vulcan_continuum/ccr/stats.py — CCR statistical gate.
"""

from __future__ import annotations

import math
from typing import Sequence

from pydantic import BaseModel, ConfigDict

from vulcan_continuum.ccr.tape import CcrError


def anytime_radius(n: int, delta: float = 0.05) -> float:
    """Anytime-valid Hoeffding radius for ``n`` samples at error level ``delta``."""
    if n < 1:
        raise CcrError("anytime_radius requires n >= 1")
    if not (0.0 < delta < 1.0):
        raise CcrError("anytime_radius requires 0 < delta < 1")
    return math.sqrt(math.log(2.0 * n * (n + 1) / delta) / (2.0 * n))


class SequentialVerdict(BaseModel):
    """Outcome of walking a boolean sequence under the anytime-valid bound."""

    model_config = ConfigDict(frozen=True)

    n: int
    successes: int
    mean: float
    lower_bound: float
    threshold: float
    certified: bool


def sequential_certify(
    outcomes: Sequence[bool],
    *,
    threshold: float,
    delta: float = 0.05,
) -> SequentialVerdict:
    """Walk ``outcomes`` and return the first prefix that crosses ``threshold``.

    After each outcome (1-based count ``i``) the lower bound ``mean_i -
    anytime_radius(i, delta)`` is computed; the first prefix whose lower bound
    meets ``threshold`` is reported as certified. If no prefix crosses, the
    final state over the full sequence is reported with ``certified=False``.
    """
    if not (0.0 <= threshold <= 1.0):
        raise CcrError("threshold must be in [0, 1]")
    if len(outcomes) == 0:
        raise CcrError("outcomes must be non-empty")

    successes = 0
    n = 0
    for outcome in outcomes:
        n += 1
        if outcome:
            successes += 1
        mean = successes / n
        lower_bound = mean - anytime_radius(n, delta)
        if lower_bound >= threshold:
            return SequentialVerdict(
                n=n,
                successes=successes,
                mean=mean,
                lower_bound=lower_bound,
                threshold=threshold,
                certified=True,
            )

    mean = successes / n
    lower_bound = mean - anytime_radius(n, delta)
    return SequentialVerdict(
        n=n,
        successes=successes,
        mean=mean,
        lower_bound=lower_bound,
        threshold=threshold,
        certified=False,
    )
