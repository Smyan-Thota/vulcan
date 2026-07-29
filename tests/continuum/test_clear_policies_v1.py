"""Tests for the v1 clear policies (P18.1).

These policies are INERT: ``ACTIVATED`` is False and ``CLEAR_GATE_INVENTORY``
still binds the wave-0 refuse-always stubs. These tests verify the policy
bodies directly against fully-synthetic packages in ``tmp_path`` — they never
depend on the real ``artifacts/qualification-evidence`` tree.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from vulcan_continuum.qualification import (
    QualificationReadinessError,
    qualification_blockers,
)
from vulcan_continuum.qualification import clear_policies_v1 as v1
from vulcan_continuum.qualification.clear_gate_inventory import CLEAR_GATE_INVENTORY
from vulcan_continuum.qualification.chaos_drills import (
    clear_no_chaos_drills_with_evidence as w0_chaos,
)
from vulcan_continuum.qualification.evidence_clear import (
    clear_evidence_completeness_with_evidence as w0_evidence,
)
from vulcan_continuum.qualification.live_keys_clear import (
    clear_live_provider_keys_with_evidence as w0_live_keys,
)
from vulcan_continuum.qualification.model_check_clear import (
    clear_formal_model_with_evidence as w0_formal,
)
from vulcan_continuum.qualification.oracle_clear import (
    clear_stub_oracle_with_evidence as w0_oracle,
)
from vulcan_continuum.qualification.reproduction_clear import (
    clear_independent_reproduction_with_evidence as w0_reproduction,
)

_SCHEMA = "vulcan.qualification_evidence.v1"
_ALL_IDS = [b.blocker_id for b in qualification_blockers()]


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _write_package(
    root: Path,
    blocker_id: str,
    files: dict[str, bytes],
    clear_api_evidence: dict[str, object] | None = None,
    *,
    qualified_claim: bool = False,
    schema: str = _SCHEMA,
    extra: dict[str, object] | None = None,
) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    entries = []
    for rel, payload in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(payload)
        entries.append({"path": rel, "sha256": _sha256(payload)})
    manifest: dict[str, object] = {
        "schema": schema,
        "created_at": "2026-07-29T00:00:00Z",
        "repo_commit": "test",
        "qualified_claim": qualified_claim,
        "blocker_id": blocker_id,
        "files": entries,
    }
    if clear_api_evidence is not None:
        manifest["clear_api_evidence"] = clear_api_evidence
    if extra:
        manifest.update(extra)
    (root / "MANIFEST.json").write_text(json.dumps(manifest, sort_keys=True), encoding="utf-8")
    return root


def _set_gate(root: Path, gate: dict[str, object]) -> None:
    manifest = json.loads((root / "MANIFEST.json").read_text(encoding="utf-8"))
    manifest["clear_api_evidence"] = gate
    (root / "MANIFEST.json").write_text(json.dumps(manifest, sort_keys=True), encoding="utf-8")


# --- live keys ---------------------------------------------------------------


def _live_keys_pkg(root: Path) -> tuple[Path, dict[str, bytes]]:
    files = {
        "live_smoke.json": b'{"smoke":"ok"}',
        "provider_presence.json": b'{"provider":"xai"}',
        "README.md": b"evidence only",
    }
    gate = {
        "live_smoke_digest": _sha256(files["live_smoke.json"]),
        "provider_presence_digest": _sha256(files["provider_presence.json"]),
        "secret_broker_attested": False,
    }
    return _write_package(root, "live_provider_keys_absent", files, gate), files


def test_live_keys_complete_clears_only_that_blocker(tmp_path: Path) -> None:
    root, _ = _live_keys_pkg(tmp_path / "live")
    remaining = v1.clear_live_keys_v1(root)
    ids = [b.blocker_id for b in remaining]
    assert "live_provider_keys_absent" not in ids
    assert set(ids) == set(_ALL_IDS) - {"live_provider_keys_absent"}


def test_live_keys_incomplete_lists_both_defects(tmp_path: Path) -> None:
    root, files = _live_keys_pkg(tmp_path / "live")
    gate = {
        "provider_presence_digest": _sha256(files["provider_presence.json"]),
    }
    _set_gate(root, gate)
    with pytest.raises(QualificationReadinessError) as exc:
        v1.clear_live_keys_v1(root)
    msg = str(exc.value)
    assert "live_smoke_digest_not_matched" in msg
    assert "secret_broker_attested_field_missing" in msg


# --- stub oracle ------------------------------------------------------------


def _oracle_pkg(root: Path, isolation: str = "container") -> Path:
    boundary = {"schema": "vulcan.oracle_isolation_boundary.v1", "isolation": isolation}
    files = {
        "blockers/stub_oracle_only/boundary.json": json.dumps(boundary).encode(),
        "blockers/stub_oracle_only/oracle_execution.log": b"executed\n",
        "blockers/stub_oracle_only/verdict.json": b'{"passed":true}',
        "README.md": b"evidence only",
    }
    gate = {
        "independent_oracle_attested": True,
        "outside_boundary_digest": _sha256(files["blockers/stub_oracle_only/boundary.json"]),
        "execution_log_digest": _sha256(files["blockers/stub_oracle_only/oracle_execution.log"]),
        "verdict_digest": _sha256(files["blockers/stub_oracle_only/verdict.json"]),
    }
    return _write_package(root, "stub_oracle_only", files, gate)


def test_oracle_complete_clears_only_that_blocker(tmp_path: Path) -> None:
    root = _oracle_pkg(tmp_path / "oracle")
    remaining = v1.clear_stub_oracle_v1(root)
    ids = [b.blocker_id for b in remaining]
    assert "stub_oracle_only" not in ids
    assert set(ids) == set(_ALL_IDS) - {"stub_oracle_only"}


def test_oracle_incomplete_lists_both_defects(tmp_path: Path) -> None:
    root = _oracle_pkg(tmp_path / "oracle", isolation="none")
    manifest = json.loads((root / "MANIFEST.json").read_text(encoding="utf-8"))
    manifest["clear_api_evidence"]["verdict_digest"] = "0" * 64
    (root / "MANIFEST.json").write_text(json.dumps(manifest, sort_keys=True), encoding="utf-8")
    with pytest.raises(QualificationReadinessError) as exc:
        v1.clear_stub_oracle_v1(root)
    msg = str(exc.value)
    assert "boundary_isolation_not_container" in msg
    assert "oracle_package_invalid" in msg


# --- no chaos drills ---------------------------------------------------------


from vulcan_continuum.ccr.ed25519_signing import Ed25519SigningKey

_DOSSIER_DIGEST = "a" * 64


def _canonical_json(payload: dict[str, object]) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def _acceptance_message_digest(obj: dict[str, object]) -> str:
    return hashlib.sha256(_canonical_json(obj).encode("utf-8")).hexdigest()


def _build_acceptance(signing_key: Ed25519SigningKey, dossier_digest: str) -> dict[str, object]:
    obj: dict[str, object] = {
        "operator_name": "op-1",
        "operator_contact": "op@example",
        "dossier_manifest_digest": dossier_digest,
        "accepted": True,
        "statement": "I accept the chaos dossier.",
        "signed_at": "2026-07-29T00:00:00Z",
    }
    digest = _acceptance_message_digest(obj)
    sig = signing_key.sign_digest(digest)
    obj["signature_hex"] = sig.signature_hex
    return obj


def _chaos_pkg(
    root: Path,
    signing_key: Ed25519SigningKey,
    public_key_hex: str,
    *,
    gate_overrides: dict[str, object] | None = None,
) -> Path:
    acceptance_obj = _build_acceptance(signing_key, _DOSSIER_DIGEST)
    acceptance_bytes = json.dumps(acceptance_obj, sort_keys=True).encode("utf-8")
    acceptance_digest = _sha256(acceptance_bytes)
    key_bytes = (json.dumps({"public_key_hex": public_key_hex}, indent=2) + "\n").encode("utf-8")
    readme = b"evidence only\n"
    files = {
        "acceptance.json": acceptance_bytes,
        "operator_public_key.json": key_bytes,
        "README.md": readme,
    }
    gate: dict[str, object] = {
        "ops_acceptance_attested": True,
        "independent_verifier_attested": True,
        "tamper_rejection_attested": True,
        "independent_verifier_digest": _DOSSIER_DIGEST,
        "policy_receipt_ids": [],
        "package_root": "",
        "acceptance_digest": acceptance_digest,
        "dossier_manifest_digest": _DOSSIER_DIGEST,
    }
    if gate_overrides:
        gate.update(gate_overrides)
    return _write_package(root, "no_chaos_drills", files, gate)


def test_chaos_complete_clears_only_that_blocker(tmp_path: Path) -> None:
    key = Ed25519SigningKey.generate(identity_id="operator")
    root = _chaos_pkg(tmp_path / "chaos", key, key.public_key_hex())
    remaining = v1.clear_no_chaos_drills_v1(root)
    ids = [b.blocker_id for b in remaining]
    assert "no_chaos_drills" not in ids
    assert set(ids) == set(_ALL_IDS) - {"no_chaos_drills"}


def test_chaos_incomplete_acceptance_digest_mismatch(tmp_path: Path) -> None:
    key = Ed25519SigningKey.generate(identity_id="operator")
    root = _chaos_pkg(
        tmp_path / "chaos",
        key,
        key.public_key_hex(),
        gate_overrides={"acceptance_digest": "0" * 64},
    )
    with pytest.raises(QualificationReadinessError) as exc:
        v1.clear_no_chaos_drills_v1(root)
    assert "acceptance_digest_not_matched" in str(exc.value)


def test_chaos_incomplete_signature_from_wrong_key(tmp_path: Path) -> None:
    signer = Ed25519SigningKey.generate(identity_id="operator")
    other = Ed25519SigningKey.generate(identity_id="operator")
    # acceptance.json signed by `signer`, but operator_public_key.json carries
    # `other`'s public key — signature must not verify.
    root = _chaos_pkg(tmp_path / "chaos", signer, other.public_key_hex())
    with pytest.raises(QualificationReadinessError) as exc:
        v1.clear_no_chaos_drills_v1(root)
    assert "signature_invalid" in str(exc.value)


# --- formal model -----------------------------------------------------------


def _formal_pkg(root: Path, log: bytes = b"Model checking complete. No error has been found.\n") -> Path:
    files = {
        "model_check.log": log,
        "tool_version.txt": b"tlc 2.18",
        "README.md": b"evidence only",
    }
    gate = {
        "tool_log_digest": _sha256(log),
        "model_checker_attested": True,
        "counterexample_bundle_digest": "",
    }
    return _write_package(root, "formal_model_not_model_checked", files, gate)


def test_formal_complete_clears_only_that_blocker(tmp_path: Path) -> None:
    root = _formal_pkg(tmp_path / "formal")
    remaining = v1.clear_formal_model_v1(root)
    ids = [b.blocker_id for b in remaining]
    assert "formal_model_not_model_checked" not in ids
    assert set(ids) == set(_ALL_IDS) - {"formal_model_not_model_checked"}


def test_formal_incomplete_lists_both_defects(tmp_path: Path) -> None:
    log = b"Model checking complete. Errors found.\n"
    files = {
        "model_check.log": log,
        "tool_version.txt": b"tlc 2.18",
        "README.md": b"evidence only",
    }
    gate = {
        "tool_log_digest": _sha256(log),
        "model_checker_attested": False,
        "counterexample_bundle_digest": "",
    }
    root = _write_package(tmp_path / "formal", "formal_model_not_model_checked", files, gate)
    with pytest.raises(QualificationReadinessError) as exc:
        v1.clear_formal_model_v1(root)
    msg = str(exc.value)
    assert "model_checker_not_attested" in msg
    assert "tool_log_missing_no_error_found" in msg


# --- independent reproduction -----------------------------------------------


def _reproduction_pkg(root: Path) -> tuple[Path, dict[str, bytes]]:
    files = {
        "blockers/no_independent_reproduction/challenge/fixture.json": b'{"fixture":1}',
        "blockers/no_independent_reproduction/independent_lab_report.json": b'{"lab":"ext"}',
        "blockers/no_independent_reproduction/access_policy.json": b'{"policy":"sealed"}',
        "blockers/no_independent_reproduction/tamper_probe.json": b'{"tamper":false}',
        "README.md": b"evidence only",
    }
    gate = {
        "sealed_challenge_attested": True,
        "independent_lab_digest": _sha256(
            files["blockers/no_independent_reproduction/independent_lab_report.json"]
        ),
        "access_policy_digest": _sha256(
            files["blockers/no_independent_reproduction/access_policy.json"]
        ),
        "independent_host_attested": True,
    }
    return _write_package(root, "no_independent_reproduction", files, gate), files


def test_reproduction_complete_clears_only_that_blocker(tmp_path: Path) -> None:
    root, _ = _reproduction_pkg(tmp_path / "repro")
    remaining = v1.clear_independent_reproduction_v1(root)
    ids = [b.blocker_id for b in remaining]
    assert "no_independent_reproduction" not in ids
    assert set(ids) == set(_ALL_IDS) - {"no_independent_reproduction"}


def test_reproduction_incomplete_lists_both_defects(tmp_path: Path) -> None:
    root, _ = _reproduction_pkg(tmp_path / "repro")
    gate = {
        "sealed_challenge_attested": True,
        "independent_lab_digest": _sha256(
            (root / "blockers/no_independent_reproduction/independent_lab_report.json").read_bytes()
        ),
        "independent_host_attested": False,
    }
    _set_gate(root, gate)
    with pytest.raises(QualificationReadinessError) as exc:
        v1.clear_independent_reproduction_v1(root)
    msg = str(exc.value)
    assert "clear_api_evidence_missing_key:access_policy_digest" in msg
    assert "independent_host_not_attested" in msg


def test_reproduction_same_host_only_refuses(tmp_path: Path) -> None:
    """The honesty crux: same-machine smoke evidence does NOT clear this blocker."""
    root, _ = _reproduction_pkg(tmp_path / "repro")
    gate = {
        "sealed_challenge_attested": True,
        "independent_lab_digest": _sha256(
            (root / "blockers/no_independent_reproduction/independent_lab_report.json").read_bytes()
        ),
        "access_policy_digest": _sha256(
            (root / "blockers/no_independent_reproduction/access_policy.json").read_bytes()
        ),
        "independent_host_attested": False,
    }
    _set_gate(root, gate)
    with pytest.raises(QualificationReadinessError) as exc:
        v1.clear_independent_reproduction_v1(root)
    assert "independent_host_not_attested" in str(exc.value)
    assert exc.value.reason == "no_independent_reproduction_evidence_incomplete"


# --- evidence completeness --------------------------------------------------


def _minimal_pkg(root: Path, blocker_id: str) -> Path:
    files = {"evidence.json": b'{"ok":true}', "README.md": b"evidence only"}
    return _write_package(root, blocker_id, files, clear_api_evidence={"attested": True})


def test_evidence_completeness_complete_clears_only_that_blocker(tmp_path: Path) -> None:
    root = tmp_path / "evidence-tree"
    for bid in _ALL_IDS:
        _minimal_pkg(root / bid, bid)
    remaining = v1.clear_evidence_completeness_v1(root)
    ids = [b.blocker_id for b in remaining]
    assert "evidence_completeness_ungated" not in ids
    assert set(ids) == set(_ALL_IDS) - {"evidence_completeness_ungated"}


def test_evidence_completeness_incomplete_lists_both_defects(tmp_path: Path) -> None:
    root = tmp_path / "evidence-tree"
    for bid in _ALL_IDS:
        if bid in ("no_chaos_drills", "no_independent_reproduction"):
            continue
        _minimal_pkg(root / bid, bid)
    with pytest.raises(QualificationReadinessError) as exc:
        v1.clear_evidence_completeness_v1(root)
    msg = str(exc.value)
    assert "no_chaos_drills:no_evidence" in msg
    assert "no_independent_reproduction:no_evidence" in msg


# --- guards and error contract ----------------------------------------------


def test_clear_gate_inventory_still_binds_wave0_stubs_and_activated_is_false() -> None:
    assert v1.ACTIVATED is False
    assert v1.POLICY_VERSION == "v1"
    wave0_modules = {
        "live_provider_keys_absent": "vulcan_continuum.qualification.live_keys_clear",
        "stub_oracle_only": "vulcan_continuum.qualification.oracle_clear",
        "no_chaos_drills": "vulcan_continuum.qualification.chaos_drills",
        "formal_model_not_model_checked": "vulcan_continuum.qualification.model_check_clear",
        "no_independent_reproduction": "vulcan_continuum.qualification.reproduction_clear",
        "evidence_completeness_ungated": "vulcan_continuum.qualification.evidence_clear",
    }
    assert len(CLEAR_GATE_INVENTORY) == 6
    for spec in CLEAR_GATE_INVENTORY:
        assert spec.module == wave0_modules[spec.blocker_id], spec.blocker_id
        assert spec.module != "vulcan_continuum.qualification.clear_policies_v1"
    assert w0_live_keys is not v1.clear_live_keys_v1
    assert w0_oracle is not v1.clear_stub_oracle_v1
    assert w0_chaos is not v1.clear_no_chaos_drills_v1
    assert w0_formal is not v1.clear_formal_model_v1
    assert w0_reproduction is not v1.clear_independent_reproduction_v1
    assert w0_evidence is not v1.clear_evidence_completeness_v1


def test_readiness_error_carries_reason_and_blockers(tmp_path: Path) -> None:
    root = _live_keys_pkg(tmp_path / "live")[0]
    gate = {"provider_presence_digest": "0" * 64}
    _set_gate(root, gate)
    with pytest.raises(QualificationReadinessError) as exc:
        v1.clear_live_keys_v1(root)
    err = exc.value
    assert err.reason == "live_provider_keys_absent_evidence_incomplete"
    assert len(err.blockers) == len(_ALL_IDS)
    assert {b.blocker_id for b in err.blockers} == set(_ALL_IDS)
