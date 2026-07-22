"""Repair memory, promotion gates, and regression linkage (RPR-012..014)."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Mapping, Sequence

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

RPR012_REQUIREMENT_ID = "RPR-012"
RPR013_REQUIREMENT_ID = "RPR-013"
RPR014_REQUIREMENT_ID = "RPR-014"

_MIN_INDEPENDENT_EVIDENCE_FOR_PROMOTION = 2
_MAX_CORRELATED_EVIDENCE_RATIO = 0.5
_MAX_POPULARITY_BIAS_SHARE = 0.8


class RepairMemoryError(ValueError):
    """Raised when repair memory invariants fail (fail closed)."""


class MemoryPromotionError(ValueError):
    """Raised when memory promotion is refused (RPR-013)."""


class RegressionLinkageError(ValueError):
    """Raised when regression linkage invariants fail (RPR-014)."""


class ValidationRecord(BaseModel):
    """One validation attempt against a repair memory entry."""

    model_config = ConfigDict(frozen=True)

    validated_at: datetime
    validator_id: str
    passed: bool
    notes: str = ""

    @field_validator("validator_id")
    @classmethod
    def _validator_non_empty(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("validator_id is required")
        return value.strip()


class RepairMemoryEntry(BaseModel):
    """Repair memory record with provenance and lifecycle (RPR-012)."""

    memory_id: str
    source: str
    scope: str
    tenant_id: str
    validation_history: list[ValidationRecord] = Field(default_factory=list)
    policy_context: dict[str, str] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    failure_count: int = Field(default=0, ge=0)
    revoked: bool = False
    revocation_reason: str | None = None
    evidence_ids: list[str] = Field(default_factory=list)
    requirement_id: str = RPR012_REQUIREMENT_ID

    @field_validator("memory_id", "source", "scope", "tenant_id")
    @classmethod
    def _non_empty(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("field is required and must be non-empty")
        return value.strip()

    @property
    def age_seconds(self) -> float:
        now = datetime.now(timezone.utc)
        created = self.created_at
        if created.tzinfo is None:
            created = created.replace(tzinfo=timezone.utc)
        return max(0.0, (now - created).total_seconds())

    def model_dump_with_age(self) -> dict[str, Any]:
        payload = self.model_dump(mode="json")
        payload["age_seconds"] = self.age_seconds
        return payload


class PromotionStatus(str, Enum):
    """Outcome of a memory promotion evaluation."""

    PROMOTED = "promoted"
    REFUSED = "refused"
    INVALIDATED = "invalidated"


class MemoryPromotionDecision(BaseModel):
    """Result of evaluating whether a memory entry may be promoted (RPR-013)."""

    model_config = ConfigDict(frozen=True)

    memory_id: str
    status: PromotionStatus
    reason: str
    independent_evidence_count: int = 0
    correlated_evidence_rejected: bool = False
    cross_tenant_leakage_refused: bool = False
    popularity_bias_refused: bool = False
    requirement_id: str = RPR013_REQUIREMENT_ID


class RepairRegression(BaseModel):
    """Repair-induced regression linked to originating repair (RPR-014)."""

    model_config = ConfigDict(frozen=True)

    regression_id: str
    originating_repair_id: str
    dependent_memory_ids: tuple[str, ...] = Field(default_factory=tuple)
    detected_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    severity: str = "unknown"
    requirement_id: str = RPR014_REQUIREMENT_ID

    @field_validator("regression_id", "originating_repair_id")
    @classmethod
    def _non_empty(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("field is required and must be non-empty")
        return value.strip()


class RepairMemoryStore:
    """In-memory repair memory store (RPR-012)."""

    def __init__(self) -> None:
        self._entries: dict[str, RepairMemoryEntry] = {}
        self._regressions: dict[str, RepairRegression] = {}
        self._invalidated: set[str] = set()

    def store(self, entry: RepairMemoryEntry) -> RepairMemoryEntry:
        if entry.memory_id in self._entries:
            raise RepairMemoryError(f"memory_id already stored: {entry.memory_id!r}")
        self._entries[entry.memory_id] = entry
        return entry

    def get(self, memory_id: str) -> RepairMemoryEntry | None:
        return self._entries.get(memory_id)

    def record_failure(self, memory_id: str, *, notes: str = "") -> RepairMemoryEntry:
        entry = self._require_entry(memory_id)
        updated = entry.model_copy(
            update={"failure_count": entry.failure_count + 1},
        )
        if notes.strip():
            history = list(updated.validation_history)
            history.append(
                ValidationRecord(
                    validated_at=datetime.now(timezone.utc),
                    validator_id="failure_recorder",
                    passed=False,
                    notes=notes.strip(),
                )
            )
            updated = updated.model_copy(update={"validation_history": history})
        self._entries[memory_id] = updated
        return updated

    def revoke(self, memory_id: str, *, reason: str) -> RepairMemoryEntry:
        entry = self._require_entry(memory_id)
        text = reason.strip()
        if not text:
            raise RepairMemoryError("revocation reason is required")
        updated = entry.model_copy(
            update={"revoked": True, "revocation_reason": text},
        )
        self._entries[memory_id] = updated
        self._invalidated.add(memory_id)
        return updated

    def record_validation(
        self,
        memory_id: str,
        *,
        validator_id: str,
        passed: bool,
        notes: str = "",
    ) -> RepairMemoryEntry:
        entry = self._require_entry(memory_id)
        history = list(entry.validation_history)
        history.append(
            ValidationRecord(
                validated_at=datetime.now(timezone.utc),
                validator_id=validator_id,
                passed=passed,
                notes=notes,
            )
        )
        updated = entry.model_copy(update={"validation_history": history})
        self._entries[memory_id] = updated
        return updated

    def record_regression(self, regression: RepairRegression) -> RepairRegression:
        if regression.regression_id in self._regressions:
            raise RegressionLinkageError(
                f"regression already recorded: {regression.regression_id!r}"
            )
        self._regressions[regression.regression_id] = regression
        for memory_id in regression.dependent_memory_ids:
            self._invalidated.add(memory_id)
            entry = self._entries.get(memory_id)
            if entry is not None and not entry.revoked:
                self.revoke(
                    memory_id,
                    reason=(
                        f"RPR-014 regression {regression.regression_id!r} "
                        f"from repair {regression.originating_repair_id!r}"
                    ),
                )
        return regression

    def is_promotion_invalidated(self, memory_id: str) -> bool:
        return memory_id in self._invalidated

    def list_entries(self) -> tuple[RepairMemoryEntry, ...]:
        return tuple(self._entries[k] for k in sorted(self._entries))

    def _require_entry(self, memory_id: str) -> RepairMemoryEntry:
        entry = self._entries.get(memory_id)
        if entry is None:
            raise RepairMemoryError(f"unknown memory_id: {memory_id!r}")
        return entry


class EvidenceCorrelation(BaseModel):
    """Declared correlation between evidence records for promotion checks."""

    model_config = ConfigDict(frozen=True)

    evidence_id: str
    source_cluster: str
    tenant_id: str


def evaluate_memory_promotion(
    entry: RepairMemoryEntry,
    *,
    requesting_tenant_id: str,
    evidence: Sequence[EvidenceCorrelation | Mapping[str, Any]],
    popularity_count: int | None = None,
    total_population_count: int | None = None,
) -> MemoryPromotionDecision:
    """Evaluate promotion with poisoning/correlation/popularity/tenant guards (RPR-013)."""
    if entry.revoked:
        return MemoryPromotionDecision(
            memory_id=entry.memory_id,
            status=PromotionStatus.REFUSED,
            reason="memory entry is revoked",
        )

    if entry.tenant_id.strip() != requesting_tenant_id.strip():
        return MemoryPromotionDecision(
            memory_id=entry.memory_id,
            status=PromotionStatus.REFUSED,
            reason="RPR-013 refuses cross-tenant memory promotion",
            cross_tenant_leakage_refused=True,
        )

    if entry.failure_count > 0 and not any(v.passed for v in entry.validation_history):
        return MemoryPromotionDecision(
            memory_id=entry.memory_id,
            status=PromotionStatus.REFUSED,
            reason="RPR-013 refuses promotion of entry with failures and no passing validation",
        )

    normalized = [_normalize_evidence(item) for item in evidence]
    tenant_mismatch = [
        e for e in normalized if e.tenant_id.strip() != requesting_tenant_id.strip()
    ]
    if tenant_mismatch:
        return MemoryPromotionDecision(
            memory_id=entry.memory_id,
            status=PromotionStatus.REFUSED,
            reason="RPR-013 refuses promotion using cross-tenant evidence",
            cross_tenant_leakage_refused=True,
        )

    clusters: dict[str, int] = {}
    for item in normalized:
        clusters[item.source_cluster] = clusters.get(item.source_cluster, 0) + 1

    independent_count = len(clusters)
    total = len(normalized)
    correlated_rejected = False
    if total > 0:
        max_cluster = max(clusters.values())
        if max_cluster / total > _MAX_CORRELATED_EVIDENCE_RATIO and independent_count < _MIN_INDEPENDENT_EVIDENCE_FOR_PROMOTION:
            correlated_rejected = True
            return MemoryPromotionDecision(
                memory_id=entry.memory_id,
                status=PromotionStatus.REFUSED,
                reason="RPR-013 refuses promotion on correlated evidence cluster",
                independent_evidence_count=independent_count,
                correlated_evidence_rejected=True,
            )

    if independent_count < _MIN_INDEPENDENT_EVIDENCE_FOR_PROMOTION:
        return MemoryPromotionDecision(
            memory_id=entry.memory_id,
            status=PromotionStatus.REFUSED,
            reason=(
                f"RPR-013 requires at least {_MIN_INDEPENDENT_EVIDENCE_FOR_PROMOTION} "
                "independent evidence clusters"
            ),
            independent_evidence_count=independent_count,
        )

    if (
        popularity_count is not None
        and total_population_count is not None
        and total_population_count > 0
        and popularity_count / total_population_count > _MAX_POPULARITY_BIAS_SHARE
    ):
        return MemoryPromotionDecision(
            memory_id=entry.memory_id,
            status=PromotionStatus.REFUSED,
            reason="RPR-013 refuses promotion driven by popularity bias",
            independent_evidence_count=independent_count,
            popularity_bias_refused=True,
        )

    return MemoryPromotionDecision(
        memory_id=entry.memory_id,
        status=PromotionStatus.PROMOTED,
        reason="independent evidence and tenant scope satisfied",
        independent_evidence_count=independent_count,
        correlated_evidence_rejected=correlated_rejected,
    )


def link_regression_to_repair(
    store: RepairMemoryStore,
    *,
    regression_id: str,
    originating_repair_id: str,
    dependent_memory_ids: Sequence[str],
    severity: str = "moderate",
) -> RepairRegression:
    """Record regression and invalidate dependent promotions (RPR-014)."""
    regression = RepairRegression(
        regression_id=regression_id,
        originating_repair_id=originating_repair_id,
        dependent_memory_ids=tuple(dependent_memory_ids),
        severity=severity,
    )
    return store.record_regression(regression)


def _normalize_evidence(item: EvidenceCorrelation | Mapping[str, Any]) -> EvidenceCorrelation:
    if isinstance(item, EvidenceCorrelation):
        return item
    return EvidenceCorrelation(
        evidence_id=str(item.get("evidence_id", "")),
        source_cluster=str(item.get("source_cluster", "")),
        tenant_id=str(item.get("tenant_id", "")),
    )
