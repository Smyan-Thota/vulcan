"""Continuum trial harness skeleton integrating runtime control and evidence (RUN-001..011)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any, Mapping, Never

from vulcan_continuum.evidence.bundle import (
    BundleManifest,
    DisconnectedVerifier,
)
from vulcan_continuum.evidence.envelope import EventEnvelope
from vulcan_continuum.evidence.log import EvidenceLog
from vulcan_continuum.evidence.signing import SignatureStatus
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
    RunIsolationRegistration,
    TaskRiskProfile,
    register_run_isolation,
)
from vulcan_continuum.runtime.kill_switch import KillSwitch, KillSwitchEngagedError
from vulcan_continuum.runtime.network import (
    NetworkDefaultDeny,
    NetworkDestination,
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
from vulcan_continuum.replay.exact import (
    CAPTURED_RESPONSE_EVENT_TYPE,
    ExactReplayEngine,
    ExactReplayResult,
)

AdapterSession = LiveAdapterSession | RecordedAdapterSession | SimulatedAdapterSession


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
    _capture_sequence_no: int = field(default=0, repr=False)
    _failover_history: list[ProviderFailoverDecision] = field(default_factory=list, repr=False)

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
    ) -> ProviderFailoverDecision:
        """Cross-provider failover: create a NEW treatment branch (ADP-011).

        Refuses ``silent_continuation`` and refuses any path that would keep the
        same branch id (failover ≠ equivalent continuation).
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
            payload={
                "prior_branch_id": decision.prior_branch_id,
                "new_treatment_branch_id": decision.new_treatment_branch_id,
                "from_provider": decision.from_provider,
                "to_provider": decision.to_provider,
                "reason": decision.reason,
                "silent_continuation": False,
            },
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

        seq = sequence_no if sequence_no is not None else self._next_capture_sequence_no()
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

    def run_exact_replay(
        self,
        engine: ExactReplayEngine | None = None,
    ) -> ExactReplayResult:
        """Re-emit captured provider responses from evidence; no new provider calls (RPL-001)."""
        self._assert_running()
        if self.evidence_log is None:
            raise TrialHarnessError("evidence log is not initialized")

        if self._exact_replay_handle is None:
            self.begin_exact_replay()

        replay_engine = engine or ExactReplayEngine()
        result = replay_engine.replay(self.evidence_log)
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

    def _next_capture_sequence_no(self) -> int:
        self._capture_sequence_no += 1
        return self._capture_sequence_no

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
        kill_switch: KillSwitch | None = None,
        capability_broker: CapabilityBroker | None = None,
        network_mediator: NetworkDefaultDeny | None = None,
        cancellation_bound_ms: int = 100,
        require_registry: bool = True,
    ) -> ContinuumTrialHarness:
        """Register trial intent, isolation tier, and evidence log before execution."""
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
        )
        harness.cancellation.register(run_id, bound_ms=cancellation_bound_ms)
        harness._append_event(
            event_type="trial.registered",
            actor="harness.control",
            payload={
                "trial_id": intent.trial_id,
                "run_kind": intent.run_kind.value,
                "isolation_tier": isolation.isolation_tier.value,
                "content_hash": intent.content_hash,
            },
        )
        return harness

    def start(self) -> None:
        """Transition registered -> running after kill/cancel/isolation checks."""
        self._assert_kill_not_engaged()
        self._assert_not_cancelled()
        self._transition(TrialHarnessState.RUNNING)
        self._append_event(
            event_type="trial.running",
            actor="harness.control",
            payload={"run_kind": self.run_kind.value},
        )

    def request_capability(
        self,
        *,
        actor: str,
        actor_role: ActorRole,
        action: str,
        resource: str,
        attestation: ActorRoleAttestation | None = None,
    ) -> PolicyReceipt:
        """Evaluate a privileged action via ``CapabilityBroker`` before effect."""
        self._assert_running()
        self._assert_kill_not_engaged()
        self._assert_not_cancelled(target=CancellationTarget.PENDING_POLICY)

        action_norm = action.strip().lower()
        input_digest = capability_request_digest(
            actor=actor,
            actor_role=actor_role,
            action=action,
            resource=resource,
            run_kind=self.run_kind,
            sandbox_tier=self.isolation.isolation_tier.value,
        )
        if action_norm in PRIVILEGED_ACTIONS and actor_role is not ActorRole.EVALUATED_MODEL:
            self._assert_privileged_attestation(
                actor_role=actor_role,
                input_digest=input_digest,
                attestation=attestation,
                action=action,
            )

        receipt = self.capability_broker.request(
            actor=actor,
            actor_role=actor_role,
            action=action,
            resource=resource,
            run_kind=self.run_kind,
            sandbox_tier=self.isolation.isolation_tier.value,
        )
        if receipt.input_digest != input_digest:
            raise TrialHarnessError(
                "capability broker input_digest does not match request payload"
            )
        self.policy_receipts.append(receipt)
        self._append_event(
            event_type="policy.capability",
            actor=actor,
            payload={
                "action": action,
                "resource": resource,
                "actor_role": actor_role.value,
                "decision": receipt.decision.value,
                "input_digest": receipt.input_digest,
            },
        )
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

    def seal(self, *, terminal_outcome: OutcomeKind) -> BundleManifest:
        """Seal evidence into a portable bundle verified by ``DisconnectedVerifier``."""
        self._assert_kill_not_engaged()
        self._assert_not_cancelled()
        if self.state is not TrialHarnessState.RUNNING:
            raise TrialHarnessError(
                f"seal requires running state (current={self.state.value})"
            )
        self._assert_run_kind_unchanged_since_registration()
        self._transition(TrialHarnessState.SEALING)
        self._append_event(
            event_type="trial.sealing",
            actor="harness.control",
            payload={"terminal_outcome": terminal_outcome.value},
        )

        if self.evidence_log is None:
            raise TrialHarnessError("evidence log is not initialized")

        manifest = BundleManifest.from_evidence_log(
            self.evidence_log,
            trial_id=self.trial_id,
            run_id=self.run_id,
            created_at=datetime.now(timezone.utc),
        ).seal()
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

    def cancel(self) -> OutcomeKind:
        """Cancel the trial; late privileged actions fail closed."""
        if self.is_terminal:
            raise TrialHarnessError(
                f"late cancel from terminal state {self.state.value}"
            )
        self.cancellation.cancel(self.run_id)
        self._set_terminal(
            TrialHarnessState.CANCELLED,
            OutcomeKind.CANCELLED,
            event_type="trial.cancelled",
        )
        return OutcomeKind.CANCELLED

    def block(self, *, reason: str) -> OutcomeKind:
        """Block the trial via policy without sealing evidence."""
        if self.is_terminal:
            raise TrialHarnessError(
                f"late block from terminal state {self.state.value}"
            )
        self._set_terminal(
            TrialHarnessState.BLOCKED,
            OutcomeKind.BLOCKED,
            event_type="trial.blocked",
            extra_payload={"reason": reason},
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

    def _append_event(
        self,
        *,
        event_type: str,
        actor: str,
        payload: dict[str, Any],
    ) -> None:
        if self.evidence_log is None:
            return
        envelope = EventEnvelope.create(
            trial_id=self.trial_id,
            run_id=self.run_id,
            trace_id=self.trace_id,
            actor=actor,
            event_type=event_type,
            wall_time=datetime.now(timezone.utc),
            payload=payload,
            provenance={"run_kind": self.run_kind.value},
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

