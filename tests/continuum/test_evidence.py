"""Fail-closed tests for Wave 1 evidence substrate slice 1."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest
from pydantic import ValidationError

from vulcan_continuum.evidence.artifact_store import ContinuumArtifactStore
from vulcan_continuum.evidence.bundle import (
    BundleManifest,
    BundleVerificationError,
    DisconnectedVerifier,
)
from vulcan_continuum.evidence.capture_gap import CaptureGap
from vulcan_continuum.evidence.envelope import (
    EVENT_ENVELOPE_SCHEMA,
    EventEnvelope,
)
from vulcan_continuum.evidence.log import (
    AppendStatus,
    EvidenceLog,
    EvidenceLogError,
    GENESIS_HASH,
)
from vulcan_continuum.evidence.trace_context import (
    TraceContextError,
    format_traceparent,
    parse_traceparent,
)


def _sample_envelope(**overrides: object) -> EventEnvelope:
    base = {
        "trial_id": "trial_alpha",
        "run_id": "run_001",
        "trace_id": "a" * 32,
        "actor": "harness.worker",
        "event_type": "tool.request",
        "wall_time": datetime(2026, 1, 1, tzinfo=timezone.utc),
        "monotonic_seq": 1,
        "provenance": {"component": "test"},
        "payload": {"tool": "read_file"},
    }
    base.update(overrides)
    return EventEnvelope.create(**base)


def _seal_bundle(
    bundle_dir: Path,
    *,
    artifact_digests: list[str] | None = None,
    capture_gaps: dict[str, CaptureGap] | None = None,
    envelopes: list[EventEnvelope] | None = None,
) -> Path:
    log_path = bundle_dir / "evidence.jsonl"
    log = EvidenceLog(log_path)
    for envelope in envelopes or [_sample_envelope()]:
        log.append(envelope)
    manifest = BundleManifest.from_evidence_log(
        log,
        trial_id="trial_alpha",
        run_id="run_001",
        created_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        artifact_digests=artifact_digests,
        capture_gaps=capture_gaps,
    ).seal()
    manifest.save(bundle_dir)
    return log_path


def test_event_envelope_requires_fields_and_is_immutable() -> None:
    envelope = _sample_envelope()
    assert envelope.schema_version == EVENT_ENVELOPE_SCHEMA
    assert envelope.wall_time.tzinfo is not None
    with pytest.raises(ValidationError, match="content_digest"):
        EventEnvelope(
            trial_id="trial_alpha",
            run_id="run_001",
            trace_id="a" * 32,
            actor="harness.worker",
            event_type="tool.request",
            wall_time=datetime(2026, 1, 1, tzinfo=timezone.utc),
            content_digest="f" * 64,
        )
    with pytest.raises(ValidationError, match="frozen"):
        envelope.trial_id = "mutated"  # type: ignore[misc]


def test_event_envelope_missing_required_field_rejected() -> None:
    with pytest.raises(ValueError, match="actor"):
        _sample_envelope(actor="")


def test_event_envelope_canonical_json_sorted_keys() -> None:
    envelope = _sample_envelope()
    parsed = json.loads(envelope.to_canonical_json())
    assert list(parsed.keys()) == sorted(parsed.keys())


def test_capture_gap_values() -> None:
    envelope = _sample_envelope(capture_gap=CaptureGap.REDACTED)
    assert envelope.capture_gap == CaptureGap.REDACTED


def test_traceparent_round_trip() -> None:
    trace_id = "4bf92f3577b34da6a3ce929d0e0e4736"
    parent_id = "00f067aa0ba902b7"
    header = format_traceparent(trace_id=trace_id, parent_id=parent_id, flags="01")
    parsed = parse_traceparent(header)
    assert parsed.trace_id == trace_id
    assert parsed.parent_id == parent_id
    assert parsed.sampled is True


@pytest.mark.parametrize(
    "value",
    [
        "",
        "not-a-traceparent",
        "00-00000000000000000000000000000000-00f067aa0ba902b7-01",
        "00-4bf92f3577b34da6a3ce929d0e0e4736-0000000000000000-01",
        "01-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01",
        "00-4bf92f3577b34da6a3ce929d0e0e4736-short-01",
    ],
)
def test_malformed_traceparent_rejected(value: str) -> None:
    with pytest.raises(TraceContextError):
        parse_traceparent(value)


def test_evidence_log_append_and_hash_chain(tmp_path: Path) -> None:
    log_path = tmp_path / "evidence.jsonl"
    log = EvidenceLog(log_path)
    first = _sample_envelope(monotonic_seq=1)
    second = _sample_envelope(
        monotonic_seq=2,
        event_type="tool.result",
        payload={"status": "ok"},
    )

    result1 = log.append(first)
    result2 = log.append(second)

    assert result1.status == AppendStatus.APPENDED
    assert result1.record_seq == 0
    assert result2.status == AppendStatus.APPENDED
    assert result2.record_seq == 1
    assert log.records[0].prev_hash == GENESIS_HASH
    assert log.records[1].prev_hash == log.records[0].record_hash
    log.verify_chain()

    reloaded = EvidenceLog(log_path)
    assert len(reloaded.records) == 2
    reloaded.verify_chain()


def test_duplicate_append_detected_without_duplicating_facts(tmp_path: Path) -> None:
    log_path = tmp_path / "evidence.jsonl"
    log = EvidenceLog(log_path)
    envelope = _sample_envelope()

    first = log.append(envelope)
    duplicate = log.append(envelope)

    assert first.status == AppendStatus.APPENDED
    assert duplicate.status == AppendStatus.DUPLICATE
    assert duplicate.record_seq is None
    assert len(log.records) == 1


def test_tampered_record_detected_on_reload(tmp_path: Path) -> None:
    log_path = tmp_path / "evidence.jsonl"
    log = EvidenceLog(log_path)
    log.append(_sample_envelope())

    lines = log_path.read_text(encoding="utf-8").splitlines()
    record = json.loads(lines[0])
    record["record_hash"] = "f" * 64
    log_path.write_text(json.dumps(record) + "\n", encoding="utf-8")

    with pytest.raises(EvidenceLogError, match="hash mismatch|broken"):
        EvidenceLog(log_path)


def test_truncated_prefix_remains_chain_valid_without_sealed_tip(tmp_path: Path) -> None:
    """Hash chains alone cannot detect suffix truncation; sealed tip is required."""
    log_path = tmp_path / "evidence.jsonl"
    log = EvidenceLog(log_path)
    log.append(_sample_envelope(monotonic_seq=1))
    log.append(
        _sample_envelope(
            monotonic_seq=2,
            event_type="tool.result",
            payload={"status": "ok"},
        )
    )

    lines = log_path.read_text(encoding="utf-8").splitlines()
    log_path.write_text(lines[0] + "\n", encoding="utf-8")

    reloaded = EvidenceLog(log_path)
    assert len(reloaded.records) == 1
    reloaded.verify_chain()


def test_reordered_log_detected(tmp_path: Path) -> None:
    log_path = tmp_path / "evidence.jsonl"
    log = EvidenceLog(log_path)
    log.append(_sample_envelope(monotonic_seq=1))
    log.append(
        _sample_envelope(
            monotonic_seq=2,
            event_type="tool.result",
            payload={"status": "ok"},
        )
    )

    lines = log_path.read_text(encoding="utf-8").splitlines()
    log_path.write_text("\n".join(reversed(lines)) + "\n", encoding="utf-8")

    with pytest.raises(EvidenceLogError, match="prev_hash|sequence"):
        EvidenceLog(log_path)


def test_artifact_store_put_get_and_preview(tmp_path: Path) -> None:
    store = ContinuumArtifactStore(tmp_path / "artifacts")
    data = b"api_key=supersecret payload"
    ref = store.put_bytes(data, path="logs/output.bin", include_preview=True)
    assert store.exists(ref.digest)
    assert store.get_bytes(ref.digest) == data
    preview = store.preview_text(data.decode("utf-8"))
    assert "supersecret" not in preview


def test_disconnected_verifier_accepts_valid_bundle(tmp_path: Path) -> None:
    bundle_dir = tmp_path / "bundle"
    artifacts = ContinuumArtifactStore(bundle_dir / "artifacts")
    ref = artifacts.put_text("hello evidence", path="notes.txt")

    _seal_bundle(
        bundle_dir,
        artifact_digests=[ref.digest],
        capture_gaps={"notes.txt": CaptureGap.REDACTED},
        envelopes=[_sample_envelope(payload={"artifact": ref.digest})],
    )

    DisconnectedVerifier().verify(bundle_dir)


def test_disconnected_verifier_rejects_tampered_manifest(tmp_path: Path) -> None:
    bundle_dir = tmp_path / "bundle"
    _seal_bundle(bundle_dir)

    manifest_path = bundle_dir / "manifest.json"
    raw = json.loads(manifest_path.read_text(encoding="utf-8"))
    raw["trial_id"] = "tampered"
    manifest_path.write_text(json.dumps(raw) + "\n", encoding="utf-8")

    with pytest.raises(BundleVerificationError, match="manifest_digest"):
        DisconnectedVerifier().verify(bundle_dir)


def test_disconnected_verifier_rejects_missing_artifact(tmp_path: Path) -> None:
    bundle_dir = tmp_path / "bundle"
    _seal_bundle(
        bundle_dir,
        artifact_digests=["a" * 64],
    )

    with pytest.raises(BundleVerificationError, match="artifact missing"):
        DisconnectedVerifier().verify(bundle_dir)


def test_disconnected_verifier_rejects_truncated_log(tmp_path: Path) -> None:
    bundle_dir = tmp_path / "bundle"
    log_path = _seal_bundle(
        bundle_dir,
        envelopes=[
            _sample_envelope(monotonic_seq=1),
            _sample_envelope(
                monotonic_seq=2,
                event_type="tool.result",
                payload={"status": "ok"},
            ),
        ],
    )
    lines = log_path.read_text(encoding="utf-8").splitlines()
    log_path.write_text(lines[0] + "\n", encoding="utf-8")

    with pytest.raises(
        BundleVerificationError,
        match="truncation|head_hash|evidence_log_digest|count",
    ):
        DisconnectedVerifier().verify(bundle_dir)


def test_disconnected_verifier_rejects_suffix_insertion(tmp_path: Path) -> None:
    bundle_dir = tmp_path / "bundle"
    log_path = _seal_bundle(bundle_dir, envelopes=[_sample_envelope(monotonic_seq=1)])
    EvidenceLog(log_path).append(
        _sample_envelope(
            monotonic_seq=2,
            event_type="tool.result",
            payload={"status": "forged"},
        )
    )

    with pytest.raises(
        BundleVerificationError,
        match="truncation|insertion|head_hash|evidence_log_digest|count",
    ):
        DisconnectedVerifier().verify(bundle_dir)


def test_disconnected_verifier_rejects_artifact_content_swap(tmp_path: Path) -> None:
    bundle_dir = tmp_path / "bundle"
    artifacts = ContinuumArtifactStore(bundle_dir / "artifacts")
    ref = artifacts.put_text("hello evidence", path="notes.txt")
    _seal_bundle(bundle_dir, artifact_digests=[ref.digest])

    object_path = bundle_dir / "artifacts" / "objects" / ref.digest[:2] / ref.digest[2:]
    object_path.write_bytes(b"TAMPERED CONTENT")

    with pytest.raises(BundleVerificationError, match="artifact content digest"):
        DisconnectedVerifier().verify(bundle_dir)
