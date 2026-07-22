"""EVD-004 tool correlation and EVD-005 model evidence completeness."""

from __future__ import annotations

import pytest

from vulcan_continuum.evidence import (
    CaptureGap,
    ModelEvidenceError,
    ModelRequestEvidence,
    ModelResponseEvidence,
    ToolCorrelationError,
    ToolCorrelationTracker,
    check_request_evidence,
    check_response_evidence,
    emit_model_request_event,
    emit_model_response_event,
)


def test_evd004_separate_correlated_tool_events() -> None:
    tracker = ToolCorrelationTracker(
        trial_id="t1",
        run_id="r1",
        trace_id="a" * 32,
        actor="worker",
    )
    req = tracker.emit_request(tool_name="read_file")
    corr = req.provenance["correlation_id"]
    tracker.emit_authorization(
        correlation_id=corr,
        tool_name="read_file",
        allowed=True,
        audit_tag="adp010_allow",
    )
    tracker.emit_execution(correlation_id=corr, tool_name="read_file")
    tracker.emit_result(
        correlation_id=corr,
        tool_name="read_file",
        status="ok",
    )
    tracker.emit_observation(
        correlation_id=corr,
        tool_name="read_file",
        observation={"bytes_read": 42},
    )

    report = tracker.verify_correlation(corr)
    assert report.complete is True
    assert len(tracker.events_for(corr)) == 5
    event_types = {e.event_type for e in tracker.events_for(corr)}
    assert event_types == {
        "tool.request",
        "tool.authorization",
        "tool.execution",
        "tool.result",
        "tool.observation",
    }


def test_evd004_incomplete_correlation_fails_closed() -> None:
    tracker = ToolCorrelationTracker(
        trial_id="t1",
        run_id="r1",
        trace_id="b" * 32,
        actor="worker",
    )
    req = tracker.emit_request(tool_name="grep")
    corr = req.provenance["correlation_id"]
    tracker.emit_authorization(
        correlation_id=corr,
        tool_name="grep",
        allowed=False,
        audit_tag="adp010_deny_unknown_tool",
    )
    report = tracker.verify_correlation(corr)
    assert report.complete is False
    assert any(g.kind.value == "missing_event" for g in report.gaps)


def test_evd004_duplicate_stage_rejected() -> None:
    tracker = ToolCorrelationTracker(
        trial_id="t1",
        run_id="r1",
        trace_id="c" * 32,
        actor="worker",
    )
    req = tracker.emit_request(tool_name="read_file")
    corr = req.provenance["correlation_id"]
    with pytest.raises(ToolCorrelationError, match="duplicate stage"):
        tracker.emit_request(tool_name="read_file", correlation_id=corr)


def test_evd005_model_request_and_response_evidence() -> None:
    request_ev = ModelRequestEvidence(
        provider="anthropic",
        adapter_id="composer_worker",
        requested_model="claude-sonnet",
        resolved_model_id="claude-sonnet-20250701",
        parameters={"temperature": 0.0},
        capture_gaps={},
    )
    req_report = check_request_evidence(request_ev)
    assert req_report.complete is True

    response_ev = ModelResponseEvidence(
        provider="anthropic",
        adapter_id="composer_worker",
        requested_model="claude-sonnet",
        resolved_model_id="claude-sonnet-20250701",
        parameters={"temperature": 0.0},
        usage={"input_tokens": 10, "output_tokens": 5},
        provider_identifier="msg_abc123",
        capture_gaps={},
    )
    resp_report = check_response_evidence(response_ev)
    assert resp_report.complete is True

    req_event = emit_model_request_event(
        trial_id="t1",
        run_id="r1",
        trace_id="d" * 32,
        actor="adapter",
        evidence=request_ev,
        monotonic_seq=1,
    )
    resp_event = emit_model_response_event(
        trial_id="t1",
        run_id="r1",
        trace_id="d" * 32,
        actor="adapter",
        evidence=response_ev,
        monotonic_seq=2,
    )
    assert req_event.event_type == "model.request"
    assert resp_event.event_type == "model.response"


def test_evd005_capture_gaps_declared_for_missing_resolved_id() -> None:
    response_ev = ModelResponseEvidence(
        provider="openai",
        adapter_id="grok_supervisor",
        requested_model="grok-4.5",
        parameters={},
        usage={"total_tokens": 1},
        provider_identifier="resp-1",
        capture_gaps={"resolved_model_id": CaptureGap.NOT_CAPTURED.value},
    )
    report = check_response_evidence(response_ev)
    assert report.complete is True
    assert "resolved_model_id" in report.declared_capture_gaps[0]


def test_evd005_incomplete_response_evidence_rejected() -> None:
    incomplete = ModelResponseEvidence(
        provider="openai",
        adapter_id="a",
        requested_model="m",
        parameters={},
    )
    with pytest.raises(ModelEvidenceError, match="incomplete"):
        emit_model_response_event(
            trial_id="t1",
            run_id="r1",
            trace_id="e" * 32,
            actor="adapter",
            evidence=incomplete,
            monotonic_seq=1,
        )
