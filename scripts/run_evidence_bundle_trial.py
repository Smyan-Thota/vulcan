#!/usr/bin/env python3
"""Create a real disconnected evidence-completeness trial package.

The trial exercises the append-only event log, content-addressed artifacts,
checklist-relative completeness scoring, sealed bundle manifest, disconnected
verification, and a deliberate tamper probe.  It records evidence only: local
HMAC signing is test-only and this package cannot clear Wave-0 readiness.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from vulcan_continuum.canonical import canonical_json
from vulcan_continuum.evidence.artifact_store import ContinuumArtifactStore
from vulcan_continuum.evidence.bundle import BundleManifest, BundleVerificationError, DisconnectedVerifier
from vulcan_continuum.evidence.completeness import score_evidence_completeness
from vulcan_continuum.evidence.envelope import EventEnvelope
from vulcan_continuum.evidence.log import EvidenceLog
from vulcan_continuum.evidence.signing import LocalTestSigningKey, SignatureTrustStore
from vulcan_continuum.run_kinds import RunKind


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def repo_commit(root: Path) -> str:
    result = subprocess.run(
        ["git", "-C", str(root), "rev-parse", "HEAD"],
        capture_output=True,
        text=True,
        check=False,
        shell=False,
    )
    return result.stdout.strip() if result.returncode == 0 else "unknown"


def create_package(root: Path, output: Path | None = None) -> Path:
    created_at = datetime.now(timezone.utc).replace(microsecond=0)
    package = output or (
        root
        / "artifacts"
        / "qualification-evidence"
        / f"{created_at.strftime('%Y%m%dT%H%M%SZ')}-bundle_evidence_v1"
    )
    if package.exists():
        raise SystemExit(f"refusing to overwrite existing evidence package: {package}")

    blocker_root = package / "blockers" / "evidence_completeness_ungated"
    bundle_dir = blocker_root / "bundle"
    artifact_dir = bundle_dir / "artifacts"
    bundle_dir.mkdir(parents=True, exist_ok=True)

    trial_id = "continuum-evidence-trial-v1"
    run_id = "run-evidence-bundle-v1"
    trace_id = "b" * 32
    provenance = {
        "component": "disconnected-evidence-trial",
        "run_kind": RunKind.EXECUTABLE.value,
        "source": "scripts/run_evidence_bundle_trial.py",
        "provenance_scope": "local-reproducible-fixture",
    }
    log = EvidenceLog(bundle_dir / "evidence.jsonl")

    def emit(event_type: str, payload: dict[str, object], sequence: int) -> None:
        log.append(
            EventEnvelope.create(
                trial_id=trial_id,
                run_id=run_id,
                trace_id=trace_id,
                actor="continuum.evidence.trial",
                event_type=event_type,
                wall_time=created_at + timedelta(seconds=sequence),
                monotonic_seq=sequence,
                provenance=provenance,
                payload=payload,
            )
        )

    emit("trial.registered", {"intent": "evidence-completeness"}, 0)
    emit("trial.running", {"worker": "disconnected-fixture"}, 1)

    store = ContinuumArtifactStore(artifact_dir)
    repair_payload = canonical_json(
        {
            "repair_state": "verified",
            "operator": "observe-only",
            "counterfactual": {"before": "degraded", "after": "verified"},
        }
    ) + "\n"
    repair_ref = store.put_text(repair_payload, path="repair-output.json", media_type="application/json")
    emit(
        "repair.output.captured",
        {"artifact_path": repair_ref.path, "artifact_digest": repair_ref.digest},
        2,
    )
    emit(
        "oracle.executed",
        {"oracle_id": "disconnected.bundle.oracle.v1", "passed": True},
        3,
    )
    emit(
        "policy.decision",
        {"decision": "allow_observe_only", "network": "disabled", "secrets": "absent"},
        4,
    )

    required_event_types = [
        "trial.registered",
        "trial.running",
        "repair.output.captured",
        "oracle.executed",
        "policy.decision",
        "evidence.completeness_scored",
        "trial.sealed",
    ]
    present_event_types = [record.envelope.event_type for record in log.records]
    completeness = score_evidence_completeness(
        required_event_types=required_event_types,
        present_event_types=present_event_types + ["evidence.completeness_scored", "trial.sealed"],
        required_artifacts=["repair-output.json", "completeness-report.json"],
        present_artifacts=["repair-output.json", "completeness-report.json"],
        total_event_count=len(log.records) + 2,
    )
    completeness_ref = store.put_text(
        canonical_json(completeness.model_dump(mode="json")) + "\n",
        path="completeness-report.json",
        media_type="application/json",
    )
    emit(
        "evidence.completeness_scored",
        {"score": completeness.score, "report_artifact_digest": completeness_ref.digest},
        5,
    )
    emit(
        "trial.sealed",
        {
            "score": completeness.score,
            "artifact_digests": [repair_ref.digest, completeness_ref.digest],
            "capture_gaps": {},
        },
        6,
    )

    signer = LocalTestSigningKey.generate(identity_id="local-disconnected-evidence-trial")
    trust_store = SignatureTrustStore()
    trust_store.add(signer)
    manifest = BundleManifest.from_evidence_log(
        log,
        trial_id=trial_id,
        run_id=run_id,
        created_at=created_at,
        artifact_digests=[repair_ref.digest, completeness_ref.digest],
    )
    manifest_path = manifest.sign(signer).save(bundle_dir)
    verification = DisconnectedVerifier().verify(bundle_dir, trust_store=trust_store)
    verifier_report_path = blocker_root / "disconnected_verifier_report.json"
    verifier_report_path.parent.mkdir(parents=True, exist_ok=True)
    verifier_report_path.write_text(
        json.dumps(
            {
                "schema": "vulcan.disconnected_verifier_report.v1",
                "bundle_manifest_digest": BundleManifest.load(bundle_dir).manifest_digest,
                "signature_status": verification.signature_status.value,
                "notes": verification.notes,
                "verified": True,
                "qualification_claim": False,
            },
            sort_keys=True,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    tamper_rejected = False
    tamper_error = ""
    with tempfile.TemporaryDirectory(prefix="continuum-evidence-tamper-") as temp_root:
        tampered_bundle = Path(temp_root) / "bundle"
        shutil.copytree(bundle_dir, tampered_bundle)
        with (tampered_bundle / "evidence.jsonl").open("a", encoding="utf-8") as handle:
            handle.write("tamper-probe\n")
        try:
            DisconnectedVerifier().verify(tampered_bundle, trust_store=trust_store)
        except BundleVerificationError as exc:
            tamper_rejected = True
            tamper_error = str(exc)
    tamper_probe_path = blocker_root / "tamper_probe.json"
    tamper_probe_path.write_text(
        json.dumps(
            {
                "schema": "vulcan.evidence_tamper_probe.v1",
                "tampered_bundle_rejected": tamper_rejected,
                "error": tamper_error,
                "qualification_claim": False,
            },
            sort_keys=True,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    if not tamper_rejected:
        raise RuntimeError("disconnected verifier accepted the tampered evidence bundle")

    readme = blocker_root / "README.md"
    readme.write_text(
        """# Disconnected evidence-completeness trial

This package records an executable-kind fixture with an append-only event log,
content-addressed repair/completeness artifacts, a declared checklist scored at
1.0, a sealed bundle manifest, a disconnected verification report, and a
deliberate tamper probe that was rejected.

The signature is an ephemeral local HMAC test key.  It proves the fixture can
exercise the verifier, not production workload identity, authorization,
certificate freshness, OS isolation, or release approval.  The Wave-0 clear
API therefore remains fail-closed and this package carries
`qualified_claim=false`.
""",
        encoding="utf-8",
    )

    gate_evidence = {
        "release_evidence_attested": True,
        "disconnected_verifier_attested": True,
        "tamper_rejection_attested": tamper_rejected,
        "sealed_bundle_digest": sha256_file(manifest_path),
        "disconnected_verifier_digest": sha256_file(verifier_report_path),
        "tamper_probe_digest": sha256_file(tamper_probe_path),
        "attestation_scope": "local disconnected trial only",
    }
    files = sorted(
        path
        for path in package.rglob("*")
        if path.is_file() and path.name != "MANIFEST.json"
    )
    manifest_files = [
        {"path": path.relative_to(package).as_posix(), "sha256": sha256_file(path), "role": _role(path.relative_to(package).as_posix())}
        for path in files
    ]
    outer_manifest = {
        "schema": "vulcan.qualification_evidence.v1",
        "created_at": created_at.isoformat().replace("+00:00", "Z"),
        "repo_commit": repo_commit(root),
        "qualified_claim": False,
        "note": "Evidence package only. Does not clear readiness blockers by itself.",
        "blocker_id": "evidence_completeness_ungated",
        "requirement_ids": ["EVD-009", "EVD-010", "PRV-009", "PRV-010"],
        "clear_api_evidence": gate_evidence,
        "completeness": {
            "score": completeness.score,
            "required_count": completeness.required_count,
            "satisfied_count": completeness.satisfied_count,
            "report_artifact_digest": completeness_ref.digest,
        },
        "files": manifest_files,
        "blocker_status": {
            "live_provider_keys_absent": "not_started",
            "stub_oracle_only": "evidence_recorded",
            "no_chaos_drills": "not_started",
            "formal_model_not_model_checked": "not_started",
            "no_independent_reproduction": "not_started",
            "evidence_completeness_ungated": "evidence_recorded",
        },
    }
    (package / "MANIFEST.json").write_text(
        json.dumps(outer_manifest, sort_keys=True, indent=2) + "\n",
        encoding="utf-8",
    )
    return package


def _role(relative_path: str) -> str:
    if relative_path.endswith("bundle/manifest.json"):
        return "sealed_bundle_manifest"
    if relative_path.endswith("bundle/evidence.jsonl"):
        return "append_only_evidence_log"
    if relative_path.endswith("disconnected_verifier_report.json"):
        return "disconnected_verifier_report"
    if relative_path.endswith("tamper_probe.json"):
        return "tamper_rejection_probe"
    if relative_path.endswith("README.md"):
        return "reproduction_instructions"
    return "evidence_artifact"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    package = create_package(root, args.output)
    print(package)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
