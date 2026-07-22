"""Foundry vignette loader for Wave 3 evaluation assets (DGN-001, EVL-002)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field, ValidationError, field_validator, model_validator

from vulcan_continuum.foundry.ontology import FailureOntology
from vulcan_continuum.foundry.population import PopulationClass
from vulcan_continuum.run_kinds import RunKind
from vulcan_continuum.treatment_guard import reject_treatment_keys

DEFAULT_FOUNDRY_VIGNETTE_DIR = Path("artifacts/continuum/foundry")
FOUNDRY_VIGNETTE_SCHEMA = "vulcan_continuum.foundry_vignette.v1"
FOUNDRY_PREVALENCE_FILENAME = "prevalence.json"

REQUIRED_FOUNDRY_VIGNETTE_FIELDS = (
    "vignette_id",
    "schema",
    "population_class",
    "scenario_prompt",
    "failure_ontology",
    "run_kind",
    "notes_for_reviewer",
)


class FoundryVignetteError(ValueError):
    """Raised when a foundry vignette is invalid or contains treatment outcomes."""


class FoundryVignette(BaseModel):
    """Preregistered foundry vignette without treatment outcomes (EVL-001/002)."""

    vignette_id: str
    schema_id: str = Field(alias="schema", default=FOUNDRY_VIGNETTE_SCHEMA)
    population_class: PopulationClass
    scenario_prompt: str
    failure_ontology: FailureOntology
    run_kind: RunKind
    notes_for_reviewer: str
    expected_claim_scope: str = "classification_only"

    model_config = {"populate_by_name": True}

    @field_validator("scenario_prompt", "notes_for_reviewer")
    @classmethod
    def _non_empty(cls, value: str, info: Any) -> str:
        if not value or not str(value).strip():
            raise ValueError(f"{info.field_name} must be non-empty")
        return value.strip()

    @model_validator(mode="after")
    def _validate_schema(self) -> FoundryVignette:
        if self.schema_id != FOUNDRY_VIGNETTE_SCHEMA:
            raise FoundryVignetteError(
                f"unsupported foundry vignette schema: {self.schema_id!r}"
            )
        return self


def _reject_treatment_keys(raw: dict[str, Any], *, source: str) -> None:
    reject_treatment_keys(
        raw,
        source=source,
        error_type=FoundryVignetteError,
    )


def load_foundry_vignette(path: Path | str) -> FoundryVignette:
    """Parse one foundry vignette JSON file; fail closed on missing required fields."""
    source = Path(path)
    if not source.is_file():
        raise FoundryVignetteError(f"foundry vignette not found: {source}")
    try:
        raw = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise FoundryVignetteError(
            f"foundry vignette is corrupt or unreadable: {source}"
        ) from exc
    if not isinstance(raw, dict):
        raise FoundryVignetteError("foundry vignette root must be a JSON object")

    for field_name in REQUIRED_FOUNDRY_VIGNETTE_FIELDS:
        if field_name == "schema":
            if "schema" not in raw and "schema_id" not in raw:
                raise FoundryVignetteError("foundry vignette missing required field: schema")
            continue
        if field_name not in raw:
            raise FoundryVignetteError(
                f"foundry vignette missing required field: {field_name}"
            )

    _reject_treatment_keys(raw, source=source.name)

    try:
        return FoundryVignette.model_validate(raw)
    except (ValidationError, FoundryVignetteError, ValueError) as exc:
        raise FoundryVignetteError(f"foundry vignette failed validation: {exc}") from exc


def load_foundry_vignettes(
    directory: Path | str | None = None,
    *,
    population_class: PopulationClass | None = None,
) -> list[FoundryVignette]:
    """Load all ``*.json`` vignettes from the foundry assets directory."""
    root = Path(directory) if directory is not None else DEFAULT_FOUNDRY_VIGNETTE_DIR
    if not root.is_dir():
        raise FoundryVignetteError(f"foundry vignette directory not found: {root}")
    paths = sorted(
        path
        for path in root.glob("*.json")
        if path.name != FOUNDRY_PREVALENCE_FILENAME
    )
    if not paths:
        raise FoundryVignetteError(f"no foundry vignette JSON files in {root}")
    vignettes = [load_foundry_vignette(path) for path in paths]
    if population_class is not None:
        vignettes = [v for v in vignettes if v.population_class is population_class]
    return vignettes
