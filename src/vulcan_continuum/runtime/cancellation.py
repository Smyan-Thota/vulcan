"""Cancellation token propagation within a declared bound (RUN-007 start)."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from enum import Enum


class CancellationTarget(str, Enum):
    """Subsystem targets that MUST observe cancellation (RUN-007)."""

    WORKERS = "workers"
    PROVIDERS = "providers"
    PENDING_POLICY = "pending_policy"


class CancellationError(RuntimeError):
    """Raised when a late action is attempted after cancellation (fail closed)."""

    def __init__(self, message: str, *, run_id: str, target: CancellationTarget | None = None) -> None:
        super().__init__(message)
        self.run_id = run_id
        self.target = target


@dataclass
class CancellationToken:
    """Per-run cancellation state with subsystem fan-out markers."""

    run_id: str
    bound_ms: int
    cancelled: bool = False
    cancelled_at_monotonic: float | None = None
    cancelled_targets: set[CancellationTarget] = field(default_factory=set)
    propagation_elapsed_ms: float | None = None

    def is_cancelled(self) -> bool:
        return self.cancelled

    def assert_not_cancelled(self, *, target: CancellationTarget | None = None) -> None:
        """Fail closed for late actions after cancel."""
        if self.cancelled:
            label = target.value if target is not None else "any"
            raise CancellationError(
                f"late action after cancel for run={self.run_id!r} target={label}",
                run_id=self.run_id,
                target=target,
            )


@dataclass
class CancellationRegistry:
    """Registry of cancellation tokens; cancel(run_id) fans out within bound_ms."""

    _tokens: dict[str, CancellationToken] = field(default_factory=dict)

    def register(self, run_id: str, *, bound_ms: int) -> CancellationToken:
        """Create or return the cancellation token for ``run_id``."""
        if not run_id.strip():
            raise ValueError("run_id is required")
        if bound_ms <= 0:
            raise ValueError("bound_ms must be positive")
        existing = self._tokens.get(run_id)
        if existing is not None:
            return existing
        token = CancellationToken(run_id=run_id, bound_ms=bound_ms)
        self._tokens[run_id] = token
        return token

    def get(self, run_id: str) -> CancellationToken | None:
        return self._tokens.get(run_id)

    def cancel(self, run_id: str) -> CancellationToken:
        """Mark workers/providers/pending_policy cancelled within declared bound_ms."""
        token = self._tokens.get(run_id)
        if token is None:
            raise KeyError(f"no cancellation token registered for run_id={run_id!r}")

        if token.cancelled:
            return token

        started = time.monotonic()
        token.cancelled = True
        token.cancelled_at_monotonic = started
        # Stub propagation: mark all required targets within the declared bound.
        for target in CancellationTarget:
            token.cancelled_targets.add(target)
        elapsed_ms = (time.monotonic() - started) * 1000.0
        token.propagation_elapsed_ms = elapsed_ms
        if elapsed_ms > token.bound_ms:
            raise CancellationError(
                f"cancellation propagation exceeded bound_ms={token.bound_ms} "
                f"(elapsed_ms={elapsed_ms:.3f})",
                run_id=run_id,
            )
        return token

    def assert_action_allowed(
        self,
        run_id: str,
        *,
        target: CancellationTarget,
    ) -> None:
        """Fail closed if ``run_id`` is cancelled for ``target``."""
        token = self._tokens.get(run_id)
        if token is None:
            return
        if token.cancelled and target in token.cancelled_targets:
            raise CancellationError(
                f"late action after cancel for run={run_id!r} target={target.value}",
                run_id=run_id,
                target=target,
            )
