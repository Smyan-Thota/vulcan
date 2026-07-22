"""Purpose-limited collection and sensitive-capture defaults (DAT-001/002)."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Mapping, Sequence

from vulcan_continuum.run_kinds import RunKind

DAT001_REQUIREMENT_ID = "DAT-001"
DAT002_REQUIREMENT_ID = "DAT-002"

SENSITIVE_FIELD_NAMES: frozenset[str] = frozenset(
    {
        "raw_prompt",
        "chain_of_thought",
        "user_content",
        "pii",
        "credentials",
        "secret",
        "token",
        "api_key",
    }
)


class DataGovernanceError(ValueError):
    """Raised when data-governance invariants fail (fail closed)."""

    def __init__(self, message: str, *, reason: str, requirement_id: str) -> None:
        super().__init__(message)
        self.reason = reason
        self.requirement_id = requirement_id


class CollectionPurpose(str, Enum):
    """Declared collection purposes bound to run kind and claim."""

    EVIDENCE = "evidence"
    DIAGNOSIS = "diagnosis"
    REPAIR = "repair"
    AUDIT = "audit"
    BENCHMARK = "benchmark"


@dataclass(frozen=True)
class CollectionPolicy:
    """DAT-001: purpose-limited, minimized field allowlist per run kind + claim."""

    run_kind: RunKind
    claim_id: str
    purpose: CollectionPurpose
    allowed_fields: tuple[str, ...]
    requirement_id: str = DAT001_REQUIREMENT_ID

    def __post_init__(self) -> None:
        if not self.claim_id.strip():
            raise DataGovernanceError(
                "DAT-001 claim_id is required",
                reason="missing_claim_id",
                requirement_id=DAT001_REQUIREMENT_ID,
            )
        if not self.allowed_fields:
            raise DataGovernanceError(
                "DAT-001 allowed_fields must be non-empty (minimization still "
                "requires an explicit allowlist)",
                reason="empty_allowlist",
                requirement_id=DAT001_REQUIREMENT_ID,
            )
        normalized = tuple(f.strip() for f in self.allowed_fields if f.strip())
        if len(normalized) != len(self.allowed_fields):
            raise DataGovernanceError(
                "DAT-001 allowed_fields must be non-empty strings",
                reason="blank_field",
                requirement_id=DAT001_REQUIREMENT_ID,
            )
        object.__setattr__(self, "allowed_fields", normalized)


@dataclass(frozen=True)
class SensitiveCaptureAuthorization:
    """DAT-002: explicit evidence need + policy before sensitive capture."""

    evidence_need: str
    policy_id: str
    authorized_by: str
    sensitive_fields: tuple[str, ...]
    requirement_id: str = DAT002_REQUIREMENT_ID

    def __post_init__(self) -> None:
        if not self.evidence_need.strip():
            raise DataGovernanceError(
                "DAT-002 evidence_need is required",
                reason="missing_evidence_need",
                requirement_id=DAT002_REQUIREMENT_ID,
            )
        if not self.policy_id.strip() or not self.authorized_by.strip():
            raise DataGovernanceError(
                "DAT-002 policy_id and authorized_by are required",
                reason="missing_authorization",
                requirement_id=DAT002_REQUIREMENT_ID,
            )
        if not self.sensitive_fields:
            raise DataGovernanceError(
                "DAT-002 sensitive_fields must list authorized capture targets",
                reason="empty_sensitive_fields",
                requirement_id=DAT002_REQUIREMENT_ID,
            )


@dataclass
class CollectionRequest:
    """Proposed field capture for a run/claim."""

    run_kind: RunKind
    claim_id: str
    purpose: CollectionPurpose
    fields: dict[str, Any] = field(default_factory=dict)
    sensitive_capture_authorized: SensitiveCaptureAuthorization | None = None


def require_purpose_limited_collection(
    request: CollectionRequest | Mapping[str, Any] | None,
    policy: CollectionPolicy | Mapping[str, Any] | None,
) -> dict[str, Any]:
    """DAT-001: refuse collection outside declared purpose/allowlist."""
    if request is None or policy is None:
        raise DataGovernanceError(
            "DAT-001 requires collection request and policy",
            reason="missing_request_or_policy",
            requirement_id=DAT001_REQUIREMENT_ID,
        )
    req = _as_collection_request(request)
    pol = _as_collection_policy(policy)
    if req.run_kind != pol.run_kind:
        raise DataGovernanceError(
            f"DAT-001 run_kind {req.run_kind.value!r} does not match policy "
            f"{pol.run_kind.value!r}",
            reason="run_kind_mismatch",
            requirement_id=DAT001_REQUIREMENT_ID,
        )
    if req.claim_id.strip() != pol.claim_id.strip():
        raise DataGovernanceError(
            f"DAT-001 claim_id {req.claim_id!r} does not match policy "
            f"{pol.claim_id!r}",
            reason="claim_mismatch",
            requirement_id=DAT001_REQUIREMENT_ID,
        )
    if req.purpose != pol.purpose:
        raise DataGovernanceError(
            f"DAT-001 purpose {req.purpose.value!r} does not match policy "
            f"{pol.purpose.value!r}",
            reason="purpose_mismatch",
            requirement_id=DAT001_REQUIREMENT_ID,
        )
    allowed = set(pol.allowed_fields)
    present = set(req.fields)
    extra = sorted(present - allowed)
    if extra:
        raise DataGovernanceError(
            f"DAT-001 refuses fields outside allowlist: {extra}",
            reason="fields_outside_purpose",
            requirement_id=DAT001_REQUIREMENT_ID,
        )
    sensitive_capture = require_sensitive_capture_authorization(
        fields=req.fields,
        authorization=req.sensitive_capture_authorized,
    )
    return {
        "requirement_id": DAT001_REQUIREMENT_ID,
        "run_kind": req.run_kind.value,
        "claim_id": req.claim_id,
        "purpose": req.purpose.value,
        "collected_fields": sorted(present),
        "minimized": True,
        "sensitive_capture": sensitive_capture,
        "qualified": False,
    }


def refuse_overcollected_fields(
    *,
    collected_fields: Sequence[str],
    allowed_fields: Sequence[str],
) -> None:
    """DAT-001: fail closed when collected fields exceed the allowlist."""
    extra = sorted(set(collected_fields) - set(allowed_fields))
    if extra:
        raise DataGovernanceError(
            f"DAT-001 overcollection refused: {extra}",
            reason="overcollection",
            requirement_id=DAT001_REQUIREMENT_ID,
        )


def require_sensitive_capture_authorization(
    *,
    fields: Mapping[str, Any] | Sequence[str],
    authorization: SensitiveCaptureAuthorization | Mapping[str, Any] | None,
    sensitive_names: Sequence[str] | None = None,
) -> dict[str, Any]:
    """DAT-002: sensitive content capture defaults off unless authorized."""
    names = {
        n.lower()
        for n in (sensitive_names if sensitive_names is not None else SENSITIVE_FIELD_NAMES)
    }
    if isinstance(fields, Mapping):
        present_sensitive = sorted(k for k in fields if str(k).lower() in names)
    else:
        present_sensitive = sorted(f for f in fields if str(f).lower() in names)
    if not present_sensitive:
        return {
            "requirement_id": DAT002_REQUIREMENT_ID,
            "sensitive_capture": False,
            "default_off": True,
            "qualified": False,
        }
    if authorization is None:
        raise DataGovernanceError(
            "DAT-002 sensitive capture defaults off; authorization required for "
            f"{present_sensitive}",
            reason="sensitive_capture_unauthorized",
            requirement_id=DAT002_REQUIREMENT_ID,
        )
    auth = _as_sensitive_auth(authorization)
    authorized = {f.lower() for f in auth.sensitive_fields}
    unauthorized = sorted(f for f in present_sensitive if f.lower() not in authorized)
    if unauthorized:
        raise DataGovernanceError(
            f"DAT-002 refuses unauthorized sensitive fields: {unauthorized}",
            reason="sensitive_field_not_authorized",
            requirement_id=DAT002_REQUIREMENT_ID,
        )
    return {
        "requirement_id": DAT002_REQUIREMENT_ID,
        "sensitive_capture": True,
        "authorized_fields": list(present_sensitive),
        "policy_id": auth.policy_id,
        "evidence_need": auth.evidence_need,
        "qualified": False,
    }


def refuse_sensitive_capture_without_authorization(
    *,
    fields: Mapping[str, Any] | Sequence[str],
    authorization: SensitiveCaptureAuthorization | Mapping[str, Any] | None,
) -> None:
    """DAT-002: refuse sensitive capture when authorization is missing."""
    require_sensitive_capture_authorization(
        fields=fields,
        authorization=authorization,
    )


def _as_collection_policy(policy: CollectionPolicy | Mapping[str, Any]) -> CollectionPolicy:
    if isinstance(policy, CollectionPolicy):
        return policy
    run_kind = policy.get("run_kind")
    if isinstance(run_kind, RunKind):
        kind = run_kind
    else:
        kind = RunKind(str(run_kind).strip().lower())
    purpose = policy.get("purpose")
    if isinstance(purpose, CollectionPurpose):
        purpose_enum = purpose
    else:
        purpose_enum = CollectionPurpose(str(purpose).strip().lower())
    return CollectionPolicy(
        run_kind=kind,
        claim_id=str(policy.get("claim_id", "")),
        purpose=purpose_enum,
        allowed_fields=tuple(str(f) for f in (policy.get("allowed_fields") or ())),
    )


def _as_collection_request(
    request: CollectionRequest | Mapping[str, Any],
) -> CollectionRequest:
    if isinstance(request, CollectionRequest):
        return request
    run_kind = request.get("run_kind")
    if isinstance(run_kind, RunKind):
        kind = run_kind
    else:
        kind = RunKind(str(run_kind).strip().lower())
    purpose = request.get("purpose")
    if isinstance(purpose, CollectionPurpose):
        purpose_enum = purpose
    else:
        purpose_enum = CollectionPurpose(str(purpose).strip().lower())
    fields = request.get("fields") or {}
    if not isinstance(fields, Mapping):
        raise DataGovernanceError(
            "DAT-001 fields must be a mapping",
            reason="invalid_fields",
            requirement_id=DAT001_REQUIREMENT_ID,
        )
    return CollectionRequest(
        run_kind=kind,
        claim_id=str(request.get("claim_id", "")),
        purpose=purpose_enum,
        fields=dict(fields),
        sensitive_capture_authorized=_parse_sensitive_auth(
            request.get("sensitive_capture_authorized")
        ),
    )


def _parse_sensitive_auth(
    auth: SensitiveCaptureAuthorization | Mapping[str, Any] | None,
) -> SensitiveCaptureAuthorization | None:
    if auth is None:
        return None
    return _as_sensitive_auth(auth)


def _as_sensitive_auth(
    auth: SensitiveCaptureAuthorization | Mapping[str, Any],
) -> SensitiveCaptureAuthorization:
    if isinstance(auth, SensitiveCaptureAuthorization):
        return auth
    return SensitiveCaptureAuthorization(
        evidence_need=str(auth.get("evidence_need", "")),
        policy_id=str(auth.get("policy_id", "")),
        authorized_by=str(auth.get("authorized_by", "")),
        sensitive_fields=tuple(str(f) for f in (auth.get("sensitive_fields") or ())),
    )
