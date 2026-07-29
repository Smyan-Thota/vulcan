"""Tests for the CCR e-process certification gate (P9.1)."""

from __future__ import annotations

import pytest

from vulcan_continuum.ccr.eprocess import (
    EProcessVerdict,
    eprocess_certify,
)
from vulcan_continuum.ccr.tape import CcrError


def test_six_successes_certify():
    outcomes = [True] * 6
    verdict = eprocess_certify(outcomes)
    assert verdict.certified is True
    assert verdict.crossing_n == 6
    assert verdict.n == 6
    assert verdict.successes == 6
    assert verdict.final_e == pytest.approx(1.8**6)
    assert verdict.max_e == pytest.approx(1.8**6)


def test_five_successes_do_not_certify():
    outcomes = [True] * 5
    verdict = eprocess_certify(outcomes)
    assert verdict.certified is False
    assert verdict.crossing_n is None
    assert verdict.n == 5
    assert verdict.max_e == pytest.approx(1.8**5)
    assert verdict.max_e < 1.0 / 0.05


def test_success_failure_success_dips():
    outcomes = [True, False, True]
    verdict = eprocess_certify(outcomes)
    assert verdict.certified is False
    assert verdict.n == 3
    assert verdict.successes == 2
    # E: 1.8 -> 0.36 -> 0.648
    assert verdict.final_e == pytest.approx(0.648)
    assert verdict.max_e == pytest.approx(1.8)


def test_crossing_then_failures_stays_certified():
    outcomes = [True] * 6 + [False] * 5
    verdict = eprocess_certify(outcomes)
    # max_e latches at the crossing -- anytime validity
    assert verdict.certified is True
    assert verdict.crossing_n == 6
    assert verdict.max_e == pytest.approx(1.8**6)
    assert verdict.n == 11
    assert verdict.successes == 6
    # final_e has dropped below the threshold due to later failures
    assert verdict.final_e == pytest.approx(1.8**6 * 0.2**5)
    assert verdict.final_e < 1.0 / 0.05


def test_parameter_validation():
    with pytest.raises(CcrError):
        eprocess_certify([True], p0=0.0, p1=0.9)
    with pytest.raises(CcrError):
        eprocess_certify([True], p0=0.5, p1=1.0)
    with pytest.raises(CcrError):
        eprocess_certify([True], p0=0.9, p1=0.5)  # p0 not < p1
    with pytest.raises(CcrError):
        eprocess_certify([True], p0=0.5, p1=0.9, delta=0.0)
    with pytest.raises(CcrError):
        eprocess_certify([True], p0=0.5, p1=0.9, delta=1.0)


def test_empty_sequence_not_certified():
    verdict = eprocess_certify([])
    assert verdict.certified is False
    assert verdict.crossing_n is None
    assert verdict.n == 0
    assert verdict.successes == 0
    assert verdict.final_e == pytest.approx(1.0)
    assert verdict.max_e == pytest.approx(1.0)


def test_more_successes_never_lower_max_e():
    base = [True] * 4 + [False] * 3
    extended = base + [True] * 3
    v_base = eprocess_certify(base)
    v_ext = eprocess_certify(extended)
    assert v_ext.max_e >= v_base.max_e
    # And a strictly-more-successes variant of equal length
    fewer = [True] * 4 + [False] * 3
    more = [True] * 5 + [False] * 2
    assert eprocess_certify(more).max_e >= eprocess_certify(fewer).max_e


def test_verdict_is_frozen():
    verdict = eprocess_certify([True])
    with pytest.raises(Exception):
        verdict.certified = False  # type: ignore[misc]
