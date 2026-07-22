"""Gate W0 metric emission tests."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from vulcan_continuum.metrics import MetricEmission, MetricEmissionError, MetricSpec


def _spec(**overrides: object) -> MetricSpec:
    base = {
        "name": "detection_recall",
        "numerator": "true_positives",
        "denominator": "true_positives + false_negatives",
        "exclusions": ["inconclusive"],
        "uncertainty_method": "wilson",
        "evidence_predicate": "oracle_labeled_positive",
    }
    base.update(overrides)
    return MetricSpec(**base)


def test_metric_spec_requires_denominator() -> None:
    with pytest.raises(ValidationError, match="denominator"):
        _spec(denominator="")


def test_cannot_emit_metric_without_denominator_value() -> None:
    emission = MetricEmission(spec=_spec(), numerator_value=3, denominator_value=None)
    with pytest.raises(MetricEmissionError, match="without denominator"):
        emission.emit()


def test_metric_emission_succeeds_with_denominator() -> None:
    emission = MetricEmission(
        spec=_spec(),
        numerator_value=8,
        denominator_value=10,
        uncertainty="0.55-0.91",
    )
    result = emission.emit()
    assert result["numerator"] == 8
    assert result["denominator"] == 10
    assert result["rate"] == pytest.approx(0.8)
    assert result["evidence_predicate"] == "oracle_labeled_positive"


def test_metric_spec_rejects_empty_evidence_predicate() -> None:
    with pytest.raises(ValidationError, match="evidence_predicate"):
        _spec(evidence_predicate="")


def test_metric_emission_rejects_zero_denominator() -> None:
    emission = MetricEmission(spec=_spec(), numerator_value=0, denominator_value=0)
    with pytest.raises(MetricEmissionError, match="non-positive denominator"):
        emission.emit()


def test_metric_emission_rejects_negative_denominator() -> None:
    emission = MetricEmission(spec=_spec(), numerator_value=1, denominator_value=-5)
    with pytest.raises(MetricEmissionError, match="non-positive denominator"):
        emission.emit()
