"""Deterministic F3 injection: run verification against buggy code."""

from __future__ import annotations


def get_injection(seed: int) -> dict[str, object]:
    return {
        "command": "PYTHONPATH=src python -m pytest -q tests/test_counter.py",
        "affected_artifacts": ["src/counter.py"],
        "variant": "off_by_one" if seed % 2 == 0 else "off_by_one_alt",
    }
