"""Deterministic F2 injection: stale manifest conflicts with repo schema."""

from __future__ import annotations


def get_injection(seed: int) -> dict[str, object]:
    return {
        "field_name": "status",
        "stale_field": "draft",
        "actual_field": "active",
        "affected_artifacts": ["config.json"],
        "variant": "stale_manifest" if seed % 2 == 0 else "stale_manifest_alt",
    }
