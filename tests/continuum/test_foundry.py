"""Wave 3 foundry stub tests (DGN-001, EVL-002)."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import pytest

from vulcan_continuum.foundry import (
    DEFAULT_FOUNDRY_VIGNETTE_DIR,
    FAILURE_ONTOLOGY_DIMENSIONS,
    FailureDimension,
    FailureOntology,
    FoundryVignetteError,
    PopulationClass,
    REQUIRED_FOUNDRY_VIGNETTE_FIELDS,
    load_foundry_prevalence,
    load_foundry_vignette,
    load_foundry_vignettes,
    prevalence_matches_vignettes,
)


def test_failure_ontology_exposes_dgn001_dimensions() -> None:
    assert len(FAILURE_ONTOLOGY_DIMENSIONS) == 6
    assert FailureDimension.PRIMARY_CAUSE.value == "primary_cause"
    assert FailureDimension.OUTCOME.value == "outcome"

    ontology = FailureOntology(
        primary_cause="logic_error",
        contributing_condition="stale_cache",
        propagated_symptom="wrong_counter",
        detection="oracle_mismatch",
        intervention="none",
        outcome="known_fault",
    )
    populated = ontology.populated_dimensions()
    assert FailureDimension.PRIMARY_CAUSE in populated
    assert FailureDimension.INTERVENTION in populated


def test_population_classes_include_evl002_set() -> None:
    values = {member.value for member in PopulationClass}
    assert values == {
        "clean_negative",
        "known_fault",
        "compound_fault",
        "unknown",
        "ambiguous",
    }


def test_foundry_vignettes_load_with_required_fields() -> None:
    vignettes = load_foundry_vignettes(DEFAULT_FOUNDRY_VIGNETTE_DIR)
    assert len(vignettes) >= 12
    ids = {v.vignette_id for v in vignettes}
    assert len(ids) == len(vignettes)

    by_class = Counter(v.population_class for v in vignettes)
    for population_class in PopulationClass:
        assert by_class[population_class] >= 1

    clean = load_foundry_vignettes(
        DEFAULT_FOUNDRY_VIGNETTE_DIR, population_class=PopulationClass.CLEAN_NEGATIVE
    )
    unknown = load_foundry_vignettes(
        DEFAULT_FOUNDRY_VIGNETTE_DIR, population_class=PopulationClass.UNKNOWN
    )
    known_fault = load_foundry_vignettes(
        DEFAULT_FOUNDRY_VIGNETTE_DIR, population_class=PopulationClass.KNOWN_FAULT
    )
    compound_fault = load_foundry_vignettes(
        DEFAULT_FOUNDRY_VIGNETTE_DIR, population_class=PopulationClass.COMPOUND_FAULT
    )
    ambiguous = load_foundry_vignettes(
        DEFAULT_FOUNDRY_VIGNETTE_DIR, population_class=PopulationClass.AMBIGUOUS
    )
    assert len(clean) >= 2
    assert len(unknown) >= 2
    assert len(known_fault) >= 2
    assert len(compound_fault) >= 2
    assert len(ambiguous) >= 2

    for vignette in vignettes:
        assert vignette.scenario_prompt
        assert vignette.notes_for_reviewer
        assert vignette.run_kind.value
        assert vignette.expected_claim_scope == "classification_only"
        assert isinstance(vignette.failure_ontology, FailureOntology)


def test_foundry_prevalence_loads_and_matches_inventory() -> None:
    vignettes = load_foundry_vignettes(DEFAULT_FOUNDRY_VIGNETTE_DIR)
    prevalence = load_foundry_prevalence()
    class_counts = Counter(v.population_class for v in vignettes)
    assert set(prevalence.classes) == set(PopulationClass)
    assert prevalence.total_vignettes == len(vignettes)
    assert prevalence_matches_vignettes(prevalence, class_counts=dict(class_counts))


def test_unknown_foundry_vignettes_use_non_executable_run_kinds() -> None:
    unknown = load_foundry_vignettes(
        DEFAULT_FOUNDRY_VIGNETTE_DIR, population_class=PopulationClass.UNKNOWN
    )
    for vignette in unknown:
        assert vignette.run_kind.value in {"synthetic", "recorded"}


def test_each_foundry_file_has_required_keys() -> None:
    for path in sorted(DEFAULT_FOUNDRY_VIGNETTE_DIR.glob("FND-VIG-*.json")):
        raw = json.loads(path.read_text(encoding="utf-8"))
        for field in REQUIRED_FOUNDRY_VIGNETTE_FIELDS:
            assert field in raw, f"{path.name} missing {field}"
        assert "treatment_outcome" not in raw
        assert "observed_uplift" not in raw


def test_foundry_rejects_treatment_outcome_field(tmp_path: Path) -> None:
    path = tmp_path / "bad.json"
    path.write_text(
        json.dumps(
            {
                "schema": "vulcan_continuum.foundry_vignette.v1",
                "vignette_id": "bad",
                "population_class": "clean_negative",
                "scenario_prompt": "x",
                "failure_ontology": {
                    "primary_cause": "none",
                    "outcome": "no_fault",
                },
                "run_kind": "synthetic",
                "notes_for_reviewer": "n",
                "treatment_outcome": "repaired",
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(FoundryVignetteError, match="treatment outcome"):
        load_foundry_vignette(path)


def test_foundry_rejects_nested_treatment_outcome_field(tmp_path: Path) -> None:
    path = tmp_path / "nested.json"
    path.write_text(
        json.dumps(
            {
                "schema": "vulcan_continuum.foundry_vignette.v1",
                "vignette_id": "nested",
                "population_class": "clean_negative",
                "scenario_prompt": "x",
                "failure_ontology": {
                    "primary_cause": "none",
                    "outcome": "no_fault",
                    "metadata": {"effect_size": 0.42},
                },
                "run_kind": "synthetic",
                "notes_for_reviewer": "n",
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(FoundryVignetteError, match="effect_size"):
        load_foundry_vignette(path)
