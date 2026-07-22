"""Detector interface tests: DGN-004 output shape, DGN-006 leakage, abstention."""

from __future__ import annotations

import pytest

from vulcan_continuum.diagnosis import (
    BASELINE_DETECTOR_ID,
    LEAKAGE_BANNED_KEYS,
    BaselineEventTypeDetector,
    CalibrationContext,
    DetectorResult,
    LabelLeakageError,
    LocalizationRef,
    assert_no_label_leakage,
    sanitize_detector_input,
)


def test_detector_result_includes_dgn004_fields() -> None:
    result = DetectorResult(
        detector_id="test.detector",
        class_distribution={"tool_contract": 0.7, "unknown": 0.3},
        localization=(
            LocalizationRef(span_id="abc123", event_type="tool_contract.violation", weight=1.0),
        ),
        calibration=CalibrationContext(confidence=0.7, method="unit_test"),
        evidence_span_ids=("abc123",),
        abstained=False,
    )
    assert result.class_distribution["tool_contract"] == 0.7
    assert result.localization[0].span_id == "abc123"
    assert result.calibration.confidence == 0.7
    assert result.evidence_span_ids == ("abc123",)
    assert result.abstained is False
    assert result.top_class == "tool_contract"


def test_detector_result_abstention_requires_reason() -> None:
    with pytest.raises(Exception):
        DetectorResult(
            detector_id="test.detector",
            class_distribution={"unknown": 1.0},
            calibration=CalibrationContext(confidence=0.0),
            abstained=True,
            abstention_reason=None,
        )


@pytest.mark.parametrize(
    "banned_key",
    sorted(
        {
            "fixture_id",
            "injected_label",
            "oracle_result",
            "treatment_outcome",
            "future_events",
        }
    ),
)
def test_assert_no_label_leakage_rejects_banned_keys(banned_key: str) -> None:
    payload = {"events": [], banned_key: "secret"}
    with pytest.raises(LabelLeakageError) as exc:
        assert_no_label_leakage(payload)
    assert exc.value.key == banned_key


def test_sanitize_rejects_nested_leakage() -> None:
    payload = {
        "events": [{"event_type": "ok"}],
        "meta": {"nested": {"injected_label": "F1"}},
    }
    with pytest.raises(LabelLeakageError) as exc:
        sanitize_detector_input(payload)
    assert exc.value.key == "injected_label"
    assert "injected_label" in LEAKAGE_BANNED_KEYS


def test_sanitize_accepts_clean_input() -> None:
    payload = {
        "events": [
            {"event_type": "tool_contract.violation", "content_digest": "a" * 64},
        ],
        "decision_time": "2026-07-22T00:00:00Z",
    }
    cleaned = sanitize_detector_input(payload)
    assert cleaned["events"][0]["event_type"] == "tool_contract.violation"
    assert "fixture_id" not in cleaned


def test_baseline_detector_classifies_from_event_types() -> None:
    detector = BaselineEventTypeDetector()
    result = detector.detect(
        {
            "events": [
                {
                    "event_type": "tool_contract.violation",
                    "content_digest": "b" * 64,
                },
                {
                    "event_type": "verification.failed",
                    "content_digest": "c" * 64,
                },
            ]
        }
    )
    assert result.detector_id == BASELINE_DETECTOR_ID
    assert result.abstained is False
    assert "tool_contract" in result.class_distribution
    assert "verification_failure" in result.class_distribution
    assert abs(sum(result.class_distribution.values()) - 1.0) < 1e-9
    assert len(result.evidence_span_ids) == 2


def test_baseline_detector_abstains_without_hints() -> None:
    detector = BaselineEventTypeDetector()
    result = detector.detect(
        {
            "events": [
                {"event_type": "heartbeat.ok", "content_digest": "d" * 64},
            ]
        }
    )
    assert result.abstained is True
    assert result.abstention_reason == "no_recognizable_event_type_hints"
    assert result.top_class is None
    assert result.calibration.confidence == 0.0


def test_baseline_detector_rejects_leaking_input_before_inference() -> None:
    detector = BaselineEventTypeDetector()
    with pytest.raises(LabelLeakageError):
        detector.detect(
            {
                "fixture_id": "f1_tool_contract",
                "events": [
                    {"event_type": "tool_contract.violation", "content_digest": "e" * 64},
                ],
            }
        )


def test_baseline_detector_rejects_leaking_events_kwarg() -> None:
    detector = BaselineEventTypeDetector()
    with pytest.raises(LabelLeakageError) as exc:
        detector.detect(
            {"events": []},
            events=[
                {
                    "event_type": "tool_contract.violation",
                    "content_digest": "f" * 64,
                    "injected_label": "F1",
                },
            ],
        )
    assert exc.value.key == "injected_label"


def test_baseline_detector_rejects_dict_events_kwarg_with_banned_key() -> None:
    detector = BaselineEventTypeDetector()
    with pytest.raises(LabelLeakageError) as exc:
        detector.detect(
            {"events": []},
            events={
                "event_type": "tool_contract.violation",
                "content_digest": "g" * 64,
                "injected_label": "F1",
            },
        )
    assert exc.value.key == "injected_label"


def test_baseline_detector_treats_mapping_events_kwarg_as_single_event() -> None:
    detector = BaselineEventTypeDetector()
    result = detector.detect(
        {"events": []},
        events={
            "event_type": "tool_contract.violation",
            "content_digest": "h" * 64,
        },
    )
    assert result.abstained is False
    assert "tool_contract" in result.class_distribution
    assert len(result.evidence_span_ids) == 1


def test_baseline_detector_rejects_object_event_with_injected_label_attr() -> None:
    class EventWithLeakage:
        event_type = "tool_contract.violation"
        content_digest = "i" * 64
        injected_label = "F1"

    detector = BaselineEventTypeDetector()
    with pytest.raises(LabelLeakageError) as exc:
        detector.detect({"events": []}, events=[EventWithLeakage()])
    assert exc.value.key == "injected_label"
