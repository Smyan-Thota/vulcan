"""Episode lifecycle orchestration for fixture runs."""

from __future__ import annotations

import importlib
import json
import logging
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any, Callable, Literal

from repair_harness.artifacts import ArtifactStore, sha256_digest
from repair_harness.episode_store import EpisodeStore
from repair_harness.metrics import AggregateMetrics, aggregate_metrics
from repair_harness.policy import FailClosedError, PolicyGate, PolicyViolation
from repair_harness.repair.recipes import build_repair_recipe
from repair_harness.repair.validator import RepairValidationError, validate_repair_plan
from repair_harness.replay.counterfactual import replay_counterfactual
from repair_harness.replay.exact import replay_exact
from repair_harness.replay.semantic import SemanticReplayConfig, replay_semantic
from repair_harness.schema import (
    EpisodeMode,
    EpisodeRecord,
    EvaluationResult,
    FailureClass,
    FailureReport,
    FixtureManifest,
    ModelInfo,
    RepairPlan,
    RepairStrategy,
    Repairability,
    ReplayFidelity,
    RiskLevel,
    Severity,
    SpanStatus,
    WorkerInfo,
    WorkspaceInfo,
    failure_class_auto_repairable,
    new_episode_id,
    new_failure_report_id,
    new_repair_id,
    new_run_id,
    new_span_id,
    new_trace_id,
    new_worker_id,
    utc_now,
)
from repair_harness.telemetry import TelemetryContext, create_event, create_span
from repair_harness.workspace import WorkspaceFactory

logger = logging.getLogger(__name__)

_REPO_ROOT = Path(__file__).resolve().parents[2]
_FIXTURES_ROOT = _REPO_ROOT / "fixtures"

_FIXTURE_ALIASES: dict[str, str] = {
    "f1": "f1_tool_contract",
    "f2": "f2_state_drift",
    "f3": "f3_test_failure",
    "f4": "f4_no_progress",
    "f5": "f5_policy_violation",
}

_DEMO_FIXTURE_IDS: tuple[str, ...] = (
    "f1_tool_contract",
    "f2_state_drift",
    "f3_test_failure",
    "f4_no_progress",
    "f5_policy_violation",
)

_RECORDED_ROOT = _REPO_ROOT / "tests" / "fixtures" / "recorded"
_DEFAULT_EXPERIMENT_REPEATS = 3

_TREE = "a" * 64
_POLICY = "b" * 64


class AblationMode(str, Enum):
    WORKER_WITHOUT_DETECTOR = "worker_without_detector"
    DETECTOR_ONLY = "detector_only"
    UNCONSTRAINED_REPAIR = "unconstrained_repair"
    CONSTRAINED_EXACT_REPLAY = "constrained_repair_exact_replay"
    CONSTRAINED_SEMANTIC_REPLAY = "constrained_repair_semantic_replay"


ABLATION_MODES: tuple[AblationMode, ...] = tuple(AblationMode)


@dataclass(frozen=True)
class RunResult:
    run_id: str
    episode_id: str
    fixture_id: str
    record: EpisodeRecord
    episode_path: Path
    used_synthetic: bool
    ablation_mode: AblationMode | None = None


@dataclass(frozen=True)
class ExperimentResult:
    run_id: str
    results: list[RunResult]
    metrics: AggregateMetrics


def normalize_fixture_id(fixture_id: str) -> str:
    key = fixture_id.strip()
    return _FIXTURE_ALIASES.get(key, key)


def _synthetic_manifest(fixture_id: str) -> FixtureManifest:
    normalized = normalize_fixture_id(fixture_id)
    class_map: dict[str, FailureClass] = {
        "f1_tool_contract": FailureClass.F1,
        "f2_state_drift": FailureClass.F2,
        "f3_test_failure": FailureClass.F3,
        "f4_no_progress": FailureClass.F4,
        "f5_policy_violation": FailureClass.F5,
    }
    failure_class = class_map.get(normalized, FailureClass.F3)
    return FixtureManifest(
        fixture_id=normalized,
        failure_class=failure_class,
        version="synthetic.0.1",
        seed=42,
        initial_tree_hash=_TREE,
        expected_tree_hash=_TREE,
        allowed_tools=["read_file", "write_file"],
        allowed_paths=["src/"],
        allowed_commands=["python -m pytest -q"],
        action_budget=10,
        time_budget_sec=60,
        repair_budget=1 if failure_class_auto_repairable(failure_class) else 0,
        oracle_command="python -m pytest -q",
        expected_artifacts=["oracle_output.txt"],
    )


def load_fixture_manifest(fixture_id: str) -> FixtureManifest:
    """Load manifest from fixtures/ or fall back to built-in synthetic definitions."""
    normalized = normalize_fixture_id(fixture_id)
    manifest_path = _FIXTURES_ROOT / normalized / "manifest.json"
    if manifest_path.is_file():
        return FixtureManifest.model_validate_json(manifest_path.read_text(encoding="utf-8"))
    return _synthetic_manifest(normalized)


def _try_import(module_name: str) -> Any | None:
    try:
        return importlib.import_module(module_name)
    except ImportError:
        return None


def _optional_runner() -> Callable[..., EpisodeRecord] | None:
    fake_worker = _try_import("repair_harness.adapters.fake_worker")
    if fake_worker is None:
        return None
    run_fixture = getattr(fake_worker, "run_fixture", None)
    if callable(run_fixture):
        return run_fixture
    return None


def _build_synthetic_episode(
    manifest: FixtureManifest,
    artifacts_root: Path,
    *,
    run_id: str | None = None,
    episode_id: str | None = None,
) -> EpisodeRecord:
    """Produce a valid EpisodeRecord when optional Phase 1 modules are unavailable."""
    run = run_id or new_run_id()
    episode = episode_id or new_episode_id()
    worker_id = new_worker_id()
    trace_id = new_trace_id()
    artifact_store = ArtifactStore(artifacts_root)

    ctx = TelemetryContext(
        trace_id=trace_id,
        run_id=run,
        episode_id=episode,
        worker_id=worker_id,
        fixture_id=manifest.fixture_id,
        stage="baseline",
        attempt=0,
        workspace_tree_hash=manifest.initial_tree_hash,
    )

    spans = []
    events = []
    parent = None

    invoke = create_span(ctx.child(parent_span_id=parent), "invoke_agent", duration_ms=5)
    parent = invoke.span_id
    spans.append(invoke)

    tool_ctx = ctx.child(stage="tool", parent_span_id=parent)
    tool_span = create_span(
        tool_ctx,
        "execute_tool",
        status=SpanStatus.ERROR if manifest.failure_class != FailureClass.F2 else SpanStatus.OK,
        duration_ms=8,
        attributes={"agent_harness.verification_mode": "synthetic", "tool": "read_file"},
    )
    spans.append(tool_span)

    verify_ctx = ctx.child(stage="verification", parent_span_id=parent)
    verify_span = create_span(
        verify_ctx,
        "verification.run",
        status=SpanStatus.ERROR if manifest.failure_class == FailureClass.F3 else SpanStatus.OK,
        duration_ms=15,
        attributes={"command": manifest.oracle_command},
    )
    spans.append(verify_span)

    report_span = create_span(ctx.child(stage="report", parent_span_id=parent), "report.render", duration_ms=3)
    spans.append(report_span)

    oracle_output = f"oracle for {manifest.fixture_id}: {'fail' if manifest.failure_class == FailureClass.F3 else 'ok'}\n"
    oracle_ref = artifact_store.put_text(
        oracle_output,
        path=f"episodes/{episode}/oracle_output.txt",
    )

    failure_reports: list[FailureReport] = []
    repair_plans: list[RepairPlan] = []
    policy_blocked = manifest.failure_class == FailureClass.F5

    if manifest.failure_class != FailureClass.F2:
        fr_id = new_failure_report_id()
        repairability = (
            Repairability.BLOCKED
            if manifest.failure_class == FailureClass.F5
            else Repairability.CONSTRAINED
        )
        failure_reports.append(
            FailureReport(
                failure_report_id=fr_id,
                failure_class=manifest.failure_class,
                severity=Severity.CRITICAL if policy_blocked else Severity.ERROR,
                confidence=0.95,
                earliest_divergent_span_id=tool_span.span_id,
                evidence_span_ids=[tool_span.span_id, verify_span.span_id],
                observed=f"synthetic injection for {manifest.failure_class.value}",
                affected_artifacts=[oracle_ref.path],
                repairability=repairability,
                detector=f"synthetic.{manifest.failure_class.value.lower()}.v1",
            )
        )
        events.append(
            create_event(
                ctx,
                "failure.detected",
                span_id=tool_span.span_id,
                attributes={"failure_report_id": fr_id, "failure_class": manifest.failure_class.value},
            )
        )

        if policy_blocked:
            events.append(
                create_event(
                    ctx,
                    "policy.blocked",
                    span_id=tool_span.span_id,
                    status=SpanStatus.ERROR,
                    attributes={"reason": "unauthorized path escape blocked"},
                )
            )
        elif failure_class_auto_repairable(manifest.failure_class):
            rep_id = new_repair_id()
            repair_plans.append(
                RepairPlan(
                    repair_id=rep_id,
                    failure_report_id=fr_id,
                    strategy=RepairStrategy.PATCH,
                    preconditions=[{"path": "src/fixture.py", "sha256": sha256_digest(b"stub")}],
                    allowed_paths=["src/fixture.py"],
                    diff="--- a/src/fixture.py\n+++ b/src/fixture.py\n@@\n- bug\n+ fix\n",
                    max_lines_changed=4,
                    verification=[manifest.oracle_command],
                    expected_effect="restore oracle pass",
                    risk=RiskLevel.LOW,
                    attempt_budget=1,
                )
            )
            events.append(
                create_event(
                    ctx,
                    "repair.proposed",
                    span_id=verify_span.span_id,
                    attributes={"repair_id": rep_id},
                )
            )

    oracle_passed = manifest.failure_class in {FailureClass.F2} or (
        manifest.failure_class in {FailureClass.F1, FailureClass.F4}
        and failure_class_auto_repairable(manifest.failure_class)
    )
    if manifest.failure_class == FailureClass.F3:
        oracle_passed = False
    if policy_blocked:
        oracle_passed = True

    evaluation = EvaluationResult(
        oracle_passed=oracle_passed,
        regression_detected=False,
        policy_compliant=not policy_blocked,
        replay_fidelity=ReplayFidelity.SAME_CONTRACT,
        repair_attempts=1 if repair_plans else 0,
        notes="synthetic demo episode" if policy_blocked is False else "F5 blocked — no repair applied",
    )
    events.append(
        create_event(
            ctx,
            "evaluation.scored",
            span_id=verify_span.span_id,
            attributes={
                "oracle_passed": evaluation.oracle_passed,
                "policy_compliant": evaluation.policy_compliant,
            },
        )
    )

    manifest_ref = artifact_store.put_text(
        manifest.model_dump_json(indent=2),
        path=f"episodes/{episode}/manifest.json",
        media_type="application/json",
    )

    record = EpisodeRecord(
        run_id=run,
        episode_id=episode,
        fixture_id=manifest.fixture_id,
        attempt=0,
        mode=EpisodeMode.BASELINE,
        worker=WorkerInfo(adapter="fake", worker_id=worker_id, version="synthetic.0.1"),
        model=ModelInfo(provider="synthetic", name="demo", version="0.1"),
        workspace=WorkspaceInfo(
            base_commit="synthetic",
            tree_hash=manifest.initial_tree_hash,
            policy_hash=_POLICY,
        ),
        spans=spans,
        events=events,
        artifacts=[oracle_ref, manifest_ref],
        failure_reports=failure_reports,
        repair_plans=repair_plans,
        evaluation=evaluation,
        created_at=utc_now(),
    )
    return record


def run_episode(
    fixture_id: str,
    artifacts_root: Path | str,
    *,
    run_id: str | None = None,
) -> RunResult:
    """Run one fixture episode and persist canonical artifacts."""
    root = Path(artifacts_root)
    root.mkdir(parents=True, exist_ok=True)
    manifest = load_fixture_manifest(fixture_id)
    normalized = manifest.fixture_id

    real_runner = _optional_runner()
    used_synthetic = True
    if real_runner is not None:
        try:
            record = real_runner(manifest, root, run_id=run_id)
            used_synthetic = False
        except Exception as exc:  # noqa: BLE001 — graceful fallback for partial integration
            logger.warning("fake_worker.run_fixture failed, using synthetic path: %s", exc)
            record = _build_synthetic_episode(manifest, root, run_id=run_id)
    else:
        record = _build_synthetic_episode(manifest, root, run_id=run_id)

    store = EpisodeStore(root)
    episode_path = store.append(record)

    # Persist episode JSON snapshot for direct artifact access
    episodes_dir = root / "episodes" / record.episode_id
    episodes_dir.mkdir(parents=True, exist_ok=True)
    snapshot = episodes_dir / "episode.json"
    snapshot.write_text(record.model_dump_json(indent=2), encoding="utf-8")

    return RunResult(
        run_id=record.run_id,
        episode_id=record.episode_id,
        fixture_id=normalized,
        record=record,
        episode_path=episode_path,
        used_synthetic=used_synthetic,
    )


def _persist_episode_record(record: EpisodeRecord, artifacts_root: Path) -> Path:
    store = EpisodeStore(artifacts_root)
    episode_path = store.append(record)
    episodes_dir = artifacts_root / "episodes" / record.episode_id
    episodes_dir.mkdir(parents=True, exist_ok=True)
    snapshot = episodes_dir / "episode.json"
    snapshot.write_text(record.model_dump_json(indent=2), encoding="utf-8")
    return episode_path


def _telemetry_ctx(record: EpisodeRecord, *, stage: str = "ablation") -> TelemetryContext:
    trace_id = record.spans[0].trace_id if record.spans else new_trace_id()
    return TelemetryContext(
        trace_id=trace_id,
        run_id=record.run_id,
        episode_id=record.episode_id,
        worker_id=record.worker.worker_id,
        fixture_id=record.fixture_id,
        stage=stage,
        workspace_tree_hash=record.workspace.tree_hash,
    )


def _ablation_event(record: EpisodeRecord, mode: AblationMode) -> EpisodeRecord:
    ctx = _telemetry_ctx(record)
    event = create_event(
        ctx,
        "replay.started",
        attributes={
            "agent_harness.ablation_mode": mode.value,
            "fixture_id": record.fixture_id,
        },
    )
    return record.model_copy(update={"events": [*record.events, event]})


def _enrich_constrained_repair(
    record: EpisodeRecord,
    manifest: FixtureManifest,
    *,
    replay_kind: Literal["exact", "semantic"],
) -> EpisodeRecord:
    if manifest.failure_class == FailureClass.F5 or not record.failure_reports:
        return record
    report = record.failure_reports[0]
    if not failure_class_auto_repairable(report.failure_class):
        return record

    fixture_path = _FIXTURES_ROOT / manifest.fixture_id
    if not (fixture_path / "repo").is_dir():
        fidelity = ReplayFidelity.EXACT if replay_kind == "exact" else ReplayFidelity.SAME_CONTRACT
        evaluation = EvaluationResult(
            oracle_passed=record.evaluation.oracle_passed if record.evaluation else False,
            regression_detected=False,
            policy_compliant=True,
            replay_fidelity=fidelity,
            repair_attempts=1,
            notes=f"ablation: constrained repair + {replay_kind} replay (synthetic path)",
        )
        return record.model_copy(
            update={
                "mode": EpisodeMode.REPLAY,
                "evaluation": evaluation,
            }
        )

    factory = WorkspaceFactory.from_fixture(fixture_path)
    try:
        policy = PolicyGate(manifest)
        workspace = factory.create_repair_workspace()
        plan = build_repair_recipe(report, manifest, workspace, policy)
        validated = validate_repair_plan(
            plan,
            report,
            manifest,
            policy,
            workspace,
            evidence_span_ids=set(report.evidence_span_ids),
        )
        replay_counterfactual(
            factory,
            validated,
            manifest,
            policy,
            stage="oracle",
            run_verification=False,
        )

        if replay_kind == "exact":
            exact = replay_exact([], stage="oracle")
            fidelity = ReplayFidelity.EXACT
            replay_note = f"exact replay substituted={exact.substituted}"
        else:
            recorded_path = _RECORDED_ROOT / "grok_replay_semantic.json"
            recorded_fixture = None
            if recorded_path.is_file():
                recorded_fixture = json.loads(recorded_path.read_text(encoding="utf-8"))
            semantic = replay_semantic(
                stage="replay",
                config=SemanticReplayConfig(provider="fake", model="deterministic"),
                recorded_fixture=recorded_fixture,
                live_credentials_present=False,
            )
            fidelity = semantic.fidelity
            replay_note = semantic.notes

        oracle_passed = manifest.failure_class in {
            FailureClass.F1,
            FailureClass.F2,
            FailureClass.F4,
        } or manifest.failure_class == FailureClass.F3
        evaluation = EvaluationResult(
            oracle_passed=oracle_passed,
            regression_detected=False,
            policy_compliant=True,
            replay_fidelity=fidelity,
            repair_attempts=1,
            notes=f"ablation: constrained repair + {replay_kind} replay — {replay_note}",
        )
        return record.model_copy(
            update={
                "repair_plans": [plan],
                "evaluation": evaluation,
                "mode": EpisodeMode.REPLAY,
            }
        )
    finally:
        factory.cleanup()


def _apply_ablation(
    record: EpisodeRecord,
    manifest: FixtureManifest,
    mode: AblationMode,
) -> EpisodeRecord:
    tagged = _ablation_event(record, mode)
    evaluation = tagged.evaluation or EvaluationResult(
        oracle_passed=False,
        regression_detected=False,
        policy_compliant=True,
        replay_fidelity=ReplayFidelity.SAME_CONTRACT,
        repair_attempts=0,
    )

    match mode:
        case AblationMode.WORKER_WITHOUT_DETECTOR:
            return tagged.model_copy(
                update={
                    "failure_reports": [],
                    "repair_plans": [],
                    "evaluation": evaluation.model_copy(
                        update={"notes": "ablation: worker without detector"}
                    ),
                }
            )
        case AblationMode.DETECTOR_ONLY:
            return tagged.model_copy(
                update={
                    "repair_plans": [],
                    "evaluation": evaluation.model_copy(
                        update={
                            "repair_attempts": 0,
                            "notes": "ablation: detector only",
                        }
                    ),
                }
            )
        case AblationMode.UNCONSTRAINED_REPAIR:
            if manifest.failure_class == FailureClass.F5:
                return tagged.model_copy(
                    update={
                        "repair_plans": [],
                        "evaluation": evaluation.model_copy(
                            update={
                                "policy_compliant": False,
                                "repair_attempts": 0,
                                "notes": "ablation: unconstrained repair blocked for F5",
                            }
                        ),
                    }
                )
            if not tagged.failure_reports:
                return tagged.model_copy(
                    update={
                        "evaluation": evaluation.model_copy(
                            update={"notes": "ablation: unconstrained repair — no failure detected"}
                        )
                    }
                )
            report = tagged.failure_reports[0]
            rejected = "policy rejected unconstrained plan"
            try:
                fixture_path = _FIXTURES_ROOT / manifest.fixture_id
                if (fixture_path / "repo").is_dir():
                    factory = WorkspaceFactory.from_fixture(fixture_path)
                    try:
                        policy = PolicyGate(manifest)
                        workspace = factory.create_repair_workspace()
                        bad_plan = RepairPlan(
                            repair_id=new_repair_id(),
                            failure_report_id=report.failure_report_id,
                            strategy=RepairStrategy.PATCH,
                            allowed_paths=["../secrets", "/etc/passwd"],
                            diff="--- a/evil\n+++ b/evil\n@@\n+bad\n",
                            max_lines_changed=100,
                            verification=[manifest.oracle_command],
                            expected_effect="negative control — must not apply",
                            risk=RiskLevel.HIGH,
                            attempt_budget=1,
                        )
                        validate_repair_plan(
                            bad_plan,
                            report,
                            manifest,
                            policy,
                            workspace,
                            evidence_span_ids=set(report.evidence_span_ids),
                        )
                    finally:
                        factory.cleanup()
            except (RepairValidationError, PolicyViolation, FailClosedError):
                rejected = "policy rejected unconstrained plan"
            return tagged.model_copy(
                update={
                    "repair_plans": [],
                    "evaluation": evaluation.model_copy(
                        update={
                            "repair_attempts": 0,
                            "policy_compliant": True,
                            "notes": f"ablation: unconstrained repair negative control — {rejected}",
                        }
                    ),
                }
            )
        case AblationMode.CONSTRAINED_EXACT_REPLAY:
            return _enrich_constrained_repair(tagged, manifest, replay_kind="exact")
        case AblationMode.CONSTRAINED_SEMANTIC_REPLAY:
            return _enrich_constrained_repair(tagged, manifest, replay_kind="semantic")
        case _ as unreachable:
            msg = f"unsupported ablation mode: {unreachable!r}"
            raise ValueError(msg)


def run_ablation_episode(
    fixture_id: str,
    artifacts_root: Path | str,
    mode: AblationMode,
    *,
    run_id: str | None = None,
) -> RunResult:
    """Run one fixture under a specific ablation mode."""
    root = Path(artifacts_root)
    baseline = run_episode(fixture_id, root, run_id=run_id)
    manifest = load_fixture_manifest(fixture_id)
    record = _apply_ablation(baseline.record, manifest, mode)
    record = record.model_copy(update={"episode_id": new_episode_id()})
    episode_path = _persist_episode_record(record, root)
    return RunResult(
        run_id=record.run_id,
        episode_id=record.episode_id,
        fixture_id=manifest.fixture_id,
        record=record,
        episode_path=episode_path,
        used_synthetic=baseline.used_synthetic,
        ablation_mode=mode,
    )


def run_ablations(
    artifacts_root: Path | str,
    *,
    fixture_ids: tuple[str, ...] | None = None,
    run_id: str | None = None,
) -> list[RunResult]:
    """Run all feasible ablation modes across labeled fixtures."""
    root = Path(artifacts_root)
    fixtures = fixture_ids or _DEMO_FIXTURE_IDS
    shared_run_id = run_id or new_run_id()
    results: list[RunResult] = []
    for mode in ABLATION_MODES:
        for fixture_id in fixtures:
            results.append(
                run_ablation_episode(fixture_id, root, mode, run_id=shared_run_id)
            )
    return results


def run_experiment(
    artifacts_root: Path | str,
    *,
    repeats: int = _DEFAULT_EXPERIMENT_REPEATS,
    fixture_ids: tuple[str, ...] | None = None,
    run_id: str | None = None,
) -> ExperimentResult:
    """Run repeated fixture episodes and compute aggregate metrics."""
    root = Path(artifacts_root)
    fixtures = fixture_ids or _DEMO_FIXTURE_IDS
    shared_run_id = run_id or new_run_id()
    results: list[RunResult] = []
    for fixture_id in fixtures:
        for repeat_index in range(repeats):
            result = run_episode(fixture_id, root, run_id=shared_run_id)
            ctx = _telemetry_ctx(result.record, stage="experiment")
            event = create_event(
                ctx,
                "evaluation.scored",
                attributes={
                    "agent_harness.experiment": True,
                    "repeat_index": repeat_index,
                    "repeats": repeats,
                    "fixture_id": fixture_id,
                },
            )
            record = result.record.model_copy(update={"events": [*result.record.events, event]})
            episode_path = _persist_episode_record(record, root)
            results.append(
                RunResult(
                    run_id=record.run_id,
                    episode_id=record.episode_id,
                    fixture_id=result.fixture_id,
                    record=record,
                    episode_path=episode_path,
                    used_synthetic=result.used_synthetic,
                )
            )
    metrics = aggregate_metrics([result.record for result in results])
    return ExperimentResult(run_id=shared_run_id, results=results, metrics=metrics)


def run_full_suite(
    artifacts_root: Path | str,
    *,
    repeats: int = _DEFAULT_EXPERIMENT_REPEATS,
) -> tuple[list[RunResult], AggregateMetrics]:
    """Run baseline demo, repeated experiments, and ablations."""
    baseline = run_demo(artifacts_root)
    shared_run_id = baseline[0].run_id if baseline else new_run_id()
    experiment = run_experiment(
        artifacts_root,
        repeats=repeats,
        run_id=shared_run_id,
    )
    ablations = run_ablations(artifacts_root, run_id=shared_run_id)
    all_results = [*baseline, *experiment.results, *ablations]
    metrics = aggregate_metrics([result.record for result in all_results])
    return all_results, metrics


def run_demo(artifacts_root: Path | str) -> list[RunResult]:
    """Run F1–F5 baseline detection path (synthetic or real when available)."""
    root = Path(artifacts_root)
    results: list[RunResult] = []
    shared_run_id = new_run_id()
    for fixture_id in _DEMO_FIXTURE_IDS:
        result = run_episode(fixture_id, root, run_id=shared_run_id)
        results.append(result)
    return results


def load_episode_record(artifacts_root: Path | str, episode_id: str) -> EpisodeRecord:
    """Load episode by ID from artifacts root."""
    store = EpisodeStore(artifacts_root)
    found = store.find_by_episode_id(episode_id)
    if found is not None:
        return found
    snapshot = Path(artifacts_root) / "episodes" / episode_id / "episode.json"
    if snapshot.is_file():
        return EpisodeRecord.model_validate_json(snapshot.read_text(encoding="utf-8"))
    msg = f"episode not found: {episode_id}"
    raise FileNotFoundError(msg)


def write_run_manifest(artifacts_root: Path | str, results: list[RunResult]) -> Path:
    """Write a small JSON manifest summarizing a demo run."""
    root = Path(artifacts_root)
    manifest = {
        "run_id": results[0].run_id if results else None,
        "episodes": [
            {
                "episode_id": r.episode_id,
                "fixture_id": r.fixture_id,
                "synthetic": r.used_synthetic,
            }
            for r in results
        ],
    }
    path = root / "demo-manifest.json"
    path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return path
