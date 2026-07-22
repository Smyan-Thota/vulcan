"""Run lineage identities for retry/resume/replay/fork/counterfactual (RUN-006)."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any, Mapping

RUN006_REQUIREMENT_ID = "RUN-006"


class RunLineageError(ValueError):
    """Raised when derived-run identities are incomplete (fail closed)."""

    def __init__(self, message: str, *, reason: str) -> None:
        super().__init__(message)
        self.reason = reason
        self.requirement_id = RUN006_REQUIREMENT_ID


class DerivedRunKind(str, Enum):
    """RUN-006 derived run kinds with distinct identities."""

    RETRY = "retry"
    RESUME = "resume"
    REPLAY = "replay"
    FORK = "fork"
    COUNTERFACTUAL = "counterfactual"
    CONTINUATION = "continuation"


@dataclass(frozen=True)
class DerivedRunIdentity:
    """Separate identity linked to parent run and base snapshot (RUN-006)."""

    run_id: str
    derived_kind: DerivedRunKind
    parent_run_id: str
    base_snapshot_id: str
    requirement_id: str = RUN006_REQUIREMENT_ID

    def __post_init__(self) -> None:
        if not self.run_id.strip():
            raise RunLineageError(
                "RUN-006 run_id is required",
                reason="missing_run_id",
            )
        if not self.parent_run_id.strip():
            raise RunLineageError(
                "RUN-006 parent_run_id is required",
                reason="missing_parent_run_id",
            )
        if not self.base_snapshot_id.strip():
            raise RunLineageError(
                "RUN-006 base_snapshot_id is required",
                reason="missing_base_snapshot_id",
            )
        if self.run_id.strip() == self.parent_run_id.strip():
            raise RunLineageError(
                "RUN-006 derived run_id MUST differ from parent_run_id",
                reason="identity_collision",
            )


def refuse_unlinked_derived_run(
    identity: DerivedRunIdentity | Mapping[str, Any] | None,
) -> None:
    """RUN-006: refuse derived runs lacking parent + base snapshot links."""
    if identity is None:
        raise RunLineageError(
            "RUN-006 requires a derived run identity",
            reason="missing_identity",
        )
    if isinstance(identity, DerivedRunIdentity):
        return
    run_id = str(identity.get("run_id", "")).strip()
    parent = str(identity.get("parent_run_id", "")).strip()
    snapshot = str(identity.get("base_snapshot_id", "")).strip()
    kind = str(identity.get("derived_kind", "")).strip()
    if not run_id or not parent or not snapshot or not kind:
        raise RunLineageError(
            "RUN-006 derived runs require run_id, derived_kind, parent_run_id, "
            "and base_snapshot_id",
            reason="incomplete_lineage",
        )
    if run_id == parent:
        raise RunLineageError(
            "RUN-006 derived run_id MUST differ from parent_run_id",
            reason="identity_collision",
        )


def require_derived_run_identity(
    identity: DerivedRunIdentity | Mapping[str, Any] | None,
) -> dict[str, Any]:
    """RUN-006: validate separate identity linked to parent and base snapshot."""
    refuse_unlinked_derived_run(identity)
    if isinstance(identity, DerivedRunIdentity):
        parsed = identity
    else:
        assert identity is not None
        try:
            kind = DerivedRunKind(str(identity.get("derived_kind", "")).strip().lower())
        except ValueError as exc:
            raise RunLineageError(
                f"RUN-006 unknown derived kind: {identity.get('derived_kind')!r}",
                reason="unknown_derived_kind",
            ) from exc
        parsed = DerivedRunIdentity(
            run_id=str(identity.get("run_id", "")),
            derived_kind=kind,
            parent_run_id=str(identity.get("parent_run_id", "")),
            base_snapshot_id=str(identity.get("base_snapshot_id", "")),
        )
    return {
        "requirement_id": RUN006_REQUIREMENT_ID,
        "run_id": parsed.run_id,
        "derived_kind": parsed.derived_kind.value,
        "parent_run_id": parsed.parent_run_id,
        "base_snapshot_id": parsed.base_snapshot_id,
        "qualified": False,
    }
