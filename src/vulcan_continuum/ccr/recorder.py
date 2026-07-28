"""CCR recorder: run a fixture/script in an isolated workspace and seal a WorldTape (P1.3).

Context: src/vulcan_continuum/ccr/recorder.py — CCR recorder.
"""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from repair_harness.runner import normalize_fixture_id
from repair_harness.workspace import WorkspaceFactory

from vulcan_continuum.ccr.snapshot import ccr_tree_hash, snapshot_workspace
from vulcan_continuum.ccr.tape import TapeStep, WorldTape, normalize_output
from vulcan_continuum.evidence.artifact_store import ContinuumArtifactStore

FIXTURES_ROOT = Path(__file__).resolve().parents[3] / "fixtures"

_STEP_TIMEOUT_SEC = 120


@dataclass(frozen=True)
class RecordingResult:
    """The sealed tape plus the store and workspace produced by a recording."""

    tape: WorldTape
    store: ContinuumArtifactStore
    workspace_dir: Path


def run_step(
    command: str,
    workspace: Path,
    store: ContinuumArtifactStore,
    sequence_no: int,
) -> TapeStep:
    """Execute one shell command in *workspace* and record a deterministic step.

    The stored stdout/stderr blobs hold the *normalized* output text, and the
    step's ``stdout_digest``/``stderr_digest`` are the content digests of those
    same blobs, so the stored artifact and the digest agree exactly.
    """
    pre = ccr_tree_hash(workspace)

    completed = subprocess.run(
        command,
        shell=True,
        cwd=workspace,
        capture_output=True,
        text=True,
        timeout=_STEP_TIMEOUT_SEC,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
    )

    stdout_norm = normalize_output(completed.stdout)
    stderr_norm = normalize_output(completed.stderr)

    stdout_ref = store.put_text(stdout_norm, path=f"steps/{sequence_no}/stdout.txt")
    stderr_ref = store.put_text(stderr_norm, path=f"steps/{sequence_no}/stderr.txt")

    post = ccr_tree_hash(workspace)

    return TapeStep(
        sequence_no=sequence_no,
        kind="command",
        command=command,
        cwd_relpath=".",
        exit_code=completed.returncode,
        stdout_digest=stdout_ref.digest,
        stderr_digest=stderr_ref.digest,
        pre_tree_hash=pre,
        post_tree_hash=post,
    )


def _load_manifest(fixture_root: Path) -> dict[str, object]:
    manifest_path = fixture_root / "manifest.json"
    return json.loads(manifest_path.read_text(encoding="utf-8"))


def _load_injection_command(fixture_root: Path, seed: int) -> str:
    inject_path = fixture_root / "inject_failure.py"
    spec = importlib.util.spec_from_file_location("ccr_inject_failure", inject_path)
    if spec is None or spec.loader is None:
        msg = f"could not load inject_failure.py: {inject_path}"
        raise RuntimeError(msg)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    injection = module.get_injection(seed)
    command = injection["command"]
    if not isinstance(command, str) or not command:
        msg = f"inject_failure.get_injection did not return a command string: {injection!r}"
        raise TypeError(msg)
    return command


def record_fixture_run(fixture_id: str, bundle_dir: Path) -> RecordingResult:
    """Run one fixture's injected command and seal a WorldTape into *bundle_dir*."""
    normalized = normalize_fixture_id(fixture_id)
    fixture_root = FIXTURES_ROOT / normalized
    manifest = _load_manifest(fixture_root)

    factory = WorkspaceFactory.from_fixture(fixture_root)
    try:
        ws = factory.create_repair_workspace()
        store = ContinuumArtifactStore(bundle_dir / "artifacts")

        command = _load_injection_command(fixture_root, int(manifest["seed"]))

        snapshot_ref = snapshot_workspace(ws.root, store)
        initial_tree_hash = ccr_tree_hash(ws.root)

        step = run_step(command, ws.root, store, 0)

        tape = WorldTape(
            fixture_id=str(manifest["fixture_id"]),
            seed=int(manifest["seed"]),
            initial_snapshot_digest=snapshot_ref.digest,
            initial_tree_hash=initial_tree_hash,
            final_tree_hash=step.post_tree_hash,
            steps=(step,),
        )
        return RecordingResult(tape=tape, store=store, workspace_dir=ws.root)
    finally:
        factory.cleanup()


def record_scripted_run(
    fixture_id: str,
    bundle_dir: Path,
    *,
    script: Sequence[str],
    pre_patches: Mapping[str, str] = {},
) -> RecordingResult:
    """Run an explicit command script over a fixture workspace and seal a WorldTape.

    *pre_patches* maps a workspace-relative path to full replacement file
    content; each is written into the workspace before the initial snapshot.
    """
    normalized = normalize_fixture_id(fixture_id)
    fixture_root = FIXTURES_ROOT / normalized
    manifest = _load_manifest(fixture_root)

    factory = WorkspaceFactory.from_fixture(fixture_root)
    try:
        ws = factory.create_repair_workspace()

        for relpath, content in pre_patches.items():
            target = ws.root / relpath
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")

        store = ContinuumArtifactStore(bundle_dir / "artifacts")

        snapshot_ref = snapshot_workspace(ws.root, store)
        initial_tree_hash = ccr_tree_hash(ws.root)

        steps: list[TapeStep] = []
        for index, command in enumerate(script):
            steps.append(run_step(command, ws.root, store, index))

        final_tree_hash = (
            steps[-1].post_tree_hash if steps else ccr_tree_hash(ws.root)
        )

        tape = WorldTape(
            fixture_id=str(manifest["fixture_id"]),
            seed=int(manifest["seed"]),
            initial_snapshot_digest=snapshot_ref.digest,
            initial_tree_hash=initial_tree_hash,
            final_tree_hash=final_tree_hash,
            steps=tuple(steps),
        )
        return RecordingResult(tape=tape, store=store, workspace_dir=ws.root)
    finally:
        factory.cleanup()
