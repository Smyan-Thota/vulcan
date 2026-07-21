"""Ensure reports never leak secrets."""

from __future__ import annotations

import re

import pytest

from repair_harness.report import render_episode_html
from repair_harness.runner import run_episode
from repair_harness.schema import ArtifactRef

_SECRET_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"API_KEY\s*=", re.I),
    re.compile(r"BEGIN PRIVATE KEY", re.I),
    re.compile(r"BEGIN RSA PRIVATE KEY", re.I),
    re.compile(r"sk-[A-Za-z0-9]{20,}"),
    re.compile(r"password\s*[:=]\s*\S+", re.I),
    re.compile(r"Bearer\s+[A-Za-z0-9._\-]{20,}"),
    re.compile(r"xai-[A-Za-z0-9]{20,}", re.I),
)


def _assert_no_secrets(html: str) -> None:
    for pattern in _SECRET_PATTERNS:
        match = pattern.search(html)
        assert match is None, f"secret pattern matched: {pattern.pattern} -> {match.group(0)!r}"


class TestNoSecretsInReports:
    def test_sample_episode_report_clean(self, sample_episode) -> None:
        _assert_no_secrets(render_episode_html(sample_episode))

    def test_runner_episodes_clean(self, artifacts_dir) -> None:
        for fixture in ("f1_tool_contract", "f5_policy_violation"):
            result = run_episode(fixture, artifacts_dir)
            _assert_no_secrets(render_episode_html(result.record))

    def test_redacted_preview_in_report(self, sample_episode) -> None:
        episode = sample_episode.model_copy(
            update={
                "artifacts": [
                    *sample_episode.artifacts,
                    ArtifactRef(
                        path="leak.txt",
                        digest="d" * 64,
                        media_type="text/plain",
                        size_bytes=32,
                        preview="API_KEY=super-secret-value",
                    ),
                ]
            }
        )
        html = render_episode_html(episode)
        assert "super-secret-value" not in html
        _assert_no_secrets(html)

    def test_demo_aggregate_clean(self, artifacts_dir) -> None:
        from repair_harness.report import render_aggregate_html
        from repair_harness.runner import run_demo

        results = run_demo(artifacts_dir)
        html = render_aggregate_html([r.record for r in results])
        _assert_no_secrets(html)
