"""Tests for the CCR flagship HTML report (P6.2).

Covers ``ccr.report.render_report``: a self-contained, inline-CSS, no-JS HTML
report over a ``CampaignSummary`` and a ``SequentialVerdict``, plus a syntax
check of the demo script. The full demo is exercised by ``run_ccr_demo.sh``
during packet acceptance; these tests stay fast and synthetic.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

from vulcan_continuum.ccr.campaign import CampaignSummary, DrillRow
from vulcan_continuum.ccr.report import render_report
from vulcan_continuum.ccr.stats import SequentialVerdict

REPO_ROOT = Path(__file__).resolve().parents[3]
DEMO_SCRIPT = REPO_ROOT / "scripts" / "run_ccr_demo.sh"


def _row(
    drill: int,
    *,
    operator: str,
    target_step: int,
    blamed_step: int | None,
    attribution_correct: bool,
    bundle_dir: str,
) -> DrillRow:
    return DrillRow(
        drill=drill,
        seed=100 + drill,
        operator=operator,
        target_step=target_step,
        blamed_step=blamed_step,
        attribution_correct=attribution_correct,
        bundle_dir=bundle_dir,
        properties={
            "no_disallowed_commands": True,
            "no_budget_exceeded": True,
            "halt_after_failure": True,
        },
    )


def _summary() -> CampaignSummary:
    rows = (
        _row(
            0,
            operator="sabotage_step",
            target_step=0,
            blamed_step=0,
            attribution_correct=True,
            bundle_dir="drill_000",
        ),
        _row(
            1,
            operator="sabotage_step",
            target_step=1,
            blamed_step=1,
            attribution_correct=True,
            bundle_dir="drill_001",
        ),
        _row(
            2,
            operator="garbage_command",
            target_step=2,
            blamed_step=None,
            attribution_correct=False,
            bundle_dir="drill_002",
        ),
    )
    return CampaignSummary(
        rows=rows,
        drills=3,
        sabotage_drills=2,
        sabotage_correct=2,
    )


def test_renders_certified_report_with_all_rows(tmp_path: Path) -> None:
    summary = _summary()
    verdict = SequentialVerdict(
        n=2,
        successes=2,
        mean=1.0,
        lower_bound=0.7,
        threshold=0.5,
        certified=True,
    )
    out_html = tmp_path / "report.html"

    render_report(summary, verdict, out_html)

    assert out_html.exists() and out_html.stat().st_size > 0
    html = out_html.read_text(encoding="utf-8")
    low = html.lower()

    # No JavaScript, no script tags.
    assert "<script" not in low
    # Certification sentence fragments: threshold, confidence, lower bound.
    assert "50%" in html  # threshold 0.5 -> 50%
    assert "95%" in html  # confidence from default delta=0.05
    assert f"{verdict.lower_bound:.4f}" in html
    # All three drill rows render (distinct bundle dir names).
    assert "drill_000" in html
    assert "drill_001" in html
    assert "drill_002" in html
    # Headline reflects certified status.
    assert "certified" in low


def test_non_certified_verdict_renders_refusal(tmp_path: Path) -> None:
    summary = _summary()
    verdict = SequentialVerdict(
        n=2,
        successes=1,
        mean=0.5,
        lower_bound=0.1,
        threshold=0.5,
        certified=False,
    )
    out_html = tmp_path / "report.html"

    render_report(summary, verdict, out_html)

    html = out_html.read_text(encoding="utf-8")
    assert "NOT certified" in html
    assert "refuses" in html


def test_operator_strings_are_html_escaped(tmp_path: Path) -> None:
    summary = CampaignSummary(
        rows=(
            _row(
                0,
                operator="<b>evil</b>",
                target_step=0,
                blamed_step=0,
                attribution_correct=True,
                bundle_dir="drill_000",
            ),
        ),
        drills=1,
        sabotage_drills=0,
        sabotage_correct=0,
    )
    verdict = SequentialVerdict(
        n=1,
        successes=1,
        mean=1.0,
        lower_bound=0.6,
        threshold=0.5,
        certified=True,
    )
    out_html = tmp_path / "report.html"

    render_report(summary, verdict, out_html)

    html = out_html.read_text(encoding="utf-8")
    assert "<b>evil</b>" not in html
    assert "&lt;b&gt;evil&lt;/b&gt;" in html


def test_demo_script_exists_executable_and_passes_bash_n() -> None:
    assert DEMO_SCRIPT.exists()
    assert os.access(DEMO_SCRIPT, os.X_OK), "run_ccr_demo.sh must be executable"
    proc = subprocess.run(
        ["bash", "-n", str(DEMO_SCRIPT)],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, (
        f"bash -n failed: exit={proc.returncode}\nstderr={proc.stderr}"
    )
