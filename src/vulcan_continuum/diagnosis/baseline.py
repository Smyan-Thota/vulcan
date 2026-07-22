"""Simple heuristic baseline detector over evidence event types (DGN-004/006/012)."""

from __future__ import annotations

from typing import Any, Mapping, Protocol, Sequence

from vulcan_continuum.diagnosis.leakage import (
    assert_no_label_leakage_event,
    sanitize_detector_input,
)
from vulcan_continuum.diagnosis.types import (
    CalibrationContext,
    DetectorResult,
    LocalizationRef,
)

BASELINE_DETECTOR_ID = "continuum.baseline.event_type_heuristic.v0"

# Map evidence event_type substrings → failure-class tokens.
# Intentionally free of fixture names / injected labels (DGN-006).
_EVENT_TYPE_CLASS_HINTS: tuple[tuple[str, str], ...] = (
    ("tool_contract", "tool_contract"),
    ("schema", "schema_mismatch"),
    ("verification", "verification_failure"),
    ("policy", "policy_violation"),
    ("timeout", "timeout"),
    ("cancel", "cancellation"),
)


class EvidenceEventLike(Protocol):
    """Minimal evidence event surface used by the baseline detector."""

    event_type: str
    content_digest: str


def _event_type_of(event: EvidenceEventLike | Mapping[str, Any]) -> str:
    if isinstance(event, Mapping):
        return str(event.get("event_type", "")).strip()
    return str(getattr(event, "event_type", "")).strip()


def _span_id_of(event: EvidenceEventLike | Mapping[str, Any], index: int) -> str:
    if isinstance(event, Mapping):
        digest = str(event.get("content_digest") or event.get("span_id") or "").strip()
    else:
        digest = str(getattr(event, "content_digest", "") or "").strip()
    return digest if digest else f"event[{index}]"


def _hint_class(event_type: str) -> str | None:
    lowered = event_type.lower()
    for needle, class_name in _EVENT_TYPE_CLASS_HINTS:
        if needle in lowered:
            return class_name
    return None


class BaselineEventTypeDetector:
    """Rule/heuristic detector using only evidence event types; may abstain."""

    detector_id: str = BASELINE_DETECTOR_ID

    def detect(
        self,
        raw_input: Mapping[str, Any],
        *,
        events: Sequence[EvidenceEventLike | Mapping[str, Any]] | Mapping[str, Any] | None = None,
    ) -> DetectorResult:
        """Sanitize input, then classify from event types only.

        ``raw_input`` must not contain DGN-006 leakage keys. Event types are
        taken from ``events`` when provided, else from ``raw_input["events"]``.
        """
        sanitized = sanitize_detector_input(raw_input)
        event_seq: Sequence[EvidenceEventLike | Mapping[str, Any]]
        if events is not None:
            if isinstance(events, Mapping):
                assert_no_label_leakage_event(events)
                event_seq = (events,)
            else:
                for event in events:
                    assert_no_label_leakage_event(event)
                event_seq = events
        else:
            maybe_events = sanitized.get("events", ())
            if not isinstance(maybe_events, (list, tuple)):
                raise TypeError("raw_input['events'] must be a sequence when events= is omitted")
            event_seq = maybe_events

        votes: dict[str, float] = {}
        localization: list[LocalizationRef] = []
        evidence_span_ids: list[str] = []

        for index, event in enumerate(event_seq):
            event_type = _event_type_of(event)
            span_id = _span_id_of(event, index)
            evidence_span_ids.append(span_id)
            hinted = _hint_class(event_type)
            if hinted is None:
                continue
            votes[hinted] = votes.get(hinted, 0.0) + 1.0
            localization.append(
                LocalizationRef(span_id=span_id, event_type=event_type, weight=1.0)
            )

        if not votes:
            return DetectorResult(
                detector_id=self.detector_id,
                class_distribution={"unknown": 1.0},
                localization=tuple(localization),
                calibration=CalibrationContext(
                    confidence=0.0,
                    method="baseline_event_type_heuristic",
                    notes="no matching event-type hints; abstained",
                ),
                evidence_span_ids=tuple(evidence_span_ids),
                abstained=True,
                abstention_reason="no_recognizable_event_type_hints",
            )

        total = sum(votes.values())
        distribution = {label: mass / total for label, mass in sorted(votes.items())}
        top_mass = max(distribution.values())
        return DetectorResult(
            detector_id=self.detector_id,
            class_distribution=distribution,
            localization=tuple(localization),
            calibration=CalibrationContext(
                confidence=float(top_mass),
                method="baseline_event_type_heuristic",
                notes="uncalibrated frequency over event-type hints",
            ),
            evidence_span_ids=tuple(evidence_span_ids),
            abstained=False,
            abstention_reason=None,
        )
