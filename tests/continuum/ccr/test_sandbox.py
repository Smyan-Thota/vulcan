"""P11.1: container execution chokepoint for the CCR oracles.

Every test here is fully monkeypatched: no test requires Docker or Podman to be
installed. We assert the exact argv shape that ``run_sandboxed`` must build,
the fail-closed behavior when no runtime is present, and the timeout contract.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from pydantic import ValidationError

from vulcan_continuum.ccr.sandbox import (
    SandboxResult,
    SandboxSpec,
    detect_runtime,
    run_sandboxed,
)
from vulcan_continuum.ccr.tape import CcrError


def _capture_run(monkeypatch, captured, returncode=0, stdout="", stderr=""):
    """Monkeypatch subprocess.run for both the preflight and the run call.

    run_sandboxed now issues ``<runtime> image inspect <image>`` before the
    ``run``. The preflight call must succeed (exit 0) so the run call is reached;
    the run call returns the canned CompletedProcess and is the one whose argv
    we capture.
    """

    def fake_run(argv, **kwargs):
        is_preflight = len(argv) >= 2 and argv[1] == "image"
        if is_preflight:
            return subprocess.CompletedProcess(list(argv), 0, "", "")
        captured["argv"] = list(argv)
        captured["kwargs"] = kwargs
        return subprocess.CompletedProcess(list(argv), returncode, stdout, stderr)

    monkeypatch.setattr("vulcan_continuum.ccr.sandbox.subprocess.run", fake_run)


def test_argv_docker_exact_match(tmp_path: Path, monkeypatch) -> None:
    ws = tmp_path / "ws"
    ws.mkdir()
    captured: dict = {}
    _capture_run(monkeypatch, captured)
    spec = SandboxSpec(workspace=ws, command=("python", "-m", "pytest", "-q"))
    result = run_sandboxed(spec, runtime="docker")
    expected = [
        "docker", "run", "--rm", "--network", "none",
        "--read-only", "--security-opt", "no-new-privileges",
        "--cap-drop", "ALL", "--cap-add", "DAC_OVERRIDE",
        "--tmpfs", "/tmp:rw,nosuid,nodev,size=64m",
        "--workdir", "/workspace",
        "-e", "PYTHONDONTWRITEBYTECODE=1",
        "-v", f"{ws.resolve()}:/workspace:rw",
        "vulcan-ccr-oracle:1", "python", "-m", "pytest", "-q",
    ]
    assert captured["argv"] == expected
    assert result.argv == tuple(expected)
    assert result.runtime == "docker"


def test_argv_podman_exact_match(tmp_path: Path, monkeypatch) -> None:
    ws = tmp_path / "ws"
    ws.mkdir()
    captured: dict = {}
    _capture_run(monkeypatch, captured)
    spec = SandboxSpec(workspace=ws, command=("ls", "-la"))
    run_sandboxed(spec, runtime="podman")
    assert captured["argv"][0] == "podman"
    assert captured["argv"][1:8] == [
        "run", "--rm", "--network", "none", "--read-only", "--security-opt",
        "no-new-privileges",
    ]


def test_hardening_flags_always_present_in_argv(tmp_path: Path, monkeypatch) -> None:
    """The five P11.3 hardening tokens must appear in argv for every spec shape."""
    ws = tmp_path / "ws"
    ws.mkdir()
    ro_src = tmp_path / "data"
    ro_src.mkdir()
    captured: dict = {}
    _capture_run(monkeypatch, captured)
    spec = SandboxSpec(
        workspace=ws,
        command=("python", "-m", "pytest", "-q"),
        readonly_mounts=((str(ro_src), "/data"),),
        env=(("PYTHONPATH", "src"), ("FOO", "bar")),
        image="my-oracle:latest",
        timeout_s=7.0,
    )
    run_sandboxed(spec, runtime="docker")
    argv = captured["argv"]
    # The five hardening tokens, in the fixed order they must appear.
    expected_tokens = [
        "--read-only",
        "--security-opt", "no-new-privileges",
        "--cap-drop", "ALL",
        "--cap-add", "DAC_OVERRIDE",
        "--tmpfs", "/tmp:rw,nosuid,nodev,size=64m",
    ]
    # Each token is present, in order, immediately after --network none and
    # before --workdir.
    net_idx = argv.index("--network")
    assert argv[net_idx + 1] == "none"
    workdir_idx = argv.index("--workdir")
    hardening_slice = argv[net_idx + 2 : workdir_idx]
    assert hardening_slice == expected_tokens
    # And they are present exactly once each.
    for token in expected_tokens:
        assert argv.count(token) == 1, f"{token!r} must appear exactly once"


def test_network_none_mounts_ro_workspace_rw_absolute(tmp_path: Path, monkeypatch) -> None:
    ws = tmp_path / "ws"
    ws.mkdir()
    ro_src = tmp_path / "data"
    ro_src.mkdir()
    captured: dict = {}
    _capture_run(monkeypatch, captured)
    spec = SandboxSpec(
        workspace=ws,
        command=("ls",),
        readonly_mounts=((str(ro_src), "/data"),),
    )
    run_sandboxed(spec, runtime="docker")
    argv = captured["argv"]
    net_idx = argv.index("--network")
    assert argv[net_idx + 1] == "none"
    assert f"{ws.resolve()}:/workspace:rw" in argv
    assert f"{ro_src.resolve()}:/data:ro" in argv
    assert f"{ws.resolve()}:/workspace:rw".endswith(":/workspace:rw")
    assert not str(ws.resolve()).startswith("ws")


def test_only_env_flag_is_pythondontwritebytecode(tmp_path: Path, monkeypatch) -> None:
    ws = tmp_path / "ws"
    ws.mkdir()
    captured: dict = {}
    _capture_run(monkeypatch, captured)
    run_sandboxed(SandboxSpec(workspace=ws, command=("ls",)), runtime="docker")
    argv = captured["argv"]
    e_indices = [i for i, a in enumerate(argv) if a == "-e"]
    assert len(e_indices) == 1
    assert argv[e_indices[0] + 1] == "PYTHONDONTWRITEBYTECODE=1"
    assert "env" not in captured["kwargs"]


def test_no_runtime_raises_ccr_error(tmp_path: Path, monkeypatch) -> None:
    ws = tmp_path / "ws"
    ws.mkdir()
    monkeypatch.setattr("vulcan_continuum.ccr.sandbox.shutil.which", lambda name: None)
    with pytest.raises(CcrError):
        run_sandboxed(SandboxSpec(workspace=ws, command=("ls",)))


def test_timeout_returns_exit_124_not_exception(tmp_path: Path, monkeypatch) -> None:
    ws = tmp_path / "ws"
    ws.mkdir()

    def fake_run(argv, **kwargs):
        # Preflight (image inspect) must succeed; only the run times out.
        if len(argv) >= 2 and argv[1] == "image":
            return subprocess.CompletedProcess(list(argv), 0, "", "")
        raise subprocess.TimeoutExpired(argv, kwargs.get("timeout", 0.0))

    monkeypatch.setattr("vulcan_continuum.ccr.sandbox.subprocess.run", fake_run)
    result = run_sandboxed(
        SandboxSpec(workspace=ws, command=("sleep", "100"), timeout_s=1.0),
        runtime="docker",
    )
    assert isinstance(result, SandboxResult)
    assert result.exit_code == 124
    assert "timeout" in result.stderr.lower()


def test_stdout_stderr_captured_verbatim(tmp_path: Path, monkeypatch) -> None:
    ws = tmp_path / "ws"
    ws.mkdir()
    captured: dict = {}
    _capture_run(monkeypatch, captured, returncode=7, stdout="exact stdout\n", stderr="exact stderr\n")
    result = run_sandboxed(SandboxSpec(workspace=ws, command=("ls",)), runtime="docker")
    assert result.exit_code == 7
    assert result.stdout == "exact stdout\n"
    assert result.stderr == "exact stderr\n"


def test_relative_workspace_resolved_to_absolute(tmp_path: Path, monkeypatch) -> None:
    ws = tmp_path / "ws"
    ws.mkdir()
    monkeypatch.chdir(tmp_path)
    captured: dict = {}
    _capture_run(monkeypatch, captured)
    spec = SandboxSpec(workspace=Path("ws"), command=("ls",))
    run_sandboxed(spec, runtime="docker")
    argv = captured["argv"]
    mount = [a for a in argv if a.endswith(":/workspace:rw")][0]
    assert mount.startswith(str((tmp_path / "ws").resolve()))
    assert not mount.startswith("ws:")


def test_empty_command_rejected_with_validation_error(tmp_path: Path) -> None:
    ws = tmp_path / "ws"
    ws.mkdir()
    with pytest.raises(ValidationError):
        SandboxSpec(workspace=ws, command=())


def test_sandbox_spec_is_frozen(tmp_path: Path) -> None:
    ws = tmp_path / "ws"
    ws.mkdir()
    spec = SandboxSpec(workspace=ws, command=("ls",))
    with pytest.raises(ValidationError):
        spec.image = "other:latest"  # type: ignore[misc]


def test_detect_runtime_docker(monkeypatch) -> None:
    monkeypatch.setattr(
        "vulcan_continuum.ccr.sandbox.shutil.which",
        lambda name: f"/usr/bin/{name}" if name == "docker" else None,
    )
    calls: list = []

    def fake_run(argv, **kwargs):
        calls.append(argv)
        return subprocess.CompletedProcess(list(argv), 0, "", "")

    monkeypatch.setattr("vulcan_continuum.ccr.sandbox.subprocess.run", fake_run)
    assert detect_runtime() == "docker"
    assert calls[0] == ["docker", "info"]


def test_detect_runtime_none(monkeypatch) -> None:
    monkeypatch.setattr("vulcan_continuum.ccr.sandbox.shutil.which", lambda name: None)
    assert detect_runtime() is None


# --- P11.2: env forwarding, image preflight, default image constant --------


def test_env_pairs_render_as_e_flags_in_order(tmp_path: Path, monkeypatch) -> None:
    ws = tmp_path / "ws"
    ws.mkdir()
    captured: dict = {}
    _capture_run(monkeypatch, captured)
    spec = SandboxSpec(
        workspace=ws,
        command=("python", "-c", "pass"),
        env=(("PYTHONPATH", "src"), ("FOO", "bar")),
    )
    run_sandboxed(spec, runtime="docker")
    argv = captured["argv"]
    e_indices = [i for i, a in enumerate(argv) if a == "-e"]
    # PYTHONDONTWRITEBYTECODE first, then the caller pairs in declared order.
    assert e_indices == [i for i, a in enumerate(argv) if a == "-e"]
    assert argv[e_indices[0] + 1] == "PYTHONDONTWRITEBYTECODE=1"
    assert argv[e_indices[1] + 1] == "PYTHONPATH=src"
    assert argv[e_indices[2] + 1] == "FOO=bar"
    # Env pairs must appear immediately after PYTHONDONTWRITEBYTECODE and before
    # the workspace volume mount.
    pydontwrite_idx = argv.index("PYTHONDONTWRITEBYTECODE=1")
    v_idx = argv.index("-v")
    assert e_indices[1] < e_indices[2] < v_idx
    assert all(e < v_idx for e in e_indices)


def test_preflight_nonzero_raises_ccr_error_naming_image(tmp_path: Path, monkeypatch) -> None:
    ws = tmp_path / "ws"
    ws.mkdir()

    def fake_run(argv, **kwargs):
        if len(argv) >= 2 and argv[1] == "image":
            return subprocess.CompletedProcess(list(argv), 1, "", "no such image")
        raise AssertionError("run must not be reached when preflight fails")

    monkeypatch.setattr("vulcan_continuum.ccr.sandbox.subprocess.run", fake_run)
    with pytest.raises(CcrError) as excinfo:
        run_sandboxed(SandboxSpec(workspace=ws, command=("ls",)), runtime="docker")
    msg = str(excinfo.value)
    assert "vulcan-ccr-oracle:1" in msg
    assert "build_oracle_image.sh" in msg


def test_preflight_timeout_raises_ccr_error(tmp_path: Path, monkeypatch) -> None:
    ws = tmp_path / "ws"
    ws.mkdir()

    def fake_run(argv, **kwargs):
        if len(argv) >= 2 and argv[1] == "image":
            raise subprocess.TimeoutExpired(argv, kwargs.get("timeout", 0.0))
        raise AssertionError("run must not be reached when preflight times out")

    monkeypatch.setattr("vulcan_continuum.ccr.sandbox.subprocess.run", fake_run)
    with pytest.raises(CcrError):
        run_sandboxed(SandboxSpec(workspace=ws, command=("ls",)), runtime="docker")


def test_default_image_constant_is_vulcan_ccr_oracle() -> None:
    from vulcan_continuum.ccr.sandbox import _DEFAULT_IMAGE

    assert _DEFAULT_IMAGE == "vulcan-ccr-oracle:1"


def test_custom_image_is_preflighted_and_used(tmp_path: Path, monkeypatch) -> None:
    ws = tmp_path / "ws"
    ws.mkdir()
    captured: dict = {}
    _capture_run(monkeypatch, captured)
    spec = SandboxSpec(workspace=ws, command=("ls",), image="my-oracle:latest")
    run_sandboxed(spec, runtime="docker")
    assert "my-oracle:latest" in captured["argv"]
