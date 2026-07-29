"""CCR proof bundle: seal a recorded WorldTape into a verifiable bundle (P2.1).

Turns a CCR recording into a sealed, portable evidence bundle: stores the tape
JSON in the artifact store, appends one evidence envelope per tape step plus a
final "sealed" envelope, and binds everything through a ``BundleManifest``.
Loading re-verifies the whole bundle (fail-closed) and round-trips the tape
back from its content-addressed artifact.

Context: src/vulcan_continuum/ccr/proof_bundle.py — CCR proof bundle.
"""

from __future__ import annotations

import hashlib
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import TYPE_CHECKING, Any

from vulcan_continuum.ccr.tape import CcrError, WorldTape
from vulcan_continuum.evidence.artifact_store import ContinuumArtifactStore
from vulcan_continuum.evidence.bundle import (
    BundleManifest,
    DisconnectedVerifier,
)
from vulcan_continuum.evidence.envelope import EventEnvelope
from vulcan_continuum.evidence.log import EvidenceLog
from vulcan_continuum.evidence.signing import LocalTestSigningKey, SignatureTrustStore

if TYPE_CHECKING:
    from vulcan_continuum.ccr.repair_engine import RepairOutcome

CCR_STEP_EVENT = "ccr.tape.step"
CCR_SEALED_EVENT = "ccr.tape.sealed"
CCR_ATTRIBUTION_EVENT = "ccr.attribution.sealed"
CCR_REPAIR_EVENT = "ccr.repair.sealed"

_TAPE_ARTIFACT_PATH = "ccr/world_tape.json"
_TAPE_MEDIA_TYPE = "application/json"
_ATTRIBUTION_ARTIFACT_PATH = "ccr/attribution.json"
_ATTRIBUTION_MEDIA_TYPE = "application/json"
_REPAIR_ARTIFACT_PATH = "ccr/repair_outcome.json"
_REPAIR_MEDIA_TYPE = "application/json"
_BASE_WALL_TIME = datetime(2026, 7, 21, 8, 0, 0, tzinfo=timezone.utc)
_ACTOR = "ccr.recorder"
_ATTRIBUTION_ACTOR = "ccr.attribution"
_REPAIR_ACTOR = "ccr.repair"


def _envelope_for(
    tape: WorldTape,
    *,
    seq: int,
    event_type: str,
    payload: dict[str, Any],
) -> EventEnvelope:
    return EventEnvelope.create(
        trial_id=f"ccr-{tape.fixture_id}",
        run_id=f"ccr-{tape.tape_digest()[:12]}",
        trace_id=hashlib.sha256(f"ccr:{tape.tape_digest()}".encode()).hexdigest()[:32],
        actor=_ACTOR,
        event_type=event_type,
        wall_time=_BASE_WALL_TIME + timedelta(milliseconds=10 * seq),
        monotonic_seq=seq,
        payload=payload,
    )


def _collect_artifact_digests(
    tape: WorldTape, tape_artifact_digest: str
) -> list[str]:
    ordered: list[str] = [tape.initial_snapshot_digest]
    for step in tape.steps:
        ordered.append(step.stdout_digest)
        ordered.append(step.stderr_digest)
    ordered.append(tape_artifact_digest)
    seen: set[str] = set()
    unique: list[str] = []
    for digest in ordered:
        if digest not in seen:
            seen.add(digest)
            unique.append(digest)
    return unique


def seal_tape_bundle(
    tape: WorldTape,
    bundle_dir: Path,
    *,
    key: LocalTestSigningKey | None = None,
) -> BundleManifest:
    """Seal *tape* into a portable evidence bundle rooted at *bundle_dir*.

    The artifact store must already live at ``bundle_dir / "artifacts"`` (the
    recorder placed the workspace tar and per-step stdout/stderr blobs there).
    The tape JSON is added to that same store, then an evidence envelope is
    appended per step plus one final ``CCR_SEALED_EVENT`` envelope, and the
    resulting log is bound through a sealed (and optionally signed) manifest.
    """
    root = Path(bundle_dir)
    store = ContinuumArtifactStore(root / "artifacts")
    tape_ref = store.put_text(
        tape.model_dump_json(),
        path=_TAPE_ARTIFACT_PATH,
        media_type=_TAPE_MEDIA_TYPE,
    )

    log_path = root / "evidence.jsonl"
    log = EvidenceLog(log_path)

    for step in tape.steps:
        log.append(
            _envelope_for(
                tape,
                seq=step.sequence_no,
                event_type=CCR_STEP_EVENT,
                payload=step.model_dump(mode="json"),
            )
        )

    sealed_seq = len(tape.steps)
    sealed_payload: dict[str, Any] = {
        "tape_digest": tape.tape_digest(),
        "tape_artifact_digest": tape_ref.digest,
    }
    sealed_envelope = _envelope_for(
        tape,
        seq=sealed_seq,
        event_type=CCR_SEALED_EVENT,
        payload=sealed_payload,
    )
    log.append(sealed_envelope)

    manifest = BundleManifest.from_evidence_log(
        log,
        trial_id=f"ccr-{tape.fixture_id}",
        run_id=f"ccr-{tape.tape_digest()[:12]}",
        created_at=sealed_envelope.wall_time,
        artifact_digests=_collect_artifact_digests(tape, tape_ref.digest),
    ).seal()
    if key is not None:
        manifest = manifest.sign(key)
    manifest.save(root)
    return manifest


def load_tape_from_bundle(
    bundle_dir: Path,
    *,
    trust_store: SignatureTrustStore | None = None,
) -> tuple[WorldTape, ContinuumArtifactStore]:
    """Re-verify and load a sealed CCR tape bundle.

    Runs the disconnected verifier first (fail closed), then locates the
    ``CCR_SEALED_EVENT`` envelope, fetches the tape JSON from the artifact
    store, and re-checks ``tape.tape_digest()`` against the sealed digest.
    Returns the rebuilt tape and the bundle's artifact store.

    *trust_store* is forwarded to the disconnected verifier so signed bundles
    can be loaded by callers holding the relevant public keys; unsigned bundles
    load unchanged with the default ``None``.
    """
    root = Path(bundle_dir)
    DisconnectedVerifier().verify(root, trust_store=trust_store)

    manifest = BundleManifest.load(root)
    log = EvidenceLog(root / manifest.evidence_log_relpath)

    sealed_record = None
    for record in log.records:
        if record.envelope.event_type == CCR_SEALED_EVENT:
            sealed_record = record
            break
    if sealed_record is None:
        raise CcrError(
            f"evidence log has no {CCR_SEALED_EVENT!r} envelope: {log.path}"
        )

    payload = sealed_record.envelope.payload
    tape_artifact_digest = payload.get("tape_artifact_digest")
    sealed_tape_digest = payload.get("tape_digest")
    if not isinstance(tape_artifact_digest, str) or not isinstance(sealed_tape_digest, str):
        raise CcrError(
            f"{CCR_SEALED_EVENT!r} envelope payload missing tape digest fields"
        )

    store = ContinuumArtifactStore(root / "artifacts")
    tape_text = store.get_text(tape_artifact_digest)
    tape = WorldTape.model_validate_json(tape_text)
    if tape.tape_digest() != sealed_tape_digest:
        raise CcrError(
            f"tape digest mismatch: sealed={sealed_tape_digest} "
            f"recomputed={tape.tape_digest()}"
        )
    return tape, store


def seal_attribution_bundle(
    record: CausalAttributionRecord,
    source_bundle_dir: Path,
    out_dir: Path,
    *,
    key: LocalTestSigningKey | None = None,
) -> BundleManifest:
    """Seal a causal attribution verdict into its own verifiable evidence bundle.

    The verdict is stored as a content-addressed artifact, one
    ``CCR_ATTRIBUTION_EVENT`` envelope is appended to a fresh evidence log, and
    the bundle is bound through a sealed (and optionally signed) manifest. The
    envelope payload cryptographically links the verdict to the bundle it
    analyzed by carrying both the source bundle's ``manifest_digest`` and the
    tape digest the verdict is about. A disconnected verifier can then validate
    the verdict bundle on its own, with no access to the original run.

    Raises ``CcrError`` if the source manifest was never sealed (its
    ``manifest_digest`` is ``None``); a missing source ``manifest.json`` surfaces
    the underlying ``BundleVerificationError`` from ``BundleManifest.load``.
    """
    source = BundleManifest.load(source_bundle_dir)
    if source.manifest_digest is None:
        raise CcrError(
            "source bundle manifest is not sealed (manifest_digest is None): "
            f"{source_bundle_dir}"
        )

    root = Path(out_dir)
    store = ContinuumArtifactStore(root / "artifacts")
    ref = store.put_text(
        record.model_dump_json(),
        path=_ATTRIBUTION_ARTIFACT_PATH,
        media_type=_ATTRIBUTION_MEDIA_TYPE,
    )

    record_digest = record.record_digest()
    payload: dict[str, Any] = {
        "record": record.model_dump(mode="json"),
        "record_digest": record_digest,
        "record_artifact_digest": ref.digest,
        "source_manifest_digest": source.manifest_digest,
        "source_tape_digest": record.tape_digest,
    }

    run_id = f"ccr-attr-{record_digest[:12]}"
    trace_id = hashlib.sha256(f"ccr-attr:{record_digest}".encode()).hexdigest()[:32]
    envelope = EventEnvelope.create(
        trial_id="ccr-attribution",
        run_id=run_id,
        trace_id=trace_id,
        actor=_ATTRIBUTION_ACTOR,
        event_type=CCR_ATTRIBUTION_EVENT,
        wall_time=_BASE_WALL_TIME,
        monotonic_seq=0,
        payload=payload,
    )

    log = EvidenceLog(root / "evidence.jsonl")
    log.append(envelope)

    manifest = BundleManifest.from_evidence_log(
        log,
        trial_id="ccr-attribution",
        run_id=run_id,
        created_at=_BASE_WALL_TIME,
        artifact_digests=[ref.digest],
    ).seal()
    if key is not None:
        manifest = manifest.sign(key)
    manifest.save(root)
    return manifest


def seal_repair_bundle(
    outcome: RepairOutcome,
    source_bundle_dir: Path,
    attribution_bundle_dir: Path,
    out_dir: Path,
    *,
    key: LocalTestSigningKey | None = None,
) -> BundleManifest:
    """Seal a CSR repair outcome into its own verifiable evidence bundle.

    Mirrors :func:`seal_attribution_bundle`: the outcome JSON is stored as a
    content-addressed artifact, one ``CCR_REPAIR_EVENT`` envelope is appended to
    a fresh evidence log, and the bundle is bound through a sealed (and
    optionally signed) manifest. The envelope payload cryptographically chains
    the repair decision to BOTH of its inputs by carrying the run bundle's
    ``manifest_digest`` and the attribution bundle's ``manifest_digest`` plus
    the outcome digest. A disconnected verifier can then validate the repair
    provenance with no access to the original run.

    Raises ``CcrError`` if either parent manifest was never sealed (its
    ``manifest_digest`` is ``None``); a missing parent ``manifest.json``
    surfaces the underlying ``BundleVerificationError`` from
    ``BundleManifest.load``.
    """
    source = BundleManifest.load(source_bundle_dir)
    if source.manifest_digest is None:
        raise CcrError(
            "source bundle manifest is not sealed (manifest_digest is None): "
            f"{source_bundle_dir}"
        )
    attribution = BundleManifest.load(attribution_bundle_dir)
    if attribution.manifest_digest is None:
        raise CcrError(
            "attribution bundle manifest is not sealed (manifest_digest is None): "
            f"{attribution_bundle_dir}"
        )

    root = Path(out_dir)
    store = ContinuumArtifactStore(root / "artifacts")
    ref = store.put_text(
        outcome.model_dump_json(),
        path=_REPAIR_ARTIFACT_PATH,
        media_type=_REPAIR_MEDIA_TYPE,
    )

    outcome_digest = outcome.outcome_digest()
    payload: dict[str, Any] = {
        "outcome": outcome.model_dump(mode="json"),
        "outcome_digest": outcome_digest,
        "outcome_artifact_digest": ref.digest,
        "source_manifest_digest": source.manifest_digest,
        "attribution_manifest_digest": attribution.manifest_digest,
    }

    run_id = f"ccr-repair-{outcome_digest[:12]}"
    trace_id = hashlib.sha256(f"ccr-repair:{outcome_digest}".encode()).hexdigest()[:32]
    envelope = EventEnvelope.create(
        trial_id="ccr-repair",
        run_id=run_id,
        trace_id=trace_id,
        actor=_REPAIR_ACTOR,
        event_type=CCR_REPAIR_EVENT,
        wall_time=_BASE_WALL_TIME,
        monotonic_seq=0,
        payload=payload,
    )

    log = EvidenceLog(root / "evidence.jsonl")
    log.append(envelope)

    manifest = BundleManifest.from_evidence_log(
        log,
        trial_id="ccr-repair",
        run_id=run_id,
        created_at=_BASE_WALL_TIME,
        artifact_digests=[ref.digest],
    ).seal()
    if key is not None:
        manifest = manifest.sign(key)
    manifest.save(root)
    return manifest
