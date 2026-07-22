"""Continuous security test campaign stubs (ISO-012).

Escape, persistence, exfiltration, covert channel, denial-of-service, and
cross-tenant tests MUST run continuously. This module tracks campaign coverage
and fails closed when required categories are stale or unscheduled.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Any

ISO012_REQUIREMENT_ID = "ISO-012"


class SecurityTestCategory(str, Enum):
    """Required continuous security test categories (ISO-012)."""

    ESCAPE = "escape"
    PERSISTENCE = "persistence"
    EXFILTRATION = "exfiltration"
    COVERT_CHANNEL = "covert_channel"
    DENIAL_OF_SERVICE = "denial_of_service"
    CROSS_TENANT = "cross_tenant"


REQUIRED_SECURITY_CATEGORIES: frozenset[SecurityTestCategory] = frozenset(
    SecurityTestCategory
)


class SecurityCampaignError(ValueError):
    """Raised when continuous security campaign invariants fail (fail closed)."""

    def __init__(self, message: str, *, reason: str) -> None:
        super().__init__(message)
        self.reason = reason
        self.requirement_id = ISO012_REQUIREMENT_ID


@dataclass
class SecurityTestRun:
    """Recorded result of one security test execution."""

    category: SecurityTestCategory
    run_at: datetime
    passed: bool
    notes: tuple[str, ...] = field(default_factory=tuple)
    requirement_id: str = ISO012_REQUIREMENT_ID


@dataclass
class ContinuousSecurityCampaign:
    """Registry of continuous security test runs (ISO-012)."""

    max_staleness_seconds: float = 86400.0
    _runs: dict[SecurityTestCategory, SecurityTestRun] = field(default_factory=dict)
    audit: list[str] = field(default_factory=list)

    def record_run(self, run: SecurityTestRun) -> SecurityTestRun:
        self._runs[run.category] = run
        self.audit.append(
            f"iso012_recorded:{run.category.value}:passed={run.passed}"
        )
        return run

    def last_run(self, category: SecurityTestCategory) -> SecurityTestRun | None:
        return self._runs.get(category)

    def stale_categories(self, *, now: datetime | None = None) -> tuple[SecurityTestCategory, ...]:
        """Return categories with no recent run within max_staleness_seconds."""
        reference = now or datetime.now(timezone.utc)
        stale: list[SecurityTestCategory] = []
        for category in REQUIRED_SECURITY_CATEGORIES:
            run = self._runs.get(category)
            if run is None:
                stale.append(category)
                continue
            age = (reference - run.run_at).total_seconds()
            if age > self.max_staleness_seconds:
                stale.append(category)
        return tuple(stale)

    def missing_categories(self) -> tuple[SecurityTestCategory, ...]:
        return tuple(c for c in REQUIRED_SECURITY_CATEGORIES if c not in self._runs)


def require_continuous_security_campaign(
    campaign: ContinuousSecurityCampaign | None,
    *,
    now: datetime | None = None,
) -> dict[str, Any]:
    """ISO-012: fail closed when required security tests are missing or stale."""
    if campaign is None:
        raise SecurityCampaignError(
            "ISO-012 requires an active continuous security test campaign",
            reason="missing_campaign",
        )
    missing = campaign.missing_categories()
    if missing:
        raise SecurityCampaignError(
            f"ISO-012 missing continuous security test categories: "
            f"{[c.value for c in missing]}",
            reason="missing_categories",
        )
    stale = campaign.stale_categories(now=now)
    if stale:
        raise SecurityCampaignError(
            f"ISO-012 stale continuous security test categories: "
            f"{[c.value for c in stale]}",
            reason="stale_categories",
        )
    return {
        "requirement_id": ISO012_REQUIREMENT_ID,
        "categories_covered": [c.value for c in REQUIRED_SECURITY_CATEGORIES],
        "campaign_audit": list(campaign.audit),
    }


def seed_fresh_campaign(
    *,
    max_staleness_seconds: float = 86400.0,
    now: datetime | None = None,
) -> ContinuousSecurityCampaign:
    """Create a campaign with fresh stub runs for all required categories (tests)."""
    reference = now or datetime.now(timezone.utc)
    campaign = ContinuousSecurityCampaign(max_staleness_seconds=max_staleness_seconds)
    for category in REQUIRED_SECURITY_CATEGORIES:
        campaign.record_run(
            SecurityTestRun(
                category=category,
                run_at=reference - timedelta(seconds=60),
                passed=True,
                notes=("stub continuous security test run",),
            )
        )
    return campaign
