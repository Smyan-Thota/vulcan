"""Tests for CCR attribution sealed as evidence (P3.4).

The blame verdict is itself a verifiable bundle, cryptographically linked to
the bundle it analyzed: ``seal_attribution_bundle`` stores the
``CausalAttributionRecord`` in its own artifact store, appends one
``CCR_ATTRIBUTION_EVENT`` envelope carrying the record digest plus the source
bundle's manifest digest, and binds it all through a sealed (optionally signed)
``BundleManifest``. A disconnected verifier can then validate the verdict on
its own, with no access to the original run.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from vulcan_continuum.ccr.attribution import CausalAttributionRecord, attribute_by_drop
from vulcan_continuum.ccr.ed25519_signing import Ed25519SigningKey, Ed25519TrustStore
from vulcan_continuum.ccr.proof_bundle import (
    CCR_ATTRIBUTION_EVENT,
    seal_attribution_bundle,
    seal_tape_bundle,
)
from vulcan_continuum.ccr.recorder import FIXTURES_ROOT, record_scripted_run
from vulcan_continuum.ccr.tape import CcrError
from vulcan_continuum.evidence.bundle import (
    BundleManifest,
    BundleVerificationError,
    DisconnectedVerifier,
)
from vulcan_continuum.evidence.log import EvidenceLog
from vulcan_continuum.evidence.signing import SignatureStatus

_F3_ROOT = FIXTURES_ROOT / "f3_test_failure"

# Pre-patch that fixes the F3 off-by-one bug before the initial snapshot.
_CORRECTED_COUNTER = "def increment(value: int) -> int:\n    return value + 1\n"

# Three-step scripted F3 run whose STEP 1 is the saboteur: step 0 writes a
# benign note, step 1 re-breaks counter.py, step 2 runs pytest (which fails).
_SABOTEUR_SCRIPT = [
    "python -c \"open('note_a.txt','w').write('a')\"",
    "python -c \"open('src/counter.py','w').write('def increment(value: int) -> int:\\n    return value\\n')\"",
    "PYTHONPATH=src python -m pytest -q tests/test_counter.py",
]


def _record_seal_attribute(tmp_path: Path) -> tuple[Path, Path, object]:
    """Build the P3.3 scenario, seal it, attribute it, return (src, attr, record)."""
    src_dir = tmp_path / "src_bundle"
    result = record_scripted_run(
        "f3",
        src_dir,
        script=_SABOTEUR_SCRIPT,
        pre_patches={"src/counter.py": _CORRECTED_COUNTER},
    )
    seal_tape_bundle(result.tape, src_dir)

    attr_dir = tmp_path / "attr_bundle"
    record = attribute_by_drop(
        src_dir, tmp_path / "work", fixture_root=_F3_ROOT
    )
    return src_dir, attr_dir, record


def _attribution_envelope(attr_dir: Path) -> object:
    log = EvidenceLog(attr_dir / "evidence.jsonl")
    assert len(log.records) == 1
    return log.records[0].envelope


def test_seal_attribution_bundle_verifies_unsigned(tmp_path: Path) -> None:
    src_dir, attr_dir, record = _record_seal_attribute(tmp_path)

    manifest = seal_attribution_bundle(record, src_dir, attr_dir)

    verification = DisconnectedVerifier().verify(attr_dir)
    assert verification.signature_status == SignatureStatus.ABSENT
    assert (attr_dir / "manifest.json").is_file()
    assert (attr_dir / "evidence.jsonl").is_file()
    assert (attr_dir / "artifacts").is_dir()
    assert manifest.manifest_digest is not None

    envelope = _attribution_envelope(attr_dir)
    assert envelope.event_type == CCR_ATTRIBUTION_EVENT
    payload = envelope.payload
    assert payload["source_manifest_digest"] == BundleManifest.load(src_dir).manifest_digest
    assert payload["source_tape_digest"] == record.tape_digest
    assert payload["record_digest"] == record.record_digest()
    assert payload["record_artifact_digest"] is not None


def test_seal_attribution_bundle_signed_verifies_valid(tmp_path: Path) -> None:
    src_dir, attr_dir, record = _record_seal_attribute(tmp_path)

    key = Ed25519SigningKey.generate()
    seal_attribution_bundle(record, src_dir, attr_dir, key=key)

    trust_store = Ed25519TrustStore()
    trust_store.add(key)
    verification = DisconnectedVerifier().verify(attr_dir, trust_store=trust_store)
    assert verification.signature_status == SignatureStatus.VALID

    # Without the trust store, a signed bundle fails closed.
    with pytest.raises(BundleVerificationError):
        DisconnectedVerifier().verify(attr_dir)


def test_tampered_attribution_evidence_rejected(tmp_path: Path) -> None:
    src_dir, attr_dir, record = _record_seal_attribute(tmp_path)
    seal_attribution_bundle(record, src_dir, attr_dir)

    log_path = attr_dir / "evidence.jsonl"
    data = bytearray(log_path.read_bytes())
    # Flip one byte in the middle of the single envelope line.
    mid = len(data) // 2
    data[mid] = (data[mid] + 1) % 256
    log_path.write_bytes(bytes(data))

    with pytest.raises(BundleVerificationError):
        DisconnectedVerifier().verify(attr_dir)


def test_seal_attribution_bundle_missing_source_manifest_propagates(
    tmp_path: Path,
) -> None:
    src_dir, attr_dir, record = _record_seal_attribute(tmp_path)

    # Point at a directory with no manifest.json: BundleManifest.load raises
    # BundleVerificationError, and seal_attribution_bundle must let it propagate
    # rather than improvising a source digest.
    empty_src = tmp_path / "no_manifest"
    empty_src.mkdir()

    with pytest.raises(BundleVerificationError):
        seal_attribution_bundle(record, empty_src, attr_dir)


def test_seal_attribution_bundle_rejects_unsealed_source(tmp_path: Path) -> None:
    # Build a source bundle directory whose manifest has no manifest_digest:
    # construct a manifest via from_evidence_log over a real (non-empty) log
    # WITHOUT calling .seal()/.save(), then save its raw JSON by hand so that
    # BundleManifest.load returns a manifest with manifest_digest is None.
    src_dir = tmp_path / "unsealed_src"
    src_dir.mkdir()
    (src_dir / "artifacts").mkdir()
    # A minimal non-empty evidence log so from_evidence_log has a tip.
    log = EvidenceLog(src_dir / "evidence.jsonl")
    from vulcan_continuum.evidence.envelope import EventEnvelope

    env = EventEnvelope.create(
        trial_id="ccr-source",
        run_id="ccr-source-run",
        trace_id="0" * 32,
        actor="ccr.source",
        event_type="ccr.source.event",
        monotonic_seq=0,
        payload={},
    )
    log.append(env)
    unsealed = BundleManifest.from_evidence_log(
        log,
        trial_id="ccr-source",
        run_id="ccr-source-run",
        created_at=env.wall_time,
    )
    assert unsealed.manifest_digest is None
    # Persist the unsealed manifest by hand (no .seal()).
    (src_dir / "manifest.json").write_text(
        json.dumps(unsealed.model_dump(mode="json")) + "\n", encoding="utf-8"
    )

    attr_dir = tmp_path / "attr_bundle"
    record = CausalAttributionRecord(tape_digest="0" * 64, blamed_step=None, outcomes=())

    with pytest.raises(CcrError):
        seal_attribution_bundle(record, src_dir, attr_dir)
