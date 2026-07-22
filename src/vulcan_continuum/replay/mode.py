"""Replay mode labels; exact and semantic must not be conflated (RPL-001/003)."""

from __future__ import annotations

from enum import Enum


class ReplayMode(str, Enum):
    EXACT = "exact"
    SEMANTIC = "semantic"


def assert_exact_mode(mode: ReplayMode) -> None:
    """Fail closed when semantic replay is presented as exact (RPL-003)."""
    if mode is not ReplayMode.EXACT:
        raise TypeError(
            f"semantic replay cannot be cast to exact (mode={mode.value!r})"
        )
