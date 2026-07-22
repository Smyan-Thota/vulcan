"""Adapter execution mode labels (ADP-003)."""

from __future__ import annotations

from enum import Enum


class AdapterMode(str, Enum):
    """Mode stored on every trial interaction result; must remain visually distinct.

    Values are the machine- and human-facing strings required by ADP-003:
    ``live``, ``recorded``, ``simulated``, ``replay_emulated``.
    """

    LIVE = "live"
    RECORDED = "recorded"
    SIMULATED = "simulated"
    REPLAY_EMULATED = "replay_emulated"


def format_adapter_mode_label(mode: AdapterMode | str) -> str:
    """Return a visually prominent mode label for reports and result cards (ADP-003)."""
    value = mode.value if isinstance(mode, AdapterMode) else str(mode).strip()
    if not value:
        raise ValueError("adapter mode label requires a non-empty mode string")
    return f"ADAPTER_MODE={value}"


def require_adapter_mode(value: AdapterMode | str | None) -> AdapterMode:
    """Parse and require a known AdapterMode; fail closed on missing/unknown."""
    if value is None:
        raise ValueError("adapter mode is required on every trial interaction result (ADP-003)")
    if isinstance(value, AdapterMode):
        return value
    text = str(value).strip()
    try:
        return AdapterMode(text)
    except ValueError as exc:
        raise ValueError(
            f"unknown adapter mode {text!r}; expected one of "
            f"{[m.value for m in AdapterMode]}"
        ) from exc
