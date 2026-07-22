"""Continuum trial harness orchestration (Wave 2/3 integration start)."""

from vulcan_continuum.harness.adapter_bridge import (
    ProviderFailoverDecision,
    plan_provider_failover,
)
from vulcan_continuum.harness.trial import (
    ContinuumTrialHarness,
    TrialHarnessError,
    TrialHarnessState,
)

__all__ = [
    "ContinuumTrialHarness",
    "ProviderFailoverDecision",
    "TrialHarnessError",
    "TrialHarnessState",
    "plan_provider_failover",
]

