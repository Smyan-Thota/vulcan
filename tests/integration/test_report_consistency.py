"""HTML verdicts must agree with canonical JSON fields."""

from __future__ import annotations

import re

from repair_harness.metrics import derive_verdicts
from repair_harness.report import render_episode_html
from repair_harness.runner import run_episode


class TestReportConsistency:
    def test_verdicts_match_json(self, sample_episode) -> None:
        html = render_episode_html(sample_episode)
        verdicts = derive_verdicts(sample_episode)
        for name, status in verdicts.as_dict().items():
            if name in {"replay_fidelity", "verification_mode"}:
                continue
            assert f'data-verdict="{name}:{status}"' in html

    def test_evaluation_fields_reflected(self, sample_episode) -> None:
        html = render_episode_html(sample_episode)
        assert sample_episode.evaluation is not None
        assert sample_episode.evaluation.notes in html
        mode = derive_verdicts(sample_episode).verification_mode
        assert f'data-verification-mode="{mode}"' in html

    def test_failure_class_in_html(self, sample_episode) -> None:
        html = render_episode_html(sample_episode)
        fr = sample_episode.failure_reports[0]
        assert fr.failure_class.value in html
        assert fr.detector in html

    def test_runner_report_round_trip(self, artifacts_dir) -> None:
        result = run_episode("f3_test_failure", artifacts_dir)
        html = render_episode_html(result.record)
        verdicts = derive_verdicts(result.record)
        assert f'data-verdict="baseline:{verdicts.baseline}"' in html
        assert result.record.episode_id in html

    def test_f5_blocked_repair_verdict(self, artifacts_dir) -> None:
        result = run_episode("f5_policy_violation", artifacts_dir)
        html = render_episode_html(result.record)
        verdicts = derive_verdicts(result.record)
        assert verdicts.repair == "BLOCKED"
        assert 'data-verdict="repair:BLOCKED"' in html
        assert "policy.blocked" in html or "Policy events" in html

    def test_span_ids_anchor_targets(self, sample_episode) -> None:
        html = render_episode_html(sample_episode)
        for span in sample_episode.spans:
            assert f'id="{span.span_id}"' in html

    def test_no_invented_narrative_beyond_json(self, sample_episode) -> None:
        html = render_episode_html(sample_episode)
        invented = re.search(r"AI judge|probably|maybe|likely", html, re.I)
        assert invented is None
