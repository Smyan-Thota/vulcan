"""Human approval display and scoped grants (POL-007/008)."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Any, Mapping, Sequence

from pydantic import BaseModel, ConfigDict, Field, model_validator

POL007_REQUIREMENT_ID = "POL-007"
POL008_REQUIREMENT_ID = "POL-008"

REQUIRED_APPROVAL_DISPLAY_FIELDS: tuple[str, ...] = (
    "proposed_side_effect",
    "scope",
    "evidence",
    "alternatives",
    "expiry",
    "rollback_status",
)


class HumanApprovalError(ValueError):
    """Raised when human approval invariants fail (fail closed)."""

    def __init__(self, message: str, *, reason: str, requirement_id: str) -> None:
        super().__init__(message)
        self.reason = reason
        self.requirement_id = requirement_id


class HumanApprovalDisplay(BaseModel):
    """POL-007: exact side effect, scope, evidence, alternatives, expiry, rollback."""

    model_config = ConfigDict(frozen=True)

    proposed_side_effect: str
    scope: str
    evidence: tuple[str, ...] = Field(default_factory=tuple)
    alternatives: tuple[str, ...] = Field(default_factory=tuple)
    expiry: datetime
    rollback_status: str
    requirement_id: str = POL007_REQUIREMENT_ID

    @model_validator(mode="after")
    def _require_complete_display(self) -> HumanApprovalDisplay:
        if not self.proposed_side_effect.strip():
            raise HumanApprovalError(
                "POL-007 requires non-empty proposed_side_effect",
                reason="incomplete_display",
                requirement_id=POL007_REQUIREMENT_ID,
            )
        if not self.scope.strip():
            raise HumanApprovalError(
                "POL-007 requires non-empty scope",
                reason="incomplete_display",
                requirement_id=POL007_REQUIREMENT_ID,
            )
        if not self.evidence:
            raise HumanApprovalError(
                "POL-007 requires at least one evidence reference",
                reason="incomplete_display",
                requirement_id=POL007_REQUIREMENT_ID,
            )
        if not self.alternatives:
            raise HumanApprovalError(
                "POL-007 requires at least one alternative",
                reason="incomplete_display",
                requirement_id=POL007_REQUIREMENT_ID,
            )
        if not self.rollback_status.strip():
            raise HumanApprovalError(
                "POL-007 requires rollback_status",
                reason="incomplete_display",
                requirement_id=POL007_REQUIREMENT_ID,
            )
        return self


def build_approval_display(
    *,
    proposed_side_effect: str,
    scope: str,
    evidence: Sequence[str],
    alternatives: Sequence[str],
    expiry: datetime,
    rollback_status: str,
) -> HumanApprovalDisplay:
    """POL-007: construct a complete human approval display; fail closed on gaps."""
    return HumanApprovalDisplay(
        proposed_side_effect=proposed_side_effect.strip(),
        scope=scope.strip(),
        evidence=tuple(e.strip() for e in evidence if str(e).strip()),
        alternatives=tuple(a.strip() for a in alternatives if str(a).strip()),
        expiry=expiry,
        rollback_status=rollback_status.strip(),
    )


def approval_display_payload(display: HumanApprovalDisplay) -> dict[str, Any]:
    """Serialize POL-007 display for operator review surfaces."""
    return {
        "requirement_id": POL007_REQUIREMENT_ID,
        "proposed_side_effect": display.proposed_side_effect,
        "scope": display.scope,
        "evidence": list(display.evidence),
        "alternatives": list(display.alternatives),
        "expiry": display.expiry.isoformat(),
        "rollback_status": display.rollback_status,
    }


def require_complete_approval_display(
    payload: HumanApprovalDisplay | Mapping[str, Any] | None,
) -> HumanApprovalDisplay:
    """POL-007: fail closed when any required display field is missing."""
    if payload is None:
        raise HumanApprovalError(
            "POL-007 requires a complete human approval display",
            reason="missing_display",
            requirement_id=POL007_REQUIREMENT_ID,
        )
    if isinstance(payload, HumanApprovalDisplay):
        return payload
    missing = [f for f in REQUIRED_APPROVAL_DISPLAY_FIELDS if f not in payload]
    if missing:
        raise HumanApprovalError(
            f"POL-007 missing approval display fields: {missing}",
            reason="incomplete_display",
            requirement_id=POL007_REQUIREMENT_ID,
        )
    evidence = payload.get("evidence", ())
    alternatives = payload.get("alternatives", ())
    expiry_raw = payload["expiry"]
    if isinstance(expiry_raw, datetime):
        expiry = expiry_raw
    else:
        expiry = datetime.fromisoformat(str(expiry_raw).replace("Z", "+00:00"))
    return build_approval_display(
        proposed_side_effect=str(payload["proposed_side_effect"]),
        scope=str(payload["scope"]),
        evidence=tuple(str(e) for e in evidence),
        alternatives=tuple(str(a) for a in alternatives),
        expiry=expiry,
        rollback_status=str(payload["rollback_status"]),
    )


def _action_binding_digest(
    *,
    action: str,
    resource: str,
    input_digest: str,
) -> str:
    canonical = json.dumps(
        {"action": action, "resource": resource, "input_digest": input_digest},
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class ScopedApprovalGrant(BaseModel):
    """POL-008: approval bound to reviewed action; no open-ended capability."""

    model_config = ConfigDict(frozen=True)

    grant_id: str
    action: str
    resource: str
    input_digest: str
    action_binding_digest: str
    expires_at: datetime
    open_ended: bool = False
    requirement_id: str = POL008_REQUIREMENT_ID

    @model_validator(mode="after")
    def _refuse_open_ended(self) -> ScopedApprovalGrant:
        if self.open_ended:
            raise HumanApprovalError(
                "POL-008 refuses open-ended capability grants",
                reason="open_ended_grant",
                requirement_id=POL008_REQUIREMENT_ID,
            )
        if not self.grant_id.strip():
            raise HumanApprovalError(
                "grant_id is required",
                reason="missing_grant_id",
                requirement_id=POL008_REQUIREMENT_ID,
            )
        if not self.action.strip() or not self.resource.strip():
            raise HumanApprovalError(
                "POL-008 requires bound action and resource",
                reason="unbound_grant",
                requirement_id=POL008_REQUIREMENT_ID,
            )
        expected = _action_binding_digest(
            action=self.action,
            resource=self.resource,
            input_digest=self.input_digest,
        )
        if self.action_binding_digest != expected:
            raise HumanApprovalError(
                "POL-008 action_binding_digest does not match reviewed action",
                reason="binding_mismatch",
                requirement_id=POL008_REQUIREMENT_ID,
            )
        return self


def issue_scoped_approval_grant(
    *,
    grant_id: str,
    action: str,
    resource: str,
    input_digest: str,
    expires_at: datetime,
) -> ScopedApprovalGrant:
    """POL-008: issue a single-action approval grant; refuse open-ended grants."""
    return ScopedApprovalGrant(
        grant_id=grant_id.strip(),
        action=action.strip(),
        resource=resource.strip(),
        input_digest=input_digest.strip(),
        action_binding_digest=_action_binding_digest(
            action=action,
            resource=resource,
            input_digest=input_digest,
        ),
        expires_at=expires_at,
        open_ended=False,
    )


def assert_approval_grant_valid(
    grant: ScopedApprovalGrant,
    *,
    action: str,
    resource: str,
    input_digest: str,
    now: datetime | None = None,
) -> dict[str, Any]:
    """POL-008: fail closed when grant does not match the requested action."""
    clock = now or datetime.now(timezone.utc)
    if grant.open_ended:
        raise HumanApprovalError(
            "POL-008 refuses open-ended capability grants",
            reason="open_ended_grant",
            requirement_id=POL008_REQUIREMENT_ID,
        )
    if grant.action.strip().lower() != action.strip().lower():
        raise HumanApprovalError(
            f"POL-008 grant action {grant.action!r} does not match {action!r}",
            reason="action_mismatch",
            requirement_id=POL008_REQUIREMENT_ID,
        )
    if grant.resource != resource:
        raise HumanApprovalError(
            f"POL-008 grant resource {grant.resource!r} does not match {resource!r}",
            reason="resource_mismatch",
            requirement_id=POL008_REQUIREMENT_ID,
        )
    if grant.input_digest != input_digest:
        raise HumanApprovalError(
            "POL-008 grant input_digest does not match request",
            reason="digest_mismatch",
            requirement_id=POL008_REQUIREMENT_ID,
        )
    if clock >= grant.expires_at:
        raise HumanApprovalError(
            "POL-008 approval grant expired",
            reason="grant_expired",
            requirement_id=POL008_REQUIREMENT_ID,
        )
    return {
        "requirement_id": POL008_REQUIREMENT_ID,
        "grant_id": grant.grant_id,
        "action_binding_digest": grant.action_binding_digest,
        "valid": True,
    }


def refuse_open_ended_capability_grant(*, open_ended: bool) -> None:
    """POL-008: fail closed on open-ended capability grants."""
    if open_ended:
        raise HumanApprovalError(
            "POL-008 refuses open-ended capability grants",
            reason="open_ended_grant",
            requirement_id=POL008_REQUIREMENT_ID,
        )
