"""CLM-007 independence / COI policy loader tests."""

from __future__ import annotations

from pathlib import Path

import pytest

from vulcan_continuum.policies import (
    REQUIRED_SECTIONS,
    IndependencePolicyError,
    load_independence_policy,
)


def test_independence_policy_exposes_required_sections() -> None:
    policy = load_independence_policy()
    assert policy.requirement_id == "CLM-007"
    for section in REQUIRED_SECTIONS:
        assert section in policy.sections
    assert "evaluation ownership must be independent" in policy.rule_summary.lower()
    assert "sole implementation owner" in policy.rule_summary.lower()


def test_independence_policy_rejects_missing_sections(tmp_path: Path) -> None:
    path = tmp_path / "independence.md"
    path.write_text(
        "# Incomplete\n\nVersion: 0.0.1\n\n## Purpose\n\nOnly purpose.\n",
        encoding="utf-8",
    )
    with pytest.raises(IndependencePolicyError, match="missing required sections"):
        load_independence_policy(path)
