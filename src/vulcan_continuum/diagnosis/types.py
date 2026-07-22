"""Detector result contracts (DGN-004)."""

from __future__ import annotations

from typing import Mapping

from pydantic import BaseModel, ConfigDict, Field, model_validator


class LocalizationRef(BaseModel):
    """Earliest-decisive or candidate localization reference."""

    model_config = ConfigDict(frozen=True)

    span_id: str
    event_type: str | None = None
    weight: float = Field(default=1.0, ge=0.0)


class CalibrationContext(BaseModel):
    """Confidence / calibration metadata accompanying a detector emission."""

    model_config = ConfigDict(frozen=True)

    confidence: float = Field(ge=0.0, le=1.0)
    temperature: float | None = Field(default=None, gt=0.0)
    method: str = "uncalibrated_stub"
    notes: str = ""


class DetectorResult(BaseModel):
    """DGN-004 detector output: distribution, localization, calibration, abstention."""

    model_config = ConfigDict(frozen=True)

    detector_id: str
    class_distribution: Mapping[str, float]
    localization: tuple[LocalizationRef, ...] = Field(default_factory=tuple)
    calibration: CalibrationContext
    evidence_span_ids: tuple[str, ...] = Field(default_factory=tuple)
    abstained: bool = False
    abstention_reason: str | None = None

    @model_validator(mode="after")
    def _validate_distribution_and_abstention(self) -> DetectorResult:
        if not self.detector_id.strip():
            raise ValueError("detector_id is required")
        total = sum(self.class_distribution.values())
        if self.abstained:
            if self.abstention_reason is None or not str(self.abstention_reason).strip():
                raise ValueError("abstention_reason is required when abstained=True")
            # Abstained emissions may carry an empty or singleton unknown mass.
            if self.class_distribution and abs(total - 1.0) > 1e-6 and abs(total) > 1e-6:
                raise ValueError(
                    "abstained class_distribution must sum to 0 or 1 when non-empty"
                )
            return self
        if not self.class_distribution:
            raise ValueError("non-abstaining DetectorResult requires class_distribution")
        if abs(total - 1.0) > 1e-6:
            raise ValueError(
                f"class_distribution must sum to 1.0 (got {total})"
            )
        for label, mass in self.class_distribution.items():
            if mass < 0.0:
                raise ValueError(f"negative mass for class {label!r}")
        return self

    @property
    def top_class(self) -> str | None:
        """Highest-mass class, or None when abstained / empty."""
        if self.abstained or not self.class_distribution:
            return None
        return max(self.class_distribution.items(), key=lambda item: item[1])[0]
