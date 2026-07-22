"""Continuum trial harness skeleton integrating runtime control and evidence (RUN-001..011)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any

from vulcan_continuum.evidence.bundle import (
    BundleManifest,
    DisconnectedVerifier,
)
from vulcan_continuum.evidence.envelope import EventEnvelope
from vulcan_continuum.evidence.log import EvidenceLog
from vulcan_continuum.evidence.signing import SignatureStatus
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

    @property
    def trial_id(self) -> str:
        return self.intent.trial_id

    @property
    def run_kind(self) -> RunKind:
        return self.intent.run_kind

    @property
    def is_terminal(self) -> bool:
        return self.state in _TERMINAL_STATES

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
            _cancellation_bound_ms=cancellation_bound_ms,
            _registered_run_kind=intent.run_kind,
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
