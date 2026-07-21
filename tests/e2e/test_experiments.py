"""Repeated experiment runs (Phase 4)."""

from __future__ import annotations

from repair_harness.metrics import aggregate_metrics
from repair_harness.runner import run_episode, run_experiment


class TestExperiments:
    def test_repeated_runs_per_fixture(self, artifacts_dir) -> None:
        records = []
        for _ in range(3):
            records.append(run_episode("f3_test_failure", artifacts_dir).record)
        metrics = aggregate_metrics(records)
        assert metrics.total_episodes == 3

    def test_experiment_runner(self, artifacts_dir) -> None:
        result = run_experiment(artifacts_dir, repeats=3)
        assert result.metrics.total_episodes == 15
        assert result.metrics.per_class["F3"].runs == 3


def test_aggregate_metrics_smoke(artifacts_dir) -> None:
    """Minimal smoke until full experiment runner lands."""
    result = run_episode("f1_tool_contract", artifacts_dir)
    metrics = aggregate_metrics([result.record])
    assert metrics.total_episodes == 1
