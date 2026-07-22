"""CLM-001..004 and CLM-010 claim registry tests."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest
from pydantic import ValidationError

from vulcan_continuum.canonical import content_digest
from vulcan_continuum.claims import (
    BinaryClaimEmission,
    Claim,
    ClaimRegistry,
    ClaimRegistryPersistenceError,
    ClaimStatus,
    ClaimValidationError,
    clm002_required_claim_fields,
    clm010_legacy_fixture_claim,
    emit_binary_label,
    label_legacy_fixture_evidence,
)


def _valid_claim(**overrides: object) -> Claim:
    base = {
        "claim_id": "CLM-TEST",
        "version": "1.0.0",
        "population": "synthetic micro-fixtures",
        "intervention": "detector v1",
        "comparator": "no-intervention control",
        "outcome": "detection recall",
        "environment": "ci-sandbox",
        "uncertainty": "wilson 95% interval",
        "exclusions": ["timed_out"],
        "expiration": datetime(2099, 1, 1, tzinfo=timezone.utc),
        "status": ClaimStatus.DRAFT,
        "time_horizon": "7d",
        "versions": {"detector": "1"},
    }
    base.update(overrides)
    return Claim(**base)


def test_claim_registry_requires_versioned_registration() -> None:
    registry = ClaimRegistry()
    claim = _valid_claim()
    registry.register(claim)
    assert registry.get("CLM-TEST", "1.0.0") == claim
    assert registry.list_versions("CLM-TEST") == ["1.0.0"]


def test_claim_without_population_rejected() -> None:
    with pytest.raises(ValueError, match="population"):
        _valid_claim(population="")


def test_claim_without_uncertainty_rejected() -> None:
    with pytest.raises(ValueError, match="uncertainty"):
        _valid_claim(uncertainty="  ")


def test_claim_missing_intervention_rejected() -> None:
    with pytest.raises(ValidationError, match="intervention"):
        _valid_claim(intervention="")


def test_clm002_required_fields_present() -> None:
    fields = clm002_required_claim_fields()
    claim = _valid_claim(time_horizon="7d", versions={"detector": "1"})
    for field_name in fields:
        assert hasattr(claim, field_name)


def test_clm010_labels_legacy_fixture_evidence() -> None:
    labeled = label_legacy_fixture_evidence({"episode_id": "ep_test"}, fixture_id="f3_test_failure")
    assert labeled["provenance_class"] == "legacy_synthetic"
    assert labeled["live_agent_effectiveness"] is False
    assert labeled["evidence_scope"] == "legacy_fixture_specific"
    assert "live-agent diagnosis" in labeled["not_a_claim_of"]
    assert labeled["fixture_id"] == "f3_test_failure"


def test_clm010_legacy_claim_is_fixture_specific() -> None:
    claim = clm010_legacy_fixture_claim()
    assert claim.claim_id == "CLM-010-legacy-v0.1"
    assert "fixture" in claim.population.lower()
    assert "not sufficient" in claim.uncertainty.lower()


def test_claim_empty_time_horizon_rejected() -> None:
    with pytest.raises(ValueError, match="time_horizon"):
        _valid_claim(time_horizon="")


def test_claim_empty_versions_rejected() -> None:
    with pytest.raises(ValueError, match="versions"):
        _valid_claim(versions={})


def test_duplicate_claim_registration_rejected() -> None:
    registry = ClaimRegistry()
    claim = _valid_claim()
    registry.register(claim)
    with pytest.raises(ClaimValidationError, match="already registered"):
        registry.register(claim)


def test_claim_registry_round_trip_persistence(tmp_path: Path) -> None:
    registry = ClaimRegistry()
    registry.register(_valid_claim())
    registry.register(_valid_claim(claim_id="CLM-TEST-B", version="2.0.0"))
    path = registry.save(tmp_path)
    assert path.name.endswith(".json")
    assert path.stem == registry.content_hash()

    loaded = ClaimRegistry.load(path)
    assert len(loaded.all_claims()) == 2
    assert loaded.get("CLM-TEST", "1.0.0") is not None
    assert loaded.get("CLM-TEST-B", "2.0.0") is not None
    assert loaded.content_hash() == registry.content_hash()


def test_claim_registry_rejects_tampered_hash(tmp_path: Path) -> None:
    registry = ClaimRegistry()
    registry.register(_valid_claim())
    path = registry.save(tmp_path)
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["content_hash"] = "0" * 64
    path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ClaimRegistryPersistenceError, match="content_hash mismatch"):
        ClaimRegistry.load(path)


def test_claim_registry_rejects_corrupt_json(tmp_path: Path) -> None:
    path = tmp_path / ("a" * 64 + ".json")
    path.write_text("{not-json", encoding="utf-8")
    with pytest.raises(ClaimRegistryPersistenceError, match="corrupt"):
        ClaimRegistry.load(path)


def test_claim_registry_rejects_invalid_claim_structure(tmp_path: Path) -> None:
    claims = [
        {
            "claim_id": "X",
            "version": "1",
            "population": "p",
            "intervention": "",
            "comparator": "c",
            "outcome": "o",
            "environment": "e",
            "uncertainty": "u",
            "exclusions": [],
            "expiration": "2099-01-01T00:00:00Z",
            "status": "draft",
            "time_horizon": "7d",
            "versions": {"a": "1"},
        }
    ]
    payload = {"schema": "vulcan_continuum.claim_registry.v1", "claims": claims}
    digest = content_digest(payload)
    sealed = {**payload, "content_hash": digest}
    path = tmp_path / f"{digest}.json"
    path.write_text(json.dumps(sealed), encoding="utf-8")
    with pytest.raises(ClaimRegistryPersistenceError, match="invalid claim"):
        ClaimRegistry.load(path)


def test_bare_pass_without_predicates_rejected() -> None:
    with pytest.raises(ValidationError, match="predicates"):
        BinaryClaimEmission(label="PASS", predicates=[], evidence_links=["ev-1"])


def test_bare_pass_without_evidence_links_rejected() -> None:
    with pytest.raises(ValidationError, match="evidence_links"):
        BinaryClaimEmission(label="PASS", predicates=["p1"], evidence_links=[])


def test_pass_with_predicates_and_links_emits() -> None:
    emission = BinaryClaimEmission(
        label="PASS",
        predicates=["oracle_passed"],
        evidence_links=["bundle://ev-001"],
    )
    result = emit_binary_label(emission)
    assert result["label"] == "PASS"
    assert result["predicates"] == ["oracle_passed"]
    assert result["evidence_links"] == ["bundle://ev-001"]
