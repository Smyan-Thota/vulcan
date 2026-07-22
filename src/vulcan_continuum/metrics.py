"""Metric specifications and fail-closed emission (Gate W0)."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field, model_validator


class MetricSpecError(ValueError):
    """Raised when a metric specification is invalid."""


class MetricEmissionError(ValueError):
    """Raised when a metric cannot be emitted under constitution rules."""


class MetricSpec(BaseModel):
    """Declared metric with denominator and evidence predicate (Gate W0)."""

    name: str
    numerator: str
    denominator: str
    exclusions: list[str] = Field(default_factory=list)
    uncertainty_method: str
    evidence_predicate: str

    @model_validator(mode="after")
    def _denominator_declared(self) -> MetricSpec:
        if not self.denominator or not self.denominator.strip():
            raise MetricSpecError("metric spec requires a declared denominator")
        if not self.evidence_predicate or not self.evidence_predicate.strip():
            raise MetricSpecError("metric spec requires an evidence_predicate")
        return self


class MetricEmission(BaseModel):
    """A single metric emission attempt; refuses missing denominator values."""

    spec: MetricSpec
    numerator_value: int
    denominator_value: int | None = None
    exclusions_applied: list[str] = Field(default_factory=list)
    uncertainty: str | None = None

    def emit(self) -> dict[str, Any]:
        """Emit the metric or fail closed when denominator is absent."""
        if self.denominator_value is None:
            raise MetricEmissionError(
                f"cannot emit metric {self.spec.name!r} without denominator"
            )
        if self.denominator_value <= 0:
            raise MetricEmissionError(
                f"cannot emit metric {self.spec.name!r} with non-positive denominator"
            )
        rate = self.numerator_value / self.denominator_value
        return {
            "name": self.spec.name,
            "numerator": self.numerator_value,
            "denominator": self.denominator_value,
            "rate": rate,
            "exclusions": list(self.spec.exclusions) + list(self.exclusions_applied),
            "uncertainty_method": self.spec.uncertainty_method,
            "uncertainty": self.uncertainty,
            "evidence_predicate": self.spec.evidence_predicate,
        }
