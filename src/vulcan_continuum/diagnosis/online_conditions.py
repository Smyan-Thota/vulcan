"""Online detector latency and evidence availability (DGN-009)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

DGN009_REQUIREMENT_ID = "DGN-009"


class OnlineConditionError(ValueError):
    """Raised when online deployability conditions are missing (fail closed)."""

    def __init__(self, message: str, *, reason: str) -> None:
        super().__init__(message)
        self.reason = reason
        self.requirement_id = DGN009_REQUIREMENT_ID


@dataclass(frozen=True)
class OnlineDeployabilityProfile:
    """Declared online conditions for detector latency and evidence availability."""

    detector_id: str
    max_latency_ms: float
    evidence_availability: str
    offline_batch_only: bool = False
    measured_latency_ms: float | None = None
    requirement_id: str = DGN009_REQUIREMENT_ID


def require_online_deployability(
    profile: OnlineDeployabilityProfile | None,
) -> dict[str, Any]:
    """DGN-009: latency and evidence availability MUST reflect deployable online conditions."""
    if profile is None:
        raise OnlineConditionError(
            "DGN-009 requires an online deployability profile",
            reason="missing_profile",
        )
    if not profile.detector_id.strip():
        raise OnlineConditionError(
            "DGN-009 detector_id is required",
            reason="missing_detector",
        )
    if profile.max_latency_ms <= 0:
        raise OnlineConditionError(
            "DGN-009 max_latency_ms must be positive",
            reason="invalid_latency_budget",
        )
    if not profile.evidence_availability.strip():
        raise OnlineConditionError(
            "DGN-009 evidence_availability must be declared",
            reason="missing_evidence_availability",
        )
    if profile.offline_batch_only:
        raise OnlineConditionError(
            "DGN-009 refuses offline-batch-only profiles as deployable online conditions",
            reason="offline_only",
        )
    return {
        "requirement_id": DGN009_REQUIREMENT_ID,
        "detector_id": profile.detector_id,
        "max_latency_ms": profile.max_latency_ms,
        "evidence_availability": profile.evidence_availability,
        "online_deployable": True,
    }


def refuse_offline_latency_as_online(
    *,
    reported_as_online: bool,
    offline_batch_only: bool,
) -> None:
    """DGN-009: fail closed when offline latency is labeled as online."""
    if reported_as_online and offline_batch_only:
        raise OnlineConditionError(
            "DGN-009 refuses reporting offline-batch latency as online deployable",
            reason="offline_as_online",
        )


def assert_measured_latency_within_budget(
    profile: OnlineDeployabilityProfile,
) -> dict[str, Any]:
    """DGN-009: fail closed when measured latency exceeds the declared online budget."""
    base = require_online_deployability(profile)
    if profile.measured_latency_ms is None:
        raise OnlineConditionError(
            "DGN-009 measured_latency_ms is required to assert online budget",
            reason="missing_measured_latency",
        )
    if profile.measured_latency_ms < 0:
        raise OnlineConditionError(
            "DGN-009 measured_latency_ms must be non-negative",
            reason="invalid_measured_latency",
        )
    if profile.measured_latency_ms > profile.max_latency_ms:
        raise OnlineConditionError(
            "DGN-009 measured latency exceeds online deployability budget",
            reason="latency_budget_exceeded",
        )
    return {
        **base,
        "measured_latency_ms": profile.measured_latency_ms,
        "within_budget": True,
    }


def online_condition_payload(profile: OnlineDeployabilityProfile) -> dict[str, Any]:
    """Serialize online deployability declaration."""
    return require_online_deployability(profile)
