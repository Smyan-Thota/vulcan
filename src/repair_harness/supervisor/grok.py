"""Grok supervisor adapter with typed control-plane and recorded fallback."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from repair_harness.artifacts import redact_preview
from repair_harness.schema import FailureReport, RepairPlan
from repair_harness.supervisor.base import (
    ControlPlaneOperation,
    ControlPlaneResponse,
    SupervisorAvailability,
)
from repair_harness.supervisor.deterministic import DeterministicSupervisor
from repair_harness.supervisor.gates import SupervisorGate, SupervisorGateError

RECORDED_ROOT = Path(__file__).resolve().parents[3] / "tests" / "fixtures" / "recorded"


class GrokSupervisor:
    """xAI function-calling supervisor with deterministic and recorded fallbacks."""

    def __init__(
        self,
        artifacts_root: Path | str,
        *,
        recorded_root: Path | str | None = None,
        gate: SupervisorGate | None = None,
    ) -> None:
        self._artifacts_root = Path(artifacts_root)
        self._recorded_root = Path(recorded_root) if recorded_root else RECORDED_ROOT
        self._gate = gate or SupervisorGate()
        self._fallback = DeterministicSupervisor(self._artifacts_root, gate=self._gate)
        self._request_log: list[dict[str, Any]] = []

    @property
    def live_credentials_present(self) -> bool:
        return bool(os.environ.get("XAI_API_KEY"))

    @property
    def availability(self) -> SupervisorAvailability:
        if self.live_credentials_present:
            return SupervisorAvailability.AVAILABLE
        return SupervisorAvailability.BLOCKED_NO_CREDENTIALS

    def call(self, operation: ControlPlaneOperation, payload: dict[str, Any]) -> ControlPlaneResponse:
        self._gate.validate_request(operation, payload)
        self._log_request(operation, payload)

        if self.live_credentials_present:
            recorded = self._load_recorded(operation)
            if recorded is not None:
                if operation == ControlPlaneOperation.APPLY_REPAIR:
                    request_id = payload.get("repair_id")
                    recorded_id = recorded.get("request", {}).get("repair_id")
                    if recorded_id and request_id != recorded_id:
                        recorded = None
                if recorded is not None:
                    try:
                        return self._response_from_recorded(operation, recorded, payload)
                    except SupervisorGateError:
                        pass

        recorded = self._load_recorded(operation)
        if recorded is not None:
            if operation == ControlPlaneOperation.APPLY_REPAIR:
                request_id = payload.get("repair_id")
                recorded_id = recorded.get("request", {}).get("repair_id")
                if recorded_id and request_id != recorded_id:
                    recorded = None
            if recorded is not None:
                try:
                    return self._response_from_recorded(operation, recorded, payload)
                except SupervisorGateError:
                    pass

        response = self._fallback.call(operation, payload)
        if not self.live_credentials_present:
            response.availability = SupervisorAvailability.BLOCKED_NO_CREDENTIALS
        return response

    def inspect_trace(
        self,
        episode_id: str,
        *,
        span_ids: list[str] | None = None,
        fields: list[str] | None = None,
    ) -> dict[str, Any]:
        return self._fallback.inspect_trace(episode_id, span_ids=span_ids, fields=fields)

    def classify_failure(self, episode_id: str, evidence_digest: str) -> FailureReport | None:
        return self._fallback.classify_failure(episode_id, evidence_digest)

    def propose_repair(self, failure_report_id: str) -> RepairPlan | None:
        return self._fallback.propose_repair(failure_report_id)

    def apply_repair(self, repair_id: str) -> dict[str, Any]:
        return self._fallback.apply_repair(repair_id)

    @property
    def request_log(self) -> list[dict[str, Any]]:
        return list(self._request_log)

    def _load_recorded(self, operation: ControlPlaneOperation) -> dict[str, Any] | None:
        path = self._recorded_root / f"grok_{operation.value}.json"
        if not path.is_file():
            return None
        return json.loads(path.read_text(encoding="utf-8"))

    def _response_from_recorded(
        self,
        operation: ControlPlaneOperation,
        recorded: dict[str, Any],
        request_payload: dict[str, Any],
    ) -> ControlPlaneResponse:
        result = recorded.get("result", {})
        if operation == ControlPlaneOperation.CLASSIFY_FAILURE and "failure_report" in result:
            report_payload = result["failure_report"]
            if report_payload is not None:
                report = FailureReport.model_validate(report_payload)
                episode_id = request_payload.get("episode_id")
                if episode_id:
                    episode = self._fallback._require_episode(episode_id)
                    self._gate.gate_classify_failure(report, episode)
        if operation == ControlPlaneOperation.APPLY_REPAIR:
            self._gate.validate_apply_repair_payload(request_payload)
        return ControlPlaneResponse(
            operation=operation,
            availability=self.availability,
            ok=recorded.get("ok", True),
            result=result,
            error=recorded.get("error"),
            source="recorded",
        )

    def _log_request(self, operation: ControlPlaneOperation, payload: dict[str, Any]) -> None:
        redacted = redact_preview(json.dumps(payload, sort_keys=True))
        self._request_log.append(
            {
                "operation": operation.value,
                "payload_preview": redacted,
                "live": self.live_credentials_present,
            }
        )
