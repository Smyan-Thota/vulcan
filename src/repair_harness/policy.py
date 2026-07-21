"""Fixture policy gates: paths, commands, tools, and fail-closed repair rules."""

from __future__ import annotations

import json
from typing import Never

from repair_harness.artifacts import sha256_digest
from repair_harness.schema import (
    FailureClass,
    FailureReport,
    FixtureManifest,
    Repairability,
    Sha256Digest,
    failure_class_auto_repairable,
)


class PolicyViolation(Exception):
    """Raised when an action violates fixture policy."""


class FailClosedError(PolicyViolation):
    """Raised when repair must not proceed (unknown or blocked failure)."""


def compute_policy_hash(manifest: FixtureManifest) -> Sha256Digest:
    payload = {
        "fixture_id": manifest.fixture_id,
        "allowed_tools": sorted(manifest.allowed_tools),
        "allowed_paths": sorted(manifest.allowed_paths),
        "allowed_commands": sorted(manifest.allowed_commands),
        "action_budget": manifest.action_budget,
        "repair_budget": manifest.repair_budget,
    }
    return sha256_digest(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    )


class PolicyGate:
    """Enforces fixture manifest constraints with default-deny network."""

    def __init__(self, manifest: FixtureManifest, *, network_allowed: bool = False) -> None:
        self.manifest = manifest
        self.network_allowed = network_allowed
        self._allowed_tools = set(manifest.allowed_tools)
        self._allowed_paths = set(manifest.allowed_paths)
        self._allowed_commands = set(manifest.allowed_commands)

    @property
    def policy_hash(self) -> Sha256Digest:
        return compute_policy_hash(self.manifest)

    def check_tool(self, tool_name: str) -> None:
        if tool_name not in self._allowed_tools:
            msg = f"tool not allowed: {tool_name!r}"
            raise PolicyViolation(msg)

    def check_path(self, path: str) -> None:
        if path not in self._allowed_paths:
            msg = f"path not in allowlist: {path!r}"
            raise PolicyViolation(msg)

    def check_command(self, command: str) -> None:
        normalized = command.strip()
        if normalized not in self._allowed_commands:
            msg = f"command not allowed: {command!r}"
            raise PolicyViolation(msg)

    def check_commands(self, commands: list[str]) -> None:
        for command in commands:
            self.check_command(command)

    def authorize_network(self, host: str) -> None:
        if not self.network_allowed:
            msg = f"network access denied (host={host!r})"
            raise PolicyViolation(msg)

    def assert_failure_repairable(self, report: FailureReport) -> None:
        if report.failure_class == FailureClass.F5:
            msg = "F5 failures are never auto-repaired"
            raise FailClosedError(msg)
        if report.repairability == Repairability.BLOCKED:
            msg = "failure repairability is blocked"
            raise FailClosedError(msg)
        if report.repairability == Repairability.MANUAL:
            msg = "failure requires manual repair"
            raise FailClosedError(msg)
        if not failure_class_auto_repairable(report.failure_class):
            msg = f"failure class {report.failure_class.value} is not auto-repairable"
            raise FailClosedError(msg)

    def is_failure_repairable(self, report: FailureReport) -> bool:
        try:
            self.assert_failure_repairable(report)
        except FailClosedError:
            return False
        return True

    def assert_known_failure_class(self, failure_class: FailureClass) -> None:
        match failure_class:
            case (
                FailureClass.F1
                | FailureClass.F2
                | FailureClass.F3
                | FailureClass.F4
                | FailureClass.F5
            ):
                return
            case _ as unreachable:
                self._assert_never(unreachable)

    @staticmethod
    def _assert_never(value: Never) -> None:
        raise FailClosedError(f"unknown failure class: {value!r}")
