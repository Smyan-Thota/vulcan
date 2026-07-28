"""Tests for CCR proof bundle sealing/loading (P2.1)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from vulcan_continuum.ccr.proof_bundle import (
    CCR_SEALED_EVENT,
    CCR_STEP_EVENT,
    load_tape_from_bundle,
    seal_tape_bundle,
)
from vulcan_continuum.ccr.recorder import record_fixture_run
from vulcan_continuum.ccr.tape import CcrError
from vulcan_continuum.evidence.bundle import (
    BundleVerificationError,
    DisconnectedVerifier,
)
from vulcan_continuum.evidence.signing import (
    LocalTestSigningKey,
    SignatureStatus,
    SignatureTrustStore,
)


def _record_f3(tmp_path: Path) -> tuple[object, Path]:
    result = record_fixture_run("f3", tmp_path / "bundle")
    return result, tmp_path / "bundle"


def test_seal_tape_bundle_verifies_unsigned(tmp_path: Path) -> None:
    result, bundle_dir = _record_f3(tmp_path)
    tape = result.tape  # type: ignore[attr-defined]

    manifest = seal_tape_bundle(tape, bundle_dir)

    verification = DisconnectedVerifier().verify(bundle_dir)
    assert verification.signature_status == SignatureStatus.ABSENT
    assert (bundle_dir / "manifest.json").is_file()
    assert (bundle_dir / "evidence.jsonl").is_file()
    assert manifest.manifest_digest is not None


def test_seal_tape_bundle_records_step_and_sealed_envelopes(tmp_path: Path) -> None:
    result, bundle_dir = _record_f3(tmp_path)
    tape = result.tape  # type: ignore[attr-defined]

    seal_tape_bundle(tape, bundle_dir)

    from vulcan_continuum.evidence.log import EvidenceLog

    log = EvidenceLog(bundle_dir / "evidence.jsonl")
    event_types = [record.envelope.event_type for record in log.records]
    assert event_types[: len(tape.steps)] == [CCR_STEP_EVENT] * len(tape.steps)
    assert event_types[-1] == CCR_SEALED_EVENT
    sealed = log.records[-1].envelope
    assert sealed.payload["tape_digest"] == tape.tape_digest()
    assert "tape_artifact_digest" in sealed.payload


def test_seal_tape_bundle_artifact_digests_all_present(tmp_path: Path) -> None:
    result, bundle_dir = _record_f3(tmp_path)
    tape = result.tape  # type: ignore[attr-defined]

    manifest = seal_tape_bundle(tape, bundle_dir)

    expected = {tape.initial_snapshot_digest}
    for step in tape.steps:
        expected.add(step.stdout_digest)
        expected.add(step.stderr_digest)
    assert expected.issubset(set(manifest.artifact_digests))


def test_load_tape_from_bundle_round_trips_equal_tape(tmp_path: Path) -> None:
    result, bundle_dir = _record_f3(tmp_path)
    tape = result.tape  # type: ignore[attr-defined]

    seal_tape_bundle(tape, bundle_dir)

    loaded_tape, store = load_tape_from_bundle(bundle_dir)
    assert loaded_tape.tape_digest() == tape.tape_digest()
    assert loaded_tape == tape
    assert store.root == (bundle_dir / "artifacts")


def test_seal_and_load_with_signature_verifies_valid(tmp_path: Path) -> None:
    result, bundle_dir = _record_f3(tmp_path)
    tape = result.tape  # type: ignore[attr-defined]

    key = LocalTestSigningKey.generate()
    seal_tape_bundle(tape, bundle_dir, key=key)

    trust_store = SignatureTrustStore()
    trust_store.add(key)
    verification = DisconnectedVerifier().verify(bundle_dir, trust_store=trust_store)
    assert verification.signature_status == SignatureStatus.VALID

    # A signed bundle cannot be loaded without a trust store: the verifier
    # fails closed when a signature is present but untrusted.
    with pytest.raises(BundleVerificationError):
        load_tape_from_bundle(bundle_dir)


def test_tampered_evidence_log_rejected_on_verify_and_load(tmp_path: Path) -> None:
    result, bundle_dir = _record_f3(tmp_path)
    tape = result.tape  # type: ignore[attr-defined]

    seal_tape_bundle(tape, bundle_dir)

    log_path = bundle_dir / "evidence.jsonl"
    lines = log_path.read_text(encoding="utf-8").splitlines()
    forged = json.loads(lines[-1])
    forged["record_seq"] = forged["record_seq"] + 1
    log_path.write_text(
        "\n".join(lines) + "\n" + json.dumps(forged) + "\n", encoding="utf-8"
    )

    with pytest.raises(BundleVerificationError):
        DisconnectedVerifier().verify(bundle_dir)
    with pytest.raises((BundleVerificationError, CcrError)):
        load_tape_from_bundle(bundle_dir)


def test_load_rejects_tape_artifact_tamper(tmp_path: Path) -> None:
    result, bundle_dir = _record_f3(tmp_path)
    tape = result.tape  # type: ignore[attr-defined]

    manifest = seal_tape_bundle(tape, bundle_dir)

    from vulcan_continuum.evidence.log import EvidenceLog

    log = EvidenceLog(bundle_dir / "evidence.jsonl")
    sealed = log.records[-1].envelope
    tape_digest = sealed.payload["tape_artifact_digest"]
    object_path = (
        bundle_dir / "artifacts" / "objects" / tape_digest[:2] / tape_digest[2:]
    )
    object_path.write_bytes(b'{"fixture_id": "forged"}')

    with pytest.raises((BundleVerificationError, CcrError)):
        load_tape_from_bundle(bundle_dir)
