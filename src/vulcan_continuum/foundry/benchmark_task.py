"""Benchmark task metadata requirements (BNM-001) and set/origin hooks."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping

from vulcan_continuum.foundry.access_policy import AccessSetKind
from vulcan_continuum.foundry.task_origin import TaskOriginKind

BNM001_REQUIREMENT_ID = "BNM-001"

REQUIRED_BENCHMARK_TASK_FIELDS: frozenset[str] = frozenset(
    {
        "source",
        "license",
        "consent_status",
        "creation_path",
        "contamination_risk",
        "environment_digest",
        "oracle",
    }
)


class BenchmarkTaskError(ValueError):
    """Raised when benchmark task metadata is incomplete (fail closed)."""

    def __init__(self, message: str, *, reason: str) -> None:
        super().__init__(message)
        self.reason = reason
        self.requirement_id = BNM001_REQUIREMENT_ID


@dataclass(frozen=True)
class BenchmarkTask:
    """Benchmark task with BNM-001 required metadata.

    Optional ``access_set`` (BNM-002) and ``origin_kind`` (BNM-003) attach
    access-policy and origin distinguishability without weakening BNM-001.
    """

    task_id: str
    source: str
    license: str
    consent_status: str
    creation_path: str
    contamination_risk: str
    environment_digest: str
    oracle: str
    access_set: AccessSetKind | None = None
    origin_kind: TaskOriginKind | None = None
    derivation_origin: str | None = None
    requirement_id: str = BNM001_REQUIREMENT_ID
    extra: dict[str, Any] = field(default_factory=dict)


def require_benchmark_task_metadata(
    task: BenchmarkTask | Mapping[str, Any] | None,
) -> dict[str, Any]:
    """BNM-001: tasks MUST carry source, license, consent, path, risk, digest, oracle."""
    if task is None:
        raise BenchmarkTaskError(
            "BNM-001 requires benchmark task metadata",
            reason="missing_task",
        )
    if isinstance(task, Mapping):
        missing = sorted(REQUIRED_BENCHMARK_TASK_FIELDS - set(task))
        if missing:
            raise BenchmarkTaskError(
                "BNM-001 missing required fields: " + ", ".join(missing),
                reason="incomplete_metadata",
            )
        task_id = str(task.get("task_id", "")).strip()
        if not task_id:
            raise BenchmarkTaskError(
                "BNM-001 task_id is required",
                reason="missing_task_id",
            )
        for field_name in REQUIRED_BENCHMARK_TASK_FIELDS:
            value = str(task.get(field_name, "")).strip()
            if not value:
                raise BenchmarkTaskError(
                    f"BNM-001 {field_name} must be non-empty",
                    reason="incomplete_metadata",
                )
        payload = {
            "requirement_id": BNM001_REQUIREMENT_ID,
            "task_id": task_id,
            "source": str(task["source"]),
            "license": str(task["license"]),
            "consent_status": str(task["consent_status"]),
            "creation_path": str(task["creation_path"]),
            "contamination_risk": str(task["contamination_risk"]),
            "environment_digest": str(task["environment_digest"]),
            "oracle": str(task["oracle"]),
            "complete": True,
        }
        if task.get("access_set") is not None:
            access = task["access_set"]
            payload["access_set"] = (
                access.value if isinstance(access, AccessSetKind) else str(access)
            )
        if task.get("origin_kind") is not None:
            origin = task["origin_kind"]
            payload["origin_kind"] = (
                origin.value if isinstance(origin, TaskOriginKind) else str(origin)
            )
        if task.get("derivation_origin") is not None:
            payload["derivation_origin"] = str(task["derivation_origin"]).strip().lower()
        return payload

    missing = [
        name
        for name in REQUIRED_BENCHMARK_TASK_FIELDS
        if not str(getattr(task, name, "")).strip()
    ]
    if not task.task_id.strip():
        missing.insert(0, "task_id")
    if missing:
        raise BenchmarkTaskError(
            "BNM-001 missing required fields: " + ", ".join(missing),
            reason="incomplete_metadata",
        )
    payload = {
        "requirement_id": BNM001_REQUIREMENT_ID,
        "task_id": task.task_id,
        "source": task.source,
        "license": task.license,
        "consent_status": task.consent_status,
        "creation_path": task.creation_path,
        "contamination_risk": task.contamination_risk,
        "environment_digest": task.environment_digest,
        "oracle": task.oracle,
        "complete": True,
    }
    if task.access_set is not None:
        payload["access_set"] = task.access_set.value
    if task.origin_kind is not None:
        payload["origin_kind"] = task.origin_kind.value
    if task.derivation_origin is not None:
        payload["derivation_origin"] = task.derivation_origin.strip().lower()
    return payload
