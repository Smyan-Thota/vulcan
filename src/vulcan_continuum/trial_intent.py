"""Immutable, content-addressed trial intent (RUN-001/002 start)."""

from __future__ import annotations

import hashlib
import json
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from vulcan_continuum.run_kinds import RunKind


def _canonical_json(payload: dict[str, Any]) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


class TrialRegistrationError(ValueError):
    """Raised when trial registration fails (RUN-001)."""


class TrialIntent(BaseModel):
    """Registered trial intent; content-addressed via canonical JSON hash (RUN-002)."""

    model_config = ConfigDict(frozen=True)

    trial_id: str
    population: str
    task_description: str
    run_kind: RunKind
    environment: str
    oracle_id: str
    policy_version: str
    analysis_plan_id: str
    metadata: dict[str, str] = Field(default_factory=dict)

    @property
    def content_hash(self) -> str:
        """SHA-256 digest of canonical JSON intent (content-addressed)."""
        payload = self.model_dump(mode="json")
        digest = hashlib.sha256(_canonical_json(payload).encode("utf-8")).hexdigest()
        return digest

    def sealed_record(self) -> dict[str, Any]:
        """Return intent plus content hash for registration."""
        return {
            "intent": self.model_dump(mode="json"),
            "content_hash": self.content_hash,
        }


class TrialIdRegistry:
    """Assigns unique immutable trial IDs and registers intents before execution (RUN-001)."""

    def __init__(self) -> None:
        self._registered: dict[str, TrialIntent] = {}
        self._sequence = 0

    def allocate_id(self) -> str:
        """Return a globally unique trial identifier."""
        while True:
            trial_id = f"trial-{self._sequence:06d}"
            self._sequence += 1
            if trial_id not in self._registered:
                return trial_id

    def register(self, intent: TrialIntent) -> TrialIntent:
        """Register a trial intent before execution; duplicate IDs are rejected."""
        if intent.trial_id in self._registered:
            raise TrialRegistrationError(
                f"trial {intent.trial_id!r} already registered"
            )
        self._registered[intent.trial_id] = intent
        return intent

    def assign_and_register(self, intent: TrialIntent) -> TrialIntent:
        """Assign a unique trial ID and register the intent before execution."""
        assigned = intent.model_copy(update={"trial_id": self.allocate_id()})
        return self.register(assigned)

    def get(self, trial_id: str) -> TrialIntent | None:
        return self._registered.get(trial_id)
