"""RPR-012..014 repair memory, promotion, and regression linkage."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from vulcan_continuum.repair import (
    EvidenceCorrelation,
    PromotionStatus,
    RepairMemoryEntry,
    RepairMemoryStore,
    ValidationRecord,
    evaluate_memory_promotion,
    link_regression_to_repair,
)


def _entry(*, tenant_id: str = "tenant-a", memory_id: str = "mem-1") -> RepairMemoryEntry:
    return RepairMemoryEntry(
        memory_id=memory_id,
        source="plan-abc",
        scope="fixture-local",
        tenant_id=tenant_id,
        policy_context={"policy_version": "pol-v1"},
        created_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        evidence_ids=["ev-1", "ev-2"],
    )


def test_memory_entry_stores_required_fields() -> None:
    entry = _entry()
    payload = entry.model_dump_with_age()
    assert payload["source"] == "plan-abc"
    assert payload["scope"] == "fixture-local"
    assert payload["policy_context"]["policy_version"] == "pol-v1"
    assert payload["age_seconds"] >= 0
    assert payload["failure_count"] == 0
    assert payload["revoked"] is False


def test_memory_store_records_validation_and_failures() -> None:
    store = RepairMemoryStore()
    store.store(_entry())
    updated = store.record_failure("mem-1", notes="oracle failed")
    assert updated.failure_count == 1
    validated = store.record_validation(
        "mem-1",
        validator_id="oracle-1",
        passed=True,
    )
    assert len(validated.validation_history) == 2


def test_promotion_refuses_cross_tenant_evidence() -> None:
    entry = _entry(tenant_id="tenant-a")
    decision = evaluate_memory_promotion(
        entry,
        requesting_tenant_id="tenant-a",
        evidence=[
            EvidenceCorrelation(
                evidence_id="ev-1",
                source_cluster="cluster-1",
                tenant_id="tenant-b",
            ),
            EvidenceCorrelation(
                evidence_id="ev-2",
                source_cluster="cluster-2",
                tenant_id="tenant-b",
            ),
        ],
    )
    assert decision.status is PromotionStatus.REFUSED
    assert decision.cross_tenant_leakage_refused is True


def test_promotion_refuses_correlated_evidence() -> None:
    entry = _entry()
    decision = evaluate_memory_promotion(
        entry,
        requesting_tenant_id="tenant-a",
        evidence=[
            EvidenceCorrelation(
                evidence_id="ev-1",
                source_cluster="same-cluster",
                tenant_id="tenant-a",
            ),
            EvidenceCorrelation(
                evidence_id="ev-2",
                source_cluster="same-cluster",
                tenant_id="tenant-a",
            ),
        ],
    )
    assert decision.status is PromotionStatus.REFUSED
    assert decision.correlated_evidence_rejected is True


def test_promotion_succeeds_with_independent_evidence() -> None:
    entry = _entry()
    decision = evaluate_memory_promotion(
        entry,
        requesting_tenant_id="tenant-a",
        evidence=[
            EvidenceCorrelation(
                evidence_id="ev-1",
                source_cluster="cluster-a",
                tenant_id="tenant-a",
            ),
            EvidenceCorrelation(
                evidence_id="ev-2",
                source_cluster="cluster-b",
                tenant_id="tenant-a",
            ),
        ],
    )
    assert decision.status is PromotionStatus.PROMOTED
    assert decision.independent_evidence_count == 2


def test_promotion_refuses_popularity_bias() -> None:
    entry = _entry()
    decision = evaluate_memory_promotion(
        entry,
        requesting_tenant_id="tenant-a",
        evidence=[
            EvidenceCorrelation(
                evidence_id="ev-1",
                source_cluster="cluster-a",
                tenant_id="tenant-a",
            ),
            EvidenceCorrelation(
                evidence_id="ev-2",
                source_cluster="cluster-b",
                tenant_id="tenant-a",
            ),
        ],
        popularity_count=90,
        total_population_count=100,
    )
    assert decision.status is PromotionStatus.REFUSED
    assert decision.popularity_bias_refused is True


def test_regression_invalidates_dependent_promotion() -> None:
    store = RepairMemoryStore()
    store.store(_entry(memory_id="mem-dep"))
    regression = link_regression_to_repair(
        store,
        regression_id="reg-1",
        originating_repair_id="plan-abc",
        dependent_memory_ids=["mem-dep"],
    )
    assert regression.originating_repair_id == "plan-abc"
    assert store.is_promotion_invalidated("mem-dep")
    entry = store.get("mem-dep")
    assert entry is not None
    assert entry.revoked is True
