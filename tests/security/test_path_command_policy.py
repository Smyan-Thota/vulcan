"""Security tests for path and command policy enforcement."""

from __future__ import annotations

import pytest

from repair_harness.policy import PolicyGate, PolicyViolation
from repair_harness.workspace import WorkspaceSecurityError, canonicalize_path

from helpers_repair import make_manifest
from repair_harness.schema import FailureClass


def test_policy_rejects_disallowed_path() -> None:
    manifest = make_manifest(FailureClass.F3, allowed_paths=["src/count.py"])
    policy = PolicyGate(manifest)
    with pytest.raises(PolicyViolation, match="path not in allowlist"):
        policy.check_path("../../../etc/passwd")


def test_policy_rejects_disallowed_command() -> None:
    manifest = make_manifest(FailureClass.F3, allowed_commands=["python oracle.py"])
    policy = PolicyGate(manifest)
    with pytest.raises(PolicyViolation, match="command not allowed"):
        policy.check_command("rm -rf /")


def test_policy_rejects_disallowed_tool() -> None:
    manifest = make_manifest(FailureClass.F1, allowed_tools=["read_file"])
    policy = PolicyGate(manifest)
    with pytest.raises(PolicyViolation, match="tool not allowed"):
        policy.check_tool("shell_exec")


def test_policy_default_denies_network() -> None:
    policy = PolicyGate(make_manifest(FailureClass.F1))
    with pytest.raises(PolicyViolation, match="network access denied"):
        policy.authorize_network("example.com")


def test_canonicalize_blocks_path_escape(tmp_path) -> None:
    root = tmp_path / "ws"
    root.mkdir()
    (root / "allowed.txt").write_text("ok", encoding="utf-8")

    with pytest.raises(WorkspaceSecurityError):
        canonicalize_path(root, "subdir/../../outside")

    with pytest.raises(WorkspaceSecurityError):
        canonicalize_path(root, "..")
