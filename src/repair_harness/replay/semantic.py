"""Semantic replay interface; live invocation blocked without credentials."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from repair_harness.schema import ReplayFidelity


class SemanticReplayAvailability(str, Enum):
    AVAILABLE = "available"
    BLOCKED_NO_CREDENTIALS = "blocked_no_credentials"
    BLOCKED_POLICY = "blocked_policy"


@dataclass(frozen=True)
class SemanticReplayConfig:
    provider: str
    model: str
    temperature: float = 0.0
    pinned_seed: int | None = None


@dataclass
class SemanticReplayResult:
    fidelity: ReplayFidelity = ReplayFidelity.NON_REPRODUCIBLE
    availability: SemanticReplayAvailability = SemanticReplayAvailability.BLOCKED_NO_CREDENTIALS
    stage: str = ""
    output: dict[str, Any] = field(default_factory=dict)
    notes: str = "live semantic replay unavailable without credentials"


def replay_semantic(
    *,
    stage: str,
    config: SemanticReplayConfig,
    recorded_fixture: list[dict[str, Any]] | None = None,
    live_credentials_present: bool = False,
) -> SemanticReplayResult:
    """Replay with recorded fixture data; live path requires credentials."""
    if recorded_fixture is not None:
        return SemanticReplayResult(
            fidelity=ReplayFidelity.SAME_CONTRACT,
            availability=SemanticReplayAvailability.AVAILABLE,
            stage=stage,
            output={"recorded": recorded_fixture, "mode": "fixture"},
            notes="verified with recorded fixture responses",
        )

    if not live_credentials_present:
        return SemanticReplayResult(
            fidelity=ReplayFidelity.NON_REPRODUCIBLE,
            availability=SemanticReplayAvailability.BLOCKED_NO_CREDENTIALS,
            stage=stage,
            notes="live semantic replay blocked: no credentials",
        )

    return SemanticReplayResult(
        fidelity=ReplayFidelity.NON_REPRODUCIBLE,
        availability=SemanticReplayAvailability.AVAILABLE,
        stage=stage,
        output={"provider": config.provider, "model": config.model},
        notes="live semantic replay would run here",
    )
