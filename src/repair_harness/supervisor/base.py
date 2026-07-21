"""Supervisor control-plane protocol, schemas, and shared types."""

from __future__ import annotations

from enum import Enum
from typing import Any, Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field

from repair_harness.schema import EpisodeRecord, FailureReport, RepairPlan
from repair_harness.supervisor.prompts import CONTROL_PLANE_OPERATIONS, OPERATION_SCHEMAS

CONTROL_PLANE_SCHEMAS = OPERATION_SCHEMAS


class ControlPlaneOperation(str, Enum):
    INSPECT_TRACE = "inspect_trace"
    GET_ARTIFACT = "get_artifact"
    CLASSIFY_FAILURE = "classify_failure"
    PROPOSE_REPAIR = "propose_repair"
    VALIDATE_REPAIR = "validate_repair"
    APPLY_REPAIR = "apply_repair"
    REPLAY = "replay"
    RENDER_REPORT = "render_report"

    @classmethod
    def from_str(cls, value: str) -> ControlPlaneOperation:
        try:
            return cls(value)
        except ValueError as exc:
            msg = f"unknown control-plane operation: {value!r}"
            raise ValueError(msg) from exc


class SupervisorAvailability(str, Enum):
    AVAILABLE = "available"
    BLOCKED_NO_CREDENTIALS = "blocked_no_credentials"
    FALLBACK_DETERMINISTIC = "fallback_deterministic"


class ControlPlaneRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    operation: ControlPlaneOperation
    payload: dict[str, Any] = Field(default_factory=dict)


class ControlPlaneResponse(BaseModel):
    operation: ControlPlaneOperation
    availability: SupervisorAvailability
    ok: bool
    result: dict[str, Any] = Field(default_factory=dict)
    error: str | None = None
    source: Literal["live", "recorded", "deterministic"] = "deterministic"


class SupervisorAdapter(Protocol):
    @property
    def availability(self) -> SupervisorAvailability: ...

    def call(self, operation: ControlPlaneOperation, payload: dict[str, Any]) -> ControlPlaneResponse: ...

    def inspect_trace(
        self,
        episode_id: str,
        *,
        span_ids: list[str] | None = None,
        fields: list[str] | None = None,
    ) -> dict[str, Any]: ...

    def classify_failure(self, episode_id: str, evidence_digest: str) -> FailureReport | None: ...

    def propose_repair(self, failure_report_id: str) -> RepairPlan | None: ...

    def apply_repair(self, repair_id: str) -> dict[str, Any]: ...


def episode_span_ids(episode: EpisodeRecord) -> set[str]:
    return {span.span_id for span in episode.spans} | {event.span_id for event in episode.events}


__all__ = [
    "CONTROL_PLANE_OPERATIONS",
    "CONTROL_PLANE_SCHEMAS",
    "ControlPlaneOperation",
    "ControlPlaneRequest",
    "ControlPlaneResponse",
    "SupervisorAdapter",
    "SupervisorAvailability",
    "episode_span_ids",
]
