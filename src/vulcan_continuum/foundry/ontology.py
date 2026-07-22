"""Failure ontology dimensions for diagnosis (DGN-001 start)."""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, ConfigDict, Field


class FailureDimension(str, Enum):
    """DGN-001: distinguishable failure-ontology axes."""

    PRIMARY_CAUSE = "primary_cause"
    CONTRIBUTING_CONDITION = "contributing_condition"
    PROPAGATED_SYMPTOM = "propagated_symptom"
    DETECTION = "detection"
    INTERVENTION = "intervention"
    OUTCOME = "outcome"


FAILURE_ONTOLOGY_DIMENSIONS: frozenset[FailureDimension] = frozenset(FailureDimension)


class FailureOntology(BaseModel):
    """Composable failure-ontology slice for a foundry vignette or diagnosis record."""

    model_config = ConfigDict(frozen=True)

    primary_cause: str | None = None
    contributing_condition: str | None = None
    propagated_symptom: str | None = None
    detection: str | None = None
    intervention: str | None = None
    outcome: str | None = None
    notes: str = Field(default="")

    def dimension_values(self) -> dict[FailureDimension, str | None]:
        """Return all DGN-001 dimensions with their current values."""
        return {
            FailureDimension.PRIMARY_CAUSE: self.primary_cause,
            FailureDimension.CONTRIBUTING_CONDITION: self.contributing_condition,
            FailureDimension.PROPAGATED_SYMPTOM: self.propagated_symptom,
            FailureDimension.DETECTION: self.detection,
            FailureDimension.INTERVENTION: self.intervention,
            FailureDimension.OUTCOME: self.outcome,
        }

    def populated_dimensions(self) -> tuple[FailureDimension, ...]:
        """Dimensions with non-empty values."""
        return tuple(
            dim
            for dim, value in self.dimension_values().items()
            if value is not None and str(value).strip()
        )
