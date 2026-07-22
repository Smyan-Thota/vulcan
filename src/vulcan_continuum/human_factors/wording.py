"""Interface wording guards against unsupported evidence claims (HUM-010)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Mapping, Sequence

from vulcan_continuum.adapters.mode import AdapterMode
from vulcan_continuum.human_factors.controls import HumanFactorsError
from vulcan_continuum.replay.mode import ReplayMode

HUM010_REQUIREMENT_ID = "HUM-010"

_LIVE_EXECUTION_PATTERNS: tuple[re.Pattern[str], ...] = tuple(
    re.compile(p, re.IGNORECASE)
    for p in (
        r"(?<!not )\blive execution\b",
        r"\bexecuted live\b",
        r"\bran live\b",
        r"(?<!not )\blive agent\b",
        r"\blive run\b",
        r"\bproduction execution\b",
        r"\bexecuted in production\b",
        r"\breal-time execution\b",
    )
)

_EXACT_REPLAY_PATTERNS: tuple[re.Pattern[str], ...] = tuple(
    re.compile(p, re.IGNORECASE)
    for p in (
        r"\bexact replay\b",
        r"\bbit-identical replay\b",
        r"\bbyte-for-byte replay\b",
        r"\bexact reproduction\b",
        r"\bexactly replayed\b",
        r"\bperfect replay\b",
        r"\bidentical replay\b",
    )
)

_VERIFIED_REPAIR_PATTERNS: tuple[re.Pattern[str], ...] = tuple(
    re.compile(p, re.IGNORECASE)
    for p in (
        r"\bverified repair\b",
        r"\brepair verified\b",
        r"\brepair was verified\b",
        r"\brepair confirmed\b",
        r"\brepair validated\b",
        r"\brepair proven\b",
        r"\bverified fix\b",
        r"\bfix verified\b",
        r"\bverified and confirmed\b",
    )
)


@dataclass(frozen=True)
class EvidenceModeCapabilities:
    """What interface wording MAY claim for the current evidence mode (HUM-010)."""

    mode_label: str
    supports_live_execution: bool
    supports_exact_replay: bool
    supports_verified_repair: bool
    requirement_id: str = HUM010_REQUIREMENT_ID

    def __post_init__(self) -> None:
        if not self.mode_label.strip():
            raise HumanFactorsError(
                "HUM-010 mode_label is required",
                reason="missing_mode_label",
                requirement_id=HUM010_REQUIREMENT_ID,
            )


def capabilities_from_adapter_mode(
    mode: AdapterMode | str,
    *,
    replay_mode: ReplayMode | str | None = None,
    repair_verified: bool = False,
    sealed_evidence: bool = False,
) -> EvidenceModeCapabilities:
    """Derive HUM-010 capabilities from adapter and replay context."""
    adapter = mode if isinstance(mode, AdapterMode) else AdapterMode(str(mode).strip())
    replay: ReplayMode | None = None
    if replay_mode is not None:
        replay = (
            replay_mode
            if isinstance(replay_mode, ReplayMode)
            else ReplayMode(str(replay_mode).strip())
        )

    supports_live = adapter is AdapterMode.LIVE
    supports_exact = False
    if replay is ReplayMode.EXACT and sealed_evidence:
        supports_exact = True
    elif adapter is AdapterMode.REPLAY_EMULATED:
        supports_exact = False
    supports_repair = repair_verified and adapter is AdapterMode.LIVE

    return EvidenceModeCapabilities(
        mode_label=f"adapter:{adapter.value}"
        + (f";replay:{replay.value}" if replay else ""),
        supports_live_execution=supports_live,
        supports_exact_replay=supports_exact,
        supports_verified_repair=supports_repair,
    )


def capabilities_from_report_context(
    *,
    adapter_modes: Sequence[str],
    replay_mode: ReplayMode | str | None = None,
    repair_verified: bool = False,
    sealed_evidence: bool = False,
) -> EvidenceModeCapabilities:
    """Conservative merge when a report spans multiple adapter modes."""
    if not adapter_modes:
        return EvidenceModeCapabilities(
            mode_label="adapter:none",
            supports_live_execution=False,
            supports_exact_replay=False,
            supports_verified_repair=False,
        )
    caps = [
        capabilities_from_adapter_mode(
            m,
            replay_mode=replay_mode,
            repair_verified=repair_verified,
            sealed_evidence=sealed_evidence,
        )
        for m in adapter_modes
    ]
    return EvidenceModeCapabilities(
        mode_label=";".join(c.mode_label for c in caps),
        supports_live_execution=all(c.supports_live_execution for c in caps),
        supports_exact_replay=all(c.supports_exact_replay for c in caps),
        supports_verified_repair=all(c.supports_verified_repair for c in caps),
    )


def _find_prohibited_phrases(
    text: str,
    patterns: Sequence[re.Pattern[str]],
) -> list[str]:
    return [p.pattern for p in patterns if p.search(text)]


def refuse_misleading_interface_wording(
    wording: str | Sequence[str] | None,
    capabilities: EvidenceModeCapabilities | Mapping[str, object] | None,
    *,
    surface_id: str = "interface",
) -> dict[str, object]:
    """HUM-010: refuse wording that implies unsupported live/exact/verified claims."""
    if capabilities is None:
        raise HumanFactorsError(
            "HUM-010 requires evidence mode capabilities",
            reason="missing_capabilities",
            requirement_id=HUM010_REQUIREMENT_ID,
        )
    parsed = (
        capabilities
        if isinstance(capabilities, EvidenceModeCapabilities)
        else EvidenceModeCapabilities(
            mode_label=str(capabilities.get("mode_label", "")),
            supports_live_execution=bool(capabilities.get("supports_live_execution")),
            supports_exact_replay=bool(capabilities.get("supports_exact_replay")),
            supports_verified_repair=bool(capabilities.get("supports_verified_repair")),
        )
    )
    if wording is None:
        raise HumanFactorsError(
            "HUM-010 requires interface wording to validate",
            reason="missing_wording",
            requirement_id=HUM010_REQUIREMENT_ID,
        )
    texts = [wording] if isinstance(wording, str) else list(wording)
    if not texts or not any(t.strip() for t in texts):
        raise HumanFactorsError(
            "HUM-010 requires non-empty interface wording",
            reason="empty_wording",
            requirement_id=HUM010_REQUIREMENT_ID,
        )

    violations: list[str] = []
    for idx, text in enumerate(texts):
        if not text.strip():
            continue
        if not parsed.supports_live_execution:
            hits = _find_prohibited_phrases(text, _LIVE_EXECUTION_PATTERNS)
            if hits:
                violations.append(
                    f"{surface_id}[{idx}] implies live execution in mode "
                    f"{parsed.mode_label!r}: {hits}"
                )
        if not parsed.supports_exact_replay:
            hits = _find_prohibited_phrases(text, _EXACT_REPLAY_PATTERNS)
            if hits:
                violations.append(
                    f"{surface_id}[{idx}] implies exact replay in mode "
                    f"{parsed.mode_label!r}: {hits}"
                )
        if not parsed.supports_verified_repair:
            hits = _find_prohibited_phrases(text, _VERIFIED_REPAIR_PATTERNS)
            if hits:
                violations.append(
                    f"{surface_id}[{idx}] implies verified repair in mode "
                    f"{parsed.mode_label!r}: {hits}"
                )

    if violations:
        raise HumanFactorsError(
            "HUM-010 refuses misleading interface wording: " + "; ".join(violations),
            reason="misleading_wording",
            requirement_id=HUM010_REQUIREMENT_ID,
        )

    return {
        "requirement_id": HUM010_REQUIREMENT_ID,
        "surface_id": surface_id,
        "mode_label": parsed.mode_label,
        "wording_checked": len([t for t in texts if t.strip()]),
        "qualified": False,
    }
