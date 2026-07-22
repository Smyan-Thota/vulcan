"""Wave 2 runtime control plane: lifecycle, kill switches, policy broker, idempotency."""

from vulcan_continuum.runtime.attestation import (
    ActorRoleAttestation,
    ActorRoleAttestationError,
    attest_actor_role,
)
from vulcan_continuum.runtime.cancellation import (
    CancellationError,
    CancellationRegistry,
    CancellationTarget,
    CancellationToken,
)
from vulcan_continuum.runtime.capability_broker import (
    ActorRole,
    CapabilityBroker,
    PolicyDecision,
    PolicyReceipt,
    PRIVILEGED_ACTIONS,
    capability_request_digest,
)
from vulcan_continuum.runtime.idempotency import (
    DuplicateActivityDelivery,
    IdempotentActivity,
)
from vulcan_continuum.runtime.isolation import (
    IsolationRegistrationError,
    IsolationTier,
    IsolationTierProfile,
    RunIsolationRegistration,
    TaskRiskProfile,
    minimum_tier_for_risk,
    profile_for_tier,
    register_run_isolation,
)
from vulcan_continuum.runtime.kill_switch import (
    KillSwitch,
    KillSwitchEngagedError,
)
from vulcan_continuum.runtime.lifecycle import (
    LIFECYCLE_VERSION,
    RunLifecycle,
    RunState,
    TransitionError,
    outcome_for_terminal_state,
    terminal_outcome_kinds,
)
from vulcan_continuum.runtime.network import (
    NetworkDefaultDeny,
    NetworkDestination,
)
from vulcan_continuum.runtime.sandbox_boundary import (
    SANDBOX_BOUNDARY_ATTACHED_EVENT,
    SANDBOX_BOUNDARY_COMPARE_EVENT,
    SandboxBoundaryRuntimeError,
    SandboxIsolationContext,
    assert_boundary_not_worker_only,
    attach_sandbox_boundary_observer,
    boundary_attachment_payload,
    emit_boundary_attachment_event,
    emit_boundary_vs_worker_event,
    emit_side_effect_observed_event,
)

__all__ = [
    "LIFECYCLE_VERSION",
    "ActorRole",
    "ActorRoleAttestation",
    "ActorRoleAttestationError",
    "CancellationError",
    "CancellationRegistry",
    "CancellationTarget",
    "CancellationToken",
    "CapabilityBroker",
    "DuplicateActivityDelivery",
    "IdempotentActivity",
    "IsolationRegistrationError",
    "IsolationTier",
    "IsolationTierProfile",
    "KillSwitch",
    "KillSwitchEngagedError",
    "NetworkDefaultDeny",
    "NetworkDestination",
    "PolicyDecision",
    "PolicyReceipt",
    "PRIVILEGED_ACTIONS",
    "RunIsolationRegistration",
    "RunLifecycle",
    "RunState",
    "SANDBOX_BOUNDARY_ATTACHED_EVENT",
    "SANDBOX_BOUNDARY_COMPARE_EVENT",
    "SandboxBoundaryRuntimeError",
    "SandboxIsolationContext",
    "TaskRiskProfile",
    "TransitionError",
    "attest_actor_role",
    "capability_request_digest",
    "minimum_tier_for_risk",
    "outcome_for_terminal_state",
    "profile_for_tier",
    "register_run_isolation",
    "assert_boundary_not_worker_only",
    "attach_sandbox_boundary_observer",
    "boundary_attachment_payload",
    "emit_boundary_attachment_event",
    "emit_boundary_vs_worker_event",
    "emit_side_effect_observed_event",
    "terminal_outcome_kinds",
]
