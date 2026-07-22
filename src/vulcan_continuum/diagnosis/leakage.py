"""Mechanical label-leakage exclusion for detector inputs (DGN-006)."""

from __future__ import annotations

from copy import deepcopy
from typing import Any, Mapping

# Keys that must never reach a detector. Fail closed on any match at any depth.
LEAKAGE_BANNED_KEYS: frozenset[str] = frozenset(
    {
        # Fixture / label identity
        "fixture_id",
        "fixture_name",
        "injected_label",
        "injected_labels",
        "ground_truth_label",
        "true_label",
        # Oracle / post-treatment outcomes
        "oracle_result",
        "oracle_results",
        "oracle_output",
        "oracle_outputs",
        "treatment_outcome",
        "treatment_arm_result",
        "effect_size",
        "uplift",
        "p_value",
        "repair_success_rate",
        "observed_uplift",
        # Future / unavailable-at-decision-time information
        "future_event",
        "future_events",
        "post_treatment",
        "post_treatment_info",
        "post_treatment_outcome",
    }
)


class LabelLeakageError(ValueError):
    """Raised when detector input contains banned label-leakage keys (DGN-006)."""

    def __init__(self, message: str, *, key: str, path: str) -> None:
        super().__init__(message)
        self.key = key
        self.path = path


def _walk_banned(value: Any, *, path: str) -> None:
    if isinstance(value, Mapping):
        for key, child in value.items():
            key_str = str(key)
            child_path = f"{path}.{key_str}" if path else key_str
            if key_str in LEAKAGE_BANNED_KEYS:
                raise LabelLeakageError(
                    f"DGN-006 label leakage: banned key {key_str!r} at {child_path}",
                    key=key_str,
                    path=child_path,
                )
            _walk_banned(child, path=child_path)
    elif isinstance(value, (list, tuple)):
        for index, child in enumerate(value):
            _walk_banned(child, path=f"{path}[{index}]")


def assert_no_label_leakage(payload: Mapping[str, Any] | dict[str, Any]) -> None:
    """Fail closed if any banned leakage key appears at any JSON depth."""
    if not isinstance(payload, Mapping):
        raise TypeError("detector input must be a mapping")
    _walk_banned(payload, path="")


def sanitize_detector_input(payload: Mapping[str, Any] | dict[str, Any]) -> dict[str, Any]:
    """Return a deep copy after asserting no label leakage (DGN-006).

    Does not strip banned keys silently — presence is a hard failure.
    """
    assert_no_label_leakage(payload)
    return deepcopy(dict(payload))


def _mapping_from_event(event: Any) -> Mapping[str, Any] | None:
    if isinstance(event, Mapping):
        return event
    model_dump = getattr(event, "model_dump", None)
    if callable(model_dump):
        dumped = model_dump()
        if isinstance(dumped, Mapping):
            return dumped
    obj_dict = getattr(event, "__dict__", None)
    if isinstance(obj_dict, Mapping):
        return obj_dict
    return None


def assert_no_label_leakage_event(event: Any) -> None:
    """Fail closed on banned keys in one evidence event (mapping or object) (DGN-006)."""
    for name in LEAKAGE_BANNED_KEYS:
        if hasattr(event, name):
            raise LabelLeakageError(
                f"DGN-006 label leakage: banned attribute {name!r} on event object",
                key=name,
                path=name,
            )
    mapping = _mapping_from_event(event)
    if mapping is not None:
        assert_no_label_leakage(mapping)
