"""P15.2: package reproduction receipts as no_independent_reproduction evidence.

Build a REAL kit via make_repro_kit, fabricate receipts, and assert the packager
labels same-machine receipts honestly (independent_host_attested=false) while
still refusing tampered kits, mismatched bundle digests, and bad receipts.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
MAKE_KIT = REPO_ROOT / "scripts" / "make_repro_kit.py"
PACKAGE_SCRIPT = REPO_ROOT / "scripts" / "package_reproduction_evidence.py"
VENDORED = REPO_ROOT / "scripts" / "repro_kit_verify.py"

_SPEC = importlib.util.spec_from_file_location(
    "_package_reproduction_evidence", PACKAGE_SCRIPT
)
assert _SPEC is not None and _SPEC.loader is not None
_MODULE = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_MODULE)

package_reproduction_evidence = _MODULE.package_reproduction_evidence

_V_SPEC = importlib.util.spec_from_file_location("_repro_kit_verify", VENDORED)
assert _V_SPEC is not None and _V_SPEC.loader is not None
_V_MODULE = importlib.util.module_from_spec(_V_SPEC)
_V_SPEC.loader.exec_module(_V_MODULE)
this_host_fingerprint = _V_MODULE._host_fingerprint


def _run(cmd: list[str], *, cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd, cwd=str(cwd), capture_output=True, text=True, shell=False
    )


def _build_kit(tmp_path: Path, *, created_at: str = "20260729T000000Z") -> tuple[Path, dict[str, str]]:
    proc = _run(
        [
            "uv", "run", "python", str(MAKE_KIT),
            "--out", str(tmp_path / "out"),
            "--created-at", created_at,
        ],
        cwd=REPO_ROOT,
    )
    assert proc.returncode == 0, (
        f"make_repro_kit exited {proc.returncode}\n"
        f"stdout={proc.stdout}\nstderr={proc.stderr}"
    )
    meta = json.loads(proc.stdout)
    return Path(meta["kit_dir"]), meta


def _bundle_digest(kit_dir: Path) -> str:
    manifest = json.loads((kit_dir / "bundle" / "manifest.json").read_text(encoding="utf-8"))
    return manifest["manifest_digest"]


def _write_receipt(
    path: Path,
    *,
    bundle_digest: str,
    host_fingerprint: str,
    verdict: str = "pass",
    verified_at: str = "2026-07-29T17:28:15Z",
) -> None:
    receipt = {
        "verdict": verdict,
        "bundle_digest": bundle_digest,
        "host_fingerprint": host_fingerprint,
        "verified_at": verified_at,
    }
    path.write_text(json.dumps(receipt, sort_keys=True) + "\n", encoding="utf-8")


def _fake_host() -> str:
    return hashlib.sha256(b"fake|machine|x86_64|3.11.6").hexdigest()


def _first_artifact(bundle_dir: Path) -> Path:
    for path in (bundle_dir / "artifacts" / "objects").rglob("*"):
        if path.is_file():
            return path
    raise AssertionError(f"no artifact blobs found under {bundle_dir}")


def _run_cli(*, kit: Path, receipts: list[Path], out: Path, created_at: str | None = None) -> subprocess.CompletedProcess[str]:
    cmd = [sys.executable, str(PACKAGE_SCRIPT), "--kit", str(kit), "--out", str(out)]
    for receipt in receipts:
        cmd += ["--receipt", str(receipt)]
    if created_at is not None:
        cmd += ["--created-at", created_at]
    return subprocess.run(cmd, capture_output=True, text=True, check=False, shell=False)


def test_happy_path_same_machine_receipt_labels_honest(tmp_path: Path) -> None:
    kit_dir, _meta = _build_kit(tmp_path)
    bundle_digest = _bundle_digest(kit_dir)
    receipt = tmp_path / "receipt.json"
    _write_receipt(receipt, bundle_digest=bundle_digest, host_fingerprint=this_host_fingerprint())

    out = tmp_path / "pkg"
    rc = package_reproduction_evidence(
        kit=kit_dir, receipts=[receipt], out=out, created_at="2026-07-29T17:28:15Z"
    )
    assert rc == 0

    packages = sorted(out.glob("*-reproduction_v2"))
    assert len(packages) == 1
    package = packages[0]
    manifest = json.loads((package / "MANIFEST.json").read_text(encoding="utf-8"))
    gate = manifest["clear_api_evidence"]
    # Honesty: same-machine receipt must NOT claim independent host attestation.
    assert gate["independent_host_attested"] is False
    assert manifest["qualified_claim"] is False
    assert manifest["blocker_id"] == "no_independent_reproduction"
    assert manifest["blocker_status"]["no_independent_reproduction"] == "evidence_recorded"
    # The receipt is LABELED same_host=true, not refused.
    receipt_entry = next(f for f in manifest["files"] if f["path"] == "receipt_0.json")
    assert receipt_entry["same_host"] is True
    assert receipt_entry["role"] == "reproduction_receipt"
    assert (package / "receipt_0.json").is_file()
    assert (package / "kit_anchor.json").is_file()
    assert (package / "README.md").is_file()


def test_different_host_fingerprint_attests_independent(tmp_path: Path) -> None:
    kit_dir, _meta = _build_kit(tmp_path)
    bundle_digest = _bundle_digest(kit_dir)
    receipt = tmp_path / "receipt.json"
    _write_receipt(receipt, bundle_digest=bundle_digest, host_fingerprint=_fake_host())

    out = tmp_path / "pkg"
    rc = package_reproduction_evidence(
        kit=kit_dir, receipts=[receipt], out=out, created_at="2026-07-29T17:28:15Z"
    )
    assert rc == 0
    package = sorted(out.glob("*-reproduction_v2"))[0]
    manifest = json.loads((package / "MANIFEST.json").read_text(encoding="utf-8"))
    gate = manifest["clear_api_evidence"]
    assert gate["independent_host_attested"] is True
    receipt_entry = next(f for f in manifest["files"] if f["path"] == "receipt_0.json")
    assert receipt_entry["same_host"] is False


def test_bundle_digest_mismatch_exits_1_nothing_written(tmp_path: Path) -> None:
    kit_dir, _meta = _build_kit(tmp_path)
    receipt = tmp_path / "receipt.json"
    _write_receipt(
        receipt,
        bundle_digest="0" * 64,
        host_fingerprint=this_host_fingerprint(),
    )
    out = tmp_path / "pkg"
    rc = package_reproduction_evidence(
        kit=kit_dir, receipts=[receipt], out=out, created_at="2026-07-29T17:28:15Z"
    )
    assert rc == 1
    assert not out.exists() or not any(out.rglob("*"))


def test_verdict_fail_exits_1(tmp_path: Path) -> None:
    kit_dir, _meta = _build_kit(tmp_path)
    bundle_digest = _bundle_digest(kit_dir)
    receipt = tmp_path / "receipt.json"
    _write_receipt(
        receipt,
        bundle_digest=bundle_digest,
        host_fingerprint=this_host_fingerprint(),
        verdict="fail",
    )
    out = tmp_path / "pkg"
    rc = package_reproduction_evidence(
        kit=kit_dir, receipts=[receipt], out=out, created_at="2026-07-29T17:28:15Z"
    )
    assert rc == 1
    assert not out.exists() or not any(out.rglob("*"))


def test_tampered_kit_exits_1_at_kit_anchor(tmp_path: Path) -> None:
    kit_dir, _meta = _build_kit(tmp_path)
    bundle_digest = _bundle_digest(kit_dir)
    # Flip one byte in a kit bundle artifact.
    artifact = _first_artifact(kit_dir / "bundle")
    data = bytearray(artifact.read_bytes())
    data[0] ^= 0xFF
    artifact.write_bytes(bytes(data))

    receipt = tmp_path / "receipt.json"
    _write_receipt(receipt, bundle_digest=bundle_digest, host_fingerprint=this_host_fingerprint())
    out = tmp_path / "pkg"
    rc = package_reproduction_evidence(
        kit=kit_dir, receipts=[receipt], out=out, created_at="2026-07-29T17:28:15Z"
    )
    assert rc == 1
    assert not out.exists() or not any(out.rglob("*"))


def test_malformed_receipt_not_json_exits_1_with_named_reason(tmp_path: Path) -> None:
    kit_dir, _meta = _build_kit(tmp_path)
    receipt = tmp_path / "receipt.json"
    receipt.write_text("{not valid json", encoding="utf-8")
    out = tmp_path / "pkg"
    rc = package_reproduction_evidence(
        kit=kit_dir, receipts=[receipt], out=out, created_at="2026-07-29T17:28:15Z"
    )
    assert rc == 1
    assert not out.exists() or not any(out.rglob("*"))


def test_created_at_determinism_cli_subprocess(tmp_path: Path) -> None:
    kit_dir, _meta = _build_kit(tmp_path / "build_a", created_at="20260729T000000Z")
    bundle_digest = _bundle_digest(kit_dir)
    receipt = tmp_path / "receipt.json"
    _write_receipt(receipt, bundle_digest=bundle_digest, host_fingerprint=this_host_fingerprint())

    out_a = tmp_path / "a"
    out_b = tmp_path / "b"
    proc_a = _run_cli(kit=kit_dir, receipts=[receipt], out=out_a, created_at="2026-07-29T17:28:15Z")
    proc_b = _run_cli(kit=kit_dir, receipts=[receipt], out=out_b, created_at="2026-07-29T17:28:15Z")
    assert proc_a.returncode == 0, proc_a.stderr
    assert proc_b.returncode == 0, proc_b.stderr
    pkg_a = sorted(out_a.glob("*-reproduction_v2"))[0]
    pkg_b = sorted(out_b.glob("*-reproduction_v2"))[0]
    assert pkg_a.name == pkg_b.name == "20260729T172815Z-reproduction_v2"
    manifest_a = (pkg_a / "MANIFEST.json").read_bytes()
    manifest_b = (pkg_b / "MANIFEST.json").read_bytes()
    assert manifest_a == manifest_b
    result = json.loads(proc_a.stdout)
    assert result["ok"] is True
    assert result["digest_walk"] == "clean"


def test_refuse_to_overwrite_existing_package(tmp_path: Path) -> None:
    kit_dir, _meta = _build_kit(tmp_path)
    bundle_digest = _bundle_digest(kit_dir)
    receipt = tmp_path / "receipt.json"
    _write_receipt(receipt, bundle_digest=bundle_digest, host_fingerprint=this_host_fingerprint())
    out = tmp_path / "pkg"
    rc = package_reproduction_evidence(
        kit=kit_dir, receipts=[receipt], out=out, created_at="2026-07-29T17:28:15Z"
    )
    assert rc == 0
    with pytest.raises(SystemExit):
        package_reproduction_evidence(
            kit=kit_dir, receipts=[receipt], out=out, created_at="2026-07-29T17:28:15Z"
        )
