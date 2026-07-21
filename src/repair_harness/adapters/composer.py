"""Composer worker adapter with harness-owned replay authority."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any, Iterable

from repair_harness.artifacts import sha256_digest
from repair_harness.policy import PolicyGate
from repair_harness.schema import ArtifactManifest, ArtifactRef, Event, Span, SpanStatus
from repair_harness.telemetry import TelemetryContext, create_event, create_span

RECORDED_ROOT = Path(__file__).resolve().parents[3] / "tests" / "fixtures" / "recorded"
ADAPTER_VERSION = "0.1.0"


class ComposerAvailability(str, Enum):
    AVAILABLE = "available"
    BLOCKED_NO_CREDENTIALS = "blocked_no_credentials"
    BLOCKED_TIMEOUT = "blocked_timeout"
    BLOCKED_CANCELLED = "blocked_cancelled"
    BLOCKED_UNAVAILABLE = "blocked_unavailable"


class ComposerAdapterError(Exception):
    """Base error for Composer adapter boundary failures."""


class ComposerUnavailableError(ComposerAdapterError):
    """Raised when the Composer provider is unavailable."""


@dataclass
class _ComposerRun:
    worker_run_id: str
    task: str
    workspace: Path
    policy: PolicyGate
    ctx: TelemetryContext
    events: list[Event] = field(default_factory=list)
    spans: list[Span] = field(default_factory=list)
    artifacts: ArtifactManifest = field(default_factory=ArtifactManifest)
    poll_index: int = 0
    finished: bool = False
    cancelled: bool = False
    availability: ComposerAvailability = ComposerAvailability.AVAILABLE
    provider_trace: dict[str, Any] = field(default_factory=dict)
    error: str | None = None


class ComposerWorkerAdapter:
    """Cursor/Composer worker adapter; harness events are replay authority."""

    def __init__(
        self,
        *,
        recorded_root: Path | str | None = None,
        timeout_sec: float = 30.0,
        scenario: str | None = None,
    ) -> None:
        self._recorded_root = Path(recorded_root) if recorded_root else RECORDED_ROOT
        self._timeout_sec = timeout_sec
        self._scenario = scenario
        self._runs: dict[str, _ComposerRun] = {}

    @property
    def live_credentials_present(self) -> bool:
        return bool(os.environ.get("CURSOR_API_KEY"))

    @property
    def availability(self) -> ComposerAvailability:
        if not self.live_credentials_present:
            return ComposerAvailability.BLOCKED_NO_CREDENTIALS
        return ComposerAvailability.AVAILABLE

    def start(self, task: str, workspace: str, policy: PolicyGate) -> str:
        workspace_path = Path(workspace)
        workspace_path.mkdir(parents=True, exist_ok=True)
        manifest = policy.manifest
        worker_run_id = f"worker_{sha256_digest(f'composer:{manifest.seed}'.encode())[:32]}"
        trace_id = sha256_digest(f"trace:{manifest.seed}".encode())[:32]
        episode_id = f"ep_{sha256_digest(f'episode:{manifest.seed}'.encode())[:32]}"
        run_id = f"run_{sha256_digest(f'run:{manifest.seed}'.encode())[:32]}"

        ctx = TelemetryContext(
            trace_id=trace_id,
            run_id=run_id,
            episode_id=episode_id,
            worker_id=worker_run_id,
            fixture_id=manifest.fixture_id,
            stage="baseline",
            workspace_tree_hash=sha256_digest(str(workspace_path).encode()),
        )

        scenario = self._resolve_scenario()
        recorded = self._load_recorded(scenario)
        run = _ComposerRun(
            worker_run_id=worker_run_id,
            task=task,
            workspace=workspace_path,
            policy=policy,
            ctx=ctx,
            provider_trace=recorded.get("provider_trace", {}),
        )
        self._runs[worker_run_id] = run

        if scenario == "timeout":
            run.availability = ComposerAvailability.BLOCKED_TIMEOUT
            run.error = recorded.get("error", "composer worker timed out")
            self._append_blocked_event(run, "adapter.worker.timeout", run.error)
            run.finished = True
            return worker_run_id

        if scenario == "unavailable" or (not self.live_credentials_present and scenario != "success"):
            run.availability = ComposerAvailability.BLOCKED_UNAVAILABLE
            run.error = recorded.get("error", "composer provider unavailable")
            self._append_blocked_event(run, "adapter.worker.unavailable", run.error)
            run.finished = True
            return worker_run_id

        self._emit_recorded_harness_telemetry(run, recorded)
        run.finished = True
        return worker_run_id

    def poll_events(self, worker_run_id: str) -> Iterable[Event]:
        run = self._runs[worker_run_id]
        while run.poll_index < len(run.events):
            event = run.events[run.poll_index]
            run.poll_index += 1
            yield event

    def inspect_artifacts(self, worker_run_id: str) -> ArtifactManifest:
        return self._runs[worker_run_id].artifacts

    def cancel(self, worker_run_id: str, reason: str) -> None:
        run = self._runs[worker_run_id]
        run.cancelled = True
        run.availability = ComposerAvailability.BLOCKED_CANCELLED
        run.error = reason
        self._append_blocked_event(run, "adapter.worker.cancelled", reason)

    def resume(self, worker_run_id: str, checkpoint_id: str, instruction: str) -> str:
        run = self._runs[worker_run_id]
        resumed_id = f"{worker_run_id}_resume_{checkpoint_id}"
        run.events.append(
            create_event(
                run.ctx.child(stage="resume"),
                "checkpoint.created",
                attributes={
                    "checkpoint_id": checkpoint_id,
                    "instruction": instruction,
                    "adapter": "composer",
                },
            )
        )
        return resumed_id

    def replay_authority(self, worker_run_id: str) -> dict[str, Any]:
        run = self._runs[worker_run_id]
        return {
            "authority": "harness_event_log",
            "harness_event_count": len(run.events),
            "harness_span_count": len(run.spans),
            "provider_trace_used_for_replay": False,
            "provider_trace_keys": sorted(run.provider_trace.keys()),
        }

    def _resolve_scenario(self) -> str:
        if self._scenario:
            return self._scenario
        if not self.live_credentials_present:
            return "unavailable"
        return "success"

    def _load_recorded(self, scenario: str) -> dict[str, Any]:
        path = self._recorded_root / f"composer_{scenario}.json"
        if not path.is_file():
            return {"events": [], "spans": [], "provider_trace": {}}
        return json.loads(path.read_text(encoding="utf-8"))

    def _emit_recorded_harness_telemetry(self, run: _ComposerRun, recorded: dict[str, Any]) -> None:
        invoke = create_span(run.ctx, "invoke_agent", duration_ms=5)
        run.spans.append(invoke)
        for item in recorded.get("events", []):
            event = create_event(
                run.ctx,
                item["event_name"],
                attributes=item.get("attributes", {}),
                status=SpanStatus.ERROR if item.get("error") else SpanStatus.OK,
                error_type=item.get("error_type"),
            )
            run.events.append(event)
        for item in recorded.get("spans", []):
            span = create_span(
                run.ctx,
                item["name"],
                duration_ms=item.get("duration_ms"),
                status=SpanStatus(item.get("status", "ok")),
                attributes=item.get("attributes", {}),
            )
            run.spans.append(span)
        for artifact in recorded.get("artifacts", []):
            run.artifacts.artifacts.append(ArtifactRef.model_validate(artifact))

    def _append_blocked_event(self, run: _ComposerRun, event_name: str, reason: str) -> None:
        run.events.append(
            create_event(
                run.ctx,
                "policy.blocked",
                status=SpanStatus.ERROR,
                attributes={
                    "adapter": "composer",
                    "blocked_reason": event_name,
                    "reason": reason,
                    "availability": run.availability.value,
                },
            )
        )

    @staticmethod
    def _timestamp() -> datetime:
        return datetime(2026, 7, 21, 8, 0, 0, tzinfo=timezone.utc)
