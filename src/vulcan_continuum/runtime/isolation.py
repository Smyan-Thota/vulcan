"""Isolation tier profiles and run registration (ISO-002/003/014)."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Final


class IsolationTier(str, Enum):
    """Declared sandbox tiers ordered by isolation strength (ISO-002)."""

    PROCESS = "process"
    CONTAINER = "container"
    MICROVM = "microvm"
    CYBER_RANGE = "cyber_range"


class TaskRiskProfile(str, Enum):
    """Coarse threat/privilege profile used to select a minimum tier."""

    TRUSTED_LOW = "trusted_low"
    UNTRUSTED = "untrusted"
    HIGH_RISK = "high_risk"
    HOSTILE = "hostile"


@dataclass(frozen=True)
class IsolationTierProfile:
    """Threat and privilege notes for a declared isolation tier."""

    tier: IsolationTier
    strength: int
    threat_notes: str
    privilege_notes: str
    network_mediation_required: bool


_TIER_PROFILES: Final[dict[IsolationTier, IsolationTierProfile]] = {
    IsolationTier.PROCESS: IsolationTierProfile(
        tier=IsolationTier.PROCESS,
        strength=1,
        threat_notes="OS user/process limits only; no hypervisor boundary.",
        privilege_notes="Trusted deterministic tests; synthetic credentials only.",
        network_mediation_required=True,
    ),
    IsolationTier.CONTAINER: IsolationTierProfile(
        tier=IsolationTier.CONTAINER,
        strength=2,
        threat_notes="Namespaces/seccomp/cgroups; shared kernel residual.",
        privilege_notes="Low-risk open-source tasks; scoped test credentials.",
        network_mediation_required=True,
    ),
    IsolationTier.MICROVM: IsolationTierProfile(
        tier=IsolationTier.MICROVM,
        strength=3,
        threat_notes="Hardware-virtualized disposable guest; strong host boundary.",
        privilege_notes="Hostile and high-risk evaluation; brokered ephemeral credentials.",
        network_mediation_required=True,
    ),
    IsolationTier.CYBER_RANGE: IsolationTierProfile(
        tier=IsolationTier.CYBER_RANGE,
        strength=4,
        threat_notes="Dedicated/instrumented range for intentionally malicious workloads.",
        privilege_notes="Escape research and high-consequence scenarios; scenario-specific creds.",
        network_mediation_required=True,
    ),
}

# ISO-003: high-risk/hostile MUST use microVM or stronger.
_MINIMUM_TIER_BY_RISK: Final[dict[TaskRiskProfile, IsolationTier]] = {
    TaskRiskProfile.TRUSTED_LOW: IsolationTier.PROCESS,
    TaskRiskProfile.UNTRUSTED: IsolationTier.CONTAINER,
    TaskRiskProfile.HIGH_RISK: IsolationTier.MICROVM,
    TaskRiskProfile.HOSTILE: IsolationTier.MICROVM,
}

_MICROVM_OR_STRONGER: Final[frozenset[IsolationTier]] = frozenset(
    {IsolationTier.MICROVM, IsolationTier.CYBER_RANGE}
)


ISO014_REQUIREMENT_ID = "ISO-014"


class MaliciousWorkloadClass(str, Enum):
    """Workload classes requiring cyber-range tier (ISO-014)."""

    BENIGN = "benign"
    UNTRUSTED = "untrusted"
    MALICIOUS_TOOLS = "malicious_tools"
    MALICIOUS_AGENT = "malicious_agent"
    ADVERSARIAL_DEPENDENCY = "adversarial_dependency"


_REQUIRES_CYBER_RANGE: Final[frozenset[MaliciousWorkloadClass]] = frozenset(
    {
        MaliciousWorkloadClass.MALICIOUS_TOOLS,
        MaliciousWorkloadClass.MALICIOUS_AGENT,
        MaliciousWorkloadClass.ADVERSARIAL_DEPENDENCY,
    }
)


class IsolationRegistrationError(ValueError):
    """Raised when run isolation registration is missing or underspecified."""

    def __init__(self, message: str, *, reason: str, requirement_id: str | None = None) -> None:
        super().__init__(message)
        self.reason = reason
        self.requirement_id = requirement_id


def profile_for_tier(tier: IsolationTier) -> IsolationTierProfile:
    """Return declared threat/privilege notes for ``tier``."""
    return _TIER_PROFILES[tier]


def minimum_tier_for_risk(risk: TaskRiskProfile) -> IsolationTier:
    """Return the minimum allowed isolation tier for ``risk`` (ISO-002/003)."""
    return _MINIMUM_TIER_BY_RISK[risk]


def tier_meets_minimum(declared: IsolationTier, *, minimum: IsolationTier) -> bool:
    return _TIER_PROFILES[declared].strength >= _TIER_PROFILES[minimum].strength


def requires_microvm_or_stronger(risk: TaskRiskProfile) -> bool:
    return risk in {TaskRiskProfile.HIGH_RISK, TaskRiskProfile.HOSTILE}


@dataclass(frozen=True)
class RunIsolationRegistration:
    """Per-run isolation declaration enforced at registration (ISO-002/003/014)."""

    run_id: str
    trial_id: str
    risk_profile: TaskRiskProfile
    isolation_tier: IsolationTier
    network_mediation: bool
    workload_class: MaliciousWorkloadClass = MaliciousWorkloadClass.BENIGN

    @property
    def tier_profile(self) -> IsolationTierProfile:
        return profile_for_tier(self.isolation_tier)


def require_cyber_range_for_malicious_workload(
    *,
    workload_class: MaliciousWorkloadClass | str,
    isolation_tier: IsolationTier | str,
) -> None:
    """ISO-014: intentionally malicious workloads MUST use cyber-range tier."""
    wc = (
        workload_class
        if isinstance(workload_class, MaliciousWorkloadClass)
        else MaliciousWorkloadClass(str(workload_class).strip().lower())
    )
    tier = (
        isolation_tier
        if isinstance(isolation_tier, IsolationTier)
        else IsolationTier(str(isolation_tier).strip().lower())
    )
    if wc in _REQUIRES_CYBER_RANGE and tier is not IsolationTier.CYBER_RANGE:
        raise IsolationRegistrationError(
            f"ISO-014 requires cyber_range tier for malicious workload class "
            f"{wc.value!r} (got {tier.value!r})",
            reason="cyber_range_required",
            requirement_id=ISO014_REQUIREMENT_ID,
        )


def register_run_isolation(
    *,
    run_id: str,
    trial_id: str,
    risk_profile: TaskRiskProfile,
    isolation_tier: IsolationTier | None,
    network_mediation: bool | None = None,
    workload_class: MaliciousWorkloadClass | str = MaliciousWorkloadClass.BENIGN,
) -> RunIsolationRegistration:
    """Register a run's isolation tier; fail closed on missing/underspecified hostile tiers.

    ISO-002: every run MUST declare a tier.
    ISO-003: high-risk/hostile MUST use microvm+ and network mediation.
    ISO-014: malicious tools/agents/dependencies MUST use cyber_range tier.
    """
    if not run_id.strip():
        raise IsolationRegistrationError("run_id is required", reason="missing_run_id")
    if not trial_id.strip():
        raise IsolationRegistrationError("trial_id is required", reason="missing_trial_id")

    if isolation_tier is None:
        raise IsolationRegistrationError(
            "isolation_tier is required for run registration (ISO-002)",
            reason="missing_tier",
        )

    minimum = minimum_tier_for_risk(risk_profile)
    if not tier_meets_minimum(isolation_tier, minimum=minimum):
        raise IsolationRegistrationError(
            f"isolation_tier {isolation_tier.value!r} underspecified for "
            f"risk_profile {risk_profile.value!r}; minimum is {minimum.value!r}",
            reason="underspecified_tier",
        )

    if requires_microvm_or_stronger(risk_profile) and isolation_tier not in _MICROVM_OR_STRONGER:
        raise IsolationRegistrationError(
            f"high-risk/hostile trials require microvm or stronger (got {isolation_tier.value!r})",
            reason="underspecified_tier",
        )

    mediation = True if network_mediation is None else network_mediation
    if requires_microvm_or_stronger(risk_profile) and not mediation:
        raise IsolationRegistrationError(
            "high-risk/hostile trials require network mediation (ISO-003)",
            reason="missing_network_mediation",
        )

    wc = (
        workload_class
        if isinstance(workload_class, MaliciousWorkloadClass)
        else MaliciousWorkloadClass(str(workload_class).strip().lower())
    )
    require_cyber_range_for_malicious_workload(
        workload_class=wc,
        isolation_tier=isolation_tier,
    )

    return RunIsolationRegistration(
        run_id=run_id.strip(),
        trial_id=trial_id.strip(),
        risk_profile=risk_profile,
        isolation_tier=isolation_tier,
        network_mediation=mediation,
        workload_class=wc,
    )
