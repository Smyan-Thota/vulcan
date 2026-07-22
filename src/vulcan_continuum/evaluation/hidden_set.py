"""Hidden-set access logging, least-privilege, developer isolation (EVL-013)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Sequence

EVL013_REQUIREMENT_ID = "EVL-013"


class HiddenSetError(ValueError):
    """Raised when hidden-set access invariants fail (fail closed)."""

    def __init__(self, message: str, *, reason: str) -> None:
        super().__init__(message)
        self.reason = reason
        self.requirement_id = EVL013_REQUIREMENT_ID


@dataclass(frozen=True)
class HiddenSetAccessEvent:
    """One logged hidden-set access attempt."""

    accessor_id: str
    set_id: str
    privilege_level: str
    treatment_developer: bool
    accessed_at: datetime
    purpose: str
    requirement_id: str = EVL013_REQUIREMENT_ID


@dataclass
class HiddenSetAccessLog:
    """Append-only hidden-set access log (EVL-013)."""

    events: list[HiddenSetAccessEvent] = field(default_factory=list)

    def record(self, event: HiddenSetAccessEvent) -> dict[str, Any]:
        """Record access after fail-closed validation."""
        payload = validate_hidden_set_access(event)
        self.events.append(event)
        return payload

    def to_payload(self) -> dict[str, Any]:
        return {
            "requirement_id": EVL013_REQUIREMENT_ID,
            "event_count": len(self.events),
            "events": [
                {
                    "accessor_id": e.accessor_id,
                    "set_id": e.set_id,
                    "privilege_level": e.privilege_level,
                    "accessed_at": e.accessed_at.isoformat(),
                    "purpose": e.purpose,
                }
                for e in self.events
            ],
        }


def refuse_treatment_developer_hidden_access(
    *,
    treatment_developer: bool,
) -> None:
    """EVL-013: treatment developers MUST NOT access hidden evaluation sets."""
    if treatment_developer:
        raise HiddenSetError(
            "EVL-013 refuses hidden-set access by treatment developers",
            reason="developer_isolation_violation",
        )


def require_least_privilege_access(
    *,
    privilege_level: str,
    purpose: str,
) -> None:
    """EVL-013: hidden-set access MUST be least-privilege."""
    level = privilege_level.strip().lower()
    if level in ("admin", "write", "full", "*"):
        raise HiddenSetError(
            "EVL-013 refuses non-least-privilege hidden-set access",
            reason="excessive_privilege",
        )
    if not purpose.strip():
        raise HiddenSetError(
            "EVL-013 access purpose is required",
            reason="missing_purpose",
        )


def validate_hidden_set_access(
    event: HiddenSetAccessEvent | None,
) -> dict[str, Any]:
    """EVL-013: validate and return payload for a hidden-set access event."""
    if event is None:
        raise HiddenSetError(
            "EVL-013 requires a hidden-set access event",
            reason="missing_access_event",
        )
    if not event.accessor_id.strip() or not event.set_id.strip():
        raise HiddenSetError(
            "EVL-013 accessor_id and set_id are required",
            reason="incomplete_access_event",
        )
    if event.accessed_at.tzinfo is None:
        raise HiddenSetError(
            "EVL-013 accessed_at must be timezone-aware",
            reason="invalid_timestamp",
        )
    refuse_treatment_developer_hidden_access(
        treatment_developer=event.treatment_developer,
    )
    require_least_privilege_access(
        privilege_level=event.privilege_level,
        purpose=event.purpose,
    )
    return {
        "requirement_id": EVL013_REQUIREMENT_ID,
        "accessor_id": event.accessor_id,
        "set_id": event.set_id,
        "logged": True,
        "least_privilege": True,
    }


def require_logged_hidden_set_access(
    log: HiddenSetAccessLog | None,
    *,
    set_id: str,
) -> dict[str, Any]:
    """EVL-013: hidden-set reads MUST appear in the access log."""
    if log is None or not log.events:
        raise HiddenSetError(
            "EVL-013 hidden-set access MUST be logged",
            reason="missing_access_log",
        )
    matches = [e for e in log.events if e.set_id == set_id]
    if not matches:
        raise HiddenSetError(
            f"EVL-013 no logged access for hidden set {set_id!r}",
            reason="unlogged_access",
        )
    return log.to_payload()
