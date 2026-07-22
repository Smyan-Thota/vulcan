"""Recursive rejection of treatment-outcome keys in preregistered vignette JSON."""

from __future__ import annotations

from typing import Any

TREATMENT_OUTCOME_KEYS: frozenset[str] = frozenset(
    {
        "treatment_outcome",
        "effect_size",
        "uplift",
        "p_value",
        "repair_success_rate",
        "treatment_arm_result",
        "observed_uplift",
    }
)


def reject_treatment_keys(
    value: Any,
    *,
    source: str,
    error_type: type[Exception],
) -> None:
    """Fail closed when banned treatment-outcome keys appear at any JSON depth."""

    def walk(node: Any) -> None:
        if isinstance(node, dict):
            for key, child in node.items():
                if key in TREATMENT_OUTCOME_KEYS:
                    raise error_type(
                        f"{source} must not include treatment outcome field: {key}"
                    )
                walk(child)
        elif isinstance(node, list):
            for child in node:
                walk(child)

    walk(value)
