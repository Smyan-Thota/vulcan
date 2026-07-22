"""Declared evaluation-set prevalence for EVL-002."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field, ValidationError, field_validator

from vulcan_continuum.foundry.population import PopulationClass

DEFAULT_PREVALENCE_PATH = Path("artifacts/continuum/foundry/prevalence.json")
PREVALENCE_SCHEMA = "vulcan_continuum.foundry_prevalence.v1"


class PrevalenceError(ValueError):
    """Raised when prevalence declaration is missing or inconsistent."""


class PopulationPrevalence(BaseModel):
    """Count and fraction for one EVL-002 population class."""

    count: int
    fraction: float

    @field_validator("count")
    @classmethod
    def _non_negative_count(cls, value: int) -> int:
        if value < 0:
            raise ValueError("count must be non-negative")
        return value

    @field_validator("fraction")
    @classmethod
    def _valid_fraction(cls, value: float) -> float:
        if not 0.0 <= value <= 1.0:
            raise ValueError("fraction must be between 0 and 1 inclusive")
        return value


class FoundryPrevalence(BaseModel):
    """Declared class→count/fraction map for foundry vignettes."""

    schema_id: str = Field(alias="schema", default=PREVALENCE_SCHEMA)
    total_vignettes: int
    classes: dict[PopulationClass, PopulationPrevalence]

    model_config = {"populate_by_name": True}

    @field_validator("classes")
    @classmethod
    def _all_population_classes_present(
        cls, value: dict[PopulationClass, PopulationPrevalence]
    ) -> dict[PopulationClass, PopulationPrevalence]:
        missing = set(PopulationClass) - set(value)
        if missing:
            names = ", ".join(sorted(member.value for member in missing))
            raise ValueError(f"missing prevalence for population classes: {names}")
        return value


def load_foundry_prevalence(path: Path | str | None = None) -> FoundryPrevalence:
    """Load and validate the foundry prevalence declaration."""
    source = Path(path) if path is not None else DEFAULT_PREVALENCE_PATH
    if not source.is_file():
        raise PrevalenceError(f"prevalence declaration not found: {source}")
    try:
        raw = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise PrevalenceError(
            f"prevalence declaration is corrupt or unreadable: {source}"
        ) from exc
    if not isinstance(raw, dict):
        raise PrevalenceError("prevalence declaration root must be a JSON object")
    try:
        return FoundryPrevalence.model_validate(raw)
    except (ValidationError, ValueError) as exc:
        raise PrevalenceError(f"prevalence declaration failed validation: {exc}") from exc


def prevalence_matches_vignettes(
    prevalence: FoundryPrevalence,
    *,
    class_counts: dict[PopulationClass, int],
) -> bool:
    """Return whether declared counts match observed vignette inventory."""
    if sum(class_counts.values()) != prevalence.total_vignettes:
        return False
    for population_class, entry in prevalence.classes.items():
        if class_counts.get(population_class, 0) != entry.count:
            return False
    return True
