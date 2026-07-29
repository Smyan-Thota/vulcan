#!/usr/bin/env python3
"""Run the real TLC model check on the CSR repair spec and emit a digest-verified
evidence package for the ``formal_model_not_model_checked`` blocker.

The package shape mirrors the P4.4 reference package
``20260728T160526Z-ccr_formal_v1`` exactly. The wave-0 probe verifier
(``verify_formal_model_evidence_package``) does NOT accept this real-TLC shape;
the v1 clear policy (P18.1) is what verifies this package.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

BLOCKER_ID = "formal_model_not_model_checked"
BLOCKER_DIR_NAME = "formal_model_not_model_checked"
SCHEMA = "vulcan.qualification_evidence.v1"
PACKAGE_SUFFIX = "csr_formal_v1"
SUCCESS_MARKER = "No error has been found"
DEFAULT_JAVA_PATH = "/opt/homebrew/opt/openjdk/bin/java"
DEFAULT_JAR_PATH = "formal/tools/tla2tools.jar"
SPEC_PATH = "formal/csr_repair.tla"
CFG_PATH = "formal/csr_repair.cfg"
JAR_URL = "https://github.com/tlaplus/tlaplus/releases/latest/download/tla2tools.jar"

NOTE = "Evidence package only. Does not clear readiness blockers by itself."
REQUIREMENT_IDS = ["FOR-001", "FOR-002", "FOR-006"]

REFERENCE_PACKAGE_DIR = "20260728T160526Z-ccr_formal_v1"


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _repo_commit_for(out_root: Path) -> str:
    """Best-effort short HEAD. Walk up from out_root for a .git dir; else unknown."""
    candidate = out_root.resolve()
    for parent in [candidate, *candidate.parents]:
        if (parent / ".git").exists():
            result = subprocess.run(
                ["git", "-C", str(parent), "rev-parse", "--short", "HEAD"],
                capture_output=True,
                text=True,
                check=False,
                shell=False,
            )
            if result.returncode == 0:
                return result.stdout.strip()
    return "unknown"


def log_indicates_success(log_bytes: bytes) -> bool:
    """True iff a TLC log carries the success marker."""
    return SUCCESS_MARKER in log_bytes.decode("utf-8", errors="replace")


def _parse_created_at(value: str | None) -> datetime:
    if value is None:
        return datetime.now(timezone.utc).replace(microsecond=0)
    cleaned = value.strip()
    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1] + "+00:00"
    dt = datetime.fromisoformat(cleaned)
    if dt.tzinfo is None:
        raise ValueError("--created-at must include a timezone (use a trailing 'Z')")
    return dt.astimezone(timezone.utc).replace(microsecond=0)


def _parse_log_stats(log_text: str) -> tuple[str, str]:
    """Return (distinct_states, depth) parsed from a TLC log, 'unknown' if absent."""
    distinct = "unknown"
    depth = "unknown"
    for line in log_text.splitlines():
        stripped = line.strip()
        if "distinct states found" in stripped:
            parts = stripped.split(",")
            for part in parts:
                if "distinct states found" in part:
                    tokens = part.strip().split()
                    if tokens and tokens[0].isdigit():
                        distinct = tokens[0]
        if stripped.startswith("The depth of the complete state graph search is"):
            tokens = stripped.replace(".", "").split()
            if tokens and tokens[-1].isdigit():
                depth = tokens[-1]
    return distinct, depth


def _build_readme(
    *,
    spec_name: str,
    cfg_name: str,
    java_path: str,
    jar_path: str,
    log_text: str,
) -> str:
    distinct, depth = _parse_log_stats(log_text)
    invariants = "NoAcceptWithoutAllGates, NoSealWithoutAccept, TamperNeverAccepted, UnboundNeverAccepted"
    return (
        f"# Qualification evidence package: `{BLOCKER_ID}`\n\n"
        f"This package records a real TLC model-check run against `{spec_name}` "
        f"(config `{cfg_name}`), a finite-state model of the CSR repair lifecycle. "
        f"TLC was invoked as "
        f"`{java_path} -cp {jar_path} tlc2.TLC -config formal/{cfg_name} formal/{spec_name}` "
        f"from the repository root. The declared invariants ({invariants}) held across "
        f"all reachable states: {distinct} distinct states found at a search depth of {depth}. "
        f"No counterexamples were found. Evidence alone does not clear the blocker; "
        f"this package records the run, it does not assert readiness. "
        f"The wave-0 probe verifier does not accept this real-TLC shape; the v1 clear "
        f"policy (P18.1) verifies this package.\n"
    )


def _build_tool_version(
    *,
    java_path: str,
    java_version_text: str,
    jar_path: str,
    jar_digest: str,
) -> str:
    return (
        "==== java -version ====\n"
        f"{java_version_text.rstrip()}\n\n"
        "==== tla2tools.jar ====\n"
        f"path: {jar_path}\n"
        f"sha256: {jar_digest}\n"
        f"URL: {JAR_URL}\n\n"
        "==== TLC command ====\n"
        f"{java_path} -cp {jar_path} tlc2.TLC -config formal/csr_repair.cfg formal/csr_repair.tla\n"
    )


def _file_entry(relative: str, path: Path, role: str) -> dict[str, str]:
    return {"path": relative, "sha256": sha256_file(path), "role": role}


def write_formal_evidence(
    out_root: Path,
    *,
    spec_path: Path,
    cfg_path: Path,
    log_bytes: bytes,
    java_version_text: str,
    jar_path: str,
    created_at: datetime,
    java_path: str = DEFAULT_JAVA_PATH,
) -> Path:
    """Write a digest-verified CSR formal evidence package. Does NOT run TLC.

    Returns the package directory path.
    """
    out_root = Path(out_root)
    out_root.mkdir(parents=True, exist_ok=True)
    stamp = created_at.strftime("%Y%m%dT%H%M%SZ")
    package = out_root / f"{stamp}-{PACKAGE_SUFFIX}"
    if package.exists():
        raise SystemExit(f"refusing to overwrite existing evidence package: {package}")
    package.mkdir(parents=True)

    blocker_root = package / "blockers" / BLOCKER_DIR_NAME
    blocker_root.mkdir(parents=True)

    spec_name = Path(spec_path).name
    cfg_name = Path(cfg_path).name
    spec_dest = blocker_root / spec_name
    cfg_dest = blocker_root / cfg_name
    shutil.copy2(spec_path, spec_dest)
    shutil.copy2(cfg_path, cfg_dest)

    log_dest = package / "model_check.log"
    log_dest.write_bytes(log_bytes)

    jar_digest = sha256_file(Path(jar_path))
    tool_version_text = _build_tool_version(
        java_path=java_path,
        java_version_text=java_version_text,
        jar_path=jar_path,
        jar_digest=jar_digest,
    )
    (package / "tool_version.txt").write_text(tool_version_text, encoding="utf-8")

    readme_text = _build_readme(
        spec_name=spec_name,
        cfg_name=cfg_name,
        java_path=java_path,
        jar_path=jar_path,
        log_text=log_bytes.decode("utf-8", errors="replace"),
    )
    (package / "README.md").write_text(readme_text, encoding="utf-8")

    log_digest = sha256_bytes(log_bytes)
    manifest: dict[str, Any] = {
        "schema": SCHEMA,
        "created_at": created_at.isoformat().replace("+00:00", "Z"),
        "repo_commit": _repo_commit_for(out_root),
        "qualified_claim": False,
        "note": NOTE,
        "blocker_id": BLOCKER_ID,
        "requirement_ids": list(REQUIREMENT_IDS),
        "clear_api_evidence": {
            "tool_log_digest": log_digest,
            "model_checker_attested": True,
            "counterexample_bundle_digest": "",
        },
        "files": [
            _file_entry("README.md", package / "README.md", "package_readme"),
            _file_entry("tool_version.txt", package / "tool_version.txt", "tool_version_record"),
            _file_entry("model_check.log", package / "model_check.log", "model_checker_tool_log"),
            _file_entry(
                f"blockers/{BLOCKER_DIR_NAME}/{spec_name}",
                spec_dest,
                "model_checked_spec",
            ),
            _file_entry(
                f"blockers/{BLOCKER_DIR_NAME}/{cfg_name}",
                cfg_dest,
                "model_checker_config",
            ),
        ],
        "blocker_status": {
            "live_provider_keys_absent": "not_started",
            "stub_oracle_only": "evidence_recorded",
            "no_chaos_drills": "not_started",
            "formal_model_not_model_checked": "evidence_recorded",
            "no_independent_reproduction": "not_started",
            "evidence_completeness_ungated": "not_started",
        },
    }
    (package / "MANIFEST.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    return package


def _preflight(java_path: str, jar_path: Path) -> tuple[bool, str]:
    if not Path(java_path).is_file():
        return False, f"java binary not found: {java_path}"
    if not jar_path.is_file():
        return False, f"tla2tools.jar not found: {jar_path}"
    return True, ""


def _run_tlc(repo_root: Path, java_path: str, jar_path: str) -> tuple[int, bytes]:
    cmd = [
        java_path,
        "-cp",
        jar_path,
        "tlc2.TLC",
        "-config",
        CFG_PATH,
        SPEC_PATH,
    ]
    result = subprocess.run(
        cmd,
        cwd=str(repo_root),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=False,
        shell=False,
    )
    return result.returncode, result.stdout


def _java_version(java_path: str) -> str:
    result = subprocess.run(
        [java_path, "-version"],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=False,
        shell=False,
    )
    return result.stdout.decode("utf-8", errors="replace")


def _emit_error(message: str) -> None:
    print(json.dumps({"error": message}))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out",
        type=Path,
        default=Path("artifacts/qualification-evidence"),
        help="Output root directory (default: artifacts/qualification-evidence).",
    )
    parser.add_argument(
        "--created-at",
        default=None,
        help="Deterministic created_at timestamp, e.g. 2026-07-28T16:05:26Z.",
    )
    parser.add_argument(
        "--java-path",
        default=DEFAULT_JAVA_PATH,
        help=f"Java binary path (default: {DEFAULT_JAVA_PATH}).",
    )
    parser.add_argument(
        "--jar-path",
        default=DEFAULT_JAR_PATH,
        help=f"tla2tools.jar path (default: {DEFAULT_JAR_PATH}).",
    )
    args = parser.parse_args(argv)

    repo_root = Path(__file__).resolve().parents[1]
    jar_path = Path(args.jar_path)
    if not jar_path.is_absolute():
        jar_path = repo_root / jar_path
    jar_display = (
        str(jar_path.relative_to(repo_root))
        if jar_path.is_relative_to(repo_root)
        else str(jar_path)
    )

    ok, message = _preflight(args.java_path, jar_path)
    if not ok:
        _emit_error(message)
        return 2

    exit_code, log_bytes = _run_tlc(repo_root, args.java_path, jar_display)
    log_text = log_bytes.decode("utf-8", errors="replace")

    states_dir = repo_root / "states"
    if states_dir.exists():
        shutil.rmtree(states_dir, ignore_errors=True)

    if exit_code != 0 or not log_indicates_success(log_bytes):
        _emit_error(
            f"TLC model check failed (exit={exit_code}, success_marker_absent={SUCCESS_MARKER not in log_text})"
        )
        return 1

    created_at = _parse_created_at(args.created_at)
    java_version_text = _java_version(args.java_path)
    package = write_formal_evidence(
        args.out,
        spec_path=repo_root / SPEC_PATH,
        cfg_path=repo_root / CFG_PATH,
        log_bytes=log_bytes,
        java_version_text=java_version_text,
        jar_path=jar_display,
        created_at=created_at,
        java_path=args.java_path,
    )
    print(str(package))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
