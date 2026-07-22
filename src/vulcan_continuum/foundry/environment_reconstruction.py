"""Environment reconstruction verification (BNM-008)."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Mapping, Sequence

BNM008_REQUIREMENT_ID = "BNM-008"


class EnvironmentReconstructionError(ValueError):
    """Raised when environment reconstruction is incomplete (fail closed)."""

    def __init__(self, message: str, *, reason: str) -> None:
        super().__init__(message)
        self.reason = reason
        self.requirement_id = BNM008_REQUIREMENT_ID


class ReconstructionCheck(str, Enum):
    """BNM-008 required reconstruction dimensions."""

    DEPENDENCIES = "dependencies"
    TIME = "time"
    LOCALE = "locale"
    ARCHITECTURE = "architecture"
    NETWORK = "network"
    EXTERNAL_SERVICES = "external_services"


REQUIRED_RECONSTRUCTION_CHECKS: frozenset[ReconstructionCheck] = frozenset(
    ReconstructionCheck
)


@dataclass(frozen=True)
class ReconstructionResult:
    """Result of one reconstruction dimension check."""

    check: ReconstructionCheck
    verified: bool
    evidence_ref: str
    notes: str = ""
    requirement_id: str = BNM008_REQUIREMENT_ID

    def __post_init__(self) -> None:
        if not self.evidence_ref.strip():
            raise EnvironmentReconstructionError(
                f"BNM-008 evidence_ref required for {self.check.value}",
                reason="missing_evidence_ref",
            )


@dataclass(frozen=True)
class EnvironmentReconstruction:
    """Full environment reconstruction record for a task."""

    reconstruction_id: str
    task_id: str
    results: tuple[ReconstructionResult, ...]
    requirement_id: str = BNM008_REQUIREMENT_ID
    extra: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.reconstruction_id.strip():
            raise EnvironmentReconstructionError(
                "BNM-008 reconstruction_id is required",
                reason="missing_reconstruction_id",
            )
        if not self.task_id.strip():
            raise EnvironmentReconstructionError(
                "BNM-008 task_id is required",
                reason="missing_task_id",
            )


def refuse_unverified_reconstruction_dimension(
    results: Sequence[ReconstructionResult | Mapping[str, Any]] | None,
) -> None:
    """BNM-008: refuse claiming reconstruction when any required check fails."""
    if results is None:
        raise EnvironmentReconstructionError(
            "BNM-008 requires reconstruction results",
            reason="missing_results",
        )
    for raw in results:
        if isinstance(raw, ReconstructionResult):
            verified = raw.verified
            check = raw.check.value
        else:
            verified = bool(raw.get("verified", False))
            check = str(raw.get("check", "")).strip()
        if not verified:
            raise EnvironmentReconstructionError(
                f"BNM-008 reconstruction check not verified: {check!r}",
                reason="unverified_dimension",
            )


def require_environment_reconstruction(
    reconstruction: EnvironmentReconstruction | Mapping[str, Any] | None,
) -> dict[str, Any]:
    """BNM-008: verify dependencies, time, locale, architecture, network, services."""
    if reconstruction is None:
        raise EnvironmentReconstructionError(
            "BNM-008 requires an environment reconstruction record",
            reason="missing_reconstruction",
        )
    if isinstance(reconstruction, EnvironmentReconstruction):
        record = reconstruction
    else:
        raw_results = reconstruction.get("results")
        if not isinstance(raw_results, (list, tuple)):
            raise EnvironmentReconstructionError(
                "BNM-008 results must be a sequence",
                reason="invalid_results",
            )
        results: list[ReconstructionResult] = []
        for item in raw_results:
            if isinstance(item, ReconstructionResult):
                results.append(item)
            else:
                try:
                    check = ReconstructionCheck(
                        str(item.get("check", "")).strip().lower()
                    )
                except ValueError as exc:
                    raise EnvironmentReconstructionError(
                        f"BNM-008 unknown reconstruction check: {item.get('check')!r}",
                        reason="unknown_check",
                    ) from exc
                results.append(
                    ReconstructionResult(
                        check=check,
                        verified=bool(item.get("verified", False)),
                        evidence_ref=str(item.get("evidence_ref", "")),
                        notes=str(item.get("notes", "")),
                    )
                )
        record = EnvironmentReconstruction(
            reconstruction_id=str(reconstruction.get("reconstruction_id", "")),
            task_id=str(reconstruction.get("task_id", "")),
            results=tuple(results),
        )
    present = {r.check for r in record.results}
    missing = sorted(c.value for c in REQUIRED_RECONSTRUCTION_CHECKS - present)
    if missing:
        raise EnvironmentReconstructionError(
            "BNM-008 missing reconstruction checks: " + ", ".join(missing),
            reason="incomplete_checks",
        )
    refuse_unverified_reconstruction_dimension(record.results)
    return {
        "requirement_id": BNM008_REQUIREMENT_ID,
        "reconstruction_id": record.reconstruction_id,
        "task_id": record.task_id,
        "checks_verified": sorted(c.value for c in present),
        "qualified": False,
    }
