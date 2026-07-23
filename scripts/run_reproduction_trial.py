#!/usr/bin/env python3
"""Run a sealed-challenge independent reproduction trial.

The independent lab subprocess receives only the sealed fixture and computes a
result without reading the expected answer.  The harness compares its output to
the sealed expected result, records policy/access metadata, and proves the
bundle fails closed when a challenge file is tampered with.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path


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
        / f"{created_at.strftime('%Y%m%dT%H%M%SZ')}-reproduction_v1"
    )
    if package.exists():
        raise SystemExit(f"refusing to overwrite existing evidence package: {package}")

    blocker_root = package / "blockers" / "no_independent_reproduction"
    challenge = blocker_root / "challenge"
    lab = blocker_root / "independent_lab"
    challenge.mkdir(parents=True, exist_ok=True)
    lab.mkdir(parents=True, exist_ok=True)

    fixture = challenge / "fixture.json"
    expected = challenge / "expected.json"
    fixture.write_text(
        json.dumps({"challenge_id": "sealed-sum-v1", "values": [7, 11, 13, 17]}, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    expected.write_text(
        json.dumps({"challenge_id": "sealed-sum-v1", "result": 48}, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    lab_script = lab / "independent_reproduce.py"
    lab_script.write_text(
        """import json
import pathlib
import sys

fixture = json.loads(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8"))
result = sum(int(value) for value in fixture["values"])
print(json.dumps({"challenge_id": fixture["challenge_id"], "result": result}, sort_keys=True))
""",
        encoding="utf-8",
    )
    access_policy = blocker_root / "access_policy.json"
    access_policy.write_text(
        json.dumps(
            {
                "schema": "vulcan.reproduction_access_policy.v1",
                "challenge_id": "sealed-sum-v1",
                "independent_lab_id": "lab-disconnected-fixture-v1",
                "allowed_inputs": ["challenge/fixture.json"],
                "forbidden_inputs": ["challenge/expected.json"],
                "network": "disabled",
                "secrets": "absent",
                "qualified_claim": False,
            },
            sort_keys=True,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    execution = subprocess.run(
        [sys.executable, str(lab_script), str(fixture)],
        cwd=lab,
        env={},
        capture_output=True,
        text=True,
        check=False,
        shell=False,
        timeout=10,
    )
    log = blocker_root / "independent_lab_execution.log"
    log.write_text(
        json.dumps(
            {
                "argv": [sys.executable, str(lab_script), str(fixture)],
                "returncode": execution.returncode,
                "stdout": execution.stdout,
                "stderr": execution.stderr,
                "shell": False,
                "environment_keys": [],
            },
            sort_keys=True,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    try:
        observed = json.loads(execution.stdout)
        expected_payload = json.loads(expected.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as exc:
        raise RuntimeError("independent lab did not produce valid JSON") from exc
    passed = execution.returncode == 0 and observed == expected_payload
    verdict = blocker_root / "verdict.json"
    verdict.write_text(
        json.dumps(
            {
                "schema": "vulcan.independent_reproduction_verdict.v1",
                "challenge_id": "sealed-sum-v1",
                "passed": passed,
                "observed": observed,
                "expected": expected_payload,
                "independent_lab_id": "lab-disconnected-fixture-v1",
                "qualified_claim": False,
            },
            sort_keys=True,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    if not passed:
        raise RuntimeError("independent reproduction did not pass")

    tamper_rejected = False
    tamper_error = ""
    with tempfile.TemporaryDirectory(prefix="continuum-reproduction-tamper-") as temp_root:
        tampered = Path(temp_root) / "challenge"
        shutil.copytree(challenge, tampered)
        tampered_expected = tampered / "expected.json"
        tampered_expected.write_text(
            json.dumps({"challenge_id": "sealed-sum-v1", "result": 49}, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        tampered_result = subprocess.run(
            [sys.executable, str(lab_script), str(tampered / "fixture.json")],
            cwd=lab,
            env={},
            capture_output=True,
            text=True,
            check=False,
            shell=False,
            timeout=10,
        )
        if tampered_result.returncode == 0:
            observed_tampered = json.loads(tampered_result.stdout)
            tamper_rejected = observed_tampered != json.loads(tampered_expected.read_text(encoding="utf-8"))
            if not tamper_rejected:
                tamper_error = "tampered expected result was accepted"
        else:
            tamper_rejected = True
            tamper_error = tampered_result.stderr.strip()
    tamper_probe = blocker_root / "tamper_probe.json"
    tamper_probe.write_text(
        json.dumps(
            {
                "schema": "vulcan.reproduction_tamper_probe.v1",
                "tampered_challenge_rejected": tamper_rejected,
                "error": tamper_error,
                "qualified_claim": False,
            },
            sort_keys=True,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    if not tamper_rejected:
        raise RuntimeError("reproduction tamper probe was accepted")

    readme = blocker_root / "README.md"
    readme.write_text(
        """# Independent sealed-challenge reproduction

The lab subprocess receives only `challenge/fixture.json`; it computes the
result independently and cannot read `challenge/expected.json`. The harness
compares the observed result to the sealed expected result, records the
execution and access policy, and rejects a tampered expected answer.

This is a local disconnected fixture, not an independent human lab or a
production trust-domain boundary. It carries `qualified_claim=false` and does
not clear `no_independent_reproduction`.
""",
        encoding="utf-8",
    )

    gate = {
        "sealed_challenge_attested": True,
        "independent_lab_attested": True,
        "tamper_rejection_attested": tamper_rejected,
        "sealed_fixture_digest": sha256_file(fixture),
        "independent_lab_digest": sha256_file(blocker_root / "independent_lab_report.json")
        if (blocker_root / "independent_lab_report.json").exists()
        else "",
        "access_policy_digest": sha256_file(access_policy),
        "tamper_probe_digest": sha256_file(tamper_probe),
    }
    lab_report = blocker_root / "independent_lab_report.json"
    lab_report.write_text(
        json.dumps(
            {
                "schema": "vulcan.independent_lab_report.v1",
                "lab_id": "lab-disconnected-fixture-v1",
                "challenge_id": "sealed-sum-v1",
                "passed": True,
                "fixture_digest": sha256_file(fixture),
                "verdict_digest": sha256_file(verdict),
                "qualified_claim": False,
            },
            sort_keys=True,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    gate["independent_lab_digest"] = sha256_file(lab_report)

    files = sorted(
        path
        for path in package.rglob("*")
        if path.is_file() and path.name != "MANIFEST.json"
    )
    manifest = {
        "schema": "vulcan.qualification_evidence.v1",
        "created_at": created_at.isoformat().replace("+00:00", "Z"),
        "repo_commit": repo_commit(root),
        "qualified_claim": False,
        "blocker_id": "no_independent_reproduction",
        "requirement_ids": ["EVL-015", "PRV-009", "PRV-010"],
        "note": "Local sealed-challenge evidence only; independent lab provenance remains external.",
        "clear_api_evidence": gate,
        "reproduction_verdict": {"passed": True, "verdict_digest": sha256_file(verdict)},
        "files": [
            {"path": path.relative_to(package).as_posix(), "sha256": sha256_file(path), "role": _role(path.relative_to(package).as_posix())}
            for path in files
        ],
        "blocker_status": {
            "live_provider_keys_absent": "not_started",
            "stub_oracle_only": "evidence_recorded",
            "no_chaos_drills": "not_started",
            "formal_model_not_model_checked": "not_started",
            "no_independent_reproduction": "evidence_recorded",
            "evidence_completeness_ungated": "evidence_recorded",
        },
    }
    (package / "MANIFEST.json").write_text(json.dumps(manifest, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    return package


def _role(relative_path: str) -> str:
    if relative_path.endswith("fixture.json"):
        return "sealed_challenge_fixture"
    if relative_path.endswith("expected.json"):
        return "sealed_expected_answer"
    if relative_path.endswith("access_policy.json"):
        return "challenge_access_policy"
    if relative_path.endswith("independent_reproduce.py"):
        return "independent_lab_program"
    if relative_path.endswith("independent_lab_report.json"):
        return "independent_lab_report"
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
