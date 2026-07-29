"""Tests for the CSR full report (P10.1): ``ccr.report.render_full_report``.

The full report reuses the P6.2 campaign sections untouched and appends a
"Self-healing" section: per-drill heal rows (operator, blame, proposal and
acceptance flags, the four-gate vector, kept hunks), the healing-rate
e-process sentence (certified or honest refusal), a plain-words explanation
of the four gates, and the abstention note for non-sabotage drills. With
``heal=None`` the output must equal ``render_report``'s byte-for-byte.
Synthetic data only; the demo script itself is checked with ``bash -n``.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

from vulcan_continuum.ccr.campaign import CampaignSummary, DrillRow
from vulcan_continuum.ccr.eprocess import eprocess_certify
from vulcan_continuum.ccr.heal_campaign import HealRow, HealSummary
from vulcan_continuum.ccr.report import render_full_report, render_report
from vulcan_continuum.ccr.stats import SequentialVerdict

REPO_ROOT = Path(__file__).resolve().parents[3]
DEMO_SCRIPT = REPO_ROOT / "scripts" / "run_ccr_demo.sh"

_ALL_GATES_PASS = {
    "footprint": True,
    "counterfactual": True,
    "visible_oracle": True,
    "holdout_oracle": True,
}


def _drill_row(drill: int, *, operator: str) -> DrillRow:
    blamed = drill % 3 if operator == "sabotage_step" else None
    return DrillRow(
        drill=drill,
        seed=100 + drill,
        operator=operator,
        target_step=(100 + drill) % 3,
        blamed_step=blamed,
        attribution_correct=operator == "sabotage_step",
        bundle_dir=f"drill_{drill:03d}",
        properties={
            "no_disallowed_commands": True,
            "no_budget_exceeded": True,
            "halt_after_failure": True,
        },
    )


def _campaign() -> CampaignSummary:
    return CampaignSummary(
        rows=(
            _drill_row(0, operator="sabotage_step"),
            _drill_row(1, operator="sabotage_step"),
            _drill_row(2, operator="garbage_command"),
        ),
        drills=3,
        sabotage_drills=2,
        sabotage_correct=2,
    )


def _verdict() -> SequentialVerdict:
    return SequentialVerdict(
        n=2,
        successes=2,
        mean=1.0,
        lower_bound=0.7,
        threshold=0.5,
        certified=True,
    )


def _heal_row(
    drill: int,
    *,
    operator: str,
    blamed_step: int | None,
    proposed: bool,
    accepted: bool,
    kept_hunks: int | None,
    gates: dict[str, bool],
    repair_bundle_dir: str | None,
) -> HealRow:
    return HealRow(
        drill=drill,
        seed=300 + drill,
        operator=operator,
        target_step=(300 + drill) % 3,
        blamed_step=blamed_step,
        proposed=proposed,
        accepted=accepted,
        kept_hunks=kept_hunks,
        gates=gates,
        repair_bundle_dir=repair_bundle_dir,
        source_verified=True,
    )


def _heal_summary(
    sabotage_outcomes: list[bool], *, operator: str = "sabotage_step"
) -> HealSummary:
    """Synthetic summary: one sabotage row per outcome plus two abstained rows."""
    rows: list[HealRow] = []
    drill = 0
    for ok in sabotage_outcomes:
        rows.append(
            _heal_row(
                drill,
                operator=operator,
                blamed_step=drill % 3,
                proposed=True,
                accepted=ok,
                kept_hunks=1 if ok else None,
                gates=(
                    dict(_ALL_GATES_PASS)
                    if ok
                    else {**_ALL_GATES_PASS, "holdout_oracle": False}
                ),
                repair_bundle_dir=(
                    f"drill_{drill:03d}/repair_bundle" if ok else None
                ),
            )
        )
        drill += 1
    for op in ("garbage_command", "disallowed_command"):
        rows.append(
            _heal_row(
                drill,
                operator=op,
                blamed_step=None,
                proposed=False,
                accepted=False,
                kept_hunks=None,
                gates={},
                repair_bundle_dir=None,
            )
        )
        drill += 1
    return HealSummary(
        rows=tuple(rows),
        sabotage_drills=len(sabotage_outcomes),
        sabotage_healed=sum(1 for ok in sabotage_outcomes if ok),
        eprocess=eprocess_certify(sabotage_outcomes),
    )


def test_certified_heal_section_renders_rows_sentence_and_gates(
    tmp_path: Path,
) -> None:
    heal = _heal_summary([True] * 6)
    out_html = tmp_path / "full.html"

    render_full_report(_campaign(), _verdict(), heal, out_html)

    assert out_html.exists() and out_html.stat().st_size > 0
    text = out_html.read_text(encoding="utf-8")
    low = text.lower()

    # The P6.2 sections are all still there, plus the new one.
    assert "<h2>Per-drill results</h2>" in text
    assert "<h2>Statistical statement</h2>" in text
    assert "<h2>How to verify a bundle</h2>" in text
    assert "<h2>Self-healing</h2>" in text

    # Certified e-process sentence, verbatim from the packet template.
    assert (
        "Certified: sabotage-repair success exceeds 50% at 95% confidence — "
        "e-value crossed 20 at trial 6 (final e=34.01)." in text
    )

    # Per-drill heal rows: operators, four-gate vector with pass marks.
    assert "sabotage_step" in text
    assert "garbage_command" in text
    assert "footprint ✓" in text
    assert "counterfactual ✓" in text
    assert "visible ✓" in text
    assert "holdout ✓" in text

    # Plain-words gates paragraph and the honest abstention note.
    assert "the fix may only touch files the blamed step actually changed" in text
    assert "never invents a fix" in text

    # Self-contained: no JavaScript, no external assets.
    assert "<script" not in low
    assert "http://" not in text
    assert "https://" not in text


def test_uncertified_heal_section_renders_honest_sentence(tmp_path: Path) -> None:
    heal = _heal_summary([True, False, False, True])
    out_html = tmp_path / "full.html"

    render_full_report(_campaign(), _verdict(), heal, out_html)

    text = out_html.read_text(encoding="utf-8")

    # Honest refusal sentence, verbatim from the packet template.
    assert (
        "Not certified: after 4 sabotage-repair trials (2 healed), the "
        "e-value stands at 0.13, below the 20 needed for 95% confidence. "
        "The harness makes no healing claim." in text
    )
    assert "Certified: sabotage-repair" not in text
    # The rejected row shows a failed gate mark.
    assert "holdout ✗" in text
    assert "footprint ✓" in text


def test_heal_none_output_matches_render_report_byte_for_byte(
    tmp_path: Path,
) -> None:
    campaign, verdict = _campaign(), _verdict()
    plain = tmp_path / "plain.html"
    full = tmp_path / "full.html"

    render_report(campaign, verdict, plain)
    render_full_report(campaign, verdict, None, full)

    assert plain.read_bytes() == full.read_bytes()


def test_heal_rows_are_html_escaped(tmp_path: Path) -> None:
    heal = _heal_summary([True], operator="<script>alert(1)</script>")
    out_html = tmp_path / "full.html"

    render_full_report(_campaign(), _verdict(), heal, out_html)

    text = out_html.read_text(encoding="utf-8")
    assert "<script>alert(1)</script>" not in text
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in text
    assert "<script" not in text.lower()


def test_demo_script_heal_stage_appended_and_passes_bash_n() -> None:
    text = DEMO_SCRIPT.read_text(encoding="utf-8")
    assert "run_ccr_heal_campaign.py" in text
    assert "render_full_report" in text
    proc = subprocess.run(
        ["bash", "-n", str(DEMO_SCRIPT)],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, (
        f"bash -n failed: exit={proc.returncode}\nstderr={proc.stderr}"
    )
