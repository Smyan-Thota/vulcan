"""Completeness scoreboard gate tests (P17.1)."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

from vulcan_continuum.qualification.completeness_gate import (
    CompletenessVerdict,
    PackageReport,
    ScanResult,
    completeness_verdict,
    scan_evidence_packages,
)
from vulcan_continuum.qualification.readiness import qualification_blockers

CLASSIC_IDS = tuple(b.blocker_id for b in qualification_blockers())
SCHEMA = "vulcan.qualification_evidence.v1"

_REPO_ROOT = Path(__file__).resolve().parents[2]
_SCRIPT = _REPO_ROOT / "scripts" / "readiness_report.py"


def _write_package(
    root: Path,
    dir_name: str,
    blocker_id: str,
    files: dict[str, bytes],
    *,
    created_at: str = "2026-07-23T06:52:51Z",
) -> Path:
    pkg = root / dir_name
    pkg.mkdir(parents=True, exist_ok=True)
    entries = []
    for rel, content in files.items():
        fp = pkg / rel
        fp.parent.mkdir(parents=True, exist_ok=True)
        fp.write_bytes(content)
        entries.append({"path": rel, "sha256": hashlib.sha256(content).hexdigest()})
    manifest = {
        "schema": SCHEMA,
        "created_at": created_at,
        "blocker_id": blocker_id,
        "qualified_claim": False,
        "files": entries,
    }
    (pkg / "MANIFEST.json").write_text(json.dumps(manifest, indent=2))
    return pkg


def _one_file_each() -> dict[str, bytes]:
    return {"README.md": b"evidence\n"}


def _run_cli(root: Path) -> tuple[int, str]:
    env = dict(os.environ)
    env["PYTHONPATH"] = str(_REPO_ROOT / "src") + os.pathsep + env.get(
        "PYTHONPATH", ""
    )
    proc = subprocess.run(
        [sys.executable, str(_SCRIPT), "--root", str(root)],
        capture_output=True,
        text=True,
        env=env,
    )
    return proc.returncode, proc.stdout


def test_all_six_present_valid_completes_and_cli_exit_zero(tmp_path: Path) -> None:
    for i, bid in enumerate(CLASSIC_IDS):
        _write_package(
            tmp_path,
            f"20260723T0{i:06d}Z-{bid}",
            bid,
            _one_file_each(),
            created_at=f"2026-07-23T0{i:06d}:00Z",
        )
    scan = scan_evidence_packages(tmp_path)
    verdict = completeness_verdict(scan)
    assert verdict.complete is True
    assert all(v == "evidence_recorded" for v in verdict.per_blocker.values())
    rc, out = _run_cli(tmp_path)
    assert rc == 0
    assert out.strip().endswith("}") or json.loads(out.splitlines()[-1])


def test_one_blocker_missing_is_no_evidence_and_cli_exit_one(tmp_path: Path) -> None:
    missing = CLASSIC_IDS[0]
    for i, bid in enumerate(CLASSIC_IDS[1:], start=1):
        _write_package(
            tmp_path,
            f"20260723T0{i:06d}Z-{bid}",
            bid,
            _one_file_each(),
        )
    scan = scan_evidence_packages(tmp_path)
    verdict = completeness_verdict(scan)
    assert verdict.complete is False
    assert verdict.per_blocker[missing] == "no_evidence"
    rc, _ = _run_cli(tmp_path)
    assert rc == 1


def test_tampered_file_makes_blocker_evidence_invalid(tmp_path: Path) -> None:
    bid = CLASSIC_IDS[0]
    pkg = _write_package(
        tmp_path, f"20260723T065251Z-{bid}", bid, {"data.txt": b"original"}
    )
    (pkg / "data.txt").write_bytes(b"tampered-bytes")
    scan = scan_evidence_packages(tmp_path)
    verdict = completeness_verdict(scan)
    assert verdict.per_blocker[bid] == "evidence_invalid"
    assert verdict.complete is False
    assert not scan.packages[0].valid
    assert scan.packages[0].reason.startswith("digest_mismatch:")


def test_unknown_blocker_id_reported_and_classic_unaffected(tmp_path: Path) -> None:
    for i, bid in enumerate(CLASSIC_IDS):
        _write_package(
            tmp_path,
            f"20260723T0{i:06d}Z-{bid}",
            bid,
            _one_file_each(),
        )
    _write_package(
        tmp_path,
        "20260723T099999Z-human_reviewer_labels",
        "human_reviewer_labels",
        _one_file_each(),
    )
    scan = scan_evidence_packages(tmp_path)
    assert "human_reviewer_labels" in scan.unknown_blocker_ids
    verdict = completeness_verdict(scan)
    assert verdict.complete is True
    assert all(v == "evidence_recorded" for v in verdict.per_blocker.values())


def test_malformed_manifest_is_invalid_named_reason_scan_survives(tmp_path: Path) -> None:
    bid = CLASSIC_IDS[0]
    pkg = tmp_path / f"20260723T065251Z-{bid}"
    pkg.mkdir(parents=True)
    (pkg / "MANIFEST.json").write_text("{ not valid json")
    scan = scan_evidence_packages(tmp_path)
    assert len(scan.packages) == 1
    assert scan.packages[0].valid is False
    assert scan.packages[0].reason == "manifest_malformed_json"
    # A malformed manifest carries no attributable blocker_id, so it cannot
    # promote a classic blocker to evidence_invalid; scan simply survives.
    verdict = completeness_verdict(scan)
    assert all(v == "no_evidence" for v in verdict.per_blocker.values())


def test_missing_root_is_empty_scan_all_no_evidence(tmp_path: Path) -> None:
    missing_root = tmp_path / "does-not-exist"
    scan = scan_evidence_packages(missing_root)
    assert scan.packages == ()
    assert scan.unknown_blocker_ids == ()
    verdict = completeness_verdict(scan)
    assert all(v == "no_evidence" for v in verdict.per_blocker.values())
    assert verdict.complete is False


def test_duplicate_packages_valid_older_invalid_newer_records_evidence(
    tmp_path: Path,
) -> None:
    bid = CLASSIC_IDS[0]
    _write_package(
        tmp_path,
        "20260723T010000Z-" + bid,
        bid,
        {"ok.txt": b"good"},
        created_at="2026-07-23T01:00:00Z",
    )
    bad_pkg = _write_package(
        tmp_path,
        "20260723T020000Z-" + bid,
        bid,
        {"bad.txt": b"will-flip"},
        created_at="2026-07-23T02:00:00Z",
    )
    (bad_pkg / "bad.txt").write_bytes(b"flipped")
    scan = scan_evidence_packages(tmp_path)
    bid_packages = [p for p in scan.packages if p.blocker_id == bid]
    assert any(p.valid for p in bid_packages)
    assert any(not p.valid for p in bid_packages)
    verdict = completeness_verdict(scan)
    assert verdict.per_blocker[bid] == "evidence_recorded"


def test_qualified_always_false_regardless_of_completeness(tmp_path: Path) -> None:
    for i, bid in enumerate(CLASSIC_IDS):
        _write_package(
            tmp_path,
            f"20260723T0{i:06d}Z-{bid}",
            bid,
            _one_file_each(),
        )
    verdict = completeness_verdict(scan_evidence_packages(tmp_path))
    assert verdict.complete is True
    assert verdict.qualified is False
    empty_verdict = completeness_verdict(ScanResult(packages=(), unknown_blocker_ids=()))
    assert empty_verdict.complete is False
    assert empty_verdict.qualified is False


def test_cli_output_contains_every_blocker_id_and_newest_package_name(
    tmp_path: Path,
) -> None:
    bid = CLASSIC_IDS[1]
    pkg_name = "20260723T123456Z-" + bid
    _write_package(tmp_path, pkg_name, bid, {"f.txt": b"x"}, created_at="2026-07-23T12:34:56Z")
    rc, out = _run_cli(tmp_path)
    for blocker_id in CLASSIC_IDS:
        assert blocker_id in out
    assert pkg_name in out
    verdict_line = json.loads(out.splitlines()[-1])
    assert "complete" in verdict_line
    assert "per_blocker" in verdict_line
    assert "unknown_blocker_ids" in verdict_line


def test_package_report_is_frozen() -> None:
    rep = PackageReport(
        path="x", blocker_id="b", created_at="", valid=True, reason="", file_count=1
    )
    try:
        rep.valid = False  # type: ignore[misc]
    except Exception:
        pass
    else:
        raise AssertionError("PackageReport must be frozen")
    assert rep.valid is True


def test_verdict_qualified_field_literal_false() -> None:
    verdict = CompletenessVerdict(
        per_blocker={bid: "no_evidence" for bid in CLASSIC_IDS},
        unknown_blocker_ids=(),
        complete=False,
    )
    assert verdict.qualified is False
