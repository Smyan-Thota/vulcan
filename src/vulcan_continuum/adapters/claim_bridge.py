"""Thin claim-bridge: legacy fixtures need CLM-010 before Continuum binary PASS."""

from __future__ import annotations

from typing import Any, Mapping, Sequence

from vulcan_continuum.adapters.errors import AdapterClaimBridgeError
from vulcan_continuum.claims import (
    BinaryClaimEmission,
    BinaryLabelEmissionError,
    emit_binary_label,
    label_legacy_fixture_evidence,
)

_LEGACY_CLAIM_ID = "CLM-010-legacy-v0.1"
_LEGACY_PROVENANCE = "legacy_synthetic"
_LEGACY_SCOPE = "legacy_fixture_specific"


def is_legacy_fixture_episode(episode: Mapping[str, Any]) -> bool:
    """Detect legacy harness / fixture episode shapes used by the claim bridge."""
    if episode.get("fixture_id"):
        return True
    if episode.get("harness") in {"legacy-v0.1", "legacy", "repair_harness"}:
        return True
    if episode.get("harness_version") == "legacy-v0.1":
        return True
    if episode.get("provenance_class") == _LEGACY_PROVENANCE:
        return True
    if episode.get("evidence_scope") == _LEGACY_SCOPE:
        return True
    if str(episode.get("claim_id", "")).startswith("CLM-010"):
        return True
    if episode.get("run_kind") == "legacy_synthetic":
        return True
    return False


def has_clm010_legacy_label(episode: Mapping[str, Any]) -> bool:
    """True when CLM-010 legacy labeling is present (truthfulness gate)."""
    claim_id = str(episode.get("claim_id", "")).strip()
    if claim_id == _LEGACY_CLAIM_ID or claim_id.startswith("CLM-010"):
        return True
    if episode.get("provenance_class") == _LEGACY_PROVENANCE:
        return True
    if episode.get("evidence_scope") == _LEGACY_SCOPE:
        return True
    labels = episode.get("claim_labels") or episode.get("labels") or []
    if isinstance(labels, (list, tuple, set)):
        for label in labels:
            text = str(label)
            if text == _LEGACY_CLAIM_ID or text.startswith("CLM-010"):
                return True
    return False


def emit_continuum_binary_claim_from_episode(
    episode: Mapping[str, Any],
    *,
    label: str,
    predicates: Sequence[str] = (),
    evidence_links: Sequence[str] = (),
) -> dict[str, Any]:
    """Emit a Continuum binary claim label from an episode, or refuse (CLM-010/CLM-004).

    Refuses Continuum CLAIM binary PASS from legacy fixture episodes that lack the
    CLM-010 legacy label, so reports cannot restated fixture results as live-agent
    Continuum qualification.
    """
    normalized = label.strip()
    if normalized.upper() == "PASS" and is_legacy_fixture_episode(episode):
        if not has_clm010_legacy_label(episode):
            raise AdapterClaimBridgeError(
                "refusing Continuum CLAIM binary PASS from legacy fixture episode "
                "without CLM-010 legacy label (CLM-010)"
            )

    try:
        emission = BinaryClaimEmission(
            label=normalized,
            predicates=list(predicates),
            evidence_links=list(evidence_links),
        )
        emitted = emit_binary_label(emission)
    except BinaryLabelEmissionError as exc:
        raise AdapterClaimBridgeError(str(exc)) from exc

    result = dict(emitted)
    if is_legacy_fixture_episode(episode):
        # Preserve CLM-010 labeling on the emitted card so reports stay truthful.
        labeled = label_legacy_fixture_evidence(
            dict(episode),
            fixture_id=str(episode["fixture_id"]) if episode.get("fixture_id") else None,
        )
        result["legacy_claim_id"] = labeled["claim_id"]
        result["provenance_class"] = labeled["provenance_class"]
        result["evidence_scope"] = labeled["evidence_scope"]
        result["live_agent_effectiveness"] = False
        result["not_a_claim_of"] = list(labeled["not_a_claim_of"])
    return result
