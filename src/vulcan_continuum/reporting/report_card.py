"""Offline Continuum trial report card (CLM-010, ADP-003, EVD-014).

Structured and HTML report surfaces that display ``ADAPTER_MODE`` prominently and
refuse unlabeled legacy fixture PASS from being restated as Continuum live-agent
effectiveness. Report generators consume qualified evidence APIs and MUST NOT
infer missing success states (EVD-014).
"""

from __future__ import annotations

import html
import json
from datetime import datetime, timezone
from typing import Any, Mapping, Sequence

from vulcan_continuum.adapters.claim_bridge import (
    emit_continuum_binary_claim_from_episode,
    has_clm010_legacy_label,
    is_legacy_fixture_episode,
)
from vulcan_continuum.adapters.errors import AdapterClaimBridgeError
from vulcan_continuum.adapters.mode import AdapterMode
from vulcan_continuum.claim_governance import (
    CLM005_REQUIREMENT_ID,
    CLM006_REQUIREMENT_ID,
    CLM008_REQUIREMENT_ID,
    CLM009_REQUIREMENT_ID,
    ClaimGovernanceState,
    build_claim_governance_report,
    consult_emergency_for_claim_strength,
    enforce_trial_visibility_for_aggregation,
)
from vulcan_continuum.claims import (
    Claim,
    aggregate_baseline_claim_surface,
    label_legacy_fixture_evidence,
    refuse_observer_effect_in_untreated_claims,
)
from vulcan_continuum.emergency_exceptions import ClaimStrength
from vulcan_continuum.trial_visibility import VisibleTrialRecord
from vulcan_continuum.evidence.observer_effect import (
    EVD013_REQUIREMENT_ID,
    InstrumentationArmKind,
    ObserverEffectArmResult,
    ObserverEffectError,
    refuse_mixing_observer_effect_into_baseline,
    refuse_observer_effect_pass_without_arm_kind,
)
from vulcan_continuum.human_factors.wording import (
    HUM010_REQUIREMENT_ID,
    capabilities_from_report_context,
    refuse_misleading_interface_wording,
)
from vulcan_continuum.human_factors.controls import HumanFactorsError
from vulcan_continuum.qualification.readiness import finalize_unqualified_emit_production
from vulcan_continuum.evidence.qualified_api import (
    EVD014_REQUIREMENT_ID,
    QualifiedEvidenceError,
    QualifiedEvidenceView,
    build_qualified_evidence_view,
    refuse_inferred_success_label,
    require_qualified_evidence_for_report,
)

CLM010_LEGACY_CLAIM_ID = "CLM-010-legacy-v0.1"
CLM010_REQUIREMENT_ID = "CLM-010"

_KNOWN_ADAPTER_MODES: frozenset[str] = frozenset(m.value for m in AdapterMode)
_SUCCESSISH: frozenset[str] = frozenset(
    {"PASS", "SUCCESS", "TASK_SUCCESS", "REPAIRED_SUCCESS", "OK", "SUCCEEDED"}
)


class ContinuumReportCardError(ValueError):
    """Raised when a report card would misstate evidence scope (CLM-010/EVD-014)."""


def refuse_unlabeled_legacy_continuum_pass(episode: Mapping[str, Any]) -> None:
    """Fail closed when legacy fixture PASS lacks CLM-010 labeling (CLM-010)."""
    label = str(episode.get("binary_label", episode.get("label", ""))).strip().upper()
    if label != "PASS":
        return
    if not is_legacy_fixture_episode(episode):
        return
    if has_clm010_legacy_label(episode):
        return
    raise ContinuumReportCardError(
        "refusing Continuum report PASS from legacy fixture episode without "
        "CLM-010 legacy label (CLM-010)"
    )


def refuse_missing_or_unknown_adapter_mode(
    trial_result_cards: Sequence[Mapping[str, Any]],
) -> None:
    """Refuse ADAPTER_MODE missing/unknown when interactions are present (ADP-003).

    Empty interaction lists are allowed (no mode to validate). Any present
    interaction must carry a known AdapterMode value — never default to
    ``unknown`` or silently omit the field.
    """
    if not trial_result_cards:
        return
    for idx, card in enumerate(trial_result_cards):
        if "ADAPTER_MODE" not in card:
            raise ContinuumReportCardError(
                f"refusing report card: interaction[{idx}] missing ADAPTER_MODE "
                "(ADP-003); unlabeled interactions are not Continuum evidence"
            )
        raw = card.get("ADAPTER_MODE")
        if raw is None:
            raise ContinuumReportCardError(
                f"refusing report card: interaction[{idx}] ADAPTER_MODE is null "
                "(ADP-003)"
            )
        mode = str(raw).strip()
        if not mode or mode.lower() == "unknown":
            raise ContinuumReportCardError(
                f"refusing report card: interaction[{idx}] ADAPTER_MODE="
                f"{mode!r} is missing/unknown (ADP-003)"
            )
        if mode not in _KNOWN_ADAPTER_MODES:
            raise ContinuumReportCardError(
                f"refusing report card: interaction[{idx}] ADAPTER_MODE={mode!r} "
                f"is not a known AdapterMode; expected one of "
                f"{sorted(_KNOWN_ADAPTER_MODES)} (ADP-003)"
            )


def refuse_invented_success_from_incomplete_evidence(
    *,
    binary_label: str | None,
    qualified_evidence: QualifiedEvidenceView | Mapping[str, Any] | None,
    trial_result_cards: Sequence[Mapping[str, Any]],
    evidence_complete: bool | None = None,
    capture_gaps: Mapping[str, str] | None = None,
) -> None:
    """EVD-014: refuse PASS/SUCCESS when evidence is incomplete or unqualified."""
    if binary_label is None:
        return
    label = binary_label.strip().upper()
    if label not in _SUCCESSISH:
        return

    gaps: list[str] = []
    if capture_gaps:
        gaps.extend(f"capture_gap:{k}={v}" for k, v in capture_gaps.items())
    for idx, card in enumerate(trial_result_cards):
        status = str(card.get("status", "")).strip().lower()
        if status in {"incomplete", "gapped", "unknown", ""}:
            gaps.append(f"interaction[{idx}].status={status or 'missing'}")
        if card.get("evidence_incomplete") is True:
            gaps.append(f"interaction[{idx}].evidence_incomplete")
        if isinstance(card.get("capture_gaps"), Mapping) and card["capture_gaps"]:
            gaps.append(f"interaction[{idx}].capture_gaps")

    inferred_incomplete = (
        evidence_complete is False
        or bool(gaps)
        or (capture_gaps is not None and bool(capture_gaps))
    )

    if qualified_evidence is None:
        if inferred_incomplete or evidence_complete is False:
            raise ContinuumReportCardError(
                f"EVD-014 refuses inferred {label!r}: evidence incomplete/gapped "
                "and no QualifiedEvidenceView supplied"
            )
        # Success without an explicit qualified view is refused — generators
        # MUST consume the qualified evidence API.
        raise ContinuumReportCardError(
            f"EVD-014 refuses inferred {label!r}: report generators MUST consume "
            "qualified evidence APIs (QualifiedEvidenceView required)"
        )

    try:
        require_qualified_evidence_for_report(
            qualified_evidence
            if isinstance(qualified_evidence, QualifiedEvidenceView)
            else None,
            proposed_label=binary_label,
        )
        if not isinstance(qualified_evidence, QualifiedEvidenceView):
            refuse_inferred_success_label(
                qualified_evidence, proposed_label=binary_label
            )
    except QualifiedEvidenceError as exc:
        raise ContinuumReportCardError(str(exc)) from exc

    if inferred_incomplete:
        raise ContinuumReportCardError(
            f"EVD-014 refuses inferred {label!r} while interactions/capture "
            f"declare incompleteness: {gaps!r}"
        )


def validate_continuum_claim_emission(
    episode: Mapping[str, Any],
    *,
    label: str,
    predicates: Sequence[str] = (),
    evidence_links: Sequence[str] = (),
) -> dict[str, Any]:
    """Validate and emit a binary claim for report inclusion (CLM-004/010)."""
    refuse_unlabeled_legacy_continuum_pass(
        {**dict(episode), "binary_label": label, "label": label}
    )
    try:
        return emit_continuum_binary_claim_from_episode(
            episode,
            label=label,
            predicates=predicates,
            evidence_links=evidence_links,
        )
    except AdapterClaimBridgeError as exc:
        raise ContinuumReportCardError(str(exc)) from exc


def refuse_observer_effect_mixing_in_report(
    *,
    claim_population: str,
    observer_effect_arm_results: Sequence[
        ObserverEffectArmResult | Mapping[str, Any]
    ],
    claim_arm_kind: InstrumentationArmKind | str | None = None,
    emitting_success: bool = False,
) -> None:
    """EVD-013: refuse observer-effect rows in untreated baseline report surfaces.

    When baseline markers are absent, defaults to refuse (fail closed) unless
    ``claim_arm_kind`` is explicitly ``observer_effect``.
    """
    refuse_mixing_observer_effect_into_baseline(
        results=observer_effect_arm_results,
        claim_population=claim_population,
        claim_arm_kind=claim_arm_kind,
        emitting_success=emitting_success,
    )


def build_claim_aggregation_report(
    *,
    claim: Mapping[str, Any],
    observer_effect_arm_results: Sequence[
        ObserverEffectArmResult | Mapping[str, Any]
    ] = (),
    claim_arm_kind: InstrumentationArmKind | str | None = None,
    trial_ids: Sequence[str] = (),
    trial_visibility_records: Sequence[VisibleTrialRecord | Mapping[str, Any]] = (),
    claim_governance: ClaimGovernanceState | None = None,
    requested_claim_strength: ClaimStrength | str | None = None,
    emergency_exception_id: str | None = None,
) -> dict[str, Any]:
    """Build a claim aggregation report with CLM-006 visibility and CLM-008 bounds."""
    if trial_visibility_records:
        enforce_trial_visibility_for_aggregation(
            trial_visibility_records,
            claim=claim,
            displaying_new_results=True,
        )
    if claim_governance is not None and requested_claim_strength is not None:
        consult_emergency_for_claim_strength(
            claim_governance.emergency_registry,
            requested_strength=requested_claim_strength,
            exception_id=emergency_exception_id,
        )
    aggregation = aggregate_baseline_claim_surface(
        claim=claim,
        arm_results=observer_effect_arm_results,
        claim_arm_kind=claim_arm_kind,
        trial_ids=trial_ids,
    )
    requirement_ids = [EVD013_REQUIREMENT_ID]
    if trial_visibility_records:
        requirement_ids.append(CLM006_REQUIREMENT_ID)
    if claim_governance is not None:
        requirement_ids.extend(
            [CLM005_REQUIREMENT_ID, CLM008_REQUIREMENT_ID, CLM009_REQUIREMENT_ID]
        )
    report: dict[str, Any] = {
        "schema": "vulcan_continuum.claim_aggregation_report.v1",
        "aggregation": aggregation,
        "requirement_ids": requirement_ids,
    }
    if claim_governance is not None:
        report["claim_governance"] = build_claim_governance_report(
            claim_governance,
            claim_id=str(claim.get("claim_id", "")),
            version=str(claim.get("version", "")),
        )
    return finalize_unqualified_emit_production(report)


def refuse_misleading_report_wording(
    *,
    adapter_modes: Sequence[str],
    ui_wording: Sequence[str] | None = None,
    human_readable_summary: str | None = None,
    replay_mode: str | None = None,
    repair_verified: bool = False,
    sealed_evidence: bool = False,
) -> None:
    """HUM-010: refuse report/UI wording unsupported by evidence mode."""
    caps = capabilities_from_report_context(
        adapter_modes=adapter_modes,
        replay_mode=replay_mode,
        repair_verified=repair_verified,
        sealed_evidence=sealed_evidence,
    )
    texts: list[str] = []
    if human_readable_summary:
        texts.append(human_readable_summary)
    if ui_wording:
        texts.extend(ui_wording)
    if not texts:
        return
    try:
        refuse_misleading_interface_wording(
            texts,
            caps,
            surface_id="report_card",
        )
    except HumanFactorsError as exc:
        raise ContinuumReportCardError(str(exc)) from exc


def build_trial_report_card(
    *,
    trial_id: str,
    run_id: str,
    trial_result_cards: Sequence[Mapping[str, Any]],
    ui_wording: Sequence[str] | None = None,
    human_readable_summary: str | None = None,
    replay_mode: str | None = None,
    repair_verified: bool = False,
    sealed_evidence: bool = False,
    binary_label: str | None = None,
    episode: Mapping[str, Any] | None = None,
    predicates: Sequence[str] = (),
    evidence_links: Sequence[str] = (),
    generated_at: datetime | None = None,
    qualified_evidence: QualifiedEvidenceView | Mapping[str, Any] | None = None,
    evidence_complete: bool | None = None,
    capture_gaps: Mapping[str, str] | None = None,
    claim_population: str | None = None,
    claim_arm_kind: InstrumentationArmKind | str | None = None,
    observer_effect_arm_results: Sequence[
        ObserverEffectArmResult | Mapping[str, Any]
    ] = (),
    baseline_claims: Sequence[Mapping[str, Any]] = (),
    trial_visibility_records: Sequence[VisibleTrialRecord | Mapping[str, Any]] = (),
    claim_governance: ClaimGovernanceState | None = None,
    bound_claim: Claim | Mapping[str, Any] | None = None,
    requested_claim_strength: ClaimStrength | str | None = None,
    emergency_exception_id: str | None = None,
) -> dict[str, Any]:
    """Build a structured Continuum trial report card with prominent ADAPTER_MODE."""
    claim_for_governance = bound_claim if bound_claim is not None else episode
    if trial_visibility_records:
        enforce_trial_visibility_for_aggregation(
            trial_visibility_records,
            claim=claim_for_governance,
            displaying_new_results=binary_label is not None,
        )
    if claim_governance is not None and requested_claim_strength is not None:
        consult_emergency_for_claim_strength(
            claim_governance.emergency_registry,
            requested_strength=requested_claim_strength,
            exception_id=emergency_exception_id,
        )
    if observer_effect_arm_results:
        population = claim_population or (
            str(episode.get("population", "")) if episode else ""
        )
        successish = (
            binary_label is not None
            and binary_label.strip().upper() in _SUCCESSISH
        )
        # Fail closed when baseline markers absent: default-refuse observer mix
        # on PASS/SUCCESS surfaces and any surface without explicit observer arm.
        try:
            refuse_observer_effect_mixing_in_report(
                claim_population=population,
                observer_effect_arm_results=observer_effect_arm_results,
                claim_arm_kind=claim_arm_kind,
                emitting_success=successish,
            )
            refuse_observer_effect_pass_without_arm_kind(
                results=observer_effect_arm_results,
                claim_arm_kind=claim_arm_kind,
                binary_label=binary_label,
            )
        except ObserverEffectError as exc:
            raise ContinuumReportCardError(str(exc)) from exc
        if baseline_claims:
            try:
                refuse_observer_effect_in_untreated_claims(
                    claims=baseline_claims,
                    arm_results=observer_effect_arm_results,
                )
            except ObserverEffectError as exc:
                raise ContinuumReportCardError(str(exc)) from exc
    refuse_missing_or_unknown_adapter_mode(trial_result_cards)
    adapter_modes = [str(card["ADAPTER_MODE"]).strip() for card in trial_result_cards]
    refuse_misleading_report_wording(
        adapter_modes=adapter_modes,
        ui_wording=ui_wording,
        human_readable_summary=human_readable_summary,
        replay_mode=replay_mode,
        repair_verified=repair_verified,
        sealed_evidence=sealed_evidence,
    )
    refuse_invented_success_from_incomplete_evidence(
        binary_label=binary_label,
        qualified_evidence=qualified_evidence,
        trial_result_cards=trial_result_cards,
        evidence_complete=evidence_complete,
        capture_gaps=capture_gaps,
    )
    when = generated_at or datetime.now(timezone.utc)
    primary_mode = adapter_modes[-1] if adapter_modes else "none"

    card: dict[str, Any] = {
        "schema": "vulcan_continuum.report_card.v1",
        "trial_id": trial_id,
        "run_id": run_id,
        "generated_at": when.isoformat(),
        "ADAPTER_MODE": primary_mode,
        "adapter_modes": adapter_modes,
        "adapter_mode_prominent": True,
        "interactions": [dict(c) for c in trial_result_cards],
        "claim_governance": {
            "CLM-001": "claims must be registered before external display",
            "CLM-004": "binary PASS requires predicates and evidence links",
            "CLM-005": "material dependency changes revoke or require requalification",
            "CLM-006": "non-success trials remain visible in denominators",
            "CLM-008": "emergency exceptions bound claim strength and expire",
            "CLM-009": "corrections are append-only and linked to superseded claims",
            "CLM-010": "legacy fixture evidence is not live-agent effectiveness",
            "EVD-013": "observer-effect arms must not mix into untreated baseline",
            "EVD-014": "report generators must not infer missing success states",
            "HUM-010": "wording must not imply live/exact/verified beyond evidence mode",
        },
    }
    req_ids = list(card.get("requirement_ids", []))
    if ui_wording or human_readable_summary:
        if HUM010_REQUIREMENT_ID not in req_ids:
            req_ids.append(HUM010_REQUIREMENT_ID)
        card["requirement_ids"] = req_ids

    if claim_governance is not None:
        card["claim_governance_detail"] = build_claim_governance_report(
            claim_governance,
            claim_id=(
                str(claim_for_governance.get("claim_id", ""))
                if isinstance(claim_for_governance, Mapping)
                else (
                    claim_for_governance.claim_id
                    if isinstance(claim_for_governance, Claim)
                    else None
                )
            ),
            version=(
                str(claim_for_governance.get("version", ""))
                if isinstance(claim_for_governance, Mapping)
                else (
                    claim_for_governance.version
                    if isinstance(claim_for_governance, Claim)
                    else None
                )
            ),
        )
        req_ids = list(card.get("requirement_ids", []))
        for req in (
            CLM005_REQUIREMENT_ID,
            CLM006_REQUIREMENT_ID,
            CLM008_REQUIREMENT_ID,
            CLM009_REQUIREMENT_ID,
        ):
            if req not in req_ids:
                req_ids.append(req)
        card["requirement_ids"] = req_ids

    if observer_effect_arm_results:
        card["observer_effect_arm_results"] = [
            r.model_dump(mode="json")
            if isinstance(r, ObserverEffectArmResult)
            else dict(r)
            for r in observer_effect_arm_results
        ]
        req_ids = list(card.get("requirement_ids", []))
        if EVD013_REQUIREMENT_ID not in req_ids:
            req_ids.append(EVD013_REQUIREMENT_ID)
        card["requirement_ids"] = req_ids

    if qualified_evidence is not None:
        if isinstance(qualified_evidence, QualifiedEvidenceView):
            card["qualified_evidence"] = qualified_evidence.model_dump(mode="json")
        else:
            card["qualified_evidence"] = dict(qualified_evidence)
        req_ids = list(card.get("requirement_ids", []))
        if EVD014_REQUIREMENT_ID not in req_ids:
            req_ids.append(EVD014_REQUIREMENT_ID)
        card["requirement_ids"] = req_ids

    if binary_label is not None:
        ep = dict(episode) if episode is not None else {}
        emission = validate_continuum_claim_emission(
            ep,
            label=binary_label,
            predicates=predicates,
            evidence_links=evidence_links,
        )
        card["binary_claim"] = emission
        card["live_agent_effectiveness"] = emission.get("live_agent_effectiveness", None)
        if is_legacy_fixture_episode(ep):
            card["legacy_fixture_evidence"] = True
            card["legacy_claim_id"] = emission.get(
                "legacy_claim_id", CLM010_LEGACY_CLAIM_ID
            )
            card["not_a_claim_of"] = emission.get("not_a_claim_of", [])
        refuse_unlabeled_legacy_continuum_pass(
            {**ep, "binary_label": binary_label, "label": binary_label}
        )

    return finalize_unqualified_emit_production(card)


def render_report_card_html(card: Mapping[str, Any]) -> str:
    """Render an offline HTML report card with prominent ADAPTER_MODE (no remote JS)."""
    adapter_mode = html.escape(str(card.get("ADAPTER_MODE", "unknown")))
    trial_id = html.escape(str(card.get("trial_id", "")))
    run_id = html.escape(str(card.get("run_id", "")))
    generated_at = html.escape(str(card.get("generated_at", "")))
    modes = card.get("adapter_modes") or []
    mode_badges = "".join(
        f'<span class="mode-badge">{html.escape(str(m))}</span>' for m in modes
    ) or '<span class="mode-badge">none</span>'

    binary = card.get("binary_claim") or {}
    label = html.escape(str(binary.get("label", "N/A")))
    legacy = card.get("legacy_fixture_evidence") is True
    live_eff = card.get("live_agent_effectiveness")
    live_eff_text = html.escape(str(live_eff))

    warning_block = ""
    if legacy:
        not_a_claim = card.get("not_a_claim_of") or []
        items = "".join(
            f"<li>{html.escape(str(item))}</li>" for item in not_a_claim
        )
        warning_block = f"""
<section class="warning">
  <h2>CLM-010 — Legacy fixture evidence</h2>
  <p>This report is <strong>legacy fixture-specific</strong> evidence only.
     It MUST NOT be restated as live-agent Continuum effectiveness.</p>
  <p>Legacy claim: <code>{html.escape(str(card.get("legacy_claim_id", CLM010_LEGACY_CLAIM_ID)))}</code></p>
  <p>live_agent_effectiveness: <code>{live_eff_text}</code></p>
  <ul>{items}</ul>
</section>
"""

    interactions = card.get("interactions") or []
    rows = ""
    for idx, interaction in enumerate(interactions):
        mode = html.escape(str(interaction.get("ADAPTER_MODE", "?")))
        status = html.escape(str(interaction.get("status", "?")))
        outcome = html.escape(str(interaction.get("outcome_kind", "?")))
        rows += (
            f"<tr><td>{idx}</td><td><strong>{mode}</strong></td>"
            f"<td>{status}</td><td>{outcome}</td></tr>"
        )

    predicates = binary.get("predicates") or []
    evidence = binary.get("evidence_links") or []
    pred_html = (
        "<ul>"
        + "".join(f"<li><code>{html.escape(str(p))}</code></li>" for p in predicates)
        + "</ul>"
        if predicates
        else '<p class="muted">none</p>'
    )
    ev_html = (
        "<ul>"
        + "".join(f"<li><code>{html.escape(str(e))}</code></li>" for e in evidence)
        + "</ul>"
        if evidence
        else '<p class="muted">none</p>'
    )

    structured_json = html.escape(
        json.dumps(dict(card), indent=2, sort_keys=True, default=str)
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Continuum report — {trial_id}</title>
  <style>
:root {{
  --bg: #0f1419; --surface: #1a2332; --border: #2d3a4f; --text: #e6edf3;
  --muted: #8b9cb3; --accent: #58a6ff; --warn: #d29922; --mode: #a371f7;
  --mono: ui-monospace, Menlo, Monaco, Consolas, monospace;
  --sans: system-ui, -apple-system, Segoe UI, Roboto, sans-serif;
}}
* {{ box-sizing: border-box; }}
body {{ margin: 0; padding: 1.5rem; font-family: var(--sans); background: var(--bg); color: var(--text); line-height: 1.5; }}
h1, h2 {{ margin-top: 0; }}
code {{ font-family: var(--mono); font-size: 0.9em; }}
section {{ background: var(--surface); border: 1px solid var(--border); border-radius: 8px; padding: 1rem 1.25rem; margin-bottom: 1rem; }}
.warning {{ border-color: var(--warn); }}
.mode-banner {{ font-size: 1.4rem; font-weight: 700; color: var(--mode); margin: 0.5rem 0; }}
.mode-badge {{ display: inline-block; background: #2d1f47; color: var(--mode); border: 1px solid var(--mode); border-radius: 4px; padding: 0.15rem 0.5rem; margin: 0.15rem; font-family: var(--mono); font-size: 0.85rem; }}
.muted {{ color: var(--muted); }}
table {{ width: 100%; border-collapse: collapse; font-size: 0.9rem; }}
th, td {{ text-align: left; padding: 0.4rem 0.6rem; border-bottom: 1px solid var(--border); }}
th {{ color: var(--muted); }}
pre {{ background: #0d1117; border: 1px solid var(--border); border-radius: 6px; padding: 0.75rem; overflow-x: auto; white-space: pre-wrap; font-family: var(--mono); font-size: 0.8rem; }}
</style>
</head>
<body>
<header>
  <h1>Continuum trial report</h1>
  <p class="muted">trial_id={trial_id} · run_id={run_id} · generated_at={generated_at}</p>
</header>

<section class="mode-section">
  <h2>ADAPTER_MODE (prominent)</h2>
  <p class="mode-banner">ADAPTER_MODE={adapter_mode}</p>
  <div>{mode_badges}</div>
</section>

<section>
  <h2>Binary claim</h2>
  <p>label: <strong>{label}</strong></p>
  <h3>Predicates (CLM-004)</h3>
  {pred_html}
  <h3>Evidence links (CLM-004)</h3>
  {ev_html}
</section>

{warning_block}

<section>
  <h2>Interactions</h2>
  <table>
    <thead><tr><th>#</th><th>ADAPTER_MODE</th><th>status</th><th>outcome_kind</th></tr></thead>
    <tbody>{rows}</tbody>
  </table>
</section>

<section>
  <h2>Structured card (JSON)</h2>
  <pre>{structured_json}</pre>
</section>
</body>
</html>
"""


def label_legacy_episode_for_report(
    episode: Mapping[str, Any],
    *,
    fixture_id: str | None = None,
) -> dict[str, Any]:
    """Convenience wrapper for CLM-010 labeling before report emission."""
    return label_legacy_fixture_evidence(dict(episode), fixture_id=fixture_id)
