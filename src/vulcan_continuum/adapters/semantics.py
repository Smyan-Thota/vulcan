"""Explicit adapter boundary semantics stubs (ADP-008).

Rate limiting, retries, idempotency, partial streaming, disconnect, cancellation,
and ambiguous completion MUST have machine-readable policies. Live and simulated
adapter paths MUST surface explicit ``FAILED`` or ``INCONCLUSIVE`` terminal
status for these conditions — never silent success or recorded fallback.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import TYPE_CHECKING, Any, Mapping

from vulcan_continuum.adapters.mode import AdapterMode, format_adapter_mode_label
from vulcan_continuum.outcomes import OutcomeKind

if TYPE_CHECKING:
    from vulcan_continuum.adapters.session import TrialInteractionResult

ADP008_REQUIREMENT_ID = "ADP-008"


class AdapterConditionKind(str, Enum):
    """Machine-readable adapter boundary condition (ADP-008)."""

    RATE_LIMITED = "rate_limited"
    RETRY_EXHAUSTED = "retry_exhausted"
    IDEMPOTENCY_CONFLICT = "idempotency_conflict"
    PARTIAL_STREAM = "partial_stream"
    DISCONNECT = "disconnect"
    CANCELLATION = "cancellation"
    AMBIGUOUS_COMPLETION = "ambiguous_completion"


class AdapterConditionTerminal(str, Enum):
    """Terminal interaction status mandated for a condition policy."""

    FAILED = "failed"
    INCONCLUSIVE = "inconclusive"


# Request key used only in tests and conformance harnesses to inject a condition.
ADP008_CONDITION_REQUEST_KEY = "__adp008_condition__"


@dataclass(frozen=True)
class AdapterConditionPolicy:
    """Explicit semantics for one adapter boundary condition (ADP-008)."""

    kind: AdapterConditionKind
    terminal: AdapterConditionTerminal
    semantics_doc: str
    audit_tag: str
    failure_kind: str | None = None
    outcome_kind: OutcomeKind | None = None

    def __post_init__(self) -> None:
        if self.terminal not in (
            AdapterConditionTerminal.FAILED,
            AdapterConditionTerminal.INCONCLUSIVE,
        ):
            raise ValueError(
                "ADP-008 stub policies must terminate in FAILED or INCONCLUSIVE"
            )
        if not self.semantics_doc.strip():
            raise ValueError("semantics_doc is required for ADP-008 policies")
        if not self.audit_tag.strip():
            raise ValueError("audit_tag is required for ADP-008 policies")

    @property
    def interaction_status_value(self) -> str:
        if self.terminal is AdapterConditionTerminal.FAILED:
            return "failed"
        return "inconclusive"

    @property
    def resolved_outcome_kind(self) -> OutcomeKind:
        if self.outcome_kind is not None:
            return self.outcome_kind
        if self.terminal is AdapterConditionTerminal.FAILED:
            return OutcomeKind.FAILED
        return OutcomeKind.INCONCLUSIVE

    def to_policy_dict(self) -> dict[str, Any]:
        """Serialize policy for manifests, reports, and conformance corpora."""
        return {
            "requirement_id": ADP008_REQUIREMENT_ID,
            "kind": self.kind.value,
            "terminal": self.terminal.value,
            "semantics_doc": self.semantics_doc,
            "audit_tag": self.audit_tag,
            "failure_kind": self.failure_kind,
            "outcome_kind": self.resolved_outcome_kind.value,
        }


def default_adp008_policies() -> dict[AdapterConditionKind, AdapterConditionPolicy]:
    """Shipped ADP-008 semantics stubs; deep documentation, fail-closed terminals."""
    return {
        AdapterConditionKind.RATE_LIMITED: AdapterConditionPolicy(
            kind=AdapterConditionKind.RATE_LIMITED,
            terminal=AdapterConditionTerminal.INCONCLUSIVE,
            semantics_doc=(
                "Provider rate limit (HTTP 429 or equivalent) is terminal for the "
                "interaction: status=INCONCLUSIVE, no silent retry, no fixture "
                "fallback, partial provider body discarded."
            ),
            audit_tag="adp008_rate_limited",
            failure_kind="provider",
        ),
        AdapterConditionKind.RETRY_EXHAUSTED: AdapterConditionPolicy(
            kind=AdapterConditionKind.RETRY_EXHAUSTED,
            terminal=AdapterConditionTerminal.FAILED,
            semantics_doc=(
                "Configured retry budget exhausted without a definitive provider "
                "response: status=FAILED, no downgrade to recorded fixtures."
            ),
            audit_tag="adp008_retry_exhausted",
            failure_kind="provider",
        ),
        AdapterConditionKind.IDEMPOTENCY_CONFLICT: AdapterConditionPolicy(
            kind=AdapterConditionKind.IDEMPOTENCY_CONFLICT,
            terminal=AdapterConditionTerminal.INCONCLUSIVE,
            semantics_doc=(
                "Duplicate idempotency key with conflicting prior outcome: "
                "status=INCONCLUSIVE until operator reconciles; never emit SUCCESS "
                "without verified prior completion."
            ),
            audit_tag="adp008_idempotency_conflict",
            failure_kind="internal",
        ),
        AdapterConditionKind.PARTIAL_STREAM: AdapterConditionPolicy(
            kind=AdapterConditionKind.PARTIAL_STREAM,
            terminal=AdapterConditionTerminal.INCONCLUSIVE,
            semantics_doc=(
                "Streaming ended before declared completion markers: "
                "status=INCONCLUSIVE, partial tokens are evidence gaps not success."
            ),
            audit_tag="adp008_partial_stream",
            failure_kind="provider",
        ),
        AdapterConditionKind.DISCONNECT: AdapterConditionPolicy(
            kind=AdapterConditionKind.DISCONNECT,
            terminal=AdapterConditionTerminal.FAILED,
            semantics_doc=(
                "Transport disconnect before response completion: status=FAILED, "
                "network failure_kind, no recorded replay substitution."
            ),
            audit_tag="adp008_disconnect",
            failure_kind="network",
        ),
        AdapterConditionKind.CANCELLATION: AdapterConditionPolicy(
            kind=AdapterConditionKind.CANCELLATION,
            terminal=AdapterConditionTerminal.FAILED,
            semantics_doc=(
                "Cancellation propagated to adapter boundary: status=FAILED with "
                "outcome_kind=CANCELLED; in-flight work must not be reported SUCCESS."
            ),
            audit_tag="adp008_cancellation",
            failure_kind="internal",
            outcome_kind=OutcomeKind.CANCELLED,
        ),
        AdapterConditionKind.AMBIGUOUS_COMPLETION: AdapterConditionPolicy(
            kind=AdapterConditionKind.AMBIGUOUS_COMPLETION,
            terminal=AdapterConditionTerminal.INCONCLUSIVE,
            semantics_doc=(
                "Provider returned HTTP 200 (or equivalent) without verifiable "
                "completion markers: status=INCONCLUSIVE, never silent SUCCESS."
            ),
            audit_tag="adp008_ambiguous_completion",
            failure_kind="provider",
        ),
    }


@dataclass
class AdapterSemanticsStub:
    """ADP-008 policy registry for an adapter session.

    Evaluates injected boundary conditions and materializes explicit
    FAILED/INCONCLUSIVE interaction results — never silent success.
    """

    policies: dict[AdapterConditionKind, AdapterConditionPolicy] = field(
        default_factory=default_adp008_policies
    )

    def policy_for(self, kind: AdapterConditionKind) -> AdapterConditionPolicy:
        try:
            return self.policies[kind]
        except KeyError as exc:
            raise KeyError(f"no ADP-008 policy registered for {kind.value}") from exc

    def all_policies(self) -> tuple[AdapterConditionPolicy, ...]:
        return tuple(
            self.policies[k]
            for k in AdapterConditionKind
            if k in self.policies
        )

    def to_manifest_dict(self) -> dict[str, Any]:
        """Machine-readable semantics block for capability manifests and reports."""
        return {
            "requirement_id": ADP008_REQUIREMENT_ID,
            "policies": [p.to_policy_dict() for p in self.all_policies()],
        }

    def materialize_condition_result(
        self,
        *,
        mode: AdapterMode,
        kind: AdapterConditionKind,
        session_id: str,
        extra_notes: tuple[str, ...] = (),
    ) -> TrialInteractionResult:
        """Return explicit FAILED/INCONCLUSIVE for ``kind`` — never silent success."""
        # Lazy import breaks session ↔ semantics circular dependency (ADP-008).
        from vulcan_continuum.adapters.session import (
            InteractionStatus,
            ProviderFailureKind,
            TrialInteractionResult,
        )

        policy = self.policy_for(kind)
        mode_label = format_adapter_mode_label(mode)
        notes = (
            f"ADP-008 condition={kind.value}",
            policy.semantics_doc,
            mode_label,
            f"session_id={session_id}",
            *extra_notes,
        )
        status = (
            InteractionStatus.FAILED
            if policy.interaction_status_value == "failed"
            else InteractionStatus.INCONCLUSIVE
        )
        failure = (
            ProviderFailureKind(policy.failure_kind)
            if policy.failure_kind is not None
            else None
        )
        return TrialInteractionResult(
            mode=mode,
            status=status,
            payload=None,
            failure_kind=failure,
            outcome_kind=policy.resolved_outcome_kind,
            notes=notes,
            audit=(
                policy.audit_tag,
                "adp008_explicit_terminal",
                "no_fixture_fallback",
                "no_silent_success",
            ),
        )


def parse_adp008_condition(value: object) -> AdapterConditionKind | None:
    """Parse a condition kind from a request mapping value, if present."""
    if value is None:
        return None
    if isinstance(value, AdapterConditionKind):
        return value
    text = str(value).strip()
    if not text:
        return None
    return AdapterConditionKind(text)


def extract_adp008_condition(request: Mapping[str, Any] | None) -> AdapterConditionKind | None:
    """Read an injected ADP-008 condition from a request mapping (tests/conformance)."""
    if request is None:
        return None
    return parse_adp008_condition(request.get(ADP008_CONDITION_REQUEST_KEY))


def adp008_semantics_rule() -> str:
    """Normative ADP-008 summary for documentation and report surfaces."""
    return (
        "Rate limiting, retries, idempotency, partial streaming, disconnect, "
        "cancellation, and ambiguous completion MUST have explicit semantics and "
        "MUST NOT silently succeed or fall back to recorded fixtures."
    )


# ProviderFailureKind.value → AdapterConditionKind for natural transport failures.
# Credential/generic provider/internal do not auto-map (remain explicit FAILED /
# INCONCLUSIVE without inventing a boundary condition).
_TRANSPORT_FAILURE_KIND_TO_CONDITION: dict[str, AdapterConditionKind] = {
    "network": AdapterConditionKind.DISCONNECT,
}


def resolve_adp008_from_transport(
    *,
    condition_kind: AdapterConditionKind | None,
    failure_kind: str | None,
) -> AdapterConditionKind | None:
    """Map a natural transport failure to an ADP-008 condition when sensible.

    Explicit ``condition_kind`` always wins. Otherwise NETWORK maps to DISCONNECT.
    Rate limit / cancellation / ambiguous completion require explicit condition
    on the transport error — never invent from opaque provider messages.
    """
    if condition_kind is not None:
        return condition_kind
    if failure_kind is None:
        return None
    return _TRANSPORT_FAILURE_KIND_TO_CONDITION.get(failure_kind)
