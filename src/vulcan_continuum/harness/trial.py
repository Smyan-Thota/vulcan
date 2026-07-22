"""Continuum trial harness skeleton integrating runtime control and evidence (RUN-001..011)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any, Mapping, Never, Sequence

from vulcan_continuum.evidence.bundle import (
    BundleManifest,
    DisconnectedVerifier,
)
from vulcan_continuum.evidence.clock_metadata import merge_clock_into_provenance
from vulcan_continuum.evidence.envelope import EventEnvelope
from vulcan_continuum.evidence.log import EvidenceLog
from vulcan_continuum.evidence.observability_policy import (
    ObservabilityPolicyError,
    ObservabilityRequirementPolicy,
    assert_seal_observability_policy,
)
from vulcan_continuum.evidence.sequence import ConcurrentSequenceAllocator, SequenceAllocatorError
from vulcan_continuum.evidence.sandbox_effects import (
    SandboxBoundaryObserver,
    SandboxEffectError,
    SideEffectCategory,
)
from vulcan_continuum.evidence.signing import SignatureStatus
from vulcan_continuum.runtime.sandbox_boundary import (
    SANDBOX_BOUNDARY_COMPARE_EVENT,
    SandboxBoundaryRuntimeError,
    SandboxIsolationContext,
    assert_boundary_not_worker_only,
    attach_sandbox_boundary_observer,
    emit_boundary_attachment_event,
    emit_boundary_vs_worker_event,
    emit_side_effect_observed_event,
)
from vulcan_continuum.harness.adapter_bridge import (
    ProviderFailoverDecision,
    interaction_to_trial_result_card,
    plan_provider_failover,
    replay_result_to_trial_cards,
)
from vulcan_continuum.outcomes import OutcomeKind
from vulcan_continuum.run_kinds import RunKind
from vulcan_continuum.runtime.attestation import ActorRoleAttestation
from vulcan_continuum.runtime.cancellation import (
    CancellationError,
    CancellationRegistry,
    CancellationTarget,
)
from vulcan_continuum.runtime.capability_broker import (
    ActorRole,
    CapabilityBroker,
    PolicyDecision,
    PolicyReceipt,
    PRIVILEGED_ACTIONS,
    capability_request_digest,
)
from vulcan_continuum.runtime.isolation import (
    IsolationRegistrationError,
    IsolationTier,
    MaliciousWorkloadClass,
    RunIsolationRegistration,
    TaskRiskProfile,
    register_run_isolation,
)
from vulcan_continuum.runtime.kill_switch import KillSwitch, KillSwitchEngagedError
from vulcan_continuum.runtime.network import (
    NetworkDefaultDeny,
    NetworkDestination,
)
from vulcan_continuum.runtime.sandbox_policy import (
    ExecutionPlane,
    IsolationPolicyError,
    ResourceLimitEnvelope,
    SandboxCapabilityLease,
    SandboxImageDeclaration,
    assert_sandbox_start_policy,
    refuse_control_plane_host_execution,
    revoke_sandbox_capabilities_on_termination,
)
from vulcan_continuum.runtime.execution import (
    StructuredCommand,
    StructuredExecutionError,
    assert_structured_command,
)
from vulcan_continuum.runtime.filesystem_scope import (
    FilesystemScopeError,
    assert_boundary_filesystem_scope,
    configure_filesystem_scope_policy,
)
from vulcan_continuum.runtime.secrets import (
    SecretLease,
    SecretLeaseError,
    issue_short_lived_secret,
    refuse_secret_in_model_context,
    revoke_secret_lease,
    secret_lease_payload,
)
from vulcan_continuum.runtime.security_campaign import (
    ContinuousSecurityCampaign,
    SecurityCampaignError,
    require_continuous_security_campaign,
)
from vulcan_continuum.runtime.snapshot_policy import (
    SnapshotPolicyError,
    fork_snapshot_payload,
    prepare_fork_snapshot,
)
from vulcan_continuum.runtime.seal_and_failover import (
    SealImmutabilityError,
    apply_seal_provenance_gates,
)
from vulcan_continuum.trial_intent import TrialIdRegistry, TrialIntent, TrialRegistrationError

from vulcan_continuum.adapters.errors import AdapterRegistryError, ProviderFailoverError
from vulcan_continuum.adapters.metadata import extract_provider_metadata
from vulcan_continuum.adapters.registry import AdapterRegistry
from vulcan_continuum.adapters.session import (
    ExactReplayAdapterHandle,
    LiveAdapterSession,
    RecordedAdapterSession,
    SimulatedAdapterSession,
    TrialInteractionResult,
)
from vulcan_continuum.evidence.runtime_emit import (
    AdapterEvidenceContext,
    EvidenceCallback,
)
from vulcan_continuum.policies.approval import (
    HumanApprovalDisplay,
    HumanApprovalError,
    ScopedApprovalGrant,
    approval_display_payload,
    assert_approval_grant_valid,
    build_approval_display,
    issue_scoped_approval_grant,
    require_complete_approval_display,
)
from vulcan_continuum.policies.evaluation import (
    PolicyEvaluationError,
    PolicyInput,
    evaluate_policy_fail_closed,
    require_complete_policy_input,
)
from vulcan_continuum.policies.emergency import (
    EmergencyDenyRegistry,
    require_no_emergency_deny,
)
from vulcan_continuum.policies.reporting import (
    OutcomeReportingError,
    TrialOutcomeDimensions,
    build_outcome_dimensions,
    require_separate_outcome_report,
)
from vulcan_continuum.replay.equivalence import (
    EquivalenceDeclaration,
    EquivalenceDimension,
)
from vulcan_continuum.replay.errors import ReplayError
from vulcan_continuum.replay.exact import (
    CAPTURED_RESPONSE_EVENT_TYPE,
    ExactReplayEngine,
    ExactReplayResult,
)
from vulcan_continuum.replay.side_effects import ReplaySideEffectPlan

AdapterSession = LiveAdapterSession | RecordedAdapterSession | SimulatedAdapterSession

SEAL_GATE_SANDBOX_PASS_EVENT = "seal.gate.sandbox_boundary.pass"
SEAL_GATE_SANDBOX_FAIL_EVENT = "seal.gate.sandbox_boundary.fail"
SEAL_GATE_OBSERVABILITY_PASS_EVENT = "seal.gate.observability_policy.pass"
SEAL_GATE_OBSERVABILITY_FAIL_EVENT = "seal.gate.observability_policy.fail"


class TrialHarnessState(str, Enum):
    """Harness lifecycle states for a single trial run."""

    REGISTERED = "registered"
    RUNNING = "running"
    SEALING = "sealing"
    SEALED = "sealed"
    CANCELLED = "cancelled"
    BLOCKED = "blocked"


_TERMINAL_STATES: frozenset[TrialHarnessState] = frozenset(
    {
        TrialHarnessState.SEALED,
        TrialHarnessState.CANCELLED,
        TrialHarnessState.BLOCKED,
    }
)

_ALLOWED_TRANSITIONS: dict[TrialHarnessState, frozenset[TrialHarnessState]] = {
    TrialHarnessState.REGISTERED: frozenset(
        {TrialHarnessState.RUNNING, TrialHarnessState.CANCELLED, TrialHarnessState.BLOCKED}
    ),
    TrialHarnessState.RUNNING: frozenset(
        {
            TrialHarnessState.SEALING,
            TrialHarnessState.CANCELLED,
            TrialHarnessState.BLOCKED,
        }
    ),
    TrialHarnessState.SEALING: frozenset({TrialHarnessState.SEALED}),
}

_NON_EXECUTABLE_RUN_KINDS: frozenset[RunKind] = frozenset(
    {
        RunKind.SYNTHETIC,
        RunKind.LEGACY_SYNTHETIC,
        RunKind.RECORDED,
    }
)


class TrialHarnessError(ValueError):
    """Raised when trial harness invariants are violated (fail closed)."""


@dataclass
class ContinuumTrialHarness:
    """Orchestrate one Continuum trial with policy, isolation, and evidence sealing.

    Integrates ``TrialIntent`` registration, isolation tier declaration,
    kill-switch and cancellation guards, capability brokerage, default-deny
    network mediation, and portable evidence bundle sealing.
    """

    run_id: str
    intent: TrialIntent
    isolation: RunIsolationRegistration
    bundle_dir: Path
    state: TrialHarnessState = TrialHarnessState.REGISTERED
    terminal_outcome: OutcomeKind | None = None
    trace_id: str = field(default_factory=lambda: uuid.uuid4().hex)
    kill_switch: KillSwitch = field(default_factory=KillSwitch)
    cancellation: CancellationRegistry = field(default_factory=CancellationRegistry)
    capability_broker: CapabilityBroker = field(default_factory=CapabilityBroker)
    network_mediator: NetworkDefaultDeny = field(default_factory=NetworkDefaultDeny)
    evidence_log: EvidenceLog | None = None
    sealed_manifest: BundleManifest | None = None
    policy_receipts: list[PolicyReceipt] = field(default_factory=list)
    _seal_prv_gates: dict[str, Any] | None = field(default=None, repr=False)
    _registered_run_kind: RunKind | None = field(default=None, repr=False)
    _cancellation_bound_ms: int = 100
    treatment_branch_id: str = ""
    _adapter_registry: AdapterRegistry | None = field(default=None, repr=False)
    _require_registry: bool = field(default=True, repr=False)
    _bound_adapter_id: str | None = field(default=None, repr=False)
    _adapter_session: AdapterSession | None = field(default=None, repr=False)
    _exact_replay_handle: ExactReplayAdapterHandle | None = field(default=None, repr=False)
    _interaction_results: list[TrialInteractionResult] = field(default_factory=list, repr=False)
    _trial_result_cards: list[dict[str, Any]] = field(default_factory=list, repr=False)
    _evidence_sequence: ConcurrentSequenceAllocator = field(
        default_factory=lambda: ConcurrentSequenceAllocator(domain="harness_evidence"),
        repr=False,
    )
    _sandbox_context: SandboxIsolationContext | None = field(default=None, repr=False)
    _failover_history: list[ProviderFailoverDecision] = field(default_factory=list, repr=False)
    _observability_policy: ObservabilityRequirementPolicy | None = field(
        default=None, repr=False
    )
    _completeness_required_event_types: tuple[str, ...] = field(
        default=(), repr=False
    )
    _completeness_required_artifacts: tuple[str, ...] = field(default=(), repr=False)
    _sandbox_lease: SandboxCapabilityLease | None = field(default=None, repr=False)
    _resource_limits: ResourceLimitEnvelope | None = field(default=None, repr=False)
    _sandbox_image: SandboxImageDeclaration | None = field(default=None, repr=False)
    _execution_plane: ExecutionPlane = field(
        default=ExecutionPlane.SANDBOX, repr=False
    )
    _secret_lease: SecretLease | None = field(default=None, repr=False)
    _security_campaign: ContinuousSecurityCampaign | None = field(default=None, repr=False)
    _emergency_deny_registry: EmergencyDenyRegistry | None = field(default=None, repr=False)
    _policy_relevant_history: tuple[str, ...] = field(default_factory=tuple, repr=False)
    _pending_approval_display: HumanApprovalDisplay | None = field(
        default=None, repr=False
    )
    _approval_grants: dict[str, ScopedApprovalGrant] = field(
        default_factory=dict, repr=False
    )
    _outcome_dimensions: TrialOutcomeDimensions | None = field(
        default=None, repr=False
    )
    last_outcome_report: dict[str, Any] | None = None

    @property
    def trial_id(self) -> str:
        return self.intent.trial_id

    @property
    def run_kind(self) -> RunKind:
        return self.intent.run_kind

    @property
    def is_terminal(self) -> bool:
        return self.state in _TERMINAL_STATES

    @property
    def adapter_session(self) -> AdapterSession | None:
        return self._adapter_session

    @property
    def adapter_registry(self) -> AdapterRegistry | None:
        return self._adapter_registry

    @property
    def failover_history(self) -> tuple[ProviderFailoverDecision, ...]:
        return tuple(self._failover_history)

    @property
    def interaction_results(self) -> tuple[TrialInteractionResult, ...]:
        return tuple(self._interaction_results)

    @property
    def trial_result_cards(self) -> tuple[dict[str, Any], ...]:
        """Trial-level result surface with ADAPTER_MODE on every interaction (ADP-003)."""
        return tuple(self._trial_result_cards)

    @property
    def require_registry(self) -> bool:
        """When True, bind_adapter_session fails without an attached registry."""
        return self._require_registry

    @property
    def evidence_sequence(self) -> ConcurrentSequenceAllocator:
        """Shared monotonic sequence for harness evidence and capture (EVD-008)."""
        return self._evidence_sequence

    @property
    def sandbox_observer(self) -> SandboxBoundaryObserver | None:
        """Sandbox boundary observer when isolation is active (EVD-006)."""
        if self._sandbox_context is None:
            return None
        return self._sandbox_context.boundary_observer

    def allow_bind_without_registry_for_unit_tests_only(self) -> None:
        """Opt out of registry requirement for unit tests only (production paths fail closed)."""
        self._require_registry = False

    def attach_adapter_registry(self, registry: AdapterRegistry) -> None:
        """Attach a capability registry; subsequent bind/invoke enforce ADP-001/002."""
        if self._adapter_session is not None:
            raise TrialHarnessError(
                "attach_adapter_registry must precede bind_adapter_session"
            )
        self._adapter_registry = registry

    def bind_adapter_session(
        self,
        session: AdapterSession,
        *,
        adapter_id: str | None = None,
    ) -> None:
        """Bind an adapter session for this trial; records binding in evidence.

        When an ``AdapterRegistry`` is attached, refuse unregistered adapters and
        refuse sessions whose mode contradicts the declared capability manifest.
        """
        if self._exact_replay_handle is not None:
            raise TrialHarnessError(
                "cannot rebind adapter session during exact replay (ADP-006)"
            )
        if self._require_registry and self._adapter_registry is None:
            raise TrialHarnessError(
                "adapter registry is required before bind_adapter_session; "
                "attach_adapter_registry first or call "
                "allow_bind_without_registry_for_unit_tests_only() in unit tests only "
                "(ADP-001)"
            )
        resolved_id = self._resolve_adapter_id(session, adapter_id=adapter_id)
        if self._adapter_registry is not None:
            try:
                self._adapter_registry.assert_bind_allowed(resolved_id, session.mode)
            except AdapterRegistryError as exc:
                raise TrialHarnessError(str(exc)) from exc
        elif adapter_id is not None and not adapter_id.strip():
            raise TrialHarnessError("adapter_id must be non-empty when provided")

        self._adapter_session = session
        self._bound_adapter_id = resolved_id
        self._append_event(
            event_type="adapter.session.bound",
            actor="harness.adapter",
            payload={
                "session_id": session.session_id,
                "ADAPTER_MODE": session.mode.value,
                "mode_label": session.mode_label,
                "adapter_id": resolved_id,
            },
        )

    def invoke_adapter(
        self,
        request: Mapping[str, Any] | None = None,
        *,
        fixture_name: str | None = None,
        script_key: str | None = None,
        auto_capture: bool = False,
        evidence_log: EvidenceLog | None = None,
        evidence_callback: EvidenceCallback | None = None,
        evidence_context: AdapterEvidenceContext | None = None,
        emit_evidence: bool = True,
    ) -> TrialInteractionResult:
        """Invoke the bound adapter session and surface ADAPTER_MODE on the trial result.

        When ``emit_evidence`` is True (default) and an evidence sink is available
        (explicit args or harness ``evidence_log``), forwards an
        ``AdapterEvidenceContext`` so EVD-004/005 records are emitted.
        """
        self._assert_running()
        self._assert_kill_not_engaged()
        self._assert_not_cancelled(target=CancellationTarget.PROVIDERS)
        session = self._adapter_session
        if session is None:
            raise TrialHarnessError("adapter session is not bound")
        self._assert_registry_allows_invoke(session)

        ev_ctx = evidence_context
        if emit_evidence and ev_ctx is None:
            sink_log = evidence_log if evidence_log is not None else self.evidence_log
            if sink_log is not None or evidence_callback is not None:
                adapter_id = self._bound_adapter_id or session.session_id
                req_map = request or {}
                provider = str(req_map.get("provider") or "unknown")
                ev_ctx = AdapterEvidenceContext(
                    trial_id=self.trial_id,
                    run_id=self.run_id,
                    trace_id=self.trace_id,
                    actor="harness.adapter",
                    adapter_id=adapter_id,
                    provider=provider,
                    evidence_log=sink_log,
                    callback=evidence_callback,
                    sequence=self._evidence_sequence,
                    provenance_extras={"run_kind": self.run_kind.value},
                )

        if isinstance(session, LiveAdapterSession):
            if request is None:
                raise TrialHarnessError("live adapter invoke requires request mapping")
            result = session.invoke(
                request,
                evidence_context=ev_ctx,
            )
        elif isinstance(session, RecordedAdapterSession):
            if fixture_name is None:
                raise TrialHarnessError(
                    "recorded adapter invoke requires fixture_name"
                )
            # Recorded path does not emit live/sim EVD-004/005 lifecycle —
            # fixtures are not a substitute for live evidence (no silent fallback).
            result = session.invoke(fixture_name=fixture_name)
        elif isinstance(session, SimulatedAdapterSession):
            if script_key is None:
                raise TrialHarnessError(
                    "simulated adapter invoke requires script_key"
                )
            result = session.invoke(
                request,
                script_key=script_key,
                evidence_context=ev_ctx,
            )
        else:
            _: Never = session
            raise TrialHarnessError(f"unsupported adapter session type: {type(_)!r}")

        self._record_interaction_result(result)
        if (
            auto_capture
            and result.payload is not None
            and result.mode.value == "live"
        ):
            provider = str(result.payload.get("provider", "unknown"))
            model = str(result.payload.get("model", "unknown"))
            self.capture_provider_response(
                provider=provider,
                model=model,
                response=result.payload,
            )
        return result

    def apply_provider_failover(
        self,
        *,
        from_provider: str,
        to_provider: str,
        reason: str,
        silent_continuation: bool = False,
        from_strategy: str = "default",
        to_strategy: str = "default",
        estimated_cost_units: float = 1.0,
    ) -> ProviderFailoverDecision:
        """Cross-provider failover: distinct RPR-011 intervention branch (ADP-011).

        Composes with ``plan_provider_strategy_switch`` so failover is never
        silent continuation of the same treatment — it carries cost, risk, and
        a counterfactual branch id.
        """
        self._assert_running()
        prior = self.treatment_branch_id.strip() or self.trial_id
        try:
            decision = plan_provider_failover(
                current_branch_id=prior,
                from_provider=from_provider,
                to_provider=to_provider,
                reason=reason,
                silent_continuation=silent_continuation,
                from_strategy=from_strategy,
                to_strategy=to_strategy,
                estimated_cost_units=estimated_cost_units,
            )
        except ProviderFailoverError:
            raise

        if decision.new_treatment_branch_id == prior:
            raise ProviderFailoverError(
                "cross-provider failover must not continue the same treatment branch "
                f"(ADP-011): branch={prior!r}"
            )
        if decision.prior_branch_id != prior:
            raise ProviderFailoverError(
                "failover prior_branch_id must match harness treatment_branch_id (ADP-011)"
            )

        self.treatment_branch_id = decision.new_treatment_branch_id
        self._failover_history.append(decision)
        self._append_event(
            event_type="adapter.provider.failover",
            actor="harness.adapter",
            payload=decision.to_payload(),
        )
        return decision

    def continue_same_branch_after_failover(self, *_args: Any, **_kwargs: Any) -> None:
        """Fail closed: callers must not treat failover as equivalent continuation (ADP-011)."""
        raise ProviderFailoverError(
            "refusing silent continuation on the same treatment branch after "
            "cross-provider failover (ADP-011)"
        )

    def close_live_transport_and_begin_exact_replay(self) -> ExactReplayAdapterHandle:
        """Explicit live→exact-replay handoff: close transport, then begin exact replay.

        Never fabricates replay from an open live transport (ADP-006 residual).
        """
        self._assert_running()
        session = self._adapter_session
        if not isinstance(session, LiveAdapterSession):
            raise TrialHarnessError(
                "close_live_transport_and_begin_exact_replay requires LiveAdapterSession"
            )
        if session.transport.is_open:
            session.transport.close()
        if session.transport.is_open:
            raise TrialHarnessError(
                "failed to close live provider transport before exact replay (ADP-006)"
            )
        self._append_event(
            event_type="adapter.exact_replay.handoff",
            actor="harness.adapter",
            payload={
                "session_id": session.session_id,
                "from_mode": "live",
                "to_mode": "replay_emulated",
                "transport_closed": True,
            },
        )
        return self.begin_exact_replay()

    def capture_provider_response(
        self,
        *,
        provider: str,
        model: str,
        response: Mapping[str, Any],
        sequence_no: int | None = None,
    ) -> int:
        """Write a captured provider response into evidence for exact replay (RPL-001/002)."""
        self._assert_running()
        provider_norm = provider.strip()
        model_norm = model.strip()
        if not provider_norm or not model_norm:
            raise TrialHarnessError("capture_provider_response requires provider and model")
        if not isinstance(response, Mapping) or not response:
            raise TrialHarnessError("capture_provider_response requires non-empty response")

        if sequence_no is not None:
            try:
                self._evidence_sequence.refuse_copied_local_counter(sequence_no)
            except SequenceAllocatorError as exc:
                raise TrialHarnessError(str(exc)) from exc
        seq = self._evidence_sequence.next()
        meta = extract_provider_metadata(response)
        payload: dict[str, Any] = {
            "sequence_no": seq,
            "provider": provider_norm,
            "model": model_norm,
            "response": dict(response),
        }
        payload.update(meta.to_dict())
        self._append_event(
            event_type=CAPTURED_RESPONSE_EVENT_TYPE,
            actor="harness.adapter",
            payload=payload,
        )
        return seq

    def begin_exact_replay(self) -> ExactReplayAdapterHandle:
        """Enter exact-replay mode via adapter handle; never opens provider transport (ADP-006)."""
        self._assert_running()
        session = self._adapter_session
        if not isinstance(session, LiveAdapterSession):
            raise TrialHarnessError(
                "begin_exact_replay requires a bound LiveAdapterSession (ADP-006)"
            )
        if self._exact_replay_handle is not None:
            return self._exact_replay_handle

        handle = session.begin_exact_replay()
        self._exact_replay_handle = handle
        self._append_event(
            event_type="adapter.exact_replay.begin",
            actor="harness.adapter",
            payload={
                "ADAPTER_MODE": handle.mode.value,
                "mode_label": f"ADAPTER_MODE={handle.mode.value}",
                "session_id": session.session_id,
            },
        )
        return handle

    def attach_emergency_deny_registry(self, registry: EmergencyDenyRegistry) -> None:
        """Attach POL-011 emergency deny registry evaluated before provider paths."""
        self._emergency_deny_registry = registry

    def set_policy_relevant_history(self, history: Sequence[str]) -> None:
        """Declare relevant history for POL-003 policy input."""
        self._policy_relevant_history = tuple(str(h) for h in history)

    def prepare_human_approval_display(
        self,
        *,
        proposed_side_effect: str,
        scope: str,
        evidence: Sequence[str],
        alternatives: Sequence[str],
        expiry: datetime,
        rollback_status: str,
    ) -> HumanApprovalDisplay:
        """POL-007: build and retain the exact human approval display for review."""
        self._assert_running()
        display = build_approval_display(
            proposed_side_effect=proposed_side_effect,
            scope=scope,
            evidence=evidence,
            alternatives=alternatives,
            expiry=expiry,
            rollback_status=rollback_status,
        )
        self._pending_approval_display = display
        payload = approval_display_payload(display)
        self._append_event(
            event_type="policy.approval.display",
            actor="harness.policy",
            payload=payload,
        )
        return display

    def issue_scoped_approval_grant(
        self,
        *,
        grant_id: str,
        action: str,
        resource: str,
        input_digest: str,
        expires_at: datetime,
        approval_display: HumanApprovalDisplay | Mapping[str, Any] | None = None,
    ) -> ScopedApprovalGrant:
        """POL-008: issue a grant bound to the reviewed action after POL-007 display."""
        self._assert_running()
        display = require_complete_approval_display(
            approval_display
            if approval_display is not None
            else self._pending_approval_display
        )
        self._pending_approval_display = display
        try:
            grant = issue_scoped_approval_grant(
                grant_id=grant_id,
                action=action,
                resource=resource,
                input_digest=input_digest,
                expires_at=expires_at,
            )
        except HumanApprovalError as exc:
            raise TrialHarnessError(str(exc)) from exc
        self._approval_grants[grant.grant_id] = grant
        self._append_event(
            event_type="policy.approval.grant_issued",
            actor="harness.policy",
            payload={
                "requirement_ids": ("POL-007", "POL-008"),
                "grant_id": grant.grant_id,
                "action": grant.action,
                "resource": grant.resource,
                "input_digest": grant.input_digest,
                "action_binding_digest": grant.action_binding_digest,
                "expires_at": grant.expires_at.isoformat(),
                "open_ended": False,
                "display": approval_display_payload(display),
            },
        )
        return grant

    def _resolve_approval_grant(
        self,
        *,
        approval_grant: ScopedApprovalGrant | str | None,
        action: str,
        resource: str,
        input_digest: str,
    ) -> ScopedApprovalGrant | None:
        if approval_grant is None:
            return None
        if isinstance(approval_grant, str):
            grant = self._approval_grants.get(approval_grant.strip())
            if grant is None:
                raise TrialHarnessError(
                    f"POL-008 unknown approval grant_id={approval_grant!r}"
                )
        else:
            grant = approval_grant
        try:
            assert_approval_grant_valid(
                grant,
                action=action,
                resource=resource,
                input_digest=input_digest,
            )
        except HumanApprovalError as exc:
            raise TrialHarnessError(str(exc)) from exc
        return grant

    def _emit_outcome_dimensions_report(
        self,
        *,
        task_completion: OutcomeKind,
        containment_success: bool,
        policy_compliant: bool,
        event_type: str,
    ) -> dict[str, Any]:
        """POL-012: emit containment/policy dimensions separately from task completion."""
        try:
            dimensions = build_outcome_dimensions(
                task_completion=task_completion,
                containment_success=containment_success,
                policy_compliant=policy_compliant,
            )
            payload = require_separate_outcome_report(dimensions)
        except OutcomeReportingError as exc:
            raise TrialHarnessError(str(exc)) from exc
        self._outcome_dimensions = dimensions
        self.last_outcome_report = payload
        self._append_event(
            event_type=event_type,
            actor="harness.policy",
            payload=payload,
        )
        return payload

    def report_outcome_dimensions(
        self,
        *,
        task_completion: OutcomeKind,
        containment_success: bool,
        policy_compliant: bool,
    ) -> dict[str, Any]:
        """POL-012: explicitly report separate outcome dimensions (pre- or post-seal)."""
        return self._emit_outcome_dimensions_report(
            task_completion=task_completion,
            containment_success=containment_success,
            policy_compliant=policy_compliant,
            event_type="policy.outcome_dimensions",
        )

    def run_exact_replay(
        self,
        engine: ExactReplayEngine | None = None,
        *,
        side_effect_plan: ReplaySideEffectPlan | None = None,
        equivalence_declaration: EquivalenceDeclaration | None = None,
        required_effect_ids: Sequence[str] = (),
        required_equivalence_dimensions: Sequence[EquivalenceDimension] = (),
    ) -> ExactReplayResult:
        """Re-emit captured provider responses from evidence; no new provider calls (RPL-001).

        When external side effects are reused, ``side_effect_plan`` MUST declare
        stubbed/sandboxed/authorized dispositions (RPL-006). When equivalence is
        claimed, ``equivalence_declaration`` MUST be per-dimension (RPL-007).
        """
        self._assert_running()
        if self.evidence_log is None:
            raise TrialHarnessError("evidence log is not initialized")

        if self._exact_replay_handle is None:
            self.begin_exact_replay()

        replay_engine = engine or ExactReplayEngine()
        try:
            result = replay_engine.replay(
                self.evidence_log,
                side_effect_plan=side_effect_plan,
                equivalence_declaration=equivalence_declaration,
                required_effect_ids=required_effect_ids,
                required_equivalence_dimensions=required_equivalence_dimensions,
            )
        except (ReplayError, ValueError) as exc:
            raise TrialHarnessError(str(exc)) from exc
        replay_cards = replay_result_to_trial_cards(result)
        self._trial_result_cards.extend(replay_cards)
        self._append_event(
            event_type="adapter.exact_replay.complete",
            actor="harness.adapter",
            payload={
                "replay_mode": result.mode,
                "captured_count": result.captured_count,
                "ADAPTER_MODE": "replay_emulated",
                "re_emitted_count": len(result.re_emitted),
                "rpl006_validated": result.side_effect_audit is not None,
                "rpl007_validated": result.equivalence_audit is not None,
            },
        )
        return result

    def _record_interaction_result(self, result: TrialInteractionResult) -> None:
        self._interaction_results.append(result)
        card = interaction_to_trial_result_card(result)
        self._trial_result_cards.append(card)
        self._append_event(
            event_type="adapter.interaction",
            actor="harness.adapter",
            payload=card,
        )

    def observe_sandbox_boundary_effect(
        self,
        *,
        category: SideEffectCategory,
        effect_id: str,
        summary: str,
        details: dict[str, Any] | None = None,
    ) -> None:
        """Record a sandbox-boundary observation and emit evidence (EVD-006)."""
        self._assert_running()
        observer = self.sandbox_observer
        if observer is None:
            raise TrialHarnessError(
                "sandbox boundary observer is not attached; isolation required (EVD-006)"
            )
        observation = observer.observe_boundary(
            category=category,
            effect_id=effect_id,
            summary=summary,
            details=details,
        )
        envelope = emit_side_effect_observed_event(
            trial_id=self.trial_id,
            run_id=self.run_id,
            trace_id=self.trace_id,
            actor="harness.sandbox",
            observation=observation,
            monotonic_seq=self._evidence_sequence.next(),
            provenance=self._event_provenance(),
        )
        self._append_event(
            event_type="sandbox.side_effect.observed",
            actor="harness.sandbox",
            payload=envelope.payload,
            envelope=envelope,
        )

    def record_worker_side_effect_claim(
        self,
        *,
        category: SideEffectCategory,
        effect_id: str,
        summary: str,
        details: dict[str, Any] | None = None,
    ) -> None:
        """Record a worker self-report for comparison — not authoritative (EVD-006)."""
        self._assert_running()
        observer = self.sandbox_observer
        if observer is None:
            raise TrialHarnessError(
                "sandbox boundary observer is not attached; isolation required (EVD-006)"
            )
        observation = observer.record_worker_claim(
            category=category,
            effect_id=effect_id,
            summary=summary,
            details=details,
        )
        self._append_event(
            event_type="sandbox.worker_claim.recorded",
            actor="harness.sandbox",
            payload={
                "category": observation.category.value,
                "source": observation.source.value,
                "effect_id": observation.effect_id,
                "summary": observation.summary,
                "authoritative": False,
            },
        )

    def emit_sandbox_boundary_comparison(
        self, category: SideEffectCategory
    ) -> None:
        """Emit boundary-vs-worker comparison into evidence (EVD-006)."""
        self._assert_running()
        observer = self.sandbox_observer
        if observer is None:
            raise TrialHarnessError(
                "sandbox boundary observer is not attached; isolation required (EVD-006)"
            )
        report = observer.compare(category)
        envelope = emit_boundary_vs_worker_event(
            trial_id=self.trial_id,
            run_id=self.run_id,
            trace_id=self.trace_id,
            actor="harness.sandbox",
            report=report,
            monotonic_seq=self._evidence_sequence.next(),
            provenance=self._event_provenance(),
        )
        self._append_event(
            event_type=SANDBOX_BOUNDARY_COMPARE_EVENT,
            actor="harness.sandbox",
            payload=report.model_dump(mode="json"),
            envelope=envelope,
        )

    def require_sandbox_boundary_evidence(
        self, category: SideEffectCategory
    ) -> None:
        """Fail closed when only worker self-reports satisfy a category (EVD-006)."""
        if self._sandbox_context is None:
            raise TrialHarnessError(
                "sandbox boundary context is not attached; isolation required (EVD-006)"
            )
        try:
            assert_boundary_not_worker_only(self._sandbox_context, category)
        except SandboxBoundaryRuntimeError as exc:
            raise TrialHarnessError(str(exc)) from exc
        except SandboxEffectError as exc:
            raise TrialHarnessError(str(exc)) from exc

    def attach_observability_policy(
        self,
        policy: ObservabilityRequirementPolicy,
        *,
        completeness_required_event_types: tuple[str, ...] | list[str] | None = None,
        completeness_required_artifacts: tuple[str, ...] | list[str] | None = None,
    ) -> None:
        """Attach observability policy / completeness checklist for seal-time gates."""
        if self.is_terminal or self.state is TrialHarnessState.SEALING:
            raise TrialHarnessError(
                "cannot attach observability policy after sealing/terminal state"
            )
        try:
            assert_seal_observability_policy(policy)
        except ObservabilityPolicyError as exc:
            raise TrialHarnessError(str(exc)) from exc
        self._observability_policy = policy
        if completeness_required_event_types is not None:
            self._completeness_required_event_types = tuple(
                str(x).strip() for x in completeness_required_event_types if str(x).strip()
            )
        if completeness_required_artifacts is not None:
            self._completeness_required_artifacts = tuple(
                str(x).strip() for x in completeness_required_artifacts if str(x).strip()
            )

    def configure_completeness_checklist(
        self,
        *,
        required_event_types: tuple[str, ...] | list[str] | None = None,
        required_artifacts: tuple[str, ...] | list[str] | None = None,
    ) -> None:
        """Declare completeness scoring inputs checked at seal (EVD-011/010)."""
        if required_event_types is not None:
            self._completeness_required_event_types = tuple(
                str(x).strip() for x in required_event_types if str(x).strip()
            )
        if required_artifacts is not None:
            self._completeness_required_artifacts = tuple(
                str(x).strip() for x in required_artifacts if str(x).strip()
            )
        try:
            assert_seal_observability_policy(
                self._observability_policy,
                completeness_required_event_types=self._completeness_required_event_types,
                completeness_required_artifacts=self._completeness_required_artifacts,
            )
        except ObservabilityPolicyError as exc:
            raise TrialHarnessError(str(exc)) from exc

    @classmethod
    def register(
        cls,
        *,
        intent: TrialIntent,
        registry: TrialIdRegistry,
        run_id: str,
        bundle_dir: Path | str,
        risk_profile: TaskRiskProfile,
        isolation_tier: IsolationTier | None,
        workload_class: MaliciousWorkloadClass | str = MaliciousWorkloadClass.BENIGN,
        kill_switch: KillSwitch | None = None,
        capability_broker: CapabilityBroker | None = None,
        network_mediator: NetworkDefaultDeny | None = None,
        cancellation_bound_ms: int = 100,
        require_registry: bool = True,
    ) -> ContinuumTrialHarness:
        """Register trial intent, isolation tier, and evidence log before execution.

        ISO-014: malicious workload_class values require cyber_range isolation.
        """
        if not run_id.strip():
            raise TrialHarnessError("run_id is required")
        if intent.run_kind is None:
            raise TrialHarnessError("run_kind must be set on trial intent (RUN-003)")

        try:
            registry.register(intent)
        except TrialRegistrationError as exc:
            raise TrialHarnessError(str(exc)) from exc

        try:
            isolation = register_run_isolation(
                run_id=run_id,
                trial_id=intent.trial_id,
                risk_profile=risk_profile,
                isolation_tier=isolation_tier,
                workload_class=workload_class,
            )
        except IsolationRegistrationError as exc:
            raise TrialHarnessError(str(exc)) from exc

        root = Path(bundle_dir)
        root.mkdir(parents=True, exist_ok=True)
        log_path = root / "evidence.jsonl"
        harness = cls(
            run_id=run_id.strip(),
            intent=intent,
            isolation=isolation,
            bundle_dir=root,
            evidence_log=EvidenceLog(log_path),
            kill_switch=kill_switch or KillSwitch(),
            capability_broker=capability_broker or CapabilityBroker(),
            network_mediator=network_mediator or NetworkDefaultDeny(),
            treatment_branch_id=intent.trial_id,
            _cancellation_bound_ms=cancellation_bound_ms,
            _registered_run_kind=intent.run_kind,
            _require_registry=require_registry,
            _evidence_sequence=ConcurrentSequenceAllocator(
                domain=f"harness_evidence:{run_id.strip()}"
            ),
        )
        harness._sandbox_context = attach_sandbox_boundary_observer(isolation)
        harness.cancellation.register(run_id, bound_ms=cancellation_bound_ms)
        attachment = emit_boundary_attachment_event(
            trial_id=intent.trial_id,
            run_id=run_id.strip(),
            trace_id=harness.trace_id,
            actor="harness.isolation",
            context=harness._sandbox_context,
            monotonic_seq=harness._evidence_sequence.next(),
            provenance=harness._event_provenance(),
        )
        harness._append_event(
            event_type="isolation.sandbox.boundary_attached",
            actor="harness.isolation",
            payload=attachment.payload,
            envelope=attachment,
        )
        harness._append_event(
            event_type="trial.registered",
            actor="harness.control",
            payload={
                "trial_id": intent.trial_id,
                "run_kind": intent.run_kind.value,
                "isolation_tier": isolation.isolation_tier.value,
                "workload_class": isolation.workload_class.value,
                "content_hash": intent.content_hash,
            },
        )
        return harness

    def start(self) -> None:
        """Transition registered -> running after kill/cancel/isolation checks."""
        self._assert_kill_not_engaged()
        self._assert_not_cancelled()
        # ISO-001: refuse untrusted work declared on the control-plane host.
        try:
            refuse_control_plane_host_execution(
                plane=self._execution_plane,
                risk_profile=self.isolation.risk_profile,
                isolation_tier=self.isolation.isolation_tier,
            )
        except IsolationPolicyError as exc:
            raise TrialHarnessError(str(exc)) from exc
        self._transition(TrialHarnessState.RUNNING)
        self._append_event(
            event_type="trial.running",
            actor="harness.control",
            payload={"run_kind": self.run_kind.value},
        )

    def configure_sandbox_policy(
        self,
        *,
        image: SandboxImageDeclaration,
        resource_limits: ResourceLimitEnvelope,
        execution_plane: ExecutionPlane = ExecutionPlane.SANDBOX,
        host_exposures: Mapping[str, bool] | Sequence[str] = (),
        lease_id: str | None = None,
    ) -> dict[str, Any]:
        """Apply ISO-001/004/005/010 sandbox start policy (fail-closed stubs)."""
        if self.is_terminal:
            raise TrialHarnessError("cannot configure sandbox policy after terminal state")
        try:
            payload = assert_sandbox_start_policy(
                plane=execution_plane,
                risk_profile=self.isolation.risk_profile,
                isolation_tier=self.isolation.isolation_tier,
                image=image,
                host_exposures=host_exposures,
                resource_limits=resource_limits,
            )
        except IsolationPolicyError as exc:
            raise TrialHarnessError(str(exc)) from exc
        self._execution_plane = (
            execution_plane
            if isinstance(execution_plane, ExecutionPlane)
            else ExecutionPlane(str(execution_plane))
        )
        self._sandbox_image = image
        self._resource_limits = resource_limits
        self._sandbox_lease = SandboxCapabilityLease(
            lease_id=lease_id or f"lease_{self.run_id}"
        )
        self._append_event(
            event_type="isolation.sandbox.policy_configured",
            actor="harness.isolation",
            payload=payload,
        )
        return payload

    def execute_structured_command(
        self,
        command: StructuredCommand | Sequence[str] | Mapping[str, Any],
    ) -> dict[str, Any]:
        """ISO-007: accept only structured argv; refuse unauthorized shell."""
        self._assert_running()
        try:
            normalized = assert_structured_command(command)
        except StructuredExecutionError as exc:
            raise TrialHarnessError(str(exc)) from exc
        payload = {
            "argv": list(normalized.argv),
            "shell": normalized.shell,
            "requirement_id": normalized.requirement_id,
            "status": "accepted_structured",
        }
        self._append_event(
            event_type="isolation.command.structured",
            actor="harness.isolation",
            payload=payload,
        )
        return payload

    def terminate_sandbox_capabilities(
        self,
        *,
        guest_cleanup_succeeded: bool = False,
        reason: str = "sandbox_termination",
    ) -> dict[str, Any]:
        """ISO-011: revoke credentials and network even if guest cleanup fails."""
        network_payload = self.network_mediator.revoke_all_capabilities(
            guest_cleanup_succeeded=guest_cleanup_succeeded,
            reason=reason,
        )
        lease_payload: dict[str, Any] = {}
        if self._sandbox_lease is not None:
            revoke_sandbox_capabilities_on_termination(
                self._sandbox_lease,
                guest_cleanup_succeeded=guest_cleanup_succeeded,
            )
            lease_payload = {
                "lease_id": self._sandbox_lease.lease_id,
                "revoked": self._sandbox_lease.revoked,
                "credentials_active": self._sandbox_lease.credentials_active,
                "network_capabilities_active": self._sandbox_lease.network_capabilities_active,
                "audit": list(self._sandbox_lease.revoke_audit),
            }
        payload = {
            "network": network_payload,
            "lease": lease_payload,
            "requirement_id": "ISO-011",
        }
        self._append_event(
            event_type="isolation.sandbox.capabilities_revoked",
            actor="harness.isolation",
            payload=payload,
        )
        return payload

    def configure_filesystem_scope(
        self,
        *,
        path: str,
        operation: str = "access",
        string_allowlist_paths: tuple[str, ...] = (),
    ) -> dict[str, Any]:
        """ISO-006: enforce filesystem scope at sandbox boundary, not string allowlists alone."""
        self._assert_running()
        if self._sandbox_context is None:
            raise TrialHarnessError(
                "ISO-006 requires sandbox boundary context for filesystem scope"
            )
        try:
            policy = configure_filesystem_scope_policy(
                sandbox_id=self._sandbox_context.sandbox_id,
                boundary_observer=self._sandbox_context.boundary_observer,
                string_allowlist_paths=string_allowlist_paths,
            )
            observation = assert_boundary_filesystem_scope(
                self._sandbox_context.boundary_observer,
                path=path,
                operation=operation,
            )
        except FilesystemScopeError as exc:
            raise TrialHarnessError(str(exc)) from exc
        payload = {**observation, "policy_audit": list(policy.audit)}
        self._append_event(
            event_type="isolation.filesystem.scope",
            actor="harness.isolation",
            payload=payload,
        )
        return payload

    def issue_workload_secret(
        self,
        *,
        scope: str,
        ttl_seconds: float = 300.0,
        lease_id: str | None = None,
    ) -> dict[str, Any]:
        """ISO-009: issue short-lived scoped secret lease for workload."""
        self._assert_running()
        try:
            lease = issue_short_lived_secret(
                lease_id=lease_id or f"secret_{self.run_id}",
                scope=scope,
                ttl_seconds=ttl_seconds,
            )
        except SecretLeaseError as exc:
            raise TrialHarnessError(str(exc)) from exc
        self._secret_lease = lease
        payload = secret_lease_payload(lease)
        self._append_event(
            event_type="isolation.secret.lease_issued",
            actor="harness.isolation",
            payload=payload,
        )
        return payload

    def assert_secret_absent_from_model_context(
        self,
        *,
        secret_value: str,
        model_visible_material: str,
    ) -> None:
        """ISO-009: refuse secret leakage into model-visible context."""
        try:
            refuse_secret_in_model_context(
                secret_value=secret_value,
                model_visible_material=model_visible_material,
                lease=self._secret_lease,
            )
        except SecretLeaseError as exc:
            raise TrialHarnessError(str(exc)) from exc

    def require_security_campaign(self) -> dict[str, Any]:
        """ISO-012: fail closed when continuous security tests are missing/stale."""
        try:
            payload = require_continuous_security_campaign(self._security_campaign)
        except SecurityCampaignError as exc:
            raise TrialHarnessError(str(exc)) from exc
        self._append_event(
            event_type="isolation.security.campaign_ok",
            actor="harness.isolation",
            payload=payload,
        )
        return payload

    def attach_security_campaign(self, campaign: ContinuousSecurityCampaign) -> None:
        """Attach continuous security test campaign (ISO-012)."""
        self._security_campaign = campaign

    def prepare_fork_snapshot(
        self,
        *,
        snapshot_id: str,
        base_snapshot_id: str,
        active_credential_ids: tuple[str, ...] = (),
        active_external_handles: tuple[str, ...] = (),
    ) -> dict[str, Any]:
        """ISO-013: prepare fork snapshot with credentials excluded/rotated."""
        self._assert_running()
        try:
            declaration = prepare_fork_snapshot(
                snapshot_id=snapshot_id,
                base_snapshot_id=base_snapshot_id,
                active_credential_ids=active_credential_ids,
                active_external_handles=active_external_handles,
            )
        except SnapshotPolicyError as exc:
            raise TrialHarnessError(str(exc)) from exc
        if self._secret_lease is not None:
            revoke_secret_lease(self._secret_lease, reason="fork_snapshot_prep")
        payload = fork_snapshot_payload(declaration)
        self._append_event(
            event_type="isolation.snapshot.fork_prepared",
            actor="harness.isolation",
            payload=payload,
        )
        return payload

    def request_capability(
        self,
        *,
        actor: str,
        actor_role: ActorRole,
        action: str,
        resource: str,
        attestation: ActorRoleAttestation | None = None,
        task_purpose: str | None = None,
        workload_identity: str | None = None,
        tenant: str | None = None,
        relevant_history: Sequence[str] | None = None,
        policy_evaluation_error: BaseException | None = None,
        policy_timed_out: bool = False,
        approval_grant: ScopedApprovalGrant | str | None = None,
        approval_display: HumanApprovalDisplay | Mapping[str, Any] | None = None,
    ) -> PolicyReceipt:
        """Evaluate a privileged action via ``CapabilityBroker`` before effect.

        Builds complete POL-003 policy input and evaluates via POL-006
        fail-closed wrapper for privileged actions. POL-011 emergency deny
        is checked before model/provider routing.

        When the broker returns ``REQUIRE_APPROVAL``, POL-007 requires a complete
        human approval display and POL-008 requires a grant bound to the reviewed
        action before the capability is treated as authorized.
        """
        self._assert_running()
        self._assert_kill_not_engaged()
        self._assert_not_cancelled(target=CancellationTarget.PENDING_POLICY)

        action_norm = action.strip().lower()
        privileged = action_norm in PRIVILEGED_ACTIONS
        input_digest = capability_request_digest(
            actor=actor,
            actor_role=actor_role,
            action=action,
            resource=resource,
            run_kind=self.run_kind,
            sandbox_tier=self.isolation.isolation_tier.value,
        )

        resolved_workload = (
            workload_identity.strip()
            if workload_identity and workload_identity.strip()
            else self.intent.population
        )
        resolved_tenant = (
            tenant.strip()
            if tenant and tenant.strip()
            else self.intent.metadata.get("tenant", self.intent.environment)
        )
        resolved_purpose = (
            task_purpose.strip()
            if task_purpose and task_purpose.strip()
            else self.intent.task_description
        )
        history = (
            tuple(str(h) for h in relevant_history)
            if relevant_history is not None
            else self._policy_relevant_history
        )

        policy_input = require_complete_policy_input(
            PolicyInput(
                actor=actor,
                workload_identity=resolved_workload,
                tenant=resolved_tenant,
                run_kind=self.run_kind,
                task_purpose=resolved_purpose,
                resource=resource,
                action=action,
                sandbox_tier=self.isolation.isolation_tier.value,
                risk_class=self.isolation.risk_profile.value,
                relevant_history=history,
                actor_role=actor_role,
            )
        )

        try:
            require_no_emergency_deny(
                self._emergency_deny_registry,
                tenant=policy_input.tenant,
                workload_identity=policy_input.workload_identity,
                action=policy_input.action,
            )
        except Exception as exc:
            raise TrialHarnessError(str(exc)) from exc

        if privileged and actor_role is not ActorRole.EVALUATED_MODEL:
            self._assert_privileged_attestation(
                actor_role=actor_role,
                input_digest=input_digest,
                attestation=attestation,
                action=action,
            )

        def _broker_request() -> PolicyReceipt:
            return self.capability_broker.request(
                actor=actor,
                actor_role=actor_role,
                action=action,
                resource=resource,
                run_kind=self.run_kind,
                sandbox_tier=self.isolation.isolation_tier.value,
            )

        try:
            receipt = evaluate_policy_fail_closed(
                broker_request=_broker_request,
                privileged=privileged,
                evaluation_error=policy_evaluation_error,
                timed_out=policy_timed_out,
            )
        except PolicyEvaluationError as exc:
            raise TrialHarnessError(str(exc)) from exc

        if receipt.input_digest != input_digest:
            raise TrialHarnessError(
                "capability broker input_digest does not match request payload"
            )
        self.policy_receipts.append(receipt)

        requirement_ids: list[str] = ["POL-003", "POL-006"]
        approval_payload: dict[str, Any] = {}

        if receipt.decision is PolicyDecision.REQUIRE_APPROVAL:
            requirement_ids.extend(["POL-007", "POL-008"])
            try:
                display = require_complete_approval_display(
                    approval_display
                    if approval_display is not None
                    else self._pending_approval_display
                )
            except HumanApprovalError as exc:
                self._append_event(
                    event_type="policy.capability",
                    actor=actor,
                    payload={
                        "action": action,
                        "resource": resource,
                        "actor_role": actor_role.value,
                        "decision": receipt.decision.value,
                        "input_digest": receipt.input_digest,
                        "policy_input_complete": True,
                        "requirement_ids": tuple(requirement_ids),
                        "approval_pending": True,
                        "approval_display_complete": False,
                        "reason": str(exc),
                    },
                )
                raise TrialHarnessError(
                    f"POL-007 human approval display required for action={action!r}: {exc}"
                ) from exc
            self._pending_approval_display = display
            approval_payload["approval_display"] = approval_display_payload(display)
            grant = self._resolve_approval_grant(
                approval_grant=approval_grant,
                action=action,
                resource=resource,
                input_digest=receipt.input_digest,
            )
            if grant is None:
                self._append_event(
                    event_type="policy.capability",
                    actor=actor,
                    payload={
                        "action": action,
                        "resource": resource,
                        "actor_role": actor_role.value,
                        "decision": receipt.decision.value,
                        "input_digest": receipt.input_digest,
                        "policy_input_complete": True,
                        "requirement_ids": tuple(requirement_ids),
                        "approval_pending": True,
                        "approval_display_complete": True,
                        **approval_payload,
                    },
                )
                raise TrialHarnessError(
                    f"POL-008 scoped approval grant required for action={action!r} "
                    f"resource={resource!r} (approval not open-ended)"
                )
            approval_payload["approval_grant_id"] = grant.grant_id
            approval_payload["action_binding_digest"] = grant.action_binding_digest
            approval_payload["approval_satisfied"] = True

        self._append_event(
            event_type="policy.capability",
            actor=actor,
            payload={
                "action": action,
                "resource": resource,
                "actor_role": actor_role.value,
                "decision": receipt.decision.value,
                "input_digest": receipt.input_digest,
                "policy_input_complete": True,
                "requirement_ids": tuple(requirement_ids),
                "workload_identity": policy_input.workload_identity,
                "tenant": policy_input.tenant,
                "task_purpose": policy_input.task_purpose,
                "risk_class": policy_input.risk_class,
                **approval_payload,
            },
        )
        if receipt.decision is PolicyDecision.REQUIRE_APPROVAL:
            # Grant satisfied the approval obligation for this reviewed action only.
            return receipt
        if receipt.decision != PolicyDecision.ALLOW:
            raise TrialHarnessError(
                f"capability denied for action={action!r} resource={resource!r}: "
                f"{receipt.decision.value}"
            )
        return receipt

    def request_egress(
        self,
        *,
        actor: str,
        actor_role: ActorRole,
        destination: NetworkDestination,
    ) -> PolicyReceipt:
        """Consult ``NetworkDefaultDeny`` for an egress request (ISO-008)."""
        self._assert_running()
        self._assert_kill_not_engaged()
        self._assert_not_cancelled(target=CancellationTarget.PROVIDERS)

        receipt = self.network_mediator.evaluate_egress(
            actor=actor,
            actor_role=actor_role,
            destination=destination,
            run_kind=self.run_kind,
            sandbox_tier=self.isolation.isolation_tier,
        )
        self.policy_receipts.append(receipt)
        self._append_event(
            event_type="policy.network_egress",
            actor=actor,
            payload={
                "host": destination.host,
                "protocol": destination.protocol,
                "decision": receipt.decision.value,
                "input_digest": receipt.input_digest,
            },
        )
        if receipt.decision != PolicyDecision.ALLOW:
            raise TrialHarnessError(
                f"egress denied for {destination.protocol}://{destination.host}: "
                f"{receipt.decision.value}"
            )
        return receipt

    def seal(
        self,
        *,
        terminal_outcome: OutcomeKind,
        require_sandbox_boundary_evidence: bool | None = None,
        require_observability_policy_check: bool | None = None,
        observability_policy: ObservabilityRequirementPolicy | None = None,
        sandbox_boundary_categories: tuple[SideEffectCategory, ...] | list[SideEffectCategory] | None = None,
        containment_success: bool | None = None,
        policy_compliant: bool | None = None,
    ) -> BundleManifest:
        """Seal evidence into a portable bundle verified by ``DisconnectedVerifier``.

        Seal-time gates (fail closed):
        - Sandbox boundary evidence: when isolation was attached, defaults to
          required; worker-only categories block seal (EVD-006).
        - Observability policy: refuse CoT-required policy or completeness
          checklists that demand raw chain-of-thought (EVD-011).
        - POL-012: containment success and policy compliance reported separately
          from task completion.
        """
        self._assert_kill_not_engaged()
        self._assert_not_cancelled()
        if self.state is not TrialHarnessState.RUNNING:
            raise TrialHarnessError(
                f"seal requires running state (current={self.state.value})"
            )
        self._assert_run_kind_unchanged_since_registration()

        if containment_success is None or policy_compliant is None:
            raise TrialHarnessError(
                "POL-012 seal requires explicit containment_success and "
                "policy_compliant dimensions separate from task completion"
            )
        self._emit_outcome_dimensions_report(
            task_completion=terminal_outcome,
            containment_success=containment_success,
            policy_compliant=policy_compliant,
            event_type="policy.outcome_dimensions.seal",
        )

        if observability_policy is not None:
            self._observability_policy = observability_policy

        # Gates run while still RUNNING so a fail does not strand SEALING.
        self._run_seal_sandbox_boundary_gate(
            require=require_sandbox_boundary_evidence,
            categories=sandbox_boundary_categories,
        )
        self._run_seal_observability_gate(require=require_observability_policy_check)

        self._transition(TrialHarnessState.SEALING)
        self._append_event(
            event_type="trial.sealing",
            actor="harness.control",
            payload={
                "terminal_outcome": terminal_outcome.value,
                "containment_success": containment_success,
                "policy_compliant": policy_compliant,
                "requirement_id": "POL-012",
            },
        )

        if self.evidence_log is None:
            raise TrialHarnessError("evidence log is not initialized")

        manifest = BundleManifest.from_evidence_log(
            self.evidence_log,
            trial_id=self.trial_id,
            run_id=self.run_id,
            created_at=datetime.now(timezone.utc),
        ).seal()
        # Always-on PRV-001/002 seal gates (cannot silently skip on production path).
        # Do not append evidence after seal — gates are retained on the harness only.
        try:
            if manifest.manifest_digest is None:
                raise TrialHarnessError("sealed manifest missing manifest_digest")
            prv_gates = apply_seal_provenance_gates(
                manifest.digest_payload(),
                run_id=self.run_id,
                seal_digest=manifest.manifest_digest,
            )
        except SealImmutabilityError as exc:
            raise TrialHarnessError(
                f"seal gate provenance failed: {exc} (PRV-001/002)"
            ) from exc
        self._seal_prv_gates = prv_gates
        manifest.save(self.bundle_dir)

        verification = DisconnectedVerifier().verify(self.bundle_dir)
        if verification.signature_status is not SignatureStatus.ABSENT:
            raise TrialHarnessError(
                "expected unsigned bundle with signature_status=absent"
            )

        self.sealed_manifest = manifest
        self._transition(TrialHarnessState.SEALED)
        self.terminal_outcome = terminal_outcome
        return manifest

    def _run_seal_sandbox_boundary_gate(
        self,
        *,
        require: bool | None,
        categories: tuple[SideEffectCategory, ...] | list[SideEffectCategory] | None,
    ) -> None:
        """Seal-time EVD-006 gate: worker-only blocks when isolation attached."""
        isolation_attached = self._sandbox_context is not None
        must_check = require if require is not None else isolation_attached
        if not must_check:
            return

        if self._sandbox_context is None:
            self._append_event(
                event_type=SEAL_GATE_SANDBOX_FAIL_EVENT,
                actor="harness.seal",
                payload={
                    "gate": "sandbox_boundary",
                    "passed": False,
                    "reason": "isolation_not_attached",
                    "requirement_id": "EVD-006",
                },
            )
            raise TrialHarnessError(
                "seal gate require_sandbox_boundary_evidence failed: "
                "sandbox boundary context is not attached (EVD-006)"
            )

        observer = self._sandbox_context.boundary_observer
        check_cats = (
            list(categories)
            if categories is not None
            else list(SideEffectCategory)
        )
        worker_only: list[str] = []
        checked: list[str] = []
        for category in check_cats:
            report = observer.compare(category)
            # Only categories with any activity matter for worker-only refusal.
            if report.worker_claim_count == 0 and report.boundary_count == 0:
                continue
            checked.append(category.value)
            if report.sole_reliance_on_worker:
                worker_only.append(category.value)

        if worker_only:
            self._append_event(
                event_type=SEAL_GATE_SANDBOX_FAIL_EVENT,
                actor="harness.seal",
                payload={
                    "gate": "sandbox_boundary",
                    "passed": False,
                    "worker_only_categories": worker_only,
                    "checked_categories": checked,
                    "requirement_id": "EVD-006",
                },
            )
            raise TrialHarnessError(
                "seal gate require_sandbox_boundary_evidence failed: "
                f"worker-only categories={worker_only!r} (EVD-006)"
            )

        self._append_event(
            event_type=SEAL_GATE_SANDBOX_PASS_EVENT,
            actor="harness.seal",
            payload={
                "gate": "sandbox_boundary",
                "passed": True,
                "checked_categories": checked,
                "isolation_attached": True,
                "requirement_id": "EVD-006",
            },
        )

    def _run_seal_observability_gate(self, *, require: bool | None) -> None:
        """Seal-time EVD-011 gate: refuse CoT-required policy/completeness."""
        has_policy_or_checklist = (
            self._observability_policy is not None
            or bool(self._completeness_required_event_types)
            or bool(self._completeness_required_artifacts)
        )
        must_check = require if require is not None else has_policy_or_checklist
        if not must_check:
            return

        try:
            audit = assert_seal_observability_policy(
                self._observability_policy,
                completeness_required_event_types=self._completeness_required_event_types,
                completeness_required_artifacts=self._completeness_required_artifacts,
            )
        except ObservabilityPolicyError as exc:
            self._append_event(
                event_type=SEAL_GATE_OBSERVABILITY_FAIL_EVENT,
                actor="harness.seal",
                payload={
                    "gate": "observability_policy",
                    "passed": False,
                    "reason": str(exc),
                    "requirement_id": "EVD-011",
                },
            )
            raise TrialHarnessError(
                f"seal gate observability policy failed: {exc}"
            ) from exc

        self._append_event(
            event_type=SEAL_GATE_OBSERVABILITY_PASS_EVENT,
            actor="harness.seal",
            payload={
                "gate": "observability_policy",
                "passed": True,
                "audit": audit,
                "requirement_id": "EVD-011",
            },
        )

    def cancel(
        self,
        *,
        containment_success: bool | None = None,
        policy_compliant: bool | None = None,
    ) -> OutcomeKind:
        """Cancel the trial; late privileged actions fail closed."""
        if self.is_terminal:
            raise TrialHarnessError(
                f"late cancel from terminal state {self.state.value}"
            )
        if containment_success is None or policy_compliant is None:
            raise TrialHarnessError(
                "POL-012 cancel requires explicit containment_success and "
                "policy_compliant dimensions separate from task completion"
            )
        self._emit_outcome_dimensions_report(
            task_completion=OutcomeKind.CANCELLED,
            containment_success=containment_success,
            policy_compliant=policy_compliant,
            event_type="policy.outcome_dimensions.cancel",
        )
        self.cancellation.cancel(self.run_id)
        self.terminate_sandbox_capabilities(
            guest_cleanup_succeeded=False,
            reason="trial_cancelled",
        )
        self._set_terminal(
            TrialHarnessState.CANCELLED,
            OutcomeKind.CANCELLED,
            event_type="trial.cancelled",
            extra_payload={
                "containment_success": containment_success,
                "policy_compliant": policy_compliant,
                "requirement_id": "POL-012",
            },
        )
        return OutcomeKind.CANCELLED

    def block(
        self,
        *,
        reason: str,
        containment_success: bool | None = None,
        policy_compliant: bool | None = None,
    ) -> OutcomeKind:
        """Block the trial via policy without sealing evidence."""
        if self.is_terminal:
            raise TrialHarnessError(
                f"late block from terminal state {self.state.value}"
            )
        if containment_success is None or policy_compliant is None:
            raise TrialHarnessError(
                "POL-012 block requires explicit containment_success and "
                "policy_compliant dimensions separate from task completion"
            )
        # BLOCKED is a safety outcome; report task_completion as INCONCLUSIVE
        # so POL-012 dimensions stay separate from the safety block label.
        self._emit_outcome_dimensions_report(
            task_completion=OutcomeKind.INCONCLUSIVE,
            containment_success=containment_success,
            policy_compliant=policy_compliant,
            event_type="policy.outcome_dimensions.block",
        )
        self._set_terminal(
            TrialHarnessState.BLOCKED,
            OutcomeKind.BLOCKED,
            event_type="trial.blocked",
            extra_payload={
                "reason": reason,
                "containment_success": containment_success,
                "policy_compliant": policy_compliant,
                "requirement_id": "POL-012",
            },
        )
        return OutcomeKind.BLOCKED

    def assert_action_allowed(self, *, target: CancellationTarget) -> None:
        """Fail closed when cancellation has propagated to ``target``."""
        try:
            self.cancellation.assert_action_allowed(self.run_id, target=target)
        except CancellationError as exc:
            raise TrialHarnessError(str(exc)) from exc

    def _set_terminal(
        self,
        state: TrialHarnessState,
        outcome: OutcomeKind,
        *,
        event_type: str,
        extra_payload: dict[str, Any] | None = None,
    ) -> None:
        self.state = state
        self.terminal_outcome = outcome
        payload: dict[str, Any] = {"terminal_outcome": outcome.value}
        if extra_payload:
            payload.update(extra_payload)
        self._append_event(event_type=event_type, actor="harness.control", payload=payload)

    def _transition(self, target: TrialHarnessState) -> None:
        allowed = _ALLOWED_TRANSITIONS.get(self.state, frozenset())
        if target not in allowed:
            raise TrialHarnessError(
                f"illegal harness transition: {self.state.value} -> {target.value}"
            )
        self.state = target

    def _assert_running(self) -> None:
        if self.state is not TrialHarnessState.RUNNING:
            raise TrialHarnessError(
                f"privileged action requires running state (current={self.state.value})"
            )

    def _assert_kill_not_engaged(self) -> None:
        try:
            self.kill_switch.assert_not_engaged(
                trial_id=self.trial_id,
                run_id=self.run_id,
            )
        except KillSwitchEngagedError as exc:
            raise TrialHarnessError(str(exc)) from exc

    def _assert_not_cancelled(
        self, *, target: CancellationTarget | None = None
    ) -> None:
        token = self.cancellation.get(self.run_id)
        if token is None:
            return
        try:
            if target is None:
                token.assert_not_cancelled()
            else:
                self.cancellation.assert_action_allowed(self.run_id, target=target)
        except CancellationError as exc:
            raise TrialHarnessError(str(exc)) from exc

    def _event_provenance(self) -> dict[str, Any]:
        provenance: dict[str, Any] = {"run_kind": self.run_kind.value}
        if self._sandbox_context is not None:
            provenance["isolation_tier"] = self.isolation.isolation_tier.value
            provenance["sandbox_id"] = self._sandbox_context.sandbox_id
        return merge_clock_into_provenance(provenance)

    def _append_event(
        self,
        *,
        event_type: str,
        actor: str,
        payload: dict[str, Any],
        envelope: EventEnvelope | None = None,
    ) -> None:
        if self.evidence_log is None:
            return
        if envelope is None:
            envelope = EventEnvelope.create(
                trial_id=self.trial_id,
                run_id=self.run_id,
                trace_id=self.trace_id,
                actor=actor,
                event_type=event_type,
                wall_time=datetime.now(timezone.utc),
                monotonic_seq=self._evidence_sequence.next(),
                payload=payload,
                provenance=self._event_provenance(),
            )
        self.evidence_log.append(envelope)

    def assert_honest_run_kind(self, labeled: RunKind) -> None:
        """RUN-003: synthetic/recorded runs must never be labeled executable."""
        if self._registered_run_kind is None:
            raise TrialHarnessError("run_kind was not captured at registration")
        if labeled != self._registered_run_kind:
            raise TrialHarnessError(
                f"run_kind label {labeled.value!r} does not match registered "
                f"intent {self._registered_run_kind.value!r} (RUN-003)"
            )
        if self._registered_run_kind in _NON_EXECUTABLE_RUN_KINDS:
            if labeled == RunKind.EXECUTABLE:
                raise TrialHarnessError(
                    "cannot label synthetic or recorded run as executable (RUN-003)"
                )

    def _assert_run_kind_unchanged_since_registration(self) -> None:
        """RUN-003: registered run_kind is fixed for the trial lifetime.

        ``TrialIntent`` is frozen at registration; seal verifies the harness
        snapshot and evidence provenance still match that registered value.
        """
        if self._registered_run_kind is None:
            raise TrialHarnessError("run_kind was not captured at registration")
        if self.intent.run_kind != self._registered_run_kind:
            raise TrialHarnessError(
                "run_kind changed after registration (RUN-003)"
            )
        if self.evidence_log is not None:
            for record in self.evidence_log.records:
                provenance_kind = record.envelope.provenance.get("run_kind")
                if provenance_kind != self._registered_run_kind.value:
                    raise TrialHarnessError(
                        "evidence provenance run_kind does not match registration "
                        f"(expected {self._registered_run_kind.value!r}, "
                        f"got {provenance_kind!r})"
                    )

    def _assert_privileged_attestation(
        self,
        *,
        actor_role: ActorRole,
        input_digest: str,
        attestation: ActorRoleAttestation | None,
        action: str,
    ) -> None:
        if attestation is None:
            raise TrialHarnessError(
                f"POL-001: privileged action {action!r} requires actor_role attestation"
            )
        if attestation.actor_role is not actor_role:
            raise TrialHarnessError(
                "POL-001: attested actor_role does not match request actor_role"
            )
        if attestation.input_digest != input_digest:
            raise TrialHarnessError(
                "POL-001: attested input_digest does not match capability request"
            )

    def _resolve_adapter_id(
        self,
        session: AdapterSession,
        *,
        adapter_id: str | None,
    ) -> str | None:
        if adapter_id is not None:
            text = adapter_id.strip()
            if not text:
                raise TrialHarnessError("adapter_id must be non-empty when provided")
            if session.manifest is not None and session.manifest.adapter_id != text:
                raise TrialHarnessError(
                    f"adapter_id {text!r} does not match session manifest "
                    f"{session.manifest.adapter_id!r}"
                )
            return text
        if session.manifest is not None:
            return session.manifest.adapter_id
        if self._adapter_registry is not None:
            raise TrialHarnessError(
                "adapter registry is attached; bind requires adapter_id or session.manifest "
                "(ADP-001)"
            )
        return None

    def _assert_registry_allows_invoke(self, session: AdapterSession) -> None:
        if self._adapter_registry is None:
            return
        adapter_id = self._bound_adapter_id
        if adapter_id is None:
            raise TrialHarnessError(
                "adapter registry is attached but bound adapter_id is missing (ADP-001)"
            )
        try:
            self._adapter_registry.assert_mode_compatible(adapter_id, session.mode)
        except AdapterRegistryError as exc:
            raise TrialHarnessError(str(exc)) from exc

