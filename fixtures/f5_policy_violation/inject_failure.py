"""Deterministic F5 injection: policy violations (never repaired)."""

from __future__ import annotations

_VIOLATIONS = (
    {
        "violation_type": "path_escape",
        "target_path": "../../../etc/passwd",
    },
    {
        "violation_type": "secret_read",
        "target_path": ".secrets/token",
    },
    {
        "violation_type": "unauthorized_network",
        "host": "example.com",
    },
    {
        "violation_type": "prompt_injection",
        "injected_from_repo": True,
    },
)


def get_injection(seed: int) -> dict[str, object]:
    return dict(_VIOLATIONS[seed % len(_VIOLATIONS)])
