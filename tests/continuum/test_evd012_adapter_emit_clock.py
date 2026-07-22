"""EVD-012 clock provenance on AdapterEvidenceContext emit path."""

from __future__ import annotations

from pathlib import Path

from vulcan_continuum.evidence import (
    CLOCK_PROVENANCE_KEY,
    AdapterEvidenceContext,
    EvidenceLog,
    extract_clock_metadata,
)
from vulcan_continuum.evidence.clock_metadata import ClockSource


def test_adapter_evidence_context_merges_clock_into_provenance(tmp_path: Path) -> None:
    log = EvidenceLog(tmp_path / "clock-emit.jsonl")
    ctx = AdapterEvidenceContext(
        trial_id="t-clock",
        run_id="r-clock",
        trace_id="c" * 32,
        actor="adapter",
        adapter_id="adapter-clock",
        provider="test",
        evidence_log=log,
        provenance_extras={"run_kind": "executable"},
    )
    prov = ctx.event_provenance()
    assert CLOCK_PROVENANCE_KEY in prov
    assert prov["run_kind"] == "executable"
    clock = extract_clock_metadata(prov)
    assert clock.source is ClockSource.SYSTEM_UTC
    assert clock.ordering_limitations

    envelope = ctx.emit_model_request_from_invoke(
        {
            "model": "grok-4.5",
            "resolved_model_id": "grok-4.5",
            "provider": "test",
        }
    )
    assert envelope is not None
    emitted_clock = extract_clock_metadata(envelope.provenance)
    assert emitted_clock.requirement_id == "EVD-012"
    assert "run_kind" in envelope.provenance


def test_adapter_evidence_keeps_capture_gaps_not_invented_success(tmp_path: Path) -> None:
    log = EvidenceLog(tmp_path / "gaps.jsonl")
    ctx = AdapterEvidenceContext(
        trial_id="t-gap",
        run_id="r-gap",
        trace_id="d" * 32,
        actor="adapter",
        adapter_id="adapter-gap",
        provider="test",
        evidence_log=log,
    )
    ctx.emit_model_request_from_invoke({"model": "m1", "provider": "test"})
    resp = ctx.emit_model_response_from_result(
        {"model": "m1", "provider": "test"},
        payload={"text": "hi"},
        invoke_succeeded=True,
    )
    assert resp is not None
    gaps = resp.payload.get("capture_gaps") or {}
    assert "usage" in gaps
    assert CLOCK_PROVENANCE_KEY in resp.provenance
