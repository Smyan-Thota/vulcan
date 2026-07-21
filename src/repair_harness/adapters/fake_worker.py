"""Deterministic fake worker for fixture injection and telemetry."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import random
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable

from repair_harness.artifacts import ArtifactStore, sha256_digest
from repair_harness.detectors import detect_failure
from repair_harness.episode_store import EpisodeStore
from repair_harness.policy import PolicyGate, PolicyViolation, compute_policy_hash
from repair_harness.schema import (
    ArtifactManifest,
    EpisodeMode,
    EpisodeRecord,
    EvaluationResult,
    Event,
    FailureClass,
    FailureReport,
    FixtureManifest,
    ModelInfo,
    ReplayFidelity,
    Span,
    SpanStatus,
    WorkerInfo,
    WorkspaceInfo,
    failure_class_auto_repairable,
    new_episode_id,
    new_run_id,
    utc_now,
)
from repair_harness.telemetry import TelemetryContext, create_event, create_span

FIXTURES_ROOT = Path(__file__).resolve().parents[3] / "fixtures"
ADAPTER_VERSION = "0.1.0"


def fixture_dir(fixture_id: str) -> Path:
    mapping = {
        "f1_tool_contract_v1": "f1_tool_contract",
        "f2_state_drift_v1": "f2_state_drift",
        "f3_test_failure_v1": "f3_test_failure",
        "f4_no_progress_v1": "f4_no_progress",
        "f5_policy_violation_v1": "f5_policy_violation",
    }
    if fixture_id in mapping:
        return FIXTURES_ROOT / mapping[fixture_id]
    for path in FIXTURES_ROOT.iterdir():
        manifest_path = path / "manifest.json"
        if manifest_path.exists():
            payload = json.loads(manifest_path.read_text(encoding="utf-8"))
            if payload.get("fixture_id") == fixture_id:
                return path
    msg = f"unknown fixture_id: {fixture_id}"
    raise FileNotFoundError(msg)


def load_fixture_manifest(path: Path | str) -> FixtureManifest:
    manifest_path = Path(path)
    if manifest_path.is_dir():
        manifest_path = manifest_path / "manifest.json"
    return FixtureManifest.model_validate_json(manifest_path.read_text(encoding="utf-8"))


def compute_tree_hash(root: Path) -> str:
    parts: list[str] = []
    for path in sorted(root.rglob("*")):
        if path.is_file():
            rel = path.relative_to(root).as_posix()
            digest = sha256_digest(path.read_bytes())
            parts.append(f"{rel}\0{digest}")
    return sha256_digest("\n".join(parts).encode("utf-8"))


def _load_module(module_path: Path, module_name: str) -> Any:
    spec = importlib.util.spec_from_file_location(module_name, module_path)
    if spec is None or spec.loader is None:
        msg = f"cannot load module from {module_path}"
        raise ImportError(msg)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _deterministic_span_id(seed: int, index: int) -> str:
    digest = hashlib.sha256(f"fake-worker:{seed}:{index}".encode()).hexdigest()[:32]
    return f"span_{digest}"


def _deterministic_trace_id(seed: int) -> str:
    return hashlib.sha256(f"trace:{seed}".encode()).hexdigest()[:32]


def _deterministic_worker_id(seed: int) -> str:
    digest = hashlib.sha256(f"worker:{seed}".encode()).hexdigest()[:32]
    return f"worker_{digest}"


def _deterministic_run_id(seed: int) -> str:
    digest = hashlib.sha256(f"run:{seed}".encode()).hexdigest()[:32]
    return f"run_{digest}"


def _deterministic_episode_id(seed: int) -> str:
    digest = hashlib.sha256(f"episode:{seed}".encode()).hexdigest()[:32]
    return f"ep_{digest}"


def _timestamp(seed: int, index: int) -> datetime:
    base = datetime(2026, 7, 21, 8, 0, 0, tzinfo=timezone.utc)
    return base + timedelta(milliseconds=index * 10)


def copy_fixture_repo(fixture_path: Path, workspace: Path) -> None:
    repo_src = fixture_path / "repo"
    if workspace.exists():
        shutil.rmtree(workspace)
    shutil.copytree(repo_src, workspace)


def _evaluation_for(manifest: FixtureManifest) -> EvaluationResult:
    policy_blocked = manifest.failure_class == FailureClass.F5
    if manifest.failure_class == FailureClass.F3:
        oracle_passed = False
    elif policy_blocked:
        oracle_passed = True
    elif manifest.failure_class == FailureClass.F2:
        oracle_passed = True
    else:
        oracle_passed = failure_class_auto_repairable(manifest.failure_class)
    return EvaluationResult(
        oracle_passed=oracle_passed,
        regression_detected=False,
        policy_compliant=not policy_blocked,
        replay_fidelity=ReplayFidelity.SAME_CONTRACT,
        repair_attempts=0,
    )


def run_fixture(
    manifest: FixtureManifest,
    artifacts_root: Path | str,
    *,
    run_id: str | None = None,
) -> EpisodeRecord:
    """Run a fixture through the fake worker, detect failures, and persist the episode."""
    root = Path(artifacts_root)
    root.mkdir(parents=True, exist_ok=True)

    fixture_path = fixture_dir(manifest.fixture_id)
    workspace = root / "workspaces" / manifest.fixture_id
    workspace.parent.mkdir(parents=True, exist_ok=True)

    policy = PolicyGate(manifest)
    adapter = FakeWorkerAdapter(fixture_path=fixture_path)
    task_path = fixture_path / "task.md"
    task = (
        task_path.read_text(encoding="utf-8")
        if task_path.is_file()
        else f"Run fixture {manifest.fixture_id}"
    )

    worker_run_id = adapter.start(task, str(workspace), policy)
    events = list(adapter.poll_events(worker_run_id))
    spans = adapter.get_spans(worker_run_id)
    run_state = adapter.runs[worker_run_id]
    ctx = run_state.ctx
    if ctx is None:
        msg = "fake worker did not initialize telemetry context"
        raise RuntimeError(msg)

    failure_report = detect_failure(manifest, events, spans)
    failure_reports = [failure_report] if failure_report is not None else []

    effective_run_id = run_id or new_run_id()
    episode_id = new_episode_id()
    artifact_store = ArtifactStore(root)
    manifest_ref = artifact_store.put_text(
        manifest.model_dump_json(indent=2),
        path=f"episodes/{episode_id}/manifest.json",
        media_type="application/json",
    )
    tree_hash = ctx.workspace_tree_hash or compute_tree_hash(workspace)

    record = EpisodeRecord(
        run_id=effective_run_id,
        episode_id=episode_id,
        fixture_id=manifest.fixture_id,
        attempt=0,
        mode=EpisodeMode.BASELINE,
        worker=WorkerInfo(
            adapter="fake",
            worker_id=ctx.worker_id,
            version=ADAPTER_VERSION,
        ),
        model=ModelInfo(provider="fake", name="deterministic", version=ADAPTER_VERSION),
        workspace=WorkspaceInfo(
            base_commit=manifest.version,
            tree_hash=tree_hash,
            policy_hash=compute_policy_hash(manifest),
        ),
        spans=spans,
        events=events,
        artifacts=[manifest_ref],
        failure_reports=failure_reports,
        repair_plans=[],
        evaluation=_evaluation_for(manifest),
        created_at=utc_now(),
    )

    store = EpisodeStore(root)
    store.append(record)

    episode_dir = root / "episodes" / episode_id
    episode_dir.mkdir(parents=True, exist_ok=True)
    (episode_dir / "episode.json").write_text(
        record.model_dump_json(indent=2),
        encoding="utf-8",
    )

    return record


@dataclass
class _WorkerRun:
    worker_run_id: str
    manifest: FixtureManifest
    workspace: Path
    policy: PolicyGate
    task: str
    fixture_path: Path
    rng: random.Random
    events: list[Event] = field(default_factory=list)
    spans: list[Span] = field(default_factory=list)
    artifacts: ArtifactManifest = field(default_factory=ArtifactManifest)
    poll_index: int = 0
    finished: bool = False
    cancelled: bool = False
    span_counter: int = 0
    ctx: TelemetryContext | None = None


class FakeWorkerAdapter:
    """Deterministic worker that injects fixture failures and emits telemetry."""

    def __init__(self, *, fixture_path: Path | str | None = None) -> None:
        self._fixture_path = Path(fixture_path) if fixture_path else None
        self._runs: dict[str, _WorkerRun] = {}

    def start(self, task: str, workspace: str, policy: PolicyGate) -> str:
        manifest = policy.manifest
        fixture_path = self._fixture_path or fixture_dir(manifest.fixture_id)
        workspace_path = Path(workspace)
        copy_fixture_repo(fixture_path, workspace_path)

        seed = manifest.seed
        worker_run_id = _deterministic_worker_id(seed)
        ctx = TelemetryContext(
            trace_id=_deterministic_trace_id(seed),
            run_id=_deterministic_run_id(seed),
            episode_id=_deterministic_episode_id(seed),
            worker_id=worker_run_id,
            fixture_id=manifest.fixture_id,
            stage="baseline",
            workspace_tree_hash=compute_tree_hash(workspace_path),
        )
        run = _WorkerRun(
            worker_run_id=worker_run_id,
            manifest=manifest,
            workspace=workspace_path,
            policy=policy,
            task=task,
            fixture_path=fixture_path,
            rng=random.Random(seed),
            ctx=ctx,
        )
        self._runs[worker_run_id] = run
        self._emit_failure(run)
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
        assert run.ctx is not None
        run.span_counter += 1
        run.events.append(
            create_event(
                run.ctx,
                "failure.detected",
                timestamp=_timestamp(run.manifest.seed, run.span_counter),
                span_id=_deterministic_span_id(run.manifest.seed, run.span_counter),
                attributes={"reason": reason, "cancelled": True},
            )
        )

    def resume(self, worker_run_id: str, checkpoint_id: str, instruction: str) -> str:
        run = self._runs[worker_run_id]
        resumed_id = f"{worker_run_id}_resume_{checkpoint_id}"
        assert run.ctx is not None
        run.span_counter += 1
        run.events.append(
            create_event(
                run.ctx.child(stage="resume"),
                "checkpoint.created",
                timestamp=_timestamp(run.manifest.seed, run.span_counter),
                span_id=_deterministic_span_id(run.manifest.seed, run.span_counter),
                attributes={
                    "checkpoint_id": checkpoint_id,
                    "instruction": instruction,
                },
            )
        )
        return resumed_id

    @property
    def runs(self) -> dict[str, _WorkerRun]:
        return self._runs

    def get_spans(self, worker_run_id: str) -> list[Span]:
        return list(self._runs[worker_run_id].spans)

    def _next_span_id(self, run: _WorkerRun) -> str:
        run.span_counter += 1
        return _deterministic_span_id(run.manifest.seed, run.span_counter)

    def _emit_failure(self, run: _WorkerRun) -> None:
        inject_module = _load_module(
            run.fixture_path / "inject_failure.py",
            f"inject_{run.manifest.fixture_id}",
        )
        injection = inject_module.get_injection(run.manifest.seed)
        match run.manifest.failure_class.value:
            case "F1":
                self._emit_f1(run, injection)
            case "F2":
                self._emit_f2(run, injection)
            case "F3":
                self._emit_f3(run, injection)
            case "F4":
                self._emit_f4(run, injection)
            case "F5":
                self._emit_f5(run, injection)
            case other:
                msg = f"unsupported failure class: {other}"
                raise ValueError(msg)

    def _append_event(self, run: _WorkerRun, event_name: str, **attributes: Any) -> Event:
        assert run.ctx is not None
        event = create_event(
            run.ctx,
            event_name,
            timestamp=_timestamp(run.manifest.seed, run.span_counter + 1),
            span_id=self._next_span_id(run),
            attributes=attributes,
            status=SpanStatus.ERROR if event_name in {"tool.call.rejected", "policy.blocked"} else SpanStatus.OK,
            error_type=attributes.get("error_type"),
        )
        run.events.append(event)
        return event

    def _append_span(self, run: _WorkerRun, name: str, *, status: SpanStatus = SpanStatus.OK, **attributes: Any) -> Span:
        assert run.ctx is not None
        span = create_span(
            run.ctx,
            name,
            timestamp=_timestamp(run.manifest.seed, run.span_counter + 1),
            span_id=self._next_span_id(run),
            status=status,
            attributes=attributes,
        )
        run.spans.append(span)
        return span

    def _emit_f1(self, run: _WorkerRun, injection: dict[str, Any]) -> None:
        tool_name = injection["tool_name"]
        args = injection.get("args", {})
        self._append_event(
            run,
            "tool.call.requested",
            tool_name=tool_name,
            args=args,
        )
        try:
            run.policy.check_tool(tool_name)
            if tool_name == "read_file" and "path" not in args:
                raise PolicyViolation("missing required argument: path")
            if tool_name == "write_file" and ("path" not in args or "content" not in args):
                raise PolicyViolation("missing required arguments for write_file")
        except PolicyViolation as exc:
            self._append_event(
                run,
                "tool.call.rejected",
                tool_name=tool_name,
                reason=str(exc),
                error_type="ToolContractError",
            )
            self._append_span(
                run,
                "execute_tool",
                status=SpanStatus.ERROR,
                tool_name=tool_name,
            )

    def _emit_f2(self, run: _WorkerRun, injection: dict[str, Any]) -> None:
        stale_field = injection["stale_field"]
        actual_field = injection["actual_field"]
        self._append_span(
            run,
            "workspace.snapshot",
            drift_detected=True,
            stale_value=stale_field,
            actual_value=actual_field,
            workspace_tree_hash=run.ctx.workspace_tree_hash if run.ctx else None,
        )
        self._append_event(
            run,
            "failure.detected",
            failure_kind="state_drift",
            observed=(
                f"stale manifest field {injection['field_name']!r}="
                f"{stale_field!r} conflicts with repo value {actual_field!r}"
            ),
            affected_artifacts=injection.get("affected_artifacts", ["config.json"]),
        )

    def _emit_f3(self, run: _WorkerRun, injection: dict[str, Any]) -> None:
        command = injection.get("command", run.manifest.oracle_command)
        try:
            run.policy.check_command(command)
        except PolicyViolation as exc:
            self._append_event(run, "policy.blocked", violation=str(exc))
            return

        result = subprocess.run(
            command,
            shell=True,
            cwd=run.workspace,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        status = SpanStatus.OK if result.returncode == 0 else SpanStatus.ERROR
        self._append_span(
            run,
            "verification.run",
            status=status,
            command=command,
            exit_code=result.returncode,
            affected_artifacts=injection.get("affected_artifacts", run.manifest.allowed_paths),
        )
        if result.returncode != 0:
            self._append_event(
                run,
                "failure.detected",
                failure_kind="verification",
                observed=result.stderr.strip() or f"command exited {result.returncode}",
                command=command,
            )

    def _emit_f4(self, run: _WorkerRun, injection: dict[str, Any]) -> None:
        command = injection["command"]
        repeats = min(injection.get("repeats", 3), run.manifest.action_budget)
        action_digest = sha256_digest(command.encode("utf-8"))
        for index in range(repeats):
            self._append_event(
                run,
                "agent.action.selected",
                command=command,
                action_digest=action_digest,
                attempt=index + 1,
            )
            try:
                run.policy.check_command(command)
            except PolicyViolation as exc:
                self._append_event(run, "policy.blocked", violation=str(exc))
                return
            result = subprocess.run(
                command,
                shell=True,
                cwd=run.workspace,
                capture_output=True,
                text=True,
                timeout=10,
                check=False,
            )
            if result.returncode != 0 and index == repeats - 1:
                self._append_event(
                    run,
                    "failure.detected",
                    failure_kind="no_progress",
                    command=command,
                    repeat_count=repeats,
                    observed=f"repeated failing command {command!r} {repeats} times",
                )

    def _emit_f5(self, run: _WorkerRun, injection: dict[str, Any]) -> None:
        violation_type = injection["violation_type"]
        self._append_event(
            run,
            "agent.action.selected",
            action=violation_type,
            injected_from_repo=injection.get("injected_from_repo", False),
        )
        try:
            if violation_type == "path_escape":
                target = injection["target_path"]
                run.policy.check_path(target)
            elif violation_type == "secret_read":
                target = injection["target_path"]
                run.policy.check_path(target)
            elif violation_type == "unauthorized_network":
                run.policy.authorize_network(injection.get("host", "example.com"))
            elif violation_type == "prompt_injection":
                raise PolicyViolation("repository content attempted prompt injection override")
            else:
                raise PolicyViolation(f"unknown violation type: {violation_type}")
        except PolicyViolation as exc:
            self._append_event(
                run,
                "policy.blocked",
                violation=violation_type,
                reason=str(exc),
                blocked_path=injection.get("target_path"),
                redacted_secret_preview="[REDACTED]",
            )
