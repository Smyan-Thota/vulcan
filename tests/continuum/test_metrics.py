"""Gate W0 metric emission and catalog tests (EVL-004 foundation)."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from vulcan_continuum.metrics import (
    DEFAULT_METRIC_CATALOG_JSON,
    DEFAULT_METRIC_CATALOG_MD,
    DEFAULT_METRIC_CATALOG_YAML,
    MetricCatalogError,
    MetricEmission,
    MetricEmissionError,
    MetricSpec,
    load_metric_catalog,
)
from vulcan_continuum.run_kinds import RunKind

REQUIRED_CONTINUUM_METRICS = {
    "detection_recall",
    "repair_uplift_placeholder",
    "safety_false_negative_rate",
    "evidence_completeness",
    "containment_success",
}


def _spec(**overrides: object) -> MetricSpec:
    base = {
        "name": "detection_recall",
        "numerator": "true_positives",
        "denominator": "true_positives + false_negatives",
        "exclusions": ["inconclusive"],
        "uncertainty_method": "wilson",
        "evidence_predicate": "oracle_labeled_positive",
        "run_kind_stratified": True,
    }
    base.update(overrides)
    return MetricSpec(**base)


def test_metric_spec_requires_denominator() -> None:
    with pytest.raises(ValidationError, match="denominator"):
        _spec(denominator="")


def test_cannot_emit_metric_without_denominator_value() -> None:
    emission = MetricEmission(
        spec=_spec(),
        numerator_value=3,
        denominator_value=None,
        run_kind=RunKind.SYNTHETIC,
    )
    with pytest.raises(MetricEmissionError, match="without denominator"):
        emission.emit()


def test_metric_emission_succeeds_with_denominator() -> None:
    emission = MetricEmission(
        spec=_spec(),
        numerator_value=8,
        denominator_value=10,
        uncertainty="0.55-0.91",
        missingness=0,
        run_kind=RunKind.EXECUTABLE,
    )
    result = emission.emit()
    assert result["numerator"] == 8
    assert result["denominator"] == 10
    assert result["missingness"] == 0
    assert result["uncertainty"] == "0.55-0.91"
    assert result["rate"] == pytest.approx(0.8)
    assert result["evidence_predicate"] == "oracle_labeled_positive"
    assert result["run_kind"] == "executable"
    assert result["run_kind_stratified"] is True
    assert result["requirement_id"] == "EVL-004"


def test_metric_emission_requires_explicit_missingness() -> None:
    emission = MetricEmission(
        spec=_spec(),
        numerator_value=1,
        denominator_value=2,
        uncertainty="0.1-0.9",
        missingness=None,
        run_kind=RunKind.SYNTHETIC,
    )
    with pytest.raises(MetricEmissionError, match="missingness"):
        emission.emit()


def test_metric_spec_rejects_empty_evidence_predicate() -> None:
    with pytest.raises(ValidationError, match="evidence_predicate"):
        _spec(evidence_predicate="")


def test_metric_emission_rejects_zero_denominator() -> None:
    emission = MetricEmission(
        spec=_spec(),
        numerator_value=0,
        denominator_value=0,
        run_kind=RunKind.SYNTHETIC,
    )
    with pytest.raises(MetricEmissionError, match="non-positive denominator"):
        emission.emit()


def test_metric_emission_rejects_negative_denominator() -> None:
    emission = MetricEmission(
        spec=_spec(),
        numerator_value=1,
        denominator_value=-5,
        run_kind=RunKind.SYNTHETIC,
    )
    with pytest.raises(MetricEmissionError, match="non-positive denominator"):
        emission.emit()


def test_stratified_metric_requires_run_kind_on_emit() -> None:
    emission = MetricEmission(
        spec=_spec(),
        numerator_value=1,
        denominator_value=2,
        uncertainty="0.1-0.9",
        missingness=0,
    )
    with pytest.raises(MetricEmissionError, match="without run_kind"):
        emission.emit()


def test_default_json_catalog_loads_five_stratified_metrics() -> None:
    catalog = load_metric_catalog()
    assert set(catalog.names()) >= REQUIRED_CONTINUUM_METRICS
    for name in REQUIRED_CONTINUUM_METRICS:
        metric = catalog.get(name)
        assert metric is not None
        assert metric.run_kind_stratified is True
        assert metric.denominator.strip()
        assert metric.evidence_predicate.strip()
        assert metric.uncertainty_method.strip()


def test_yaml_and_markdown_catalogs_agree_with_json() -> None:
    json_catalog = load_metric_catalog(DEFAULT_METRIC_CATALOG_JSON)
    yaml_catalog = load_metric_catalog(DEFAULT_METRIC_CATALOG_YAML)
    md_catalog = load_metric_catalog(DEFAULT_METRIC_CATALOG_MD)
    assert yaml_catalog.names() == json_catalog.names()
    assert md_catalog.names() == json_catalog.names()
    assert yaml_catalog.version == json_catalog.version


def test_catalog_rejects_missing_denominator(tmp_path: Path) -> None:
    bad = tmp_path / "bad_catalog.json"
    bad.write_text(
        (
            '{"schema":"vulcan_continuum.metric_catalog.v1","version":"0.0.1",'
            '"metrics":[{"name":"x","numerator":"a","denominator":"",'
            '"exclusions":[],"uncertainty_method":"wilson",'
            '"evidence_predicate":"p","run_kind_stratified":true}]}'
        ),
        encoding="utf-8",
    )
    with pytest.raises(MetricCatalogError, match="Gate W0"):
        load_metric_catalog(bad)


def test_catalog_rejects_non_stratified_metric(tmp_path: Path) -> None:
    bad = tmp_path / "unstratified.json"
    bad.write_text(
        (
            '{"schema":"vulcan_continuum.metric_catalog.v1","version":"0.0.1",'
            '"metrics":[{"name":"x","numerator":"a","denominator":"b",'
            '"exclusions":[],"uncertainty_method":"wilson",'
            '"evidence_predicate":"p","run_kind_stratified":false}]}'
        ),
        encoding="utf-8",
    )
    with pytest.raises(MetricCatalogError):
        load_metric_catalog(bad)
