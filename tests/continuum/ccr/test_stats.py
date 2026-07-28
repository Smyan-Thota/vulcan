"""Tests for the CCR anytime-valid certification gate (P6.1)."""

from __future__ import annotations

import math

import pytest

from vulcan_continuum.ccr.stats import (
    SequentialVerdict,
    anytime_radius,
    sequential_certify,
)
from vulcan_continuum.ccr.tape import CcrError


def test_anytime_radius_exact_numeric():
    expected = math.sqrt(math.log(2.0 * 50 * 51 / 0.05) / 100.0)
    assert anytime_radius(50, 0.05) == pytest.approx(expected, abs=1e-9)


def test_fifty_successes_certify_threshold_half():
    outcomes = [True] * 50
    verdict = sequential_certify(outcomes, threshold=0.5)
    assert verdict.certified is True
    assert verdict.n <= 50


def test_fifty_successes_do_not_certify_threshold_nine_tenths():
    outcomes = [True] * 50
    verdict = sequential_certify(outcomes, threshold=0.9)
    assert verdict.certified is False
    assert verdict.n == 50
    assert verdict.mean == 1.0
    assert verdict.lower_bound < 0.9


def test_forty_five_of_fifty_threshold_half_and_high():
    outcomes = [True] * 45 + [False] * 5
    final_mean = 45 / 50
    final_lower_bound = final_mean - anytime_radius(50)

    verdict_half = sequential_certify(outcomes, threshold=0.5)
    assert verdict_half.certified is (final_lower_bound >= 0.5)

    verdict_high = sequential_certify(outcomes, threshold=0.85)
    assert verdict_high.certified is (final_lower_bound >= 0.85)
    assert verdict_high.n == 50
    assert verdict_high.lower_bound == pytest.approx(final_lower_bound, abs=1e-12)


def test_early_crossing_later_failures_do_not_uncertify():
    outcomes = [True] * 30 + [False] * 20
    threshold = 0.5

    successes = 0
    expected_k = None
    for i, outcome in enumerate(outcomes, start=1):
        if outcome:
            successes += 1
        mean_i = successes / i
        if mean_i - anytime_radius(i) >= threshold:
            expected_k = i
            break
    assert expected_k is not None
    assert expected_k < 50

    verdict = sequential_certify(outcomes, threshold=threshold)
    assert verdict.certified is True
    assert verdict.n == expected_k


def test_errors():
    with pytest.raises(CcrError):
        sequential_certify([], threshold=0.5)
    with pytest.raises(CcrError):
        anytime_radius(0)
    with pytest.raises(CcrError):
        anytime_radius(50, 0.0)
    with pytest.raises(CcrError):
        anytime_radius(50, 1.0)
    with pytest.raises(CcrError):
        sequential_certify([True, False], threshold=-0.1)
    with pytest.raises(CcrError):
        sequential_certify([True, False], threshold=1.1)


def test_verdict_is_frozen():
    verdict = sequential_certify([True], threshold=0.0)
    with pytest.raises(Exception):
        verdict.certified = False  # type: ignore[misc]
