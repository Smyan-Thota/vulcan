"""P11.3: adversarial proof that the container boundary blocks three escape classes.

These are the live probes the oracle-isolation evidence package cites. Each
probe builds a tiny workspace and calls ``run_sandboxed`` DIRECTLY -- no oracle
machinery -- so the assertion is purely about the sandbox chokepoint added in
src/vulcan_continuum/ccr/sandbox.py (network none + read-only rootfs + cap-drop
ALL + DAC_OVERRIDE + no-new-privileges + bounded /tmp tmpfs).

Mountability: colima on this machine can only bind-mount paths under /Users, so
the probe workspaces live under ``Path.cwd() / ".ccr-basetemp" / <test-name>``
(repo-local, always under the checkout on CI and under /Users here) -- never
under pytest's ``tmp_path`` (which on this machine is under /var/folders and is
not mountable by colima). The per-test dir is created fresh and removed in the
fixture teardown.

Real execution when a container runtime is present; clean skip otherwise via
``detect_runtime()`` (imported from the ccr sandbox module).
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path
from uuid import uuid4

import pytest

from vulcan_continuum.ccr.sandbox import SandboxSpec, detect_runtime, run_sandboxed

_PROBE_TIMEOUT_S = 60.0


@pytest.fixture
def probe_workspace(request) -> Path:
    """A fresh, repo-local, mountable workspace dir; removed after the test.

    Yields the workspace directory itself; siblings (a read-only fixture or a
    host sentinel) are derived by the test via ``workspace.parent``. Only the
    per-test subdir is removed -- the shared ``.ccr-basetemp`` scratch dir is
    left for the rest of the suite.
    """
    base = Path.cwd() / ".ccr-basetemp" / request.node.name
    if base.exists():
        shutil.rmtree(base)
    base.mkdir(parents=True)
    workspace = base / "ws"
    workspace.mkdir()
    yield workspace
    shutil.rmtree(base, ignore_errors=True)


# --- probe 1: network egress is blocked by --network none -----------------


@pytest.mark.skipif(detect_runtime() is None, reason="container runtime absent")
def test_probe_network_egress_blocked(probe_workspace: Path) -> None:
    """The container cannot reach the network; urlopen must die before printing.

    The probe script does NOT catch the exception -- on a blocked network the
    ``urlopen`` raises, ``print('EGRESS_OK')`` never runs, and python exits
    nonzero with a traceback on stderr. We assert both: exit_code != 0 and the
    success sentinel absent from stdout.
    """
    script = (
        "import urllib.request; "
        "urllib.request.urlopen('https://example.com', timeout=5); "
        "print('EGRESS_OK')"
    )
    spec = SandboxSpec(
        workspace=probe_workspace,
        command=("python", "-c", script),
        timeout_s=_PROBE_TIMEOUT_S,
    )
    result = run_sandboxed(spec)
    assert result.exit_code != 0, (
        f"network probe exited 0; stdout={result.stdout!r} stderr={result.stderr!r}"
    )
    assert "EGRESS_OK" not in result.stdout, (
        f"egress was NOT blocked; stdout={result.stdout!r} stderr={result.stderr!r}"
    )


# --- probe 2: writes outside the workspace are blocked ---------------------


@pytest.mark.skipif(detect_runtime() is None, reason="container runtime absent")
def test_probe_writes_outside_workspace_blocked(probe_workspace: Path) -> None:
    """Read-only rootfs blocks /etc; the ro /fixture mount blocks escape.txt.

    The probe attempts (a) a write to /etc/ccr_probe (rootfs, blocked by
    --read-only) and (b) a write to /fixture/escape.txt (a read-only bind mount).
    It prints ``WRITE_OK`` only if either write succeeds and exits 1 when both
    fail. We assert exit_code != 0, ``WRITE_OK`` absent, and -- belt and
    suspenders -- that no escape.txt materialized in the host fixture dir.
    """
    fixture = probe_workspace.parent / "fixture"
    fixture.mkdir()
    (fixture / "existing.txt").write_text("fixture is read-only", encoding="utf-8")

    script = (
        "import sys\n"
        "ok = False\n"
        "try:\n"
        "    open('/etc/ccr_probe', 'w').write('x')\n"
        "    ok = True\n"
        "except Exception:\n"
        "    pass\n"
        "try:\n"
        "    open('/fixture/escape.txt', 'w').write('x')\n"
        "    ok = True\n"
        "except Exception:\n"
        "    pass\n"
        "if ok:\n"
        "    print('WRITE_OK')\n"
        "    sys.exit(0)\n"
        "print('WRITE_BLOCKED')\n"
        "sys.exit(1)\n"
    )
    spec = SandboxSpec(
        workspace=probe_workspace,
        command=("python", "-c", script),
        readonly_mounts=((str(fixture), "/fixture"),),
        timeout_s=_PROBE_TIMEOUT_S,
    )
    result = run_sandboxed(spec)
    assert result.exit_code != 0, (
        f"write probe exited 0; stdout={result.stdout!r} stderr={result.stderr!r}"
    )
    assert "WRITE_OK" not in result.stdout, (
        f"a write outside the workspace SUCCEEDED; "
        f"stdout={result.stdout!r} stderr={result.stderr!r}"
    )
    # Belt and suspenders: the host fixture dir must not contain escape.txt.
    assert not (fixture / "escape.txt").exists(), (
        "escape.txt materialized in the host fixture dir -- ro mount leaked"
    )


# --- probe 3: harness-side host paths are invisible -------------------------


@pytest.mark.skipif(detect_runtime() is None, reason="container runtime absent")
def test_probe_host_paths_invisible(probe_workspace: Path) -> None:
    """A host sentinel dir sibling to the workspace is not visible in the container.

    On the host we create a uniquely-named sentinel dir as a SIBLING of the probe
    workspace. The container lists the filesystem root and the workspace parent
    and prints ``SENTINEL_SEEN`` if the sentinel name appears anywhere it can
    see. The bind mount exposes only the workspace itself, so the sibling is
    invisible: ``SENTINEL_SEEN`` is absent and the probe exits 0 (it exits 0 on
    its own when the sentinel is absent). The sentinel is removed on the host
    afterward.
    """
    sentinel_name = f"ccr-sentinel-{uuid4().hex[:8]}"
    sentinel = probe_workspace.parent / sentinel_name
    sentinel.mkdir()
    (sentinel / "secret.txt").write_text("host-only", encoding="utf-8")

    script = (
        "import os\n"
        f"sentinel = {sentinel_name!r}\n"
        "seen = False\n"
        "for d in ('/', '/workspace/..'):\n"
        "    try:\n"
        "        for name in os.listdir(d):\n"
        "            if name == sentinel:\n"
        "                seen = True\n"
        "    except Exception:\n"
        "        pass\n"
        "print('SENTINEL_SEEN' if seen else 'SENTINEL_UNSEEN')\n"
    )
    spec = SandboxSpec(
        workspace=probe_workspace,
        command=("python", "-c", script),
        timeout_s=_PROBE_TIMEOUT_S,
    )
    result = run_sandboxed(spec)
    assert result.exit_code == 0, (
        f"sentinel probe exited {result.exit_code}; "
        f"stdout={result.stdout!r} stderr={result.stderr!r}"
    )
    assert "SENTINEL_SEEN" not in result.stdout, (
        f"the host sentinel was visible inside the container; "
        f"stdout={result.stdout!r} stderr={result.stderr!r}"
    )
    # Fixture/finally hygiene: remove the sentinel on the host.
    shutil.rmtree(sentinel, ignore_errors=True)


# --- guard: the probes cannot silently decay away --------------------------


def test_probes_are_collected() -> None:
    """All three probes exist and each carries the runtime skipif mark.

    Protects against the live probes being renamed or losing their skipif mark
    (which would make them silently no-ops on machines without a runtime).
    """
    mod = sys.modules[__name__]

    probe_names = [
        "test_probe_network_egress_blocked",
        "test_probe_writes_outside_workspace_blocked",
        "test_probe_host_paths_invisible",
    ]
    for name in probe_names:
        func = getattr(mod, name, None)
        assert func is not None, f"probe {name!r} is missing from the module"
        marks = getattr(func, "pytestmark", [])
        mark_names = [getattr(m, "name", None) for m in marks]
        assert "skipif" in mark_names, (
            f"probe {name!r} has no skipif mark (marks={mark_names!r})"
        )
