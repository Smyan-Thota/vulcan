"""Operator evidence-kind distinction and high-impact approval controls (HUM-001..004)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Mapping, Sequence

from vulcan_continuum.canonical import content_digest

HUM001_REQUIREMENT_ID = "HUM-001"
HUM002_REQUIREMENT_ID = "HUM-002"
HUM003_REQUIREMENT_ID = "HUM-003"
HUM004_REQUIREMENT_ID = "HUM-004"


class HumanFactorsError(ValueError):
    """Raised when human-control invariants fail (fail closed)."""

    def __init__(self, message: str, *, reason: str, requirement_id: str) -> None:
        super().__init__(message)
        self.reason = reason
        self.requirement_id = requirement_id


class OperatorSignalKind(str, Enum):
    """HUM-001: visually/semantically distinct operator signal kinds."""

    OBSERVED_EVIDENCE = "observed_evidence"
    MODEL_INFERENCE = "model_inference"
    POLICY_DECISION = "policy_decision"
    ORACLE_RESULT = "oracle_result"
    HUMAN_JUDGMENT = "human_judgment"


REQUIRED_OPERATOR_SIGNAL_KINDS: frozenset[str] = frozenset(
    k.value for k in OperatorSignalKind
)


@dataclass(frozen=True)
class OperatorSignal:
    """One labeled operator-facing signal (HUM-001)."""

    kind: OperatorSignalKind
    label: str
    semantic_tag: str
    visual_token: str
    payload_ref: str
    requirement_id: str = HUM001_REQUIREMENT_ID

    def __post_init__(self) -> None:
        if not self.label.strip() or not self.semantic_tag.strip():
            raise HumanFactorsError(
                "HUM-001 label and semantic_tag are required",
                reason="incomplete_signal",
                requirement_id=HUM001_REQUIREMENT_ID,
            )
        if not self.visual_token.strip():
            raise HumanFactorsError(
                "HUM-001 visual_token is required for visual distinction",
                reason="missing_visual_token",
                requirement_id=HUM001_REQUIREMENT_ID,
            )
        expected_tag = f"kind:{self.kind.value}"
        if self.semantic_tag.strip() != expected_tag:
            raise HumanFactorsError(
                f"HUM-001 semantic_tag must be {expected_tag!r}, "
                f"got {self.semantic_tag!r}",
                reason="semantic_tag_mismatch",
                requirement_id=HUM001_REQUIREMENT_ID,
            )


def require_operator_signal_distinction(
    signals: Sequence[OperatorSignal | Mapping[str, Any]] | None,
) -> dict[str, Any]:
    """HUM-001: operators MUST distinguish evidence/inference/policy/oracle/human."""
    if signals is None or not signals:
        raise HumanFactorsError(
            "HUM-001 requires operator signals for all distinct kinds",
            reason="missing_signals",
            requirement_id=HUM001_REQUIREMENT_ID,
        )
    parsed: list[OperatorSignal] = []
    kinds: set[str] = set()
    for raw in signals:
        if isinstance(raw, OperatorSignal):
            sig = raw
        else:
            kind_raw = raw.get("kind")
            kind = (
                kind_raw
                if isinstance(kind_raw, OperatorSignalKind)
                else OperatorSignalKind(str(kind_raw).strip().lower())
            )
            sig = OperatorSignal(
                kind=kind,
                label=str(raw.get("label", "")),
                semantic_tag=str(raw.get("semantic_tag", "")),
                visual_token=str(raw.get("visual_token", "")),
                payload_ref=str(raw.get("payload_ref", "")),
            )
        if sig.kind.value in kinds:
            raise HumanFactorsError(
                f"HUM-001 duplicate signal kind {sig.kind.value!r}",
                reason="duplicate_kind",
                requirement_id=HUM001_REQUIREMENT_ID,
            )
        kinds.add(sig.kind.value)
        parsed.append(sig)
    missing = sorted(REQUIRED_OPERATOR_SIGNAL_KINDS - kinds)
    if missing:
        raise HumanFactorsError(
            f"HUM-001 missing operator signal kinds: {missing}",
            reason="incomplete_signal_kinds",
            requirement_id=HUM001_REQUIREMENT_ID,
        )
    return {
        "requirement_id": HUM001_REQUIREMENT_ID,
        "kinds": sorted(kinds),
        "signal_count": len(parsed),
        "qualified": False,
    }


@dataclass(frozen=True)
class HighImpactApprovalPreview:
    """HUM-002: side-effect preview, scope, reversibility, alternatives, uncertainty."""

    proposed_side_effect: str
    scope: str
    reversibility: str
    alternatives: tuple[str, ...]
    uncertainty: str
    requirement_id: str = HUM002_REQUIREMENT_ID

    def __post_init__(self) -> None:
        for name in (
            "proposed_side_effect",
            "scope",
            "reversibility",
            "uncertainty",
        ):
            if not str(getattr(self, name)).strip():
                raise HumanFactorsError(
                    f"HUM-002 {name} is required",
                    reason="incomplete_approval_preview",
                    requirement_id=HUM002_REQUIREMENT_ID,
                )
        if not self.alternatives:
            raise HumanFactorsError(
                "HUM-002 alternatives are required",
                reason="missing_alternatives",
                requirement_id=HUM002_REQUIREMENT_ID,
            )


class OperatorControlAction(str, Enum):
    """HUM-003: controls beyond approve-only."""

    DENY = "deny"
    NARROW = "narrow"
    REQUEST_MORE_EVIDENCE = "request_more_evidence"
    ISOLATE = "isolate"
    STOP = "stop"
    ESCALATE = "escalate"
    APPROVE = "approve"


REQUIRED_CONTROL_ACTIONS: frozenset[str] = frozenset(
    {
        OperatorControlAction.DENY.value,
        OperatorControlAction.NARROW.value,
        OperatorControlAction.REQUEST_MORE_EVIDENCE.value,
        OperatorControlAction.ISOLATE.value,
        OperatorControlAction.STOP.value,
        OperatorControlAction.ESCALATE.value,
    }
)


@dataclass(frozen=True)
class HumanDecisionRecord:
    """HUM-004: attributable, time-bounded human decision in the evidence graph."""

    decision_id: str
    actor_id: str
    action: OperatorControlAction
    scope: str
    rationale: str
    decided_at: datetime
    expires_at: datetime
    evidence_graph_node_id: str
    requirement_id: str = HUM004_REQUIREMENT_ID

    def __post_init__(self) -> None:
        if not self.decision_id.strip() or not self.actor_id.strip():
            raise HumanFactorsError(
                "HUM-004 decision_id and actor_id are required",
                reason="missing_attribution",
                requirement_id=HUM004_REQUIREMENT_ID,
            )
        if not self.evidence_graph_node_id.strip():
            raise HumanFactorsError(
                "HUM-004 evidence_graph_node_id is required",
                reason="missing_evidence_graph_link",
                requirement_id=HUM004_REQUIREMENT_ID,
            )
        if not self.rationale.strip() or not self.scope.strip():
            raise HumanFactorsError(
                "HUM-004 scope and rationale are required",
                reason="incomplete_decision",
                requirement_id=HUM004_REQUIREMENT_ID,
            )
        if self.decided_at.tzinfo is None or self.expires_at.tzinfo is None:
            raise HumanFactorsError(
                "HUM-004 decided_at and expires_at must be timezone-aware",
                reason="naive_timestamp",
                requirement_id=HUM004_REQUIREMENT_ID,
            )
        if self.expires_at <= self.decided_at:
            raise HumanFactorsError(
                "HUM-004 expires_at must be after decided_at",
                reason="invalid_time_bound",
                requirement_id=HUM004_REQUIREMENT_ID,
            )


def require_high_impact_approval_preview(
    preview: HighImpactApprovalPreview | Mapping[str, Any] | None,
) -> dict[str, Any]:
    """HUM-002: high-impact approvals MUST show required preview fields."""
    if preview is None:
        raise HumanFactorsError(
            "HUM-002 requires a high-impact approval preview",
            reason="missing_preview",
            requirement_id=HUM002_REQUIREMENT_ID,
        )
    parsed = (
        preview
        if isinstance(preview, HighImpactApprovalPreview)
        else HighImpactApprovalPreview(
            proposed_side_effect=str(preview.get("proposed_side_effect", "")),
            scope=str(preview.get("scope", "")),
            reversibility=str(preview.get("reversibility", "")),
            alternatives=tuple(str(a) for a in (preview.get("alternatives") or ())),
            uncertainty=str(preview.get("uncertainty", "")),
        )
    )
    return {
        "requirement_id": HUM002_REQUIREMENT_ID,
        "proposed_side_effect": parsed.proposed_side_effect,
        "scope": parsed.scope,
        "reversibility": parsed.reversibility,
        "alternatives": list(parsed.alternatives),
        "uncertainty": parsed.uncertainty,
        "qualified": False,
    }


def require_non_approve_only_controls(
    available_actions: Sequence[str | OperatorControlAction] | None,
) -> dict[str, Any]:
    """HUM-003: interface MUST support deny/narrow/escalate/etc., not only approve."""
    if available_actions is None:
        raise HumanFactorsError(
            "HUM-003 requires declared operator control actions",
            reason="missing_actions",
            requirement_id=HUM003_REQUIREMENT_ID,
        )
    present = {
        (
            a.value
            if isinstance(a, OperatorControlAction)
            else str(a).strip().lower()
        )
        for a in available_actions
    }
    if present == {OperatorControlAction.APPROVE.value}:
        raise HumanFactorsError(
            "HUM-003 refuses approve-only interfaces",
            reason="approve_only",
            requirement_id=HUM003_REQUIREMENT_ID,
        )
    missing = sorted(REQUIRED_CONTROL_ACTIONS - present)
    if missing:
        raise HumanFactorsError(
            f"HUM-003 missing required controls: {missing}",
            reason="incomplete_controls",
            requirement_id=HUM003_REQUIREMENT_ID,
        )
    return {
        "requirement_id": HUM003_REQUIREMENT_ID,
        "available_actions": sorted(present),
        "approve_only": False,
        "qualified": False,
    }


def record_human_decision(
    decision: HumanDecisionRecord | Mapping[str, Any],
    *,
    now: datetime | None = None,
) -> dict[str, Any]:
    """HUM-004: record attributable time-bounded decision linked to evidence graph."""
    parsed = (
        decision
        if isinstance(decision, HumanDecisionRecord)
        else HumanDecisionRecord(
            decision_id=str(decision.get("decision_id", "")),
            actor_id=str(decision.get("actor_id", "")),
            action=(
                decision["action"]
                if isinstance(decision.get("action"), OperatorControlAction)
                else OperatorControlAction(str(decision.get("action", "")).strip().lower())
            ),
            scope=str(decision.get("scope", "")),
            rationale=str(decision.get("rationale", "")),
            decided_at=(
                decision["decided_at"]
                if isinstance(decision.get("decided_at"), datetime)
                else datetime.fromisoformat(
                    str(decision.get("decided_at", "")).replace("Z", "+00:00")
                )
            ),
            expires_at=(
                decision["expires_at"]
                if isinstance(decision.get("expires_at"), datetime)
                else datetime.fromisoformat(
                    str(decision.get("expires_at", "")).replace("Z", "+00:00")
                )
            ),
            evidence_graph_node_id=str(decision.get("evidence_graph_node_id", "")),
        )
    )
    clock = now or datetime.now(timezone.utc)
    if clock >= parsed.expires_at:
        raise HumanFactorsError(
            "HUM-004 decision expired",
            reason="decision_expired",
            requirement_id=HUM004_REQUIREMENT_ID,
        )
    digest = content_digest(
        {
            "decision_id": parsed.decision_id,
            "actor_id": parsed.actor_id,
            "action": parsed.action.value,
            "scope": parsed.scope,
            "evidence_graph_node_id": parsed.evidence_graph_node_id,
            "decided_at": parsed.decided_at.isoformat(),
            "expires_at": parsed.expires_at.isoformat(),
        }
    )
    return {
        "requirement_id": HUM004_REQUIREMENT_ID,
        "decision_id": parsed.decision_id,
        "actor_id": parsed.actor_id,
        "action": parsed.action.value,
        "evidence_graph_node_id": parsed.evidence_graph_node_id,
        "decision_digest": digest,
        "time_bounded": True,
        "attributable": True,
        "qualified": False,
    }


def refuse_unattributed_human_decision(
    *,
    actor_id: str,
    evidence_graph_node_id: str,
) -> None:
    """HUM-004: fail closed when human decisions lack attribution or graph link."""
    if not actor_id.strip() or not evidence_graph_node_id.strip():
        raise HumanFactorsError(
            "HUM-004 human decisions MUST be attributable and included in "
            "the evidence graph",
            reason="unattributed_decision",
            requirement_id=HUM004_REQUIREMENT_ID,
        )
