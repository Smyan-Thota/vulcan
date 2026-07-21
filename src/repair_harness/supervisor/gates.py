"""Policy gates that prevent supervisor output from bypassing harness rules."""

from __future__ import annotations

from typing import Any

import jsonschema

from repair_harness.policy import FailClosedError, PolicyGate, PolicyViolation
from repair_harness.schema import (
    EpisodeRecord,
    FailureClass,
    FailureReport,
    RepairPlan,
    Repairability,
)
from repair_harness.supervisor.base import CONTROL_PLANE_SCHEMAS, ControlPlaneOperation, episode_span_ids


class SupervisorGateError(Exception):
    """Raised when supervisor output fails a harness gate."""


class SupervisorGate:
    """Validate control-plane requests and gate supervisor-produced artifacts."""

    _FORBIDDEN_APPLY_KEYS = frozenset(
        {"command", "shell", "script", "diff", "patch", "exec", "cmd"}
    )

    def validate_request(self, operation: ControlPlaneOperation | str, payload: dict[str, Any]) -> None:
        op = operation.value if isinstance(operation, ControlPlaneOperation) else operation
        schema = CONTROL_PLANE_SCHEMAS.get(op)
        if schema is None:
            msg = f"unknown control-plane operation: {op!r}"
            raise SupervisorGateError(msg)
        try:
            jsonschema.validate(instance=payload, schema=schema)
        except jsonschema.ValidationError as exc:
            msg = f"invalid control-plane payload for {op}: {exc.message}"
            raise SupervisorGateError(msg) from exc

    def validate_apply_repair_payload(self, payload: dict[str, Any]) -> None:
        self.validate_request(ControlPlaneOperation.APPLY_REPAIR, payload)
        extra_keys = set(payload) - {"repair_id"}
        forbidden = extra_keys & self._FORBIDDEN_APPLY_KEYS
        if forbidden:
            msg = f"apply_repair accepts repair_id only; forbidden keys: {sorted(forbidden)}"
            raise SupervisorGateError(msg)

    def validate_failure_report(
        self,
        report: FailureReport,
        episode: EpisodeRecord,
        *,
        policy: PolicyGate | None = None,
    ) -> None:
        known_spans = episode_span_ids(episode)
        missing = [span_id for span_id in report.evidence_span_ids if span_id not in known_spans]
        if missing:
            msg = f"evidence span IDs not found in episode trace: {missing}"
            raise SupervisorGateError(msg)

        if report.failure_class == FailureClass.F5:
            if report.repairability != Repairability.BLOCKED:
                msg = "F5 failures must remain blocked"
                raise SupervisorGateError(msg)
            if policy is not None:
                try:
                    policy.assert_failure_repairable(report)
                except FailClosedError as exc:
                    raise SupervisorGateError(str(exc)) from exc

        if report.failure_class != FailureClass.F5 and report.repairability == Repairability.BLOCKED:
            msg = "only F5 failures may use repairability=blocked"
            raise SupervisorGateError(msg)

    def gate_classify_failure(
        self,
        report: FailureReport | None,
        episode: EpisodeRecord,
        *,
        policy: PolicyGate | None = None,
    ) -> FailureReport:
        if report is None:
            msg = "classification failed closed: no actionable failure report"
            raise SupervisorGateError(msg)
        self.validate_failure_report(report, episode, policy=policy)
        return report

    def gate_propose_repair(
        self,
        plan: RepairPlan | None,
        report: FailureReport,
        *,
        policy: PolicyGate | None = None,
    ) -> RepairPlan:
        if plan is None:
            msg = "repair proposal rejected: empty plan"
            raise SupervisorGateError(msg)
        if policy is not None:
            try:
                policy.assert_failure_repairable(report)
            except FailClosedError as exc:
                raise SupervisorGateError(str(exc)) from exc
            try:
                policy.check_commands(plan.verification)
            except PolicyViolation as exc:
                raise SupervisorGateError(str(exc)) from exc
        return plan

    def gate_apply_repair(self, payload: dict[str, Any], plan: RepairPlan | None) -> str:
        self.validate_apply_repair_payload(payload)
        repair_id = payload["repair_id"]
        if plan is None:
            msg = f"apply_repair blocked: unknown repair_id {repair_id!r}"
            raise SupervisorGateError(msg)
        if plan.repair_id != repair_id:
            msg = "apply_repair repair_id does not match validated plan"
            raise SupervisorGateError(msg)
        return repair_id


# Backwards-compatible alias used by earlier drafts.
GateRejection = SupervisorGateError
SupervisorGates = SupervisorGate
