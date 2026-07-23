"""Machine-readable qualification readiness checklist (wave-0 fail-closed stub).

Nothing may be marked ``qualified`` / ``ClaimStatus.QUALIFIED`` while blockers
remain. This module enumerates residual blockers; it does not clear them.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, MutableMapping, Sequence

# Keep ClaimStatus out of imports to avoid circular dependency with claims.py.
_QUALIFIED_STATUS = "qualified"
# Truthy forms that count as a qualified attempt (not only bool True).
_TRUTHY_QUALIFIED_STRINGS = frozenset({"true", "1", "yes"})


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


def is_qualified_attempt(value: Any) -> bool:
    """Return True when ``value`` is a qualified-flag attempt (fail-closed).

    Treats ``True``, ``1``, ``"true"`` / ``"True"``, and ``"1"`` / ``"yes"``
    as attempts. ``False`` / ``None`` / other values are not.
    """
    if value is True:
        return True
    if value is False or value is None:
        return False
    if isinstance(value, bool):
        return False
    if isinstance(value, (int, float)):
        return value == 1
    if isinstance(value, str):
        return value.strip().lower() in _TRUTHY_QUALIFIED_STRINGS
    return False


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


def _refuse_cleared_blocker_ids_bypass(
    cleared_blocker_ids: Sequence[str],
    *,
    allow_cleared_blocker_ids_for_tests: bool,
) -> None:
    cleared = {b.strip() for b in cleared_blocker_ids if str(b).strip()}
    if cleared and not allow_cleared_blocker_ids_for_tests:
        raise QualificationReadinessError(
            "refusing cleared_blocker_ids without evidence-backed clear API; "
            "use allow_cleared_blocker_ids_for_tests=True for hermetic unit tests only",
            reason="suspicious_cleared_blocker_ids_bypass",
            blockers=tuple(_DEFAULT_BLOCKERS),
        )


def _resolve_blockers(
    blockers: Sequence[QualificationBlocker] | None,
    *,
    allow_empty_blockers_for_tests: bool = False,
) -> list[QualificationBlocker]:
    """Resolve active blockers; fail closed on suspicious empty-list bypass."""
    if blockers is None:
        return qualification_blockers()
    active = list(blockers)
    if not active and not allow_empty_blockers_for_tests:
        raise QualificationReadinessError(
            "refusing suspicious empty blockers bypass; "
            "use allow_empty_blockers_for_tests=True for hermetic unit tests only",
            reason="suspicious_empty_blockers_bypass",
            blockers=(),
        )
    return active


def qualification_blockers(
    *,
    cleared_blocker_ids: Sequence[str] = (),
    extra_blockers: Sequence[QualificationBlocker] = (),
    allow_cleared_blocker_ids_for_tests: bool = False,
) -> list[QualificationBlocker]:
    """Return structured blockers to ``qualified`` (machine-readable checklist).

    ``cleared_blocker_ids`` is only for hermetic unit tests of the empty-list
    path; production callers MUST NOT clear real blockers without evidence.
  """
    _refuse_cleared_blocker_ids_bypass(
        cleared_blocker_ids,
        allow_cleared_blocker_ids_for_tests=allow_cleared_blocker_ids_for_tests,
    )
    cleared = {b.strip() for b in cleared_blocker_ids if str(b).strip()}
    blockers = [b for b in _DEFAULT_BLOCKERS if b.blocker_id not in cleared]
    blockers.extend(extra_blockers)
    return blockers


def assert_not_qualified(
    *,
    cleared_blocker_ids: Sequence[str] = (),
    extra_blockers: Sequence[QualificationBlocker] = (),
    allow_cleared_blocker_ids_for_tests: bool = False,
) -> dict[str, Any]:
    """Assert the continuum is not ready to mark claims/requirements qualified.

    Always returns a checklist payload with ``qualified=False``. Raises if the
    blocker list is unexpectedly empty without an explicit test clear-all.
    """
    blockers = qualification_blockers(
        cleared_blocker_ids=cleared_blocker_ids,
        extra_blockers=extra_blockers,
        allow_cleared_blocker_ids_for_tests=allow_cleared_blocker_ids_for_tests,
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
    allow_empty_blockers_for_tests: bool = False,
) -> None:
    """Refuse ``qualified`` attempts (or status qualified) while blockers remain.

    Loud fail-closed: truthy forms (``True``, ``1``, ``"true"``, ``"True"``)
    raise when blockers are non-empty — they are never silently coerced.

    **Test-only bypass:** pass ``blockers=()`` only with
    ``allow_empty_blockers_for_tests=True``. Production callers must use
    ``refuse_qualified_flag_production`` instead.
    """
    active = _resolve_blockers(
        blockers,
        allow_empty_blockers_for_tests=allow_empty_blockers_for_tests,
    )
    if payload is None:
        return
    qualified_flag = payload.get("qualified")
    status_raw = str(payload.get("status", "")).strip().lower()
    wants_qualified = is_qualified_attempt(qualified_flag) or status_raw in {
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
    allow_empty_blockers_for_tests: bool = False,
) -> None:
    """Recursively refuse ``qualified: True`` anywhere in nested emit trees.

    **Test-only bypass:** pass ``blockers=()`` only with
    ``allow_empty_blockers_for_tests=True``. Production callers must use
    ``refuse_qualified_in_tree_production`` instead.
    """
    if isinstance(value, Mapping):
        refuse_qualified_flag(
            value,
            blockers=blockers,
            allow_empty_blockers_for_tests=allow_empty_blockers_for_tests,
        )
        for nested in value.values():
            refuse_qualified_in_tree(
                nested,
                blockers=blockers,
                allow_empty_blockers_for_tests=allow_empty_blockers_for_tests,
            )
    elif isinstance(value, (list, tuple)):
        for item in value:
            refuse_qualified_in_tree(
                item,
                blockers=blockers,
                allow_empty_blockers_for_tests=allow_empty_blockers_for_tests,
            )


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
    allow_empty_blockers_for_tests: bool = False,
    status: str = "implemented_unqualified",
) -> dict[str, Any]:
    """Seal an emit payload: refuse qualified slips (top-level + nested), then force unqualified.

    Top-level ``qualified`` truthy attempts fail closed (raise) while blockers
    remain — they are not silently coerced to ``False``. Nested slips already
    raise via ``refuse_qualified_in_tree``.

    **Test-only bypass:** pass ``blockers=()`` only with
    ``allow_empty_blockers_for_tests=True``. Production callers must use
    ``finalize_unqualified_emit_production`` instead.
    """
    result = dict(payload)
    # Loud fail-closed on top-level qualified / status=qualified attempts first.
    refuse_qualified_flag(
        result,
        blockers=blockers,
        allow_empty_blockers_for_tests=allow_empty_blockers_for_tests,
    )
    for key, value in result.items():
        if key != "qualified":
            refuse_qualified_in_tree(
                value,
                blockers=blockers,
                allow_empty_blockers_for_tests=allow_empty_blockers_for_tests,
            )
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
    allow_empty_blockers_for_tests: bool = False,
) -> None:
    """Refuse flipping a claim to ``ClaimStatus.QUALIFIED`` without empty blockers.

    **Test-only bypass:** pass ``blockers=()`` only with
    ``allow_empty_blockers_for_tests=True``. Production callers must use
    ``refuse_claim_qualified_transition_production`` instead.
    """
    if hasattr(new_status, "value"):
        status_value = str(new_status.value).strip().lower()
    else:
        status_value = str(new_status).strip().lower()
    if status_value != _QUALIFIED_STATUS:
        return
    active = _resolve_blockers(
        blockers,
        allow_empty_blockers_for_tests=allow_empty_blockers_for_tests,
    )
    if active:
        raise QualificationReadinessError(
            f"refusing ClaimStatus.QUALIFIED for {claim_id}@{version}: "
            f"{len(active)} blocker(s) remain",
            reason="blockers_present",
            blockers=active,
        )


def refuse_qualified_flag_production(
    payload: Mapping[str, Any] | None,
) -> None:
    """Production API: always uses live ``qualification_blockers()``; no caller bypass."""
    refuse_qualified_flag(payload, blockers=None)


def refuse_qualified_in_tree_production(value: Any) -> None:
    """Production API: recursively refuse qualified slips using live blockers only."""
    refuse_qualified_in_tree(value, blockers=None)


def finalize_unqualified_emit_production(
    payload: Mapping[str, Any],
    *,
    status: str = "implemented_unqualified",
) -> dict[str, Any]:
    """Production API: seal emit payloads using live readiness blockers only."""
    sealed = finalize_unqualified_emit(payload, blockers=None, status=status)
    sealed.setdefault("status", status)
    return sealed


def refuse_claim_qualified_transition_production(
    *,
    claim_id: str,
    version: str,
    new_status: Any,
) -> None:
    """Production API: refuse QUALIFIED transitions using live readiness blockers only."""
    refuse_claim_qualified_transition(
        claim_id=claim_id,
        version=version,
        new_status=new_status,
        blockers=None,
    )
