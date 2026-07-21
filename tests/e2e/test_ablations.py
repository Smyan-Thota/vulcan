"""Ablation runner tests (Phase 4)."""

from __future__ import annotations

from repair_harness.report import render_aggregate_html
from repair_harness.runner import run_ablations, run_demo


class TestAblations:
    def test_ablation_aggregate_report(self, artifacts_dir) -> None:
        results = run_ablations(artifacts_dir)
        html = render_aggregate_html([r.record for r in results])
        assert "Aggregate per-class metrics" in html
        assert "Ablation comparison" in html
        assert "worker_without_detector" in html


def test_aggregate_report_from_demo(artifacts_dir) -> None:
    """Smoke: demo produces aggregate-capable records."""
    results = run_demo(artifacts_dir)
    assert len(results) == 5
