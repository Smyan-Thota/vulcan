"""Machine-readable qualification readiness checklist (wave-0 fail-closed stub).

Nothing may be marked ``qualified`` / ``ClaimStatus.QUALIFIED`` while blockers
remain. This module enumerates residual blockers; it does not clear them.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, MutableMapping, Sequence

# Keep ClaimStatus out of imports to avoid circular dependency with claims.py.
_QUALIFIED_STATUS = "qualified"


class QualificationReadinessError(ValueError):
    """Raised when a qualification flip is refused (fail closed)."""

    def __init__(
        self,
        message: str,
        *,
        reason: str,
        blockers: Sequence["QualificationBlocker"] = (),
    ) -> None:
        super().__init__(message)
        self.reason = reason
        self.blockers = tuple(blockers)


@dataclass(frozen=True)
class QualificationBlocker:
    """One structured blocker preventing ``qualified`` status."""

    blocker_id: str
    category: str
    message: str
    requirement_ids: tuple[str, ...] = ()
    clearing_requires: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "blocker_id": self.blocker_id,
            "category": self.category,
            "message": self.message,
            "requirement_ids": list(self.requirement_ids),
            "clearing_requires": self.clearing_requires,
        }


_DEFAULT_BLOCKERS: tuple[QualificationBlocker, ...] = (
    QualificationBlocker(
        blocker_id="live_provider_keys_absent",
        category="credentials",
        message="Live provider API keys (XAI/CURSOR) are absent; live ADP qualification blocked",
        requirement_ids=("ADP-001", "ADP-009"),
        clearing_requires="inject live keys into outer secret broker and pass live smoke",
    ),
    QualificationBlocker(
        blocker_id="stub_oracle_only",
        category="verification",
        message="Independent oracles remain stubbed/simulated; RPR-008 refuses hard-coded success",
        requirement_ids=("RPR-005", "RPR-008"),
        clearing_requires="execute real independent oracles outside mutable worker boundary",
    ),
    QualificationBlocker(
        blocker_id="no_chaos_drills",
        category="operations",
        message="Chaos / hostile-workload drills have not met OPS acceptance gate",
        requirement_ids=("OPS-001", "OPS-005", "ISO-014"),
        clearing_requires="run declared chaos exercises with correlated policy receipts",
    ),
    QualificationBlocker(
        blocker_id="formal_model_not_model_checked",
        category="formal",
        message="FOR-001 lifecycle_models.tla is a documentation stub, not a TLC/Apalache run",
        requirement_ids=("FOR-001", "FOR-002", "FOR-006"),
        clearing_requires="model-check lifecycle Spec and link counterexamples to regressions",
    ),
    QualificationBlocker(
        blocker_id="no_independent_reproduction",
        category="evaluation",
        message="Independent reproduction / sealed-challenge qualification not completed",
        requirement_ids=("EVL-015", "BNM-002", "CLM-001"),
        clearing_requires="complete independent reproduction subset under sealed access policy",
    ),
    QualificationBlocker(
        blocker_id="evidence_completeness_ungated",
        category="evidence",
        message="End-to-end evidence completeness + disconnected verifier gates not release-qualified",
        requirement_ids=("EVD-014", "PRV-010", "PRV-001"),
        clearing_requires="pass release evidence completeness suite with sealed bundles",
    ),
)


def qualification_blockers(
    *,
    cleared_blocker_ids: Sequence[str] = (),
    extra_blockers: Sequence[QualificationBlocker] = (),
) -> list[QualificationBlocker]:
    """Return structured blockers to ``qualified`` (machine-readable checklist).

    ``cleared_blocker_ids`` is only for hermetic unit tests of the empty-list
    path; production callers MUST NOT clear real blockers without evidence.
    """
    cleared = {b.strip() for b in cleared_blocker_ids if str(b).strip()}
    blockers = [b for b in _DEFAULT_BLOCKERS if b.blocker_id not in cleared]
    blockers.extend(extra_blockers)
    return blockers


def assert_not_qualified(
    *,
    cleared_blocker_ids: Sequence[str] = (),
    extra_blockers: Sequence[QualificationBlocker] = (),
) -> dict[str, Any]:
    """Assert the continuum is not ready to mark claims/requirements qualified.

    Always returns a checklist payload with ``qualified=False``. Raises if the
    blocker list is unexpectedly empty without an explicit test clear-all.
    """
    blockers = qualification_blockers(
        cleared_blocker_ids=cleared_blocker_ids,
        extra_blockers=extra_blockers,
    )
    payload = {
        "qualified": False,
        "status": "implemented_unqualified",
        "blocker_count": len(blockers),
        "blockers": [b.to_dict() for b in blockers],
    }
    if not blockers and not cleared_blocker_ids:
        raise QualificationReadinessError(
            "qualification_blockers() returned empty without explicit clears; "
            "refusing accidental ready state",
            reason="empty_blockers_without_clear",
            blockers=(),
        )
    return payload


def refuse_qualified_flag(
    payload: Mapping[str, Any] | None,
    *,
    blockers: Sequence[QualificationBlocker] | None = None,
) -> None:
    """Refuse ``qualified: True`` (or status qualified) while blockers remain."""
    active = list(blockers) if blockers is not None else qualification_blockers()
    if payload is None:
        return
    qualified_flag = payload.get("qualified")
    status_raw = str(payload.get("status", "")).strip().lower()
    wants_qualified = qualified_flag is True or status_raw in {
        "qualified",
        _QUALIFIED_STATUS,
    }
    if not wants_qualified:
        return
    if active:
        raise QualificationReadinessError(
            "refusing qualified=True while qualification blockers remain: "
            + ", ".join(b.blocker_id for b in active),
            reason="blockers_present",
            blockers=active,
        )


def refuse_qualified_in_tree(
    value: Any,
    *,
    blockers: Sequence[QualificationBlocker] | None = None,
) -> None:
    """Recursively refuse ``qualified: True`` anywhere in nested emit trees."""
    if isinstance(value, Mapping):
        refuse_qualified_flag(value, blockers=blockers)
        for nested in value.values():
            refuse_qualified_in_tree(nested, blockers=blockers)
    elif isinstance(value, (list, tuple)):
        for item in value:
            refuse_qualified_in_tree(item, blockers=blockers)


def _force_unqualified_tree(value: Any) -> None:
    """Force ``qualified=False`` and non-qualified status through nested dicts."""
    if isinstance(value, MutableMapping):
        if "qualified" in value:
            value["qualified"] = False
        status = value.get("status")
        if isinstance(status, str) and status.strip().lower() == _QUALIFIED_STATUS:
            value["status"] = "implemented_unqualified"
        for nested in value.values():
            _force_unqualified_tree(nested)
    elif isinstance(value, list):
        for item in value:
            _force_unqualified_tree(item)


def finalize_unqualified_emit(
    payload: Mapping[str, Any],
    *,
    blockers: Sequence[QualificationBlocker] | None = None,
    status: str = "implemented_unqualified",
) -> dict[str, Any]:
    """Seal an emit payload: refuse nested qualified slips, then force unqualified."""
    result = dict(payload)
    for key, value in result.items():
        if key != "qualified":
            refuse_qualified_in_tree(value, blockers=blockers)
    result["qualified"] = False
    if str(result.get("status", "")).strip().lower() == _QUALIFIED_STATUS:
        result["status"] = status
    _force_unqualified_tree(result)
    return result


def refuse_claim_qualified_transition(
    *,
    claim_id: str,
    version: str,
    new_status: Any,
    blockers: Sequence[QualificationBlocker] | None = None,
) -> None:
    """Refuse flipping a claim to ``ClaimStatus.QUALIFIED`` without empty blockers."""
    if hasattr(new_status, "value"):
        status_value = str(new_status.value).strip().lower()
    else:
        status_value = str(new_status).strip().lower()
    if status_value != _QUALIFIED_STATUS:
        return
    active = list(blockers) if blockers is not None else qualification_blockers()
    if active:
        raise QualificationReadinessError(
            f"refusing ClaimStatus.QUALIFIED for {claim_id}@{version}: "
            f"{len(active)} blocker(s) remain",
            reason="blockers_present",
            blockers=active,
        )
