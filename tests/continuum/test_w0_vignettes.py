"""EXP-W0-CLAIM-TAXONOMY-001 vignette asset tests."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from vulcan_continuum.vignettes import (
    DEFAULT_VIGNETTE_DIR,
    REQUIRED_VIGNETTE_FIELDS,
    VignetteError,
    load_vignette,
    load_w0_vignettes,
)


def test_w0_vignettes_parse_with_required_fields() -> None:
    vignettes = load_w0_vignettes(DEFAULT_VIGNETTE_DIR)
    assert len(vignettes) >= 6
    ids = {v.vignette_id for v in vignettes}
    assert len(ids) == len(vignettes)
    for vignette in vignettes:
        assert vignette.prompt
        assert vignette.claim_ladder_step
        assert vignette.run_kind.value
        assert vignette.outcome.value
        assert vignette.exclusion
        assert vignette.notes_for_reviewer
        assert vignette.expected_claim_scope == "classification_only"


def test_each_vignette_file_has_required_keys() -> None:
    for path in sorted(DEFAULT_VIGNETTE_DIR.glob("*.json")):
        raw = json.loads(path.read_text(encoding="utf-8"))
        for field in REQUIRED_VIGNETTE_FIELDS:
            assert field in raw, f"{path.name} missing {field}"
        assert "treatment_outcome" not in raw
        assert "observed_uplift" not in raw


def test_vignette_rejects_treatment_outcome_field(tmp_path: Path) -> None:
    path = tmp_path / "bad.json"
    path.write_text(
        json.dumps(
            {
                "schema": "vulcan_continuum.w0_vignette.v1",
                "vignette_id": "bad",
                "prompt": "x",
                "claim_ladder_step": "detection",
                "run_kind": "synthetic",
                "outcome": "failed",
                "exclusion": "none",
                "notes_for_reviewer": "n",
                "treatment_outcome": "repaired",
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(VignetteError, match="treatment outcome"):
        load_vignette(path)


def test_vignette_rejects_nested_effect_size_field(tmp_path: Path) -> None:
    path = tmp_path / "nested.json"
    path.write_text(
        json.dumps(
            {
                "schema": "vulcan_continuum.w0_vignette.v1",
                "vignette_id": "nested",
                "prompt": "x",
                "claim_ladder_step": "detection",
                "run_kind": "synthetic",
                "outcome": "failed",
                "exclusion": "none",
                "notes_for_reviewer": "n",
                "annotations": {"treatment_outcome": "repaired"},
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(VignetteError, match="treatment_outcome"):
        load_vignette(path)
