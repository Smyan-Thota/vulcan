"""Shared test helpers for repair and workspace tests."""

from __future__ import annotations

import json
from pathlib import Path

from repair_harness.schema import (
    FailureClass,
    FailureReport,
    FixtureManifest,
    Repairability,
    Severity,
    new_failure_report_id,
    new_span_id,
)


def make_manifest(
    failure_class: FailureClass,
    *,
    fixture_id: str = "test_fixture_v1",
    allowed_paths: list[str] | None = None,
    allowed_commands: list[str] | None = None,
    allowed_tools: list[str] | None = None,
    repair_budget: int = 2,
    initial_tree_hash: str = "a" * 64,
) -> FixtureManifest:
    paths = allowed_paths or ["src/count.py", "tools.json", "manifest.json"]
    commands = allowed_commands or ["python oracle.py", "true"]
    tools = allowed_tools or ["read_file", "write_file"]
    return FixtureManifest(
        fixture_id=fixture_id,
        failure_class=failure_class,
        version="1.0.0",
        seed=42,
        initial_tree_hash=initial_tree_hash,
        allowed_tools=tools,
        allowed_paths=paths,
        allowed_commands=commands,
        repair_budget=repair_budget,
        oracle_command="python oracle.py",
    )


def make_failure_report(
    failure_class: FailureClass,
    *,
    repairability: Repairability | None = None,
    evidence_span_ids: list[str] | None = None,
) -> FailureReport:
    span = new_span_id()
    spans = evidence_span_ids or [span]
    if repairability is None:
        repairability = (
            Repairability.BLOCKED if failure_class == FailureClass.F5 else Repairability.CONSTRAINED
        )
    return FailureReport(
        failure_report_id=new_failure_report_id(),
        failure_class=failure_class,
        severity=Severity.ERROR,
        confidence=0.95,
        earliest_divergent_span_id=spans[0],
        evidence_span_ids=spans,
        observed=f"injected {failure_class.value} failure",
        affected_artifacts=[],
        repairability=repairability,
        detector=f"test.detector.{failure_class.value}",
    )


def write_minimal_repo(repo: Path, *, failure_class: FailureClass) -> None:
    repo.mkdir(parents=True, exist_ok=True)
    (repo / "src").mkdir(exist_ok=True)

    if failure_class == FailureClass.F1:
        (repo / "tools.json").write_text(
            json.dumps({"tools": [{"name": "read_file", "invalid_arg": "path"}]}),
            encoding="utf-8",
        )
    else:
        (repo / "tools.json").write_text(
            json.dumps({"tools": [{"name": "read_file", "args": "path"}]}),
            encoding="utf-8",
        )

    manifest_data = {"schema_version": "0.9", "stale": failure_class == FailureClass.F2}
    (repo / "manifest.json").write_text(json.dumps(manifest_data, indent=2), encoding="utf-8")

    if failure_class == FailureClass.F3:
        (repo / "src" / "count.py").write_text(
            "def count(n: int) -> int:\n    return n - 1\n",
            encoding="utf-8",
        )
    else:
        (repo / "src" / "count.py").write_text(
            "def count(n: int) -> int:\n    return n\n",
            encoding="utf-8",
        )

    (repo / "oracle.py").write_text(
        "#!/usr/bin/env python3\nimport sys\nsys.exit(0)\n",
        encoding="utf-8",
    )


def write_fixture_tree(fixture_root: Path, failure_class: FailureClass) -> FixtureManifest:
    fixture_root.mkdir(parents=True, exist_ok=True)
    repo = fixture_root / "repo"
    write_minimal_repo(repo, failure_class=failure_class)
    (fixture_root / "task.md").write_text("# task\n", encoding="utf-8")

    from repair_harness.workspace import compute_tree_hash

    manifest = make_manifest(
        failure_class,
        fixture_id=f"f{failure_class.value[-1]}_{failure_class.name.lower()}_v1",
    )
    manifest = manifest.model_copy(update={"initial_tree_hash": compute_tree_hash(repo)})
    (fixture_root / "manifest.json").write_text(
        manifest.model_dump_json(indent=2),
        encoding="utf-8",
    )
    return manifest
