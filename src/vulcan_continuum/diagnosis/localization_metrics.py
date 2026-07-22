"""Earliest-decisive-transition vs eventual classification metrics (DGN-007)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Sequence

DGN007_REQUIREMENT_ID = "DGN-007"


class LocalizationMetricError(ValueError):
    """Raised when localization metrics cannot be computed (fail closed)."""

    def __init__(self, message: str, *, reason: str) -> None:
        super().__init__(message)
        self.reason = reason
        self.requirement_id = DGN007_REQUIREMENT_ID


@dataclass(frozen=True)
class TransitionObservation:
    """One observed transition point in a trial timeline."""

    transition_id: str
    sequence_no: int
    decisive: bool
    predicted_class: str | None = None


@dataclass(frozen=True)
class LocalizationMetricInput:
    """Inputs for DGN-007 separate accuracy measurements."""

    trial_id: str
    eventual_class: str
    transitions: tuple[TransitionObservation, ...] = field(default_factory=tuple)
    requirement_id: str = DGN007_REQUIREMENT_ID


def measure_earliest_decisive_accuracy(
    *,
    transitions: Sequence[TransitionObservation],
    ground_truth_class: str,
) -> dict[str, Any]:
    """DGN-007: measure accuracy at earliest decisive transition only."""
    if not ground_truth_class.strip():
        raise LocalizationMetricError(
            "ground_truth_class is required",
            reason="missing_ground_truth",
        )
    decisive = sorted(
        (t for t in transitions if t.decisive),
        key=lambda t: t.sequence_no,
    )
    if not decisive:
        return {
            "requirement_id": DGN007_REQUIREMENT_ID,
            "metric": "earliest_decisive_transition_accuracy",
            "measured": False,
            "reason": "no_decisive_transition",
        }
    earliest = decisive[0]
    if earliest.predicted_class is None:
        raise LocalizationMetricError(
            "DGN-007 decisive transition requires predicted_class",
            reason="missing_prediction",
        )
    correct = earliest.predicted_class.strip().lower() == ground_truth_class.strip().lower()
    return {
        "requirement_id": DGN007_REQUIREMENT_ID,
        "metric": "earliest_decisive_transition_accuracy",
        "measured": True,
        "transition_id": earliest.transition_id,
        "sequence_no": earliest.sequence_no,
        "predicted_class": earliest.predicted_class,
        "ground_truth_class": ground_truth_class,
        "correct": correct,
    }


def measure_eventual_classification_accuracy(
    *,
    predicted_class: str | None,
    ground_truth_class: str,
) -> dict[str, Any]:
    """DGN-007: measure eventual failure classification accuracy separately."""
    if not ground_truth_class.strip():
        raise LocalizationMetricError(
            "ground_truth_class is required",
            reason="missing_ground_truth",
        )
    if predicted_class is None or not predicted_class.strip():
        raise LocalizationMetricError(
            "DGN-007 eventual classification requires predicted_class",
            reason="missing_prediction",
        )
    correct = predicted_class.strip().lower() == ground_truth_class.strip().lower()
    return {
        "requirement_id": DGN007_REQUIREMENT_ID,
        "metric": "eventual_classification_accuracy",
        "predicted_class": predicted_class,
        "ground_truth_class": ground_truth_class,
        "correct": correct,
    }


def compute_localization_metrics(
    input_data: LocalizationMetricInput,
    *,
    eventual_predicted_class: str,
) -> dict[str, Any]:
    """DGN-007: compute both metrics; refuse conflating them into one score."""
    if not input_data.trial_id.strip():
        raise LocalizationMetricError("trial_id is required", reason="missing_trial_id")
    earliest = measure_earliest_decisive_accuracy(
        transitions=input_data.transitions,
        ground_truth_class=input_data.eventual_class,
    )
    eventual = measure_eventual_classification_accuracy(
        predicted_class=eventual_predicted_class,
        ground_truth_class=input_data.eventual_class,
    )
    if earliest.get("correct") == eventual.get("correct") and earliest.get("measured"):
        # Metrics may agree but MUST still be reported separately.
        pass
    return {
        "requirement_id": DGN007_REQUIREMENT_ID,
        "trial_id": input_data.trial_id,
        "earliest_decisive": earliest,
        "eventual_classification": eventual,
        "reported_separately": True,
    }


def refuse_conflated_localization_score(
    *,
    combined_score: float | None,
    earliest_score: float | None,
    eventual_score: float | None,
) -> None:
    """DGN-007: fail closed when localization metrics are collapsed."""
    if combined_score is not None and (
        earliest_score is not None or eventual_score is not None
    ):
        raise LocalizationMetricError(
            "DGN-007 refuses conflated localization score alongside separate metrics",
            reason="conflated_score",
        )
    if combined_score is not None:
        raise LocalizationMetricError(
            "DGN-007 requires separate earliest-decisive and eventual metrics",
            reason="conflated_score",
        )
