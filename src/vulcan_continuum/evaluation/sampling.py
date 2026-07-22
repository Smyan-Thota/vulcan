"""Explicit sampling units, clustering, and dependence (EVL-003)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Sequence

EVL003_REQUIREMENT_ID = "EVL-003"


class SamplingDesignError(ValueError):
    """Raised when sampling/dependence structure is implicit (fail closed)."""

    def __init__(self, message: str, *, reason: str) -> None:
        super().__init__(message)
        self.reason = reason
        self.requirement_id = EVL003_REQUIREMENT_ID


@dataclass(frozen=True)
class SamplingDesign:
    """Declared sampling and dependence structure for an evaluation population."""

    sampling_unit: str
    cluster_id_field: str | None = None
    repeated_measures: bool = False
    repeated_measure_id_field: str | None = None
    dependence_declared: bool = False
    dependence_notes: str = ""
    requirement_id: str = EVL003_REQUIREMENT_ID
    extra: dict[str, Any] = field(default_factory=dict)


def require_explicit_sampling_design(
    design: SamplingDesign | None,
) -> dict[str, Any]:
    """EVL-003: sampling units, clustering, repeated measures, dependence MUST be explicit."""
    if design is None:
        raise SamplingDesignError(
            "EVL-003 requires an explicit sampling design",
            reason="missing_design",
        )
    if not design.sampling_unit.strip():
        raise SamplingDesignError(
            "EVL-003 sampling_unit must be declared",
            reason="missing_sampling_unit",
        )
    if design.cluster_id_field is not None and not design.cluster_id_field.strip():
        raise SamplingDesignError(
            "EVL-003 cluster_id_field must be non-empty when provided",
            reason="invalid_cluster_field",
        )
    if design.repeated_measures:
        if not design.repeated_measure_id_field or not design.repeated_measure_id_field.strip():
            raise SamplingDesignError(
                "EVL-003 repeated measures require repeated_measure_id_field",
                reason="missing_repeated_measure_field",
            )
    if not design.dependence_declared:
        raise SamplingDesignError(
            "EVL-003 dependence MUST be explicitly declared (even if independent)",
            reason="missing_dependence_declaration",
        )
    if design.dependence_declared and not design.dependence_notes.strip():
        raise SamplingDesignError(
            "EVL-003 dependence_notes must describe the dependence structure",
            reason="missing_dependence_notes",
        )
    return {
        "requirement_id": EVL003_REQUIREMENT_ID,
        "sampling_unit": design.sampling_unit,
        "cluster_id_field": design.cluster_id_field,
        "repeated_measures": design.repeated_measures,
        "repeated_measure_id_field": design.repeated_measure_id_field,
        "dependence_declared": True,
        "dependence_notes": design.dependence_notes,
        "explicit": True,
    }


def refuse_implicit_independence(
    *,
    independence_assumed: bool,
    dependence_declared: bool,
) -> None:
    """EVL-003: fail closed when independence is assumed without declaration."""
    if independence_assumed and not dependence_declared:
        raise SamplingDesignError(
            "EVL-003 refuses implicit independence assumptions",
            reason="implicit_independence",
        )


def sampling_design_payload(design: SamplingDesign) -> dict[str, Any]:
    """Serialize a validated EVL-003 sampling design."""
    return require_explicit_sampling_design(design)
