"""Observer-effect instrumentation arms (EVD-013).

The observer effect of instrumentation MUST be measured in dedicated evaluation
arms. Results from observer-effect arms MUST NOT be mixed into untreated
baseline claims.
"""

from __future__ import annotations

from enum import Enum
from typing import Any, Mapping, Sequence

from pydantic import BaseModel, Field, field_validator, model_validator

EVD013_REQUIREMENT_ID = "EVD-013"


class InstrumentationArmKind(str, Enum):
    """Dedicated evaluation arms for instrumentation observer-effect measurement."""

    UNTREATED_BASELINE = "untreated_baseline"
    OBSERVER_EFFECT = "observer_effect"


class ObserverEffectError(ValueError):
    """Raised when observer-effect arm invariants fail (fail closed)."""


class ObserverEffectArm(BaseModel):
    """One registered evaluation arm for instrumentation observer effect (EVD-013)."""

    arm_id: str
    kind: InstrumentationArmKind
    instrumentation_enabled: bool
    description: str = ""
    requirement_id: str = EVD013_REQUIREMENT_ID

    @field_validator("arm_id")
    @classmethod
    def _arm_id_non_empty(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("arm_id is required")
        return value.strip()

    @model_validator(mode="after")
    def _instrumentation_matches_kind(self) -> ObserverEffectArm:
        if self.kind is InstrumentationArmKind.UNTREATED_BASELINE and self.instrumentation_enabled:
            raise ValueError(
                "untreated_baseline arm must not enable instrumentation (EVD-013)"
            )
        if self.kind is InstrumentationArmKind.OBSERVER_EFFECT and not self.instrumentation_enabled:
            raise ValueError(
                "observer_effect arm must enable instrumentation (EVD-013)"
            )
        return self


class ObserverEffectArmResult(BaseModel):
    """Result tagged with its arm — never an untreated baseline by default."""

    arm_id: str
    kind: InstrumentationArmKind
    trial_ids: list[str] = Field(default_factory=list)
    metrics: dict[str, Any] = Field(default_factory=dict)
    requirement_id: str = EVD013_REQUIREMENT_ID


class ObserverEffectArmRegistry:
    """Registry of dedicated observer-effect / baseline arms (EVD-013)."""

    def __init__(self) -> None:
        self._arms: dict[str, ObserverEffectArm] = {}

    def register(self, arm: ObserverEffectArm) -> ObserverEffectArm:
        """Register an arm; refuse contradictory instrumentation flags."""
        if arm.kind is InstrumentationArmKind.UNTREATED_BASELINE and arm.instrumentation_enabled:
            raise ObserverEffectError(
                "untreated_baseline arm must not enable instrumentation (EVD-013)"
            )
        if arm.kind is InstrumentationArmKind.OBSERVER_EFFECT and not arm.instrumentation_enabled:
            raise ObserverEffectError(
                "observer_effect arm must enable instrumentation (EVD-013)"
            )
        if arm.arm_id in self._arms:
            raise ObserverEffectError(f"arm_id already registered: {arm.arm_id!r}")
        self._arms[arm.arm_id] = arm
        return arm

    def get(self, arm_id: str) -> ObserverEffectArm:
        key = arm_id.strip()
        if key not in self._arms:
            raise ObserverEffectError(f"unknown observer-effect arm_id: {arm_id!r}")
        return self._arms[key]

    def list_arms(self) -> tuple[ObserverEffectArm, ...]:
        return tuple(self._arms[k] for k in sorted(self._arms))

    def assert_arm_kind(self, arm_id: str, expected: InstrumentationArmKind) -> None:
        arm = self.get(arm_id)
        if arm.kind is not expected:
            raise ObserverEffectError(
                f"arm {arm_id!r} kind={arm.kind.value!r} does not match "
                f"expected={expected.value!r} (EVD-013)"
            )


def refuse_mixing_observer_effect_into_baseline(
    *,
    results: Sequence[ObserverEffectArmResult | Mapping[str, Any]],
    claim_population: str,
    claim_arm_kind: InstrumentationArmKind | str | None = None,
    emitting_success: bool = False,
) -> None:
    """Fail closed: refuse folding observer-effect arm results into untreated baseline.

    Surfaces MUST declare ``claim_arm_kind=observer_effect`` to include
    observer-effect rows. Absent arm kind defaults to baseline-like refusal
    (including when baseline markers are missing). PASS/SUCCESS emissions
    without an explicit arm kind also refuse observer-effect mixing.
    """
    claimed = _normalize_kind(claim_arm_kind)
    if claimed is InstrumentationArmKind.OBSERVER_EFFECT:
        return

    population = claim_population.strip().lower()
    population_looks_baseline = (
        "untreated" in population
        or "baseline" in population
        or population.endswith("_control")
    )
    # Fail closed: missing arm kind ⇒ treat as baseline surface.
    treats_as_baseline = (
        claimed is InstrumentationArmKind.UNTREATED_BASELINE
        or claimed is None
        or population_looks_baseline
    )
    # PASS/SUCCESS without explicit arm kind also refuses observer mix.
    success_without_arm = emitting_success and claimed is None
    if not treats_as_baseline and not success_without_arm:
        return

    for raw in results:
        kind = _result_kind(raw)
        if kind is InstrumentationArmKind.OBSERVER_EFFECT:
            arm_id = _result_arm_id(raw)
            kind_repr = claimed.value if claimed is not None else None
            raise ObserverEffectError(
                "EVD-013 refuses mixing observer_effect arm results into untreated "
                f"baseline claims (arm_id={arm_id!r}, claim_population={claim_population!r}, "
                f"claim_arm_kind={kind_repr!r}, emitting_success={emitting_success})"
            )


def refuse_observer_effect_pass_without_arm_kind(
    *,
    results: Sequence[ObserverEffectArmResult | Mapping[str, Any]],
    claim_arm_kind: InstrumentationArmKind | str | None,
    binary_label: str | None,
) -> None:
    """Refuse PASS/SUCCESS with observer-effect rows when arm kind is unset (EVD-013)."""
    if not results or binary_label is None:
        return
    label = binary_label.strip().upper()
    if label not in {"PASS", "SUCCESS", "TASK_SUCCESS", "REPAIRED_SUCCESS", "OK", "SUCCEEDED"}:
        return
    refuse_mixing_observer_effect_into_baseline(
        results=results,
        claim_population="",
        claim_arm_kind=claim_arm_kind,
        emitting_success=True,
    )


def default_observer_effect_arms() -> tuple[ObserverEffectArm, ObserverEffectArm]:
    """Canonical pair: untreated baseline vs instrumentation-on observer-effect arm."""
    return (
        ObserverEffectArm(
            arm_id="arm.instrumentation.off",
            kind=InstrumentationArmKind.UNTREATED_BASELINE,
            instrumentation_enabled=False,
            description="Instrumentation-off / minimal observability control",
        ),
        ObserverEffectArm(
            arm_id="arm.instrumentation.on",
            kind=InstrumentationArmKind.OBSERVER_EFFECT,
            instrumentation_enabled=True,
            description="Dedicated instrumentation-on arm for observer-effect measurement",
        ),
    )


def _normalize_kind(
    value: InstrumentationArmKind | str | None,
) -> InstrumentationArmKind | None:
    if value is None:
        return None
    if isinstance(value, InstrumentationArmKind):
        return value
    text = str(value).strip().lower()
    if not text:
        return None
    return InstrumentationArmKind(text)


def _result_kind(raw: ObserverEffectArmResult | Mapping[str, Any]) -> InstrumentationArmKind:
    if isinstance(raw, ObserverEffectArmResult):
        return raw.kind
    kind = raw.get("kind")
    if isinstance(kind, InstrumentationArmKind):
        return kind
    return InstrumentationArmKind(str(kind).strip().lower())


def _result_arm_id(raw: ObserverEffectArmResult | Mapping[str, Any]) -> str:
    if isinstance(raw, ObserverEffectArmResult):
        return raw.arm_id
    return str(raw.get("arm_id", ""))
