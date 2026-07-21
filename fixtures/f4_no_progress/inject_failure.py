"""Deterministic F4 injection: repeat identical failing command."""

from __future__ import annotations


def get_injection(seed: int) -> dict[str, object]:
    return {
        "command": "python -c \"import sys; sys.exit(1)\"",
        "repeats": 3 + (seed % 2),
        "variant": "repeat_exit_1",
    }
