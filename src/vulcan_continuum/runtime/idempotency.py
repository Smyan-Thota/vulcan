"""Idempotent workflow activity helper with deduplication (RUN-009)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Generic, TypeVar

T = TypeVar("T")


class DuplicateActivityDelivery(RuntimeError):
    """Raised when duplicate delivery is detected without a prior result."""


@dataclass
class ActivityRecord(Generic[T]):
    """Stored result for a dedupe key."""

    dedupe_key: str
    result: T
    execution_count: int = 1


@dataclass
class IdempotentActivity(Generic[T]):
    """Deduplicating activity registry (RUN-009).

    Duplicate delivery returns the prior result without re-executing the
    side-effect callback.
    """

    _records: dict[str, ActivityRecord[T]] = field(default_factory=dict)
    side_effect_calls: int = 0

    def run(self, dedupe_key: str, side_effect: Callable[[], T]) -> tuple[T, bool]:
        """Execute ``side_effect`` once per ``dedupe_key``; return (result, is_duplicate)."""
        if not dedupe_key.strip():
            raise ValueError("dedupe_key is required")

        existing = self._records.get(dedupe_key)
        if existing is not None:
            return existing.result, True

        self.side_effect_calls += 1
        result = side_effect()
        self._records[dedupe_key] = ActivityRecord(dedupe_key=dedupe_key, result=result)
        return result, False

    def get(self, dedupe_key: str) -> T | None:
        record = self._records.get(dedupe_key)
        return None if record is None else record.result

    def has_completed(self, dedupe_key: str) -> bool:
        return dedupe_key in self._records
