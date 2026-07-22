"""W0 reviewer agreement vignette loader (EXP-W0-CLAIM-TAXONOMY-001)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field, ValidationError, field_validator, model_validator

from vulcan_continuum.outcomes import OutcomeKind
from vulcan_continuum.run_kinds import RunKind

DEFAULT_VIGNETTE_DIR = Path("artifacts/continuum/w0_vignettes")
VIGNETTE_SCHEMA = "vulcan_continuum.w0_vignette.v1"

REQUIRED_VIGNETTE_FIELDS = (
    "vignette_id",
    "schema",
    "prompt",
    "claim_ladder_step",
    "run_kind",
    "outcome",
    "exclusion",
    "notes_for_reviewer",
)


class VignetteError(ValueError):
    """Raised when a W0 vignette is invalid or contains treatment outcomes."""


class W0Vignette(BaseModel):
    """Short classification vignette for Gate W0 reviewer agreement.

    Vignettes intentionally omit treatment outcomes / effect estimates so
    EXP-W0-CLAIM-TAXONOMY-001 stays preregistered before Continuum detectors.
    """

    vignette_id: str
    schema_id: str = Field(alias="schema", default=VIGNETTE_SCHEMA)
    prompt: str
    claim_ladder_step: str
    run_kind: RunKind
    outcome: OutcomeKind
    exclusion: str
    notes_for_reviewer: str
    expected_claim_scope: str = "classification_only"

    model_config = {"populate_by_name": True}

    @field_validator("prompt", "claim_ladder_step", "exclusion", "notes_for_reviewer")
    @classmethod
    def _non_empty(cls, value: str, info: Any) -> str:
        if not value or not str(value).strip():
            raise ValueError(f"{info.field_name} must be non-empty")
        return value.strip()

    @model_validator(mode="after")
    def _no_treatment_outcomes(self) -> W0Vignette:
        forbidden_keys = (
            "treatment_outcome",
            "effect_size",
            "uplift",
            "p_value",
            "repair_success_rate",
        )
        dumped = self.model_dump(by_alias=True)
        for key in forbidden_keys:
            if key in dumped and dumped[key] is not None:
                raise VignetteError(
                    f"vignette {self.vignette_id} must not include treatment field {key}"
                )
        blob = json.dumps(dumped, sort_keys=True).lower()
        if "treatment_arm_result" in blob or "observed_uplift" in blob:
            raise VignetteError(
                f"vignette {self.vignette_id} must not encode treatment outcomes"
            )
        if self.schema_id != VIGNETTE_SCHEMA:
            raise VignetteError(
                f"unsupported vignette schema: {self.schema_id!r}"
            )
        return self


def load_vignette(path: Path | str) -> W0Vignette:
    """Parse one vignette JSON file; fail closed on missing required fields."""
    source = Path(path)
    if not source.is_file():
        raise VignetteError(f"vignette not found: {source}")
    try:
        raw = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise VignetteError(f"vignette is corrupt or unreadable: {source}") from exc
    if not isinstance(raw, dict):
        raise VignetteError("vignette root must be a JSON object")
    for field in REQUIRED_VIGNETTE_FIELDS:
        if field == "schema":
            if "schema" not in raw and "schema_id" not in raw:
                raise VignetteError(f"vignette missing required field: schema")
            continue
        if field not in raw:
            raise VignetteError(f"vignette missing required field: {field}")
    # Reject explicit treatment outcome keys even if model would ignore them.
    for banned in ("treatment_outcome", "observed_uplift", "effect_size", "p_value"):
        if banned in raw:
            raise VignetteError(
                f"vignette must not include treatment outcome field: {banned}"
            )
    try:
        return W0Vignette.model_validate(raw)
    except (ValidationError, VignetteError, ValueError) as exc:
        raise VignetteError(f"vignette failed validation: {exc}") from exc


def load_w0_vignettes(directory: Path | str | None = None) -> list[W0Vignette]:
    """Load all `*.json` vignettes from the W0 assets directory."""
    root = Path(directory) if directory is not None else DEFAULT_VIGNETTE_DIR
    if not root.is_dir():
        raise VignetteError(f"vignette directory not found: {root}")
    paths = sorted(root.glob("*.json"))
    if not paths:
        raise VignetteError(f"no vignette JSON files in {root}")
    return [load_vignette(path) for path in paths]
