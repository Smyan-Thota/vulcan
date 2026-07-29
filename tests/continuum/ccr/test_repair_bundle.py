"""Tests for the sealed repair provenance bundle (P7.5).

The repair decision itself becomes tamper-evident evidence, chained to its
inputs: ``seal_repair_bundle`` stores the accepted ``RepairOutcome`` in its own
artifact store, appends one ``CCR_REPAIR_EVENT`` envelope carrying the outcome
digest plus BOTH parent digests (the run bundle's manifest digest and the
attribution bundle's manifest digest), and binds it all through a sealed
(optionally signed) ``BundleManifest``. A disconnected verifier can then
validate the repair provenance with no access to the original run.

The scenario is built once per module: one sealed sabotage chaos bundle (the
run), drop-attribution over it (sealed as the attribution bundle), and a
correct-fix ``RepairProposal`` that all four gates accept.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from vulcan_continuum.ccr.attribution import attribute_by_drop
from vulcan_continuum.ccr.chaos import ChaosOperator, build_chaos_run
from vulcan_continuum.ccr.ed25519_signing import Ed25519SigningKey, Ed25519TrustStore
from vulcan_continuum.ccr.proof_bundle import (
    CCR_REPAIR_EVENT,
    seal_attribution_bundle,
    seal_repair_bundle,
)
from vulcan_continuum.ccr.recorder import FIXTURES_ROOT
from vulcan_continuum.ccr.repair_engine import attempt_repair
from vulcan_continuum.ccr.repair_types import RepairPatch, RepairProposal
from vulcan_continuum.evidence.bundle import (
    BundleManifest,
    BundleVerificationError,
    DisconnectedVerifier,
)
from vulcan_continuum.evidence.log import EvidenceLog
from vulcan_continuum.evidence.signing import SignatureStatus

_F3_ROOT = FIXTURES_ROOT / "f3_test_failure"
_CORRECTED_COUNTER = "def increment(value: int) -> int:\n    return value + 1\n"


def _proposal(tape_digest: str) -> RepairProposal:
    return RepairProposal(
        tape_digest=tape_digest,
        blamed_step=1,
        proposer_id="test_revert_v1",
        rationale="restore the correct counter body",
        patches=(RepairPatch(file_relpath="src/counter.py", new_content=_CORRECTED_COUNTER),),
    )


@pytest.fixture(scope="module")
def scenario(tmp_path_factory: pytest.TempPathFactory) -> dict:
    """Build the run bundle, attribution bundle, and an accepted outcome once."""
    bundle_dir = tmp_path_factory.mktemp("run_bundle")
    build_chaos_run(
        "f3",
        bundle_dir,
        operator=ChaosOperator.SABOTAGE_STEP,
        target_step=1,
        seed=0,
    )

    attr_dir = tmp_path_factory.mktemp("attr_bundle")
    record = attribute_by_drop(
        bundle_dir,
        tmp_path_factory.mktemp("attribution_work"),
        fixture_root=_F3_ROOT,
    )
    assert record.blamed_step == 1
    seal_attribution_bundle(record, bundle_dir, attr_dir)

    outcome = attempt_repair(
        bundle_dir,
        _proposal(record.tape_digest),
        record,
        tmp_path_factory.mktemp("repair_work"),
        fixture_root=_F3_ROOT,
    )
    assert outcome.accepted is True
    return {
        "bundle_dir": bundle_dir,
        "attr_dir": attr_dir,
        "outcome": outcome,
    }


def _repair_envelope(out_dir: Path) -> object:
    log = EvidenceLog(out_dir / "evidence.jsonl")
    assert len(log.records) == 1
    return log.records[0].envelope


def _artifact_file(out_dir: Path, digest: str) -> Path:
    return out_dir / "artifacts" / "objects" / digest[:2] / digest[2:]


def test_seal_repair_bundle_verifies_unsigned(
    scenario: dict, tmp_path: Path
) -> None:
    out_dir = tmp_path / "repair_bundle"
    manifest = seal_repair_bundle(
        scenario["outcome"],
        scenario["bundle_dir"],
        scenario["attr_dir"],
        out_dir,
    )

    verification = DisconnectedVerifier().verify(out_dir)
    assert verification.signature_status == SignatureStatus.ABSENT
    assert (out_dir / "manifest.json").is_file()
    assert (out_dir / "evidence.jsonl").is_file()
    assert (out_dir / "artifacts").is_dir()
    assert manifest.manifest_digest is not None

    envelope = _repair_envelope(out_dir)
    assert envelope.event_type == CCR_REPAIR_EVENT
    payload = envelope.payload
    assert payload["outcome_digest"] == scenario["outcome"].outcome_digest()
    assert payload["source_manifest_digest"] == BundleManifest.load(
        scenario["bundle_dir"]
    ).manifest_digest
    assert payload["attribution_manifest_digest"] == BundleManifest.load(
        scenario["attr_dir"]
    ).manifest_digest
    assert payload["outcome_artifact_digest"] is not None


def test_seal_repair_bundle_signed_verifies_valid(
    scenario: dict, tmp_path: Path
) -> None:
    out_dir = tmp_path / "repair_bundle"
    key = Ed25519SigningKey.generate()
    seal_repair_bundle(
        scenario["outcome"],
        scenario["bundle_dir"],
        scenario["attr_dir"],
        out_dir,
        key=key,
    )

    trust_store = Ed25519TrustStore()
    trust_store.add(key)
    verification = DisconnectedVerifier().verify(out_dir, trust_store=trust_store)
    assert verification.signature_status == SignatureStatus.VALID

    # Without the trust store, a signed bundle fails closed.
    with pytest.raises(BundleVerificationError):
        DisconnectedVerifier().verify(out_dir)


def test_seal_repair_bundle_unsigned_round_trip(
    scenario: dict, tmp_path: Path
) -> None:
    out_dir = tmp_path / "repair_bundle"
    seal_repair_bundle(
        scenario["outcome"],
        scenario["bundle_dir"],
        scenario["attr_dir"],
        out_dir,
    )

    # A fresh verifier with no trust store accepts the unsigned bundle.
    verification = DisconnectedVerifier().verify(out_dir)
    assert verification.signature_status == SignatureStatus.ABSENT

    # The stored outcome artifact round-trips back to the original outcome JSON.
    envelope = _repair_envelope(out_dir)
    artifact_digest = envelope.payload["outcome_artifact_digest"]
    artifact_path = _artifact_file(out_dir, artifact_digest)
    import json

    stored = json.loads(artifact_path.read_text(encoding="utf-8"))
    assert stored == scenario["outcome"].model_dump(mode="json")


def test_tampered_outcome_artifact_rejected(
    scenario: dict, tmp_path: Path
) -> None:
    out_dir = tmp_path / "repair_bundle"
    seal_repair_bundle(
        scenario["outcome"],
        scenario["bundle_dir"],
        scenario["attr_dir"],
        out_dir,
    )

    envelope = _repair_envelope(out_dir)
    artifact_digest = envelope.payload["outcome_artifact_digest"]
    artifact_path = _artifact_file(out_dir, artifact_digest)
    assert artifact_path.is_file()

    data = bytearray(artifact_path.read_bytes())
    mid = len(data) // 2
    data[mid] = (data[mid] + 1) % 256
    artifact_path.write_bytes(bytes(data))

    with pytest.raises(BundleVerificationError):
        DisconnectedVerifier().verify(out_dir)


def test_seal_repair_bundle_payload_links_both_parents(
    scenario: dict, tmp_path: Path
) -> None:
    out_dir = tmp_path / "repair_bundle"
    seal_repair_bundle(
        scenario["outcome"],
        scenario["bundle_dir"],
        scenario["attr_dir"],
        out_dir,
    )

    envelope = _repair_envelope(out_dir)
    payload = envelope.payload
    # The outcome itself is carried in the payload, plus its digest.
    assert payload["outcome"] == scenario["outcome"].model_dump(mode="json")
    assert payload["outcome_digest"] == scenario["outcome"].outcome_digest()
    # Both parent manifest digests are present and match the sealed parents.
    assert payload["source_manifest_digest"] == BundleManifest.load(
        scenario["bundle_dir"]
    ).manifest_digest
    assert payload["attribution_manifest_digest"] == BundleManifest.load(
        scenario["attr_dir"]
    ).manifest_digest
