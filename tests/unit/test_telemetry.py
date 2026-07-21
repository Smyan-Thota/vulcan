"""Unit tests for telemetry span/event helpers."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from repair_harness.schema import SpanStatus, new_trace_id, new_worker_id
from repair_harness.telemetry import (
    HARNESS_EVENT_NAMES,
    OTEL_SPAN_NAMES,
    TelemetryContext,
    create_event,
    create_span,
    harness_attribute,
    merge_harness_attributes,
)

_TS = datetime(2026, 7, 21, 8, 0, 0, tzinfo=timezone.utc)


def _ctx() -> TelemetryContext:
    return TelemetryContext(
        trace_id=new_trace_id(),
        run_id="run_" + "1" * 32,
        episode_id="ep_" + "2" * 32,
        worker_id=new_worker_id(),
        fixture_id="f3_test_failure_v1",
        stage="baseline",
        attempt=0,
        workspace_tree_hash="a" * 64,
    )


class TestTelemetryHelpers:
    def test_harness_attribute_prefix(self) -> None:
        key, _ = harness_attribute("fixture_id", "f1")
        assert key == "agent_harness.fixture_id"

    def test_merge_harness_attributes(self) -> None:
        merged = merge_harness_attributes({"agent_harness.stage": "x"}, stage="y")
        assert merged["agent_harness.stage"] == "y"

    def test_create_span_sets_correlation_fields(self) -> None:
        ctx = _ctx()
        span = create_span(ctx, "execute_tool", duration_ms=25, timestamp=_TS)
        assert span.name == "execute_tool"
        assert span.run_id == ctx.run_id
        assert span.fixture_id == ctx.fixture_id
        assert span.duration_ms == 25
        assert span.attributes["agent_harness.span_name"] == "execute_tool"

    def test_create_event_sets_error_type(self) -> None:
        ctx = _ctx()
        event = create_event(
            ctx,
            "failure.detected",
            status=SpanStatus.ERROR,
            error_type="ValidationError",
            timestamp=_TS,
        )
        assert event.event_name == "failure.detected"
        assert event.error_type == "ValidationError"
        assert event.attributes["error.type"] == "ValidationError"
        assert event.duration_ms is None

    def test_rejects_unknown_span_name(self) -> None:
        with pytest.raises(ValueError, match="unknown otel span name"):
            create_span(_ctx(), "not.a.real.span")

    def test_rejects_unknown_event_name(self) -> None:
        with pytest.raises(ValueError, match="unknown harness event name"):
            create_event(_ctx(), "not.a.real.event")

    def test_sequence_numbers_increment(self) -> None:
        ctx = _ctx()
        span = create_span(ctx, "agent.turn", timestamp=_TS)
        event = create_event(ctx, "agent.action.selected", timestamp=_TS)
        assert span.sequence_no == 0
        assert event.sequence_no == 1

    def test_otel_and_event_name_lists_cover_expected_values(self) -> None:
        assert "execute_tool" in OTEL_SPAN_NAMES
        assert "failure.detected" in HARNESS_EVENT_NAMES
