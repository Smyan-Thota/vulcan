"""Fail-closed tests for Wave 1 evidence slice 2 (PRV-003/004, EVD-003/007/010)."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from vulcan_continuum.evidence.bundle import (
    BundleManifest,
    BundleVerificationError,
    DisconnectedVerifier,
)
from vulcan_continuum.evidence.capture_gap import CaptureGap
from vulcan_continuum.evidence.completeness import (
    CompletenessGapKind,
    score_evidence_completeness,
)
from vulcan_continuum.evidence.envelope import EventEnvelope
from vulcan_continuum.evidence.log import EvidenceLog
from vulcan_continuum.evidence.otlp import load_otlp_mapping_notes, otlp_mapping_path
from vulcan_continuum.evidence.privacy import (
    assert_secrets_absent,
    hash_payload,
    redact_payload,
)
from vulcan_continuum.evidence.signing import (
    LocalTestSigningKey,
    SignatureStatus,
    SignatureTrustStore,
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


def _build_manifest(
    bundle_dir: Path,
    *,
    envelopes: list[EventEnvelope] | None = None,
) -> BundleManifest:
    log_path = bundle_dir / "evidence.jsonl"
    log = EvidenceLog(log_path)
    for envelope in envelopes or [_sample_envelope()]:
        log.append(envelope)
    return BundleManifest.from_evidence_log(
        log,
        trial_id="trial_alpha",
        run_id="run_001",
        created_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
    ).seal()


# --- PRV-003 / PRV-004: workload identity + signature stub ---


def test_unsigned_bundle_verifies_with_signature_absent(tmp_path: Path) -> None:
    bundle_dir = tmp_path / "bundle"
    _build_manifest(bundle_dir).save(bundle_dir)

    result = DisconnectedVerifier().verify(bundle_dir)
    assert result.signature_status == SignatureStatus.ABSENT


def test_signed_bundle_verifies_with_ephemeral_local_key(tmp_path: Path) -> None:
    bundle_dir = tmp_path / "bundle"
    key = LocalTestSigningKey.generate(identity_id="worker-test-1")
    trust = SignatureTrustStore()
    trust.add(key)

    _build_manifest(bundle_dir).sign(key).save(bundle_dir)

    result = DisconnectedVerifier().verify(bundle_dir, trust_store=trust)
    assert result.signature_status == SignatureStatus.VALID
    assert any("unchecked" in note or "PRV-004" in note for note in result.notes)


def test_bad_signature_fails_closed(tmp_path: Path) -> None:
    bundle_dir = tmp_path / "bundle"
    key = LocalTestSigningKey.generate()
    trust = SignatureTrustStore()
    trust.add(key)
    _build_manifest(bundle_dir).sign(key).save(bundle_dir)

    manifest_path = bundle_dir / "manifest.json"
    raw = json.loads(manifest_path.read_text(encoding="utf-8"))
    raw["signature"]["signature_hex"] = "ab" * 32
    manifest_path.write_text(json.dumps(raw) + "\n", encoding="utf-8")

    with pytest.raises(BundleVerificationError, match="signature verification failed"):
        DisconnectedVerifier().verify(bundle_dir, trust_store=trust)


def test_signed_bundle_without_trust_store_fails_closed(tmp_path: Path) -> None:
    bundle_dir = tmp_path / "bundle"
    key = LocalTestSigningKey.generate()
    _build_manifest(bundle_dir).sign(key).save(bundle_dir)

    with pytest.raises(BundleVerificationError, match="no trust_store"):
        DisconnectedVerifier().verify(bundle_dir)


def test_wrong_trust_key_fails_closed(tmp_path: Path) -> None:
    bundle_dir = tmp_path / "bundle"
    signer = LocalTestSigningKey.generate(identity_id="signer")
    other = LocalTestSigningKey.generate(identity_id="other")
    trust = SignatureTrustStore()
    trust.add(other)
    _build_manifest(bundle_dir).sign(signer).save(bundle_dir)

    with pytest.raises(BundleVerificationError, match="signature verification failed"):
        DisconnectedVerifier().verify(bundle_dir, trust_store=trust)


def test_signature_excluded_from_manifest_digest(tmp_path: Path) -> None:
    bundle_dir = tmp_path / "bundle"
    key = LocalTestSigningKey.generate()
    unsigned = _build_manifest(bundle_dir)
    signed = unsigned.sign(key)
    assert unsigned.manifest_digest == signed.manifest_digest
    assert signed.signature is not None
    assert "signature" not in unsigned.digest_payload()


# --- EVD-010: evidence completeness scoring ---


def test_completeness_score_against_checklist_not_event_count() -> None:
    required = ["tool.request", "tool.result", "policy.decision"]
    present = ["tool.request", "tool.result"]
    # Flood of irrelevant events must not inflate completeness.
    flooded = present + [f"noise.event.{i}" for i in range(500)]

    report = score_evidence_completeness(
        required_event_types=required,
        present_event_types=flooded,
        total_event_count=len(flooded),
    )

    assert report.score == pytest.approx(2 / 3)
    assert report.total_event_count == 502
    assert report.score != 1.0
    assert any(
        g.kind == CompletenessGapKind.MISSING_EVENT_TYPE and g.item == "policy.decision"
        for g in report.gaps
    )


def test_completeness_lists_capture_gaps_for_required_artifacts() -> None:
    report = score_evidence_completeness(
        required_event_types=["tool.request"],
        present_event_types=["tool.request"],
        required_artifacts=["secrets.env", "stdout.log"],
        present_artifacts=["secrets.env", "stdout.log"],
        capture_gaps={
            "secrets.env": CaptureGap.NOT_CAPTURED,
            "stdout.log": CaptureGap.RAW,
        },
    )
    assert report.score == pytest.approx(2 / 3)
    assert any(
        g.kind == CompletenessGapKind.CAPTURE_GAP and g.item == "secrets.env"
        for g in report.gaps
    )


def test_completeness_full_checklist_scores_one() -> None:
    report = score_evidence_completeness(
        required_event_types=["a", "b"],
        present_event_types=["b", "a", "a"],
        required_artifacts=["art"],
        present_artifacts=["art"],
        capture_gaps={"art": CaptureGap.REDACTED},
    )
    assert report.score == 1.0
    assert report.gaps == []


# --- EVD-007 deepen: privacy transforms ---


def test_redact_payload_removes_secrets_and_sets_capture_gap() -> None:
    secret = "supersecret-token-value-9f3a"
    payload = {
        "api_key": secret,
        "note": f"connected with {secret}",
        "tool": "curl",
    }
    result = redact_payload(payload, secret_values=[secret])
    assert result.capture_gap == CaptureGap.REDACTED
    assert result.retained_digest
    assert secret not in json.dumps(result.payload)
    assert secret not in json.dumps(result.report_safe_dict())
    assert_secrets_absent(result.report_safe_dict(), [secret])


def test_hash_payload_retains_digest_without_secrets() -> None:
    secret = "hmac-live-credential-should-not-leak"
    payload = {"authorization": f"Bearer {secret}", "body": "ok"}
    result = hash_payload(payload)
    assert result.capture_gap == CaptureGap.HASHED
    assert result.payload["content_digest"] == result.retained_digest
    assert secret not in json.dumps(result.payload)
    assert_secrets_absent(result.report_safe_dict(), [secret])


def test_assert_secrets_absent_fails_closed_on_leak() -> None:
    with pytest.raises(AssertionError, match="secret material"):
        assert_secrets_absent({"preview": "leak-me-now"}, ["leak-me-now"])


# --- EVD-003: OTLP mapping notes ---


def test_otlp_mapping_notes_exist_and_mention_spans_events() -> None:
    path = otlp_mapping_path()
    assert path.is_file()
    text = load_otlp_mapping_notes()
    lowered = text.lower()
    assert "span" in lowered
    assert "event" in lowered
    assert "developmental" in lowered
