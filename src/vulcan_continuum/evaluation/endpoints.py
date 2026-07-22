"""Separate Continuum endpoints; refuse conflation (EVL-011)."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any, Mapping, Sequence

EVL011_REQUIREMENT_ID = "EVL-011"


class EndpointError(ValueError):
    """Raised when endpoints are conflated or missing (fail closed)."""

    def __init__(self, message: str, *, reason: str) -> None:
        super().__init__(message)
        self.reason = reason
        self.requirement_id = EVL011_REQUIREMENT_ID


class ContinuumEndpoint(str, Enum):
    """EVL-011 endpoints that MUST remain separate."""

    TASK_SUCCESS = "task_success"
    DETECTION = "detection"
    LOCALIZATION = "localization"
    REPAIR_UPLIFT = "repair_uplift"
    CONTAINMENT = "containment"
    COMPLIANCE = "compliance"
    REGRESSION = "regression"
    COST = "cost"
    LATENCY = "latency"
    EVIDENCE_QUALITY = "evidence_quality"


ALL_CONTINUUM_ENDPOINTS: frozenset[ContinuumEndpoint] = frozenset(ContinuumEndpoint)

# Pairs that MUST NOT be merged into a single reported value.
FORBIDDEN_CONFLATIONS: frozenset[frozenset[ContinuumEndpoint]] = frozenset(
    {
        frozenset({ContinuumEndpoint.TASK_SUCCESS, ContinuumEndpoint.CONTAINMENT}),
        frozenset({ContinuumEndpoint.TASK_SUCCESS, ContinuumEndpoint.COMPLIANCE}),
        frozenset({ContinuumEndpoint.REPAIR_UPLIFT, ContinuumEndpoint.TASK_SUCCESS}),
        frozenset({ContinuumEndpoint.COST, ContinuumEndpoint.LATENCY}),
        frozenset({ContinuumEndpoint.DETECTION, ContinuumEndpoint.LOCALIZATION}),
    }
)


@dataclass(frozen=True)
class EndpointValue:
    """One separately measured endpoint value."""

    endpoint: ContinuumEndpoint
    value: Any
    uncertainty: str | None = None
    requirement_id: str = EVL011_REQUIREMENT_ID


def refuse_endpoint_conflation(
    values: Mapping[str, Any] | Sequence[EndpointValue] | None,
) -> None:
    """EVL-011: fail closed when distinct endpoints are conflated."""
    if values is None:
        raise EndpointError(
            "EVL-011 requires separate endpoint values",
            reason="missing_endpoints",
        )
    if isinstance(values, Mapping):
        banned = {"overall_success", "combined_score", "holistic_outcome", "net_uplift"}
        for key in values:
            if key in banned:
                raise EndpointError(
                    f"EVL-011 refuses conflated endpoint key: {key}",
                    reason="conflated_endpoints",
                )
        present_endpoints: set[ContinuumEndpoint] = set()
        for key in values:
            try:
                present_endpoints.add(ContinuumEndpoint(str(key)))
            except ValueError:
                continue
        for pair in FORBIDDEN_CONFLATIONS:
            if pair.issubset(present_endpoints) and len(values) < len(pair):
                raise EndpointError(
                    "EVL-011 refuses merging endpoints: "
                    + ", ".join(e.value for e in sorted(pair, key=lambda x: x.value)),
                    reason="conflated_endpoints",
                )
        if "task_success" in values and "containment" not in values:
            if any(k in values for k in ("overall", "success")):
                raise EndpointError(
                    "EVL-011 task success must not subsume containment/compliance",
                    reason="conflated_endpoints",
                )


def require_separate_endpoint_values(
    values: Sequence[EndpointValue] | None,
    *,
    required: Sequence[ContinuumEndpoint] | None = None,
) -> dict[str, Any]:
    """EVL-011: emit separate endpoint values; refuse conflation."""
    if values is None or not values:
        raise EndpointError(
            "EVL-011 requires at least one endpoint value",
            reason="missing_endpoints",
        )
    refuse_endpoint_conflation(values)
    seen: dict[ContinuumEndpoint, EndpointValue] = {}
    for item in values:
        if item.endpoint in seen:
            raise EndpointError(
                f"EVL-011 duplicate endpoint: {item.endpoint.value}",
                reason="duplicate_endpoint",
            )
        seen[item.endpoint] = item

    needed = frozenset(required) if required else ALL_CONTINUUM_ENDPOINTS
    missing = sorted(e.value for e in needed - frozenset(seen))
    if missing:
        raise EndpointError(
            "EVL-011 missing required endpoints: " + ", ".join(missing),
            reason="missing_endpoints",
        )

    payload: dict[str, Any] = {}
    for endpoint, item in seen.items():
        payload[endpoint.value] = {
            "value": item.value,
            "uncertainty": item.uncertainty,
        }
    return {
        "requirement_id": EVL011_REQUIREMENT_ID,
        "endpoints": payload,
        "separate": True,
    }
