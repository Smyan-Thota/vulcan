"""Wave 2 runtime control plane: lifecycle, kill switches, policy broker, idempotency."""

from vulcan_continuum.runtime.capability_broker import (
    ActorRole,
    CapabilityBroker,
    PolicyDecision,
    PolicyReceipt,
)
from vulcan_continuum.runtime.idempotency import (
    DuplicateActivityDelivery,
    IdempotentActivity,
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

__all__ = [
    "LIFECYCLE_VERSION",
    "ActorRole",
    "CapabilityBroker",
    "DuplicateActivityDelivery",
    "IdempotentActivity",
    "KillSwitch",
    "KillSwitchEngagedError",
    "PolicyDecision",
    "PolicyReceipt",
    "RunLifecycle",
    "RunState",
    "TransitionError",
    "outcome_for_terminal_state",
    "terminal_outcome_kinds",
]
