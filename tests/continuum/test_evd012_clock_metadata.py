"""EVD-012 clock source, uncertainty, and ordering limitations."""

from __future__ import annotations

import pytest

from vulcan_continuum.evidence import (
    ClockMetadata,
    ClockMetadataError,
    ClockSource,
    default_harness_clock_metadata,
    extract_clock_metadata,
    merge_clock_into_provenance,
    require_clock_metadata_on_envelope_provenance,
)
from vulcan_continuum.evidence.envelope import EventEnvelope


def test_default_harness_clock_metadata_declares_limitations() -> None:
    clock = default_harness_clock_metadata()
    assert clock.source is ClockSource.SYSTEM_UTC
    assert clock.uncertainty_ms is not None
    assert clock.ordering_limitations
    assert "monotonic_seq" in clock.ordering_limitations[0]


def test_merge_clock_into_provenance() -> None:
    provenance = merge_clock_into_provenance({"run_kind": "synthetic"})
    clock = extract_clock_metadata(provenance)
    assert clock.requirement_id == "EVD-012"


def test_envelope_with_clock_provenance_round_trips() -> None:
    provenance = merge_clock_into_provenance({"component": "test"})
    envelope = EventEnvelope.create(
        trial_id="t1",
        run_id="r1",
        trace_id="c" * 32,
        actor="test",
        event_type="test.clock",
        monotonic_seq=1,
        provenance=provenance,
        payload={},
    )
    parsed = require_clock_metadata_on_envelope_provenance(envelope.provenance)
    assert parsed.skew_correction_ms == 0.0


def test_extract_clock_metadata_fails_closed_when_missing() -> None:
    with pytest.raises(ClockMetadataError, match="clock"):
        extract_clock_metadata({})
