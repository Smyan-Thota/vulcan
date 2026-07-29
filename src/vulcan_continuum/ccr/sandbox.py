"""P11.1: container execution chokepoint for the CCR oracles.

SandboxSpec/run_sandboxed build the single argv shape that later packets will
route run_oracle and run_holdout_oracle through, so no oracle ever runs with
the harness's full host privileges again. Fail-closed: if no container
runtime is detected we raise CcrError rather than falling back to a bare
subprocess.

Context: src/vulcan_continuum/ccr/sandbox.py -- CCR sandbox chokepoint.
See CONTEXT.md (repo root) for vocabulary and
docs/adr/0002-certified-self-repair.md for the certification decision.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, field_validator

from vulcan_continuum.ccr.tape import CcrError

_DEFAULT_IMAGE = "vulcan-ccr-oracle:1"
_WORKDIR = "/workspace"
_RUNTIME_PROBE_TIMEOUT = 10.0
_IMAGE_PREFLIGHT_TIMEOUT = 10.0


class SandboxSpec(BaseModel):
    """A declarative request to run a command inside a network-less container."""

    model_config = ConfigDict(frozen=True)

    image: str = _DEFAULT_IMAGE
    workspace: Path
    command: tuple[str, ...]
    timeout_s: float = 120.0
    network: Literal["none"] = "none"
    readonly_mounts: tuple[tuple[str, str], ...] = ()
    # Extra environment pairs forwarded into the container as ``-e KEY=VALUE``,
    # rendered immediately after the always-on PYTHONDONTWRITEBYTECODE=1. The
    # sandbox does no allowlisting here -- callers own the responsibility for
    # which variables they forward (the whole point is a tight, named surface).
    env: tuple[tuple[str, str], ...] = ()

    @field_validator("command")
    @classmethod
    def _command_non_empty(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        if len(value) == 0:
            raise ValueError("sandbox: command must be non-empty")
        return value


class SandboxResult(BaseModel):
    """Evidence returned by run_sandboxed: the exact argv plus captured I/O."""

    model_config = ConfigDict(frozen=True)

    exit_code: int
    stdout: str
    stderr: str
    runtime: str
    argv: tuple[str, ...]


def detect_runtime() -> str | None:
    """Return "docker" or "podman" if the binary is on PATH and `info` exits 0.

    Probes docker first, then podman, each with a 10s timeout. Returns None if
    neither runtime is available. The result is not cached so tests can
    monkeypatch subprocess freely.
    """
    for name in ("docker", "podman"):
        if shutil.which(name) is None:
            continue
        probe = [name, "info"]
        try:
            completed = subprocess.run(
                probe,
                capture_output=True,
                text=True,
                timeout=_RUNTIME_PROBE_TIMEOUT,
                check=False,
            )
        except subprocess.TimeoutExpired:
            continue
        if completed.returncode == 0:
            return name
    return None


def _preflight_image(runtime: str, image: str) -> None:
    """Verify *image* exists locally before ``run``; fail closed if not.

    Runs ``<runtime> image inspect <image>`` with a 10s timeout. A nonzero exit
    raises :class:`CcrError` naming the missing image and the build script so
    the operator gets a single actionable instruction instead of docker's
    pull-failure surface. Network is disabled for the sandbox, so an implicit
    pull would never succeed anyway.
    """
    probe = [runtime, "image", "inspect", image]
    try:
        completed = subprocess.run(
            probe,
            capture_output=True,
            text=True,
            timeout=_IMAGE_PREFLIGHT_TIMEOUT,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise CcrError(
            f"sandbox: image inspect timed out for {image!r} "
            f"(run `bash scripts/build_oracle_image.sh`)"
        ) from exc
    if completed.returncode != 0:
        raise CcrError(
            f"sandbox: image {image!r} not found locally -- "
            f"run `bash scripts/build_oracle_image.sh` to build it"
        )


def run_sandboxed(spec: SandboxSpec, *, runtime: str | None = None) -> SandboxResult:
    """Run spec.command inside a network-less container and return evidence.

    Fail-closed: if *runtime* is None and detect_runtime() returns None, raise
    CcrError. Never falls back to a bare subprocess. Before ``run``, the image
    is preflighted with ``<runtime> image inspect <image>``; a missing image
    raises CcrError naming the image and the build script -- docker's own
    pull-failure is never the error surface. The container receives only
    PYTHONDONTWRITEBYTECODE plus the caller-supplied ``env`` pairs; no other
    host environment is forwarded.
    """
    if runtime is None:
        runtime = detect_runtime()
    if runtime is None:
        raise CcrError("sandbox: no container runtime available (docker/podman)")

    _preflight_image(runtime, spec.image)

    argv: list[str] = [
        runtime,
        "run",
        "--rm",
        "--network",
        "none",
        # Hardening posture (P11.3): read-only rootfs blocks writes to /etc and
        # any other rootfs path -- the container can only mutate the bind-mounted
        # workspace and the bounded /tmp tmpfs. cap-drop ALL removes every Linux
        # capability vector; DAC_OVERRIDE is added back *only* so the bind-mounted
        # workspace keeps today's write semantics across colima/Docker-Desktop uid
        # mappings (we deliberately do NOT add --user -- colima uid mapping would
        # break the rw workspace mount; uid 0 with no capabilities and a read-only
        # rootfs is the tested posture). no-new-privileges blocks setuid elevation.
        # The tmpfs gives pytest a bounded writable scratch (it needs /tmp) with a
        # nosuid/nodev posture; size=64m caps blast radius.
        "--read-only",
        "--security-opt",
        "no-new-privileges",
        "--cap-drop",
        "ALL",
        "--cap-add",
        "DAC_OVERRIDE",
        "--tmpfs",
        "/tmp:rw,nosuid,nodev,size=64m",
        "--workdir",
        _WORKDIR,
        "-e",
        "PYTHONDONTWRITEBYTECODE=1",
    ]
    for key, value in spec.env:
        argv.extend(["-e", f"{key}={value}"])
    argv.extend([
        "-v",
        f"{spec.workspace.resolve()}:/workspace:rw",
    ])
    for src, dst in spec.readonly_mounts:
        argv.extend(["-v", f"{Path(src).resolve()}:{dst}:ro"])
    argv.append(spec.image)
    argv.extend(spec.command)

    try:
        completed = subprocess.run(
            argv,
            capture_output=True,
            text=True,
            timeout=spec.timeout_s,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return SandboxResult(
            exit_code=124,
            stdout="",
            stderr=f"sandbox: timeout after {spec.timeout_s}s",
            runtime=runtime,
            argv=tuple(argv),
        )

    return SandboxResult(
        exit_code=completed.returncode,
        stdout=completed.stdout,
        stderr=completed.stderr,
        runtime=runtime,
        argv=tuple(argv),
    )
