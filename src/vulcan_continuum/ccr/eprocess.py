"""Test-martingale e-process certification gate for CCR (P9.1).

Evidence against the null ``success rate <= p0`` accumulates multiplicatively
as a likelihood-ratio martingale (an e-process). An e-value reaching ``1/delta``
means the evidence against ``success rate <= p0`` is significant at level
``delta``, and -- by Ville's inequality -- the bound holds under continuous
monitoring: it is valid to stop at any time. This is the test-martingale /
SGM-style gate lineage (2025-26); we use the closed form, no derivation here.

Context: src/vulcan_continuum/ccr/eprocess.py — CCR e-process gate.
"""

from __future__ import annotations

from typing import Sequence

from pydantic import BaseModel, ConfigDict

from vulcan_continuum.ccr.tape import CcrError


class EProcessVerdict(BaseModel):
    """Outcome of walking a boolean sequence under the e-process gate."""

    model_config = ConfigDict(frozen=True)

    n: int
    successes: int
    p0: float
    p1: float
    delta: float
    final_e: float
    max_e: float
    certified: bool
    crossing_n: int | None


def eprocess_certify(
    outcomes: Sequence[bool],
    *,
    p0: float = 0.5,
    p1: float = 0.9,
    delta: float = 0.05,
) -> EProcessVerdict:
    """Walk ``outcomes`` multiplying a likelihood-ratio e-process.

    Starts at ``E = 1.0``; for each outcome ``x`` multiplies by ``p1/p0`` on a
    success and by ``(1-p1)/(1-p0)`` on a failure. ``max_e`` latches the
    running maximum; ``certified`` is True iff ``max_e >= 1/delta`` at some
    prefix (Ville's inequality gives anytime validity, so later failures
    cannot un-certify a run). ``crossing_n`` is the 1-based index of the first
    prefix where ``E >= 1/delta``.
    """
    if not (0.0 < p0 < 1.0):
        raise CcrError("eprocess requires 0 < p0 < 1")
    if not (0.0 < p1 < 1.0):
        raise CcrError("eprocess requires 0 < p1 < 1")
    if not (p0 < p1):
        raise CcrError("eprocess requires p0 < p1")
    if not (0.0 < delta < 1.0):
        raise CcrError("eprocess requires 0 < delta < 1")

    threshold = 1.0 / delta
    success_factor = p1 / p0
    failure_factor = (1.0 - p1) / (1.0 - p0)

    e = 1.0
    max_e = 1.0
    successes = 0
    n = 0
    crossing_n: int | None = None

    for outcome in outcomes:
        n += 1
        if outcome:
            successes += 1
            e *= success_factor
        else:
            e *= failure_factor
        if e > max_e:
            max_e = e
        if crossing_n is None and e >= threshold:
            crossing_n = n

    certified = max_e >= threshold
    return EProcessVerdict(
        n=n,
        successes=successes,
        p0=p0,
        p1=p1,
        delta=delta,
        final_e=e,
        max_e=max_e,
        certified=certified,
        crossing_n=crossing_n,
    )
