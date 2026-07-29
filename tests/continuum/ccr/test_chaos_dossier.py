"""Tests for the chaos dossier + operator acceptance packagers (P16.1).

``scripts/make_chaos_dossier.py`` wraps fresh chaos + heal campaigns into a
reviewable dossier; ``scripts/package_chaos_acceptance.py`` validates an
operator's signed acceptance of that dossier into an evidence package. The
package is a new ``chaos_acceptance_v1`` shape (NOT the wave-0
``verify_chaos_evidence_package`` shape); it is validated by its own MANIFEST
digest walk, like ``csr_formal_v1``.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pytest

from vulcan_continuum.ccr.ed25519_signing import Ed25519SigningKey

_REPO_ROOT = Path(__file__).resolve().parents[3]

_DOSSIER_SCRIPT = _REPO_ROOT / "scripts" / "make_chaos_dossier.py"
_SPEC = importlib.util.spec_from_file_location("make_chaos_dossier", _DOSSIER_SCRIPT)
assert _SPEC is not None and _SPEC.loader is not None
_DOSSIER_MOD = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_DOSSIER_MOD)
build_dossier = _DOSSIER_MOD.build_dossier
sha256_file_dossier = _DOSSIER_MOD.sha256_file

_PKG_SCRIPT = _REPO_ROOT / "scripts" / "package_chaos_acceptance.py"
_PSPEC = importlib.util.spec_from_file_location("package_chaos_acceptance", _PKG_SCRIPT)
assert _PSPEC is not None and _PSPEC.loader is not None
_PKG_MOD = importlib.util.module_from_spec(_PSPEC)
_PSPEC.loader.exec_module(_PKG_MOD)
validate_acceptance = _PKG_MOD.validate_acceptance
package_acceptance = _PKG_MOD.package_acceptance
acceptance_message_digest = _PKG_MOD.acceptance_message_digest

_CREATED_AT = datetime(2026, 7, 29, 0, 0, 0, tzinfo=timezone.utc)
_STATEMENT = (
    "I independently inspected the chaos dossier and accept that the recorded "
    "campaigns meet the chaos acceptance criteria."
)


# ---- helpers --------------------------------------------------------------- #


def _build_dossier(tmp_path: Path, *, n_chaos: int = 2, n_heal: int = 1) -> Path:
    return build_dossier(
        tmp_path / "dossier-root",
        n_chaos=n_chaos,
        n_heal=n_heal,
        seed=20260729,
        created_at=_CREATED_AT,
    )


def _dossier_manifest_digest(dossier: Path) -> str:
    return hashlib.sha256((dossier / "DOSSIER_MANIFEST.json").read_bytes()).hexdigest()


def _acceptance_obj(
    dossier: Path, *, key: Ed25519SigningKey, accepted: bool = True
) -> dict[str, Any]:
    obj: dict[str, Any] = {
        "operator_name": "Ada Lovelace",
        "operator_contact": "ada@example.org",
        "dossier_manifest_digest": _dossier_manifest_digest(dossier),
        "accepted": accepted,
        "statement": _STATEMENT,
        "signed_at": _CREATED_AT.isoformat().replace("+00:00", "Z"),
    }
    digest = acceptance_message_digest(
        {k: v for k, v in obj.items() if k != "signature_hex"}
    )
    sig = key.sign_digest(digest)
    obj["signature_hex"] = sig.signature_hex
    return obj


def _write_acceptance(path: Path, obj: dict[str, Any]) -> None:
    path.write_text(json.dumps(obj, indent=2) + "\n", encoding="utf-8")


def _digest_walk(package: Path) -> dict[str, str]:
    manifest = json.loads((package / "MANIFEST.json").read_text(encoding="utf-8"))
    actual: dict[str, str] = {}
    for entry in manifest["files"]:
        actual[entry["path"]] = hashlib.sha256(
            (package / entry["path"]).read_bytes()
        ).hexdigest()
    return actual


# ---- dossier --------------------------------------------------------------- #


def test_dossier_builds_all_files_and_manifest_walk_verifies(tmp_path: Path) -> None:
    dossier = _build_dossier(tmp_path)
    expected = {
        "chaos_summary.json",
        "heal_summary.json",
        "eprocess.json",
        "bundle_digests.json",
        "METHODOLOGY.md",
        "DOSSIER_MANIFEST.json",
    }
    top = {p.name for p in dossier.iterdir() if p.is_file()}
    assert expected.issubset(top)
    assert (dossier / "bundles" / "chaos").is_dir()
    assert (dossier / "bundles" / "heal").is_dir()

    manifest = json.loads((dossier / "DOSSIER_MANIFEST.json").read_text())
    for entry in manifest["files"]:
        assert entry["sha256"] == sha256_file_dossier(dossier / entry["path"])


def test_dossier_bundle_digests_list_present_and_nonempty(tmp_path: Path) -> None:
    dossier = _build_dossier(tmp_path)
    digests = json.loads((dossier / "bundle_digests.json").read_text())
    assert len(digests) >= 3
    for entry in digests:
        assert "manifest_digest" in entry and len(entry["manifest_digest"]) == 64
        assert (dossier / entry["bundle_path"] / "manifest.json").is_file()


def test_dossier_eprocess_is_heal_verdict(tmp_path: Path) -> None:
    dossier = _build_dossier(tmp_path)
    ep = json.loads((dossier / "eprocess.json").read_text())
    assert ep["n"] == 1
    assert "certified" in ep and "final_e" in ep and "max_e" in ep


# ---- acceptance happy path ------------------------------------------------ #


def test_acceptance_happy_path_writes_package(tmp_path: Path) -> None:
    dossier = _build_dossier(tmp_path)
    key = Ed25519SigningKey.generate()
    obj = _acceptance_obj(dossier, key=key)
    acc_path = tmp_path / "acceptance.json"
    _write_acceptance(acc_path, obj)

    package = package_acceptance(
        tmp_path / "out",
        dossier_path=dossier,
        acceptance_path=acc_path,
        operator_key_hex=key.public_key_hex(),
        created_at=_CREATED_AT,
    )
    assert package.is_dir()
    assert package.name == "20260729T000000Z-chaos_acceptance_v1"

    manifest = json.loads((package / "MANIFEST.json").read_text())
    assert manifest["blocker_id"] == "no_chaos_drills"
    assert manifest["qualified_claim"] is False
    assert manifest["schema"] == "vulcan.qualification_evidence.v1"

    # MANIFEST digest walk verifies.
    actual = _digest_walk(package)
    for entry in manifest["files"]:
        assert entry["sha256"] == actual[entry["path"]]

    # clear_api_evidence carries the keys chaos_drills.py's clear API expects.
    gate = manifest["clear_api_evidence"]
    for k in (
        "policy_receipt_ids",
        "ops_acceptance_attested",
        "independent_verifier_digest",
        "package_root",
        "independent_verifier_attested",
        "tamper_rejection_attested",
        "acceptance_digest",
        "dossier_manifest_digest",
    ):
        assert k in gate
    assert gate["ops_acceptance_attested"] is True
    assert gate["independent_verifier_attested"] is True
    assert gate["tamper_rejection_attested"] is True
    assert gate["dossier_manifest_digest"] == _dossier_manifest_digest(dossier)
    assert gate["acceptance_digest"] == hashlib.sha256(
        (package / "acceptance.json").read_bytes()
    ).hexdigest()

    # reference field order
    assert list(manifest.keys()) == [
        "schema",
        "created_at",
        "repo_commit",
        "qualified_claim",
        "note",
        "blocker_id",
        "requirement_ids",
        "clear_api_evidence",
        "files",
        "blocker_status",
    ]


# ---- acceptance failures (fail-closed, named reasons) --------------------- #


def test_acceptance_wrong_dossier_digest_exits_1(tmp_path: Path) -> None:
    dossier = _build_dossier(tmp_path)
    key = Ed25519SigningKey.generate()
    obj = _acceptance_obj(dossier, key=key)
    obj["dossier_manifest_digest"] = "0" * 64
    # Re-sign over the tampered object so only the digest mismatch fails.
    digest = acceptance_message_digest(
        {k: v for k, v in obj.items() if k != "signature_hex"}
    )
    obj["signature_hex"] = key.sign_digest(digest).signature_hex
    acc_path = tmp_path / "acceptance.json"
    _write_acceptance(acc_path, obj)

    ok, reasons, _ = validate_acceptance(acc_path, dossier, key.public_key_hex())
    assert ok is False
    assert "dossier_manifest_digest_mismatch" in reasons


def test_acceptance_signature_over_different_bytes_exits_1(tmp_path: Path) -> None:
    dossier = _build_dossier(tmp_path)
    key = Ed25519SigningKey.generate()
    obj = _acceptance_obj(dossier, key=key)
    # Tamper the statement AFTER signing (do not re-sign).
    obj["statement"] = "I reject everything."
    acc_path = tmp_path / "acceptance.json"
    _write_acceptance(acc_path, obj)

    ok, reasons, _ = validate_acceptance(acc_path, dossier, key.public_key_hex())
    assert ok is False
    assert "signature_invalid" in reasons


def test_acceptance_wrong_operator_key_exits_1(tmp_path: Path) -> None:
    dossier = _build_dossier(tmp_path)
    signing_key = Ed25519SigningKey.generate()
    obj = _acceptance_obj(dossier, key=signing_key)
    acc_path = tmp_path / "acceptance.json"
    _write_acceptance(acc_path, obj)

    other_key = Ed25519SigningKey.generate()
    ok, reasons, _ = validate_acceptance(acc_path, dossier, other_key.public_key_hex())
    assert ok is False
    assert "signature_invalid" in reasons


def test_acceptance_accepted_false_exits_1(tmp_path: Path) -> None:
    dossier = _build_dossier(tmp_path)
    key = Ed25519SigningKey.generate()
    obj = _acceptance_obj(dossier, key=key, accepted=False)
    acc_path = tmp_path / "acceptance.json"
    _write_acceptance(acc_path, obj)

    ok, reasons, _ = validate_acceptance(acc_path, dossier, key.public_key_hex())
    assert ok is False
    assert "accepted_not_true" in reasons


def test_package_writes_nothing_on_failure(tmp_path: Path) -> None:
    dossier = _build_dossier(tmp_path)
    key = Ed25519SigningKey.generate()
    obj = _acceptance_obj(dossier, key=key, accepted=False)
    acc_path = tmp_path / "acceptance.json"
    _write_acceptance(acc_path, obj)

    out_root = tmp_path / "out"
    with pytest.raises(ValueError):
        package_acceptance(
            out_root,
            dossier_path=dossier,
            acceptance_path=acc_path,
            operator_key_hex=key.public_key_hex(),
            created_at=_CREATED_AT,
        )
    # Nothing written.
    assert not out_root.exists() or not any(out_root.iterdir())


# ---- tamper detection in the packaged MANIFEST ---------------------------- #


def test_tamper_packaged_acceptance_byte_is_caught_by_walk(tmp_path: Path) -> None:
    dossier = _build_dossier(tmp_path)
    key = Ed25519SigningKey.generate()
    obj = _acceptance_obj(dossier, key=key)
    acc_path = tmp_path / "acceptance.json"
    _write_acceptance(acc_path, obj)

    package = package_acceptance(
        tmp_path / "out",
        dossier_path=dossier,
        acceptance_path=acc_path,
        operator_key_hex=key.public_key_hex(),
        created_at=_CREATED_AT,
    )
    manifest = json.loads((package / "MANIFEST.json").read_text())
    acc_entry = next(e for e in manifest["files"] if e["path"] == "acceptance.json")
    original = (package / "acceptance.json").read_bytes()
    tampered = original[:-1] + (b"X" if original[-1:] != b"X" else b"Y")
    (package / "acceptance.json").write_bytes(tampered)
    actual = hashlib.sha256((package / "acceptance.json").read_bytes()).hexdigest()
    assert actual != acc_entry["sha256"]


# ---- determinism ---------------------------------------------------------- #


def test_dossier_created_at_determinism(tmp_path: Path) -> None:
    a = build_dossier(
        tmp_path / "a", n_chaos=2, n_heal=1, seed=20260729, created_at=_CREATED_AT
    )
    b = build_dossier(
        tmp_path / "b", n_chaos=2, n_heal=1, seed=20260729, created_at=_CREATED_AT
    )
    assert a.name == b.name == "20260729T000000Z-chaos-dossier"
    assert (a / "DOSSIER_MANIFEST.json").read_bytes() == (
        b / "DOSSIER_MANIFEST.json"
    ).read_bytes()


# ---- CLI subprocess coverage (happy path of package_chaos_acceptance) ------ #


def test_cli_package_acceptance_happy_path(tmp_path: Path) -> None:
    dossier = _build_dossier(tmp_path)
    key = Ed25519SigningKey.generate()
    obj = _acceptance_obj(dossier, key=key)
    acc_path = tmp_path / "acceptance.json"
    _write_acceptance(acc_path, obj)

    proc = subprocess.run(
        [
            sys.executable,
            str(_PKG_SCRIPT),
            "--dossier",
            str(dossier),
            "--acceptance",
            str(acc_path),
            "--operator-key-hex",
            key.public_key_hex(),
            "--out",
            str(tmp_path / "cli-out"),
            "--created-at",
            "2026-07-29T00:00:00Z",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr + proc.stdout
    package_line = proc.stdout.strip().splitlines()[-1]
    package = Path(package_line)
    assert package.is_dir()
    assert (package / "MANIFEST.json").is_file()
    assert (package / "acceptance.json").is_file()
    assert (package / "operator_public_key.json").is_file()
    assert (package / "README.md").is_file()
