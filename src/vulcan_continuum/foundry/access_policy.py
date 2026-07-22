"""Benchmark access-set policies (BNM-002)."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Mapping, Sequence

BNM002_REQUIREMENT_ID = "BNM-002"


class BenchmarkAccessError(ValueError):
    """Raised when benchmark access-set policies are violated (fail closed)."""

    def __init__(self, message: str, *, reason: str) -> None:
        super().__init__(message)
        self.reason = reason
        self.requirement_id = BNM002_REQUIREMENT_ID


class AccessSetKind(str, Enum):
    """BNM-002: public development, private qualification, sealed challenge."""

    PUBLIC_DEVELOPMENT = "public_development"
    PRIVATE_QUALIFICATION = "private_qualification"
    SEALED_CHALLENGE = "sealed_challenge"


REQUIRED_ACCESS_SET_KINDS: frozenset[AccessSetKind] = frozenset(AccessSetKind)


@dataclass(frozen=True)
class AccessPolicy:
    """One access policy bound to a single access-set kind."""

    set_kind: AccessSetKind
    policy_id: str
    allowed_principals: tuple[str, ...]
    allows_treatment_developers: bool
    allows_public_read: bool
    requirement_id: str = BNM002_REQUIREMENT_ID

    def __post_init__(self) -> None:
        if not self.policy_id.strip():
            raise BenchmarkAccessError(
                "BNM-002 policy_id is required",
                reason="missing_policy_id",
            )
        if not self.allowed_principals:
            raise BenchmarkAccessError(
                "BNM-002 allowed_principals must be non-empty",
                reason="empty_principals",
            )


@dataclass(frozen=True)
class TaskAccessBinding:
    """Bind a benchmark task to exactly one access-set kind."""

    task_id: str
    set_kind: AccessSetKind
    requirement_id: str = BNM002_REQUIREMENT_ID


def _as_set_kind(value: AccessSetKind | str) -> AccessSetKind:
    if isinstance(value, AccessSetKind):
        return value
    try:
        return AccessSetKind(str(value).strip().lower())
    except ValueError as exc:
        raise BenchmarkAccessError(
            f"BNM-002 unknown access set kind: {value!r}",
            reason="unknown_set_kind",
        ) from exc


def refuse_shared_access_policy(
    policies: Sequence[AccessPolicy | Mapping[str, Any]] | None,
) -> None:
    """BNM-002: refuse one policy covering multiple access-set kinds."""
    if policies is None:
        raise BenchmarkAccessError(
            "BNM-002 requires separate access policies",
            reason="missing_policies",
        )
    seen_kinds: set[AccessSetKind] = set()
    for raw in policies:
        if isinstance(raw, AccessPolicy):
            kind = raw.set_kind
            policy_id = raw.policy_id
        else:
            kind = _as_set_kind(str(raw.get("set_kind", "")))
            policy_id = str(raw.get("policy_id", "")).strip()
        if kind in seen_kinds:
            raise BenchmarkAccessError(
                f"BNM-002 refuses shared policy across set kind {kind.value!r} "
                f"(policy_id={policy_id!r})",
                reason="shared_access_policy",
            )
        seen_kinds.add(kind)


def refuse_cross_set_principal_collapse(
    policies: Sequence[AccessPolicy],
) -> None:
    """BNM-002: sealed challenge principals MUST NOT equal public development."""
    by_kind = {p.set_kind: p for p in policies}
    public = by_kind.get(AccessSetKind.PUBLIC_DEVELOPMENT)
    sealed = by_kind.get(AccessSetKind.SEALED_CHALLENGE)
    if public is None or sealed is None:
        return
    if set(public.allowed_principals) == set(sealed.allowed_principals):
        raise BenchmarkAccessError(
            "BNM-002 sealed challenge access MUST differ from public development",
            reason="collapsed_principals",
        )
    if sealed.allows_public_read:
        raise BenchmarkAccessError(
            "BNM-002 sealed challenge MUST NOT allow public read",
            reason="sealed_public_read",
        )
    if sealed.allows_treatment_developers:
        raise BenchmarkAccessError(
            "BNM-002 sealed challenge MUST NOT allow treatment developers",
            reason="sealed_treatment_developer_access",
        )


def refuse_task_access_set_mixing(
    bindings: Sequence[TaskAccessBinding | Mapping[str, Any]] | None,
    *,
    claimed_set: AccessSetKind | str,
) -> None:
    """BNM-002: refuse evaluating tasks from mixed access sets as one set."""
    if bindings is None:
        raise BenchmarkAccessError(
            "BNM-002 requires task access bindings",
            reason="missing_bindings",
        )
    expected = _as_set_kind(claimed_set)
    for raw in bindings:
        if isinstance(raw, TaskAccessBinding):
            kind = raw.set_kind
            task_id = raw.task_id
        else:
            kind = _as_set_kind(str(raw.get("set_kind", "")))
            task_id = str(raw.get("task_id", "")).strip()
        if kind is not expected:
            raise BenchmarkAccessError(
                f"BNM-002 refuses mixing task {task_id!r} "
                f"({kind.value}) into claimed set {expected.value}",
                reason="cross_set_mixing",
            )


def require_separate_access_policies(
    policies: Sequence[AccessPolicy | Mapping[str, Any]] | None,
) -> dict[str, Any]:
    """BNM-002: require distinct policies for all three access-set kinds."""
    if policies is None or not policies:
        raise BenchmarkAccessError(
            "BNM-002 requires access policies for all set kinds",
            reason="missing_policies",
        )
    parsed: list[AccessPolicy] = []
    for raw in policies:
        if isinstance(raw, AccessPolicy):
            parsed.append(raw)
        else:
            principals = raw.get("allowed_principals")
            if not isinstance(principals, (list, tuple)):
                raise BenchmarkAccessError(
                    "BNM-002 allowed_principals must be a sequence",
                    reason="invalid_principals",
                )
            parsed.append(
                AccessPolicy(
                    set_kind=_as_set_kind(str(raw.get("set_kind", ""))),
                    policy_id=str(raw.get("policy_id", "")),
                    allowed_principals=tuple(str(p) for p in principals),
                    allows_treatment_developers=bool(
                        raw.get("allows_treatment_developers", False)
                    ),
                    allows_public_read=bool(raw.get("allows_public_read", False)),
                )
            )
    refuse_shared_access_policy(parsed)
    kinds = {p.set_kind for p in parsed}
    missing = sorted(k.value for k in REQUIRED_ACCESS_SET_KINDS - kinds)
    if missing:
        raise BenchmarkAccessError(
            "BNM-002 missing access policies for: " + ", ".join(missing),
            reason="incomplete_set_coverage",
        )
    refuse_cross_set_principal_collapse(parsed)
    return {
        "requirement_id": BNM002_REQUIREMENT_ID,
        "set_kinds": sorted(k.value for k in kinds),
        "policy_count": len(parsed),
        "separated": True,
        "qualified": False,
    }


@dataclass
class AccessPolicyRegistry:
    """In-memory registry of per-set access policies (fail-closed stub)."""

    policies: list[AccessPolicy] = field(default_factory=list)
    requirement_id: str = BNM002_REQUIREMENT_ID

    def register(self, policy: AccessPolicy) -> None:
        for existing in self.policies:
            if existing.set_kind is policy.set_kind:
                raise BenchmarkAccessError(
                    f"BNM-002 access policy already registered for {policy.set_kind.value}",
                    reason="duplicate_set_policy",
                )
        self.policies.append(policy)

    def require_complete(self) -> dict[str, Any]:
        return require_separate_access_policies(self.policies)
