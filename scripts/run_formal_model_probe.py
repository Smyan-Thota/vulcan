#!/usr/bin/env python3
"""Record formal-model checker/toolchain readiness without fabricating a run."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def repo_commit(root: Path) -> str:
    import subprocess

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
        / f"{created_at.strftime('%Y%m%dT%H%M%SZ')}-formal_model_probe_v1"
    )
    if package.exists():
        raise SystemExit(f"refusing to overwrite existing evidence package: {package}")
    blocker_root = package / "blockers" / "formal_model_not_model_checked"
    model_dir = blocker_root / "model"
    model_dir.mkdir(parents=True, exist_ok=True)
    source = root / "src" / "vulcan_continuum" / "formal" / "lifecycle_models.tla"
    model = model_dir / "lifecycle_models.tla"
    shutil.copy2(source, model)
    java_path = shutil.which("java")
    tlc_path = shutil.which("tlc")
    apalache_path = shutil.which("apalache-mc")
    tool_probe = blocker_root / "tool_probe.json"
    tool_probe.write_text(
        json.dumps(
            {
                "schema": "vulcan.formal_tool_probe.v1",
                "java_path": java_path,
                "tlc_path": tlc_path,
                "apalache_path": apalache_path,
                "model_checker_attested": bool(tlc_path or apalache_path),
                "checker_invoked": False,
                "reason": "probe only; no model checker invocation was made",
                "qualified_claim": False,
            },
            sort_keys=True,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    counterexamples = blocker_root / "counterexample_bundle.json"
    counterexamples.write_text(
        json.dumps(
            {
                "schema": "vulcan.formal_counterexample_bundle.v1",
                "checker_invoked": False,
                "counterexamples_checked": False,
                "note": "No TLC/Apalache output exists until the checker toolchain is installed.",
                "qualified_claim": False,
            },
            sort_keys=True,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    readme = blocker_root / "README.md"
    readme.write_text(
        """# Formal-model checker readiness probe

This package copies the independent lifecycle model and records whether Java,
TLC, or Apalache is available. No checker was invoked and no proof is claimed;
`qualified_claim=false` is intentional. Install and pin a checker toolchain,
run the model with a declared finite configuration, retain TLC/Apalache output,
and add counterexample regressions before attempting the formal clear gate.
""",
        encoding="utf-8",
    )
    gate = {
        "model_checker_attested": bool(tlc_path or apalache_path),
        "model_artifact_digest": sha256_file(model),
        "tool_log_digest": sha256_file(tool_probe),
        "counterexample_bundle_digest": sha256_file(counterexamples),
    }
    files = sorted(path for path in package.rglob("*") if path.is_file() and path.name != "MANIFEST.json")
    manifest = {
        "schema": "vulcan.qualification_evidence.v1",
        "created_at": created_at.isoformat().replace("+00:00", "Z"),
        "repo_commit": repo_commit(root),
        "qualified_claim": False,
        "blocker_id": "formal_model_not_model_checked",
        "requirement_ids": ["FOR-001", "FOR-002", "FOR-003"],
        "toolchain": {
            "java_path": java_path,
            "tlc_path": tlc_path,
            "apalache_path": apalache_path,
            "model_checker_attested": bool(tlc_path or apalache_path),
            "checker_invoked": False,
        },
        "clear_api_evidence": gate,
        "files": [{"path": path.relative_to(package).as_posix(), "sha256": sha256_file(path), "role": _role(path.relative_to(package).as_posix())} for path in files],
        "blocker_status": {
            "live_provider_keys_absent": "not_started",
            "stub_oracle_only": "evidence_recorded",
            "no_chaos_drills": "evidence_recorded",
            "formal_model_not_model_checked": "incomplete",
            "no_independent_reproduction": "evidence_recorded",
            "evidence_completeness_ungated": "evidence_recorded",
        },
    }
    (package / "MANIFEST.json").write_text(json.dumps(manifest, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    return package


def _role(relative_path: str) -> str:
    if relative_path.endswith("lifecycle_models.tla"):
        return "formal_model_source"
    if relative_path.endswith("tool_probe.json"):
        return "checker_toolchain_probe"
    if relative_path.endswith("counterexample_bundle.json"):
        return "counterexample_bundle"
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
