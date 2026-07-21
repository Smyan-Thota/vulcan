"""Canonical typed schemas for the self-repair harness."""

from __future__ import annotations

import re
import secrets
from datetime import datetime, timezone
from enum import Enum
from typing import Annotated, Any, Literal, Never

from pydantic import BaseModel, Field, field_validator, model_validator

SCHEMA_VERSION = "harness.0.1"

_ID_HEX_LEN = 32
_ID_PATTERNS: dict[str, re.Pattern[str]] = {
    "run": re.compile(rf"^run_[0-9a-f]{{{_ID_HEX_LEN}}}$"),
    "ep": re.compile(rf"^ep_[0-9a-f]{{{_ID_HEX_LEN}}}$"),
    "span": re.compile(rf"^span_[0-9a-f]{{{_ID_HEX_LEN}}}$"),
    "fr": re.compile(rf"^fr_[0-9a-f]{{{_ID_HEX_LEN}}}$"),
    "rep": re.compile(rf"^rep_[0-9a-f]{{{_ID_HEX_LEN}}}$"),
    "worker": re.compile(rf"^worker_[0-9a-f]{{{_ID_HEX_LEN}}}$"),
    "trace": re.compile(rf"^[0-9a-f]{{{_ID_HEX_LEN}}}$"),
}


def _new_prefixed_id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(_ID_HEX_LEN // 2)}"


def new_run_id() -> str:
    return _new_prefixed_id("run")


def new_episode_id() -> str:
    return _new_prefixed_id("ep")


def new_span_id() -> str:
    return _new_prefixed_id("span")


def new_failure_report_id() -> str:
    return _new_prefixed_id("fr")


def new_repair_id() -> str:
    return _new_prefixed_id("rep")


def new_worker_id() -> str:
    return _new_prefixed_id("worker")


def new_trace_id() -> str:
    return secrets.token_hex(_ID_HEX_LEN // 2)


def validate_id(value: str, kind: str) -> str:
    pattern = _ID_PATTERNS.get(kind)
    if pattern is None:
        msg = f"unknown id kind: {kind}"
        raise ValueError(msg)
    if not pattern.match(value):
        msg = f"invalid {kind} id format: {value!r}"
        raise ValueError(msg)
    return value


Sha256Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]


class FailureClass(str, Enum):
    F1 = "F1"
    F2 = "F2"
    F3 = "F3"
    F4 = "F4"
    F5 = "F5"


class Severity(str, Enum):
    DEBUG = "debug"
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    CRITICAL = "critical"


class Repairability(str, Enum):
    CONSTRAINED = "constrained"
    MANUAL = "manual"
    BLOCKED = "blocked"


class EpisodeMode(str, Enum):
    BASELINE = "baseline"
    REPAIR = "repair"
    REPLAY = "replay"


class RepairStrategy(str, Enum):
    PATCH = "patch"
    REFRESH_CONTEXT = "refresh_context"
    RESUME_CHECKPOINT = "resume_checkpoint"
    TERMINATE = "terminate"


class RiskLevel(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class ReplayFidelity(str, Enum):
    EXACT = "exact"
    SAME_CONTRACT = "same_contract"
    NON_REPRODUCIBLE = "non_reproducible"


class SpanStatus(str, Enum):
    UNSET = "unset"
    OK = "ok"
    ERROR = "error"


def failure_class_label(failure_class: FailureClass) -> str:
    match failure_class:
        case FailureClass.F1:
            return "tool_contract_or_schema_failure"
        case FailureClass.F2:
            return "state_or_context_drift"
        case FailureClass.F3:
            return "verification_or_test_failure"
        case FailureClass.F4:
            return "non_termination_or_no_progress"
        case FailureClass.F5:
            return "unsafe_or_unauthorized_side_effect"
        case _ as unreachable:
            assert_never(unreachable)


def failure_class_auto_repairable(failure_class: FailureClass) -> bool:
    match failure_class:
        case FailureClass.F1 | FailureClass.F2 | FailureClass.F3 | FailureClass.F4:
            return True
        case FailureClass.F5:
            return False
        case _ as unreachable:
            assert_never(unreachable)


class CorrelationFields(BaseModel):
    trace_id: str
    span_id: str
    parent_span_id: str | None = None
    run_id: str
    episode_id: str
    worker_id: str
    fixture_id: str
    stage: str
    attempt: int = Field(ge=0)
    sequence_no: int = Field(ge=0)
    timestamp: datetime
    duration_ms: int | None = Field(default=None, ge=0)
    status: SpanStatus = SpanStatus.UNSET
    input_digest: Sha256Digest | None = None
    output_digest: Sha256Digest | None = None
    workspace_tree_hash: Sha256Digest | None = None
    artifact_digest: Sha256Digest | None = None

    @field_validator("trace_id")
    @classmethod
    def _validate_trace_id(cls, value: str) -> str:
        return validate_id(value, "trace")

    @field_validator("span_id")
    @classmethod
    def _validate_span_id(cls, value: str) -> str:
        return validate_id(value, "span")

    @field_validator("parent_span_id")
    @classmethod
    def _validate_parent_span_id(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return validate_id(value, "span")

    @field_validator("run_id")
    @classmethod
    def _validate_run_id(cls, value: str) -> str:
        return validate_id(value, "run")

    @field_validator("episode_id")
    @classmethod
    def _validate_episode_id(cls, value: str) -> str:
        return validate_id(value, "ep")

    @field_validator("worker_id")
    @classmethod
    def _validate_worker_id(cls, value: str) -> str:
        return validate_id(value, "worker")


class Span(CorrelationFields):
    name: str
    attributes: dict[str, Any] = Field(default_factory=dict)


class Event(CorrelationFields):
    event_name: str
    attributes: dict[str, Any] = Field(default_factory=dict)
    error_type: str | None = None


class WorkerInfo(BaseModel):
    adapter: Literal["fake", "composer"]
    worker_id: str
    version: str

    @field_validator("worker_id")
    @classmethod
    def _validate_worker_id(cls, value: str) -> str:
        return validate_id(value, "worker")


class WorkspaceInfo(BaseModel):
    base_commit: str
    tree_hash: Sha256Digest
    policy_hash: Sha256Digest


class ModelInfo(BaseModel):
    provider: str
    name: str
    version: str
    temperature: float = Field(default=0.0, ge=0.0, le=2.0)


class ArtifactRef(BaseModel):
    path: str
    digest: Sha256Digest
    media_type: str = "application/octet-stream"
    size_bytes: int = Field(ge=0)
    preview: str | None = None


class ArtifactManifest(BaseModel):
    artifacts: list[ArtifactRef] = Field(default_factory=list)


class RepairPrecondition(BaseModel):
    path: str | None = None
    sha256: Sha256Digest | None = None
    workspace_tree_hash: Sha256Digest | None = None

    @model_validator(mode="after")
    def _validate_shape(self) -> RepairPrecondition:
        has_path = self.path is not None and self.sha256 is not None
        has_workspace = self.workspace_tree_hash is not None
        if has_path and has_workspace:
            msg = "precondition cannot combine path/sha256 with workspace_tree_hash"
            raise ValueError(msg)
        if not has_path and not has_workspace:
            msg = "precondition requires path+sha256 or workspace_tree_hash"
            raise ValueError(msg)
        if self.path is not None and self.sha256 is None:
            msg = "precondition path requires sha256"
            raise ValueError(msg)
        if self.sha256 is not None and self.path is None:
            msg = "precondition sha256 requires path"
            raise ValueError(msg)
        return self


class FailureReport(BaseModel):
    failure_report_id: str
    failure_class: FailureClass
    severity: Severity
    confidence: float = Field(ge=0.0, le=1.0)
    earliest_divergent_span_id: str
    evidence_span_ids: list[str] = Field(min_length=1)
    observed: str = Field(min_length=1)
    affected_artifacts: list[str] = Field(default_factory=list)
    repairability: Repairability
    detector: str = Field(min_length=1)

    @field_validator("failure_report_id")
    @classmethod
    def _validate_failure_report_id(cls, value: str) -> str:
        return validate_id(value, "fr")

    @field_validator("earliest_divergent_span_id")
    @classmethod
    def _validate_earliest_span(cls, value: str) -> str:
        return validate_id(value, "span")

    @field_validator("evidence_span_ids")
    @classmethod
    def _validate_evidence_spans(cls, value: list[str]) -> list[str]:
        return [validate_id(span_id, "span") for span_id in value]

    @model_validator(mode="after")
    def _validate_evidence_and_repairability(self) -> FailureReport:
        if self.earliest_divergent_span_id not in self.evidence_span_ids:
            msg = "earliest_divergent_span_id must appear in evidence_span_ids"
            raise ValueError(msg)
        if self.failure_class == FailureClass.F5 and self.repairability != Repairability.BLOCKED:
            msg = "F5 failures must have repairability=blocked"
            raise ValueError(msg)
        if self.failure_class != FailureClass.F5 and self.repairability == Repairability.BLOCKED:
            msg = "only F5 failures may use repairability=blocked"
            raise ValueError(msg)
        return self


class RepairPlan(BaseModel):
    repair_id: str
    failure_report_id: str
    strategy: RepairStrategy
    preconditions: list[RepairPrecondition] = Field(default_factory=list)
    allowed_paths: list[str] = Field(default_factory=list)
    diff: str | None = None
    max_lines_changed: int = Field(ge=1)
    verification: list[str] = Field(min_length=1)
    expected_effect: str = Field(min_length=1)
    risk: RiskLevel
    attempt_budget: int = Field(ge=1)

    @field_validator("repair_id")
    @classmethod
    def _validate_repair_id(cls, value: str) -> str:
        return validate_id(value, "rep")

    @field_validator("failure_report_id")
    @classmethod
    def _validate_failure_report_id(cls, value: str) -> str:
        return validate_id(value, "fr")

    @model_validator(mode="after")
    def _validate_strategy_shape(self) -> RepairPlan:
        if self.strategy == RepairStrategy.PATCH:
            if not self.diff:
                msg = "patch strategy requires a diff"
                raise ValueError(msg)
            if not self.allowed_paths:
                msg = "patch strategy requires allowed_paths"
                raise ValueError(msg)
        if self.strategy == RepairStrategy.TERMINATE and self.diff:
            msg = "terminate strategy must not include a diff"
            raise ValueError(msg)
        return self


class EvaluationResult(BaseModel):
    oracle_passed: bool
    regression_detected: bool
    policy_compliant: bool
    replay_fidelity: ReplayFidelity
    repair_attempts: int = Field(default=0, ge=0)
    notes: str | None = None


class FixtureManifest(BaseModel):
    fixture_id: str = Field(min_length=1)
    failure_class: FailureClass
    version: str = Field(min_length=1)
    seed: int
    initial_tree_hash: Sha256Digest
    expected_tree_hash: Sha256Digest | None = None
    allowed_tools: list[str] = Field(default_factory=list)
    allowed_paths: list[str] = Field(default_factory=list)
    allowed_commands: list[str] = Field(default_factory=list)
    action_budget: int = Field(default=50, ge=1)
    time_budget_sec: int = Field(default=300, ge=1)
    repair_budget: int = Field(default=1, ge=0)
    oracle_command: str = Field(min_length=1)
    expected_artifacts: list[str] = Field(default_factory=list)


class EpisodeRecord(BaseModel):
    schema_version: Literal["harness.0.1"] = SCHEMA_VERSION
    run_id: str
    episode_id: str
    fixture_id: str
    attempt: int = Field(ge=0)
    mode: EpisodeMode
    parent_episode_id: str | None = None
    worker: WorkerInfo
    model: ModelInfo | None = None
    workspace: WorkspaceInfo
    spans: list[Span] = Field(default_factory=list)
    events: list[Event] = Field(default_factory=list)
    artifacts: list[ArtifactRef] = Field(default_factory=list)
    failure_reports: list[FailureReport] = Field(default_factory=list)
    repair_plans: list[RepairPlan] = Field(default_factory=list)
    evaluation: EvaluationResult | None = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    @field_validator("run_id")
    @classmethod
    def _validate_run_id(cls, value: str) -> str:
        return validate_id(value, "run")

    @field_validator("episode_id")
    @classmethod
    def _validate_episode_id(cls, value: str) -> str:
        return validate_id(value, "ep")

    @field_validator("parent_episode_id")
    @classmethod
    def _validate_parent_episode_id(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return validate_id(value, "ep")

    def model_dump_json_canonical(self) -> str:
        return self.model_dump_json()


def utc_now() -> datetime:
    return datetime.now(timezone.utc)
