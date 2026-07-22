"""External side-effect handling for replay (RPL-006).

Reused external side effects MUST be stubbed, sandboxed, or separately
authorized. Replay MUST NOT duplicate production effects.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Mapping, Sequence

RPL006_REQUIREMENT_ID = "RPL-006"


class SideEffectDisposition(str, Enum):
    """How a reused external side effect is handled during replay."""

    STUBBED = "stubbed"
    SANDBOXED = "sandboxed"
    SEPARATELY_AUTHORIZED = "separately_authorized"
    PRODUCTION = "production"


class ReplaySideEffectError(ValueError):
    """Raised when replay would duplicate production side effects (fail closed)."""

    def __init__(self, message: str, *, reason: str) -> None:
        super().__init__(message)
        self.reason = reason
        self.requirement_id = RPL006_REQUIREMENT_ID


@dataclass(frozen=True)
class ExternalSideEffect:
    """One external side effect considered for reuse during replay."""

    effect_id: str
    category: str
    disposition: SideEffectDisposition
    production_target: str | None = None
    authorization_id: str | None = None
    requirement_id: str = RPL006_REQUIREMENT_ID


@dataclass
class ReplaySideEffectPlan:
    """Declared side-effect dispositions for a replay run (RPL-006)."""

    run_id: str
    effects: list[ExternalSideEffect] = field(default_factory=list)
    audit: list[str] = field(default_factory=list)
    requirement_id: str = RPL006_REQUIREMENT_ID


_SAFE_DISPOSITIONS: frozenset[SideEffectDisposition] = frozenset(
    {
        SideEffectDisposition.STUBBED,
        SideEffectDisposition.SANDBOXED,
        SideEffectDisposition.SEPARATELY_AUTHORIZED,
    }
)


def declare_side_effect(
    plan: ReplaySideEffectPlan,
    *,
    effect_id: str,
    category: str,
    disposition: SideEffectDisposition | str,
    production_target: str | None = None,
    authorization_id: str | None = None,
) -> ExternalSideEffect:
    """Register a side-effect disposition; refuse bare production reuse."""
    if not effect_id.strip():
        raise ReplaySideEffectError("effect_id is required", reason="missing_effect_id")
    if not category.strip():
        raise ReplaySideEffectError("category is required", reason="missing_category")
    disp = (
        disposition
        if isinstance(disposition, SideEffectDisposition)
        else SideEffectDisposition(str(disposition).strip().lower())
    )
    if disp is SideEffectDisposition.PRODUCTION:
        raise ReplaySideEffectError(
            "RPL-006 refuses production disposition for replay side effects; "
            "stub, sandbox, or separately authorize instead",
            reason="production_duplication",
        )
    if disp is SideEffectDisposition.SEPARATELY_AUTHORIZED and not (
        authorization_id and authorization_id.strip()
    ):
        raise ReplaySideEffectError(
            "RPL-006 separately_authorized side effects require authorization_id",
            reason="missing_authorization",
        )
    effect = ExternalSideEffect(
        effect_id=effect_id.strip(),
        category=category.strip(),
        disposition=disp,
        production_target=production_target.strip() if production_target else None,
        authorization_id=authorization_id.strip() if authorization_id else None,
    )
    plan.effects.append(effect)
    plan.audit.append(f"rpl006_declared:{effect.effect_id}:{effect.disposition.value}")
    return effect


def refuse_production_side_effect_replay(
    *,
    effect: ExternalSideEffect | Mapping[str, Any],
    would_hit_production: bool,
) -> None:
    """Fail closed when replay would duplicate a production side effect."""
    if isinstance(effect, ExternalSideEffect):
        disposition = effect.disposition
        effect_id = effect.effect_id
    else:
        raw = str(effect.get("disposition", "")).strip().lower()
        disposition = SideEffectDisposition(raw) if raw else SideEffectDisposition.PRODUCTION
        effect_id = str(effect.get("effect_id", "unknown"))
    if would_hit_production or disposition is SideEffectDisposition.PRODUCTION:
        raise ReplaySideEffectError(
            f"RPL-006 refuses duplicating production side effect {effect_id!r}",
            reason="production_duplication",
        )


def require_replay_side_effects_safe(
    plan: ReplaySideEffectPlan | None,
    *,
    required_effect_ids: Sequence[str] = (),
) -> dict[str, Any]:
    """RPL-006: every reused external effect must be stubbed/sandboxed/authorized."""
    if plan is None:
        raise ReplaySideEffectError(
            "RPL-006 requires a replay side-effect plan when external effects are reused",
            reason="missing_plan",
        )
    if not plan.run_id.strip():
        raise ReplaySideEffectError("run_id is required", reason="missing_run_id")

    by_id = {e.effect_id: e for e in plan.effects}
    missing = [eid for eid in required_effect_ids if eid not in by_id]
    if missing:
        raise ReplaySideEffectError(
            f"RPL-006 missing side-effect declarations: {missing}",
            reason="missing_effects",
        )

    unsafe: list[str] = []
    for effect in plan.effects:
        if effect.disposition not in _SAFE_DISPOSITIONS:
            unsafe.append(effect.effect_id)
        if effect.disposition is SideEffectDisposition.SEPARATELY_AUTHORIZED and not (
            effect.authorization_id and effect.authorization_id.strip()
        ):
            raise ReplaySideEffectError(
                f"RPL-006 effect {effect.effect_id!r} lacks authorization_id",
                reason="missing_authorization",
            )
    if unsafe:
        raise ReplaySideEffectError(
            f"RPL-006 unsafe side-effect dispositions for: {unsafe}",
            reason="production_duplication",
        )

    return {
        "requirement_id": RPL006_REQUIREMENT_ID,
        "run_id": plan.run_id,
        "effect_ids": [e.effect_id for e in plan.effects],
        "dispositions": {e.effect_id: e.disposition.value for e in plan.effects},
        "audit": list(plan.audit),
    }


def create_side_effect_plan(
    run_id: str,
    *,
    effects: Sequence[ExternalSideEffect] = (),
) -> ReplaySideEffectPlan:
    """Build a side-effect plan; rejects any production dispositions upfront."""
    if not run_id.strip():
        raise ReplaySideEffectError("run_id is required", reason="missing_run_id")
    plan = ReplaySideEffectPlan(run_id=run_id.strip())
    for effect in effects:
        declare_side_effect(
            plan,
            effect_id=effect.effect_id,
            category=effect.category,
            disposition=effect.disposition,
            production_target=effect.production_target,
            authorization_id=effect.authorization_id,
        )
    return plan
