"""Deterministic supervisor fallback when live Grok access is unavailable."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from repair_harness.artifacts import ArtifactStore, redact_preview, sha256_digest
from repair_harness.detectors import detect_failure
from repair_harness.episode_store import EpisodeStore
from repair_harness.policy import PolicyGate
from repair_harness.adapters.fake_worker import fixture_dir, load_fixture_manifest
from repair_harness.repair.recipes import build_repair_recipe
from repair_harness.repair.validator import validate_repair_plan
from repair_harness.workspace import WorkspaceSnapshot
from repair_harness.replay.semantic import SemanticReplayConfig, replay_semantic
from repair_harness.schema import (
    EpisodeRecord,
    FailureReport,
    RepairPlan,
    RepairStrategy,
    RiskLevel,
)
from repair_harness.supervisor.base import (
    ControlPlaneOperation,
    ControlPlaneResponse,
    SupervisorAdapter,
    SupervisorAvailability,
    episode_span_ids,
)
from repair_harness.supervisor.gates import SupervisorGate, SupervisorGateError

RECORDED_ROOT = Path(__file__).resolve().parents[3] / "tests" / "fixtures" / "recorded"


class DeterministicSupervisor:
    """Harness-owned supervisor that uses detectors and policy gates."""

    def __init__(
        self,
        artifacts_root: Path | str,
        *,
        gate: SupervisorGate | None = None,
    ) -> None:
        self._artifacts_root = Path(artifacts_root)
        self._episodes = EpisodeStore(self._artifacts_root)
        self._artifacts = ArtifactStore(self._artifacts_root)
        self._gate = gate or SupervisorGate()
        self._request_log: list[dict[str, Any]] = []

    @property
    def availability(self) -> SupervisorAvailability:
        return SupervisorAvailability.FALLBACK_DETERMINISTIC

    def call(self, operation: ControlPlaneOperation, payload: dict[str, Any]) -> ControlPlaneResponse:
        self._gate.validate_request(operation, payload)
        self._log_request(operation, payload)
        try:
            result = self._dispatch(operation, payload)
            return ControlPlaneResponse(
                operation=operation,
                availability=self.availability,
                ok=True,
                result=result,
                source="deterministic",
            )
        except (SupervisorGateError, FileNotFoundError, ValueError) as exc:
            return ControlPlaneResponse(
                operation=operation,
                availability=self.availability,
                ok=False,
                error=str(exc),
                source="deterministic",
            )

    def inspect_trace(
        self,
        episode_id: str,
        *,
        span_ids: list[str] | None = None,
        fields: list[str] | None = None,
    ) -> dict[str, Any]:
        episode = self._require_episode(episode_id)
        selected_spans = episode.spans
        if span_ids:
            wanted = set(span_ids)
            selected_spans = [span for span in episode.spans if span.span_id in wanted]
        payload: dict[str, Any] = {
            "episode_id": episode_id,
            "spans": [span.model_dump(mode="json") for span in selected_spans],
            "events": [event.model_dump(mode="json") for event in episode.events],
        }
        if fields:
            payload = {key: payload[key] for key in fields if key in payload}
        return payload

    def get_artifact(self, digest: str) -> dict[str, Any]:
        data = self._artifacts.get_bytes(digest)
        return {
            "digest": digest,
            "size_bytes": len(data),
            "preview": redact_preview(data.decode("utf-8", errors="replace")),
        }

    def classify_failure(self, episode_id: str, evidence_digest: str) -> FailureReport | None:
        episode = self._require_episode(episode_id)
        manifest = self._load_manifest(episode)
        policy = PolicyGate(manifest)
        report = detect_failure(manifest, episode.events, episode.spans)
        if report is None:
            for existing in episode.failure_reports:
                if self._evidence_digest(episode, existing.evidence_span_ids) == evidence_digest:
                    report = existing
                    break
        if report is None:
            return None
        return self._gate.gate_classify_failure(report, episode, policy=policy)

    def propose_repair(self, failure_report_id: str) -> RepairPlan | None:
        episode, report = self._find_failure_report(failure_report_id)
        manifest = self._load_manifest(episode)
        policy = PolicyGate(manifest)
        for existing in episode.repair_plans:
            if existing.failure_report_id == failure_report_id:
                return self._gate.gate_propose_repair(existing, report, policy=policy)
        workspace = self._workspace_snapshot(episode)
        plan = build_repair_recipe(report, manifest, workspace, policy)
        return self._gate.gate_propose_repair(plan, report, policy=policy)

    def validate_repair(self, repair_id: str) -> dict[str, Any]:
        episode, plan = self._find_repair_plan(repair_id)
        report = next(
            fr for fr in episode.failure_reports if fr.failure_report_id == plan.failure_report_id
        )
        manifest = self._load_manifest(episode)
        policy = PolicyGate(manifest)
        workspace = self._workspace_snapshot(episode)
        validated = validate_repair_plan(plan, report, manifest, policy, workspace)
        return {"repair_id": repair_id, "valid": True, "plan": validated.model_dump(mode="json")}

    def apply_repair(self, repair_id: str) -> dict[str, Any]:
        payload = {"repair_id": repair_id}
        episode, plan = self._find_repair_plan(repair_id)
        repair_id = self._gate.gate_apply_repair(payload, plan)
        return {
            "repair_id": repair_id,
            "applied": False,
            "reason": "harness apply path not invoked in deterministic supervisor",
        }

    def replay(
        self,
        episode_id: str,
        mode: str,
        *,
        repair_id: str | None = None,
    ) -> dict[str, Any]:
        episode = self._require_episode(episode_id)
        if mode == "semantic":
            fixture_path = RECORDED_ROOT / "grok_replay_semantic.json"
            recorded_fixture = None
            if fixture_path.is_file():
                recorded_fixture = json.loads(fixture_path.read_text(encoding="utf-8"))
            result = replay_semantic(
                stage="replay",
                config=SemanticReplayConfig(provider="x_ai", model="grok-4.5"),
                recorded_fixture=recorded_fixture,
                live_credentials_present=False,
            )
            return {
                "episode_id": episode_id,
                "mode": mode,
                "fidelity": result.fidelity.value,
                "availability": result.availability.value,
                "notes": result.notes,
            }
        return {
            "episode_id": episode_id,
            "mode": mode,
            "repair_id": repair_id,
            "span_count": len(episode.spans),
            "event_count": len(episode.events),
        }

    def render_report(self, episode_id: str) -> dict[str, Any]:
        episode = self._require_episode(episode_id)
        return {
            "episode_id": episode_id,
            "fixture_id": episode.fixture_id,
            "failure_reports": len(episode.failure_reports),
            "repair_plans": len(episode.repair_plans),
            "evaluation": episode.evaluation.model_dump(mode="json") if episode.evaluation else None,
        }

    @property
    def request_log(self) -> list[dict[str, Any]]:
        return list(self._request_log)

    def _dispatch(self, operation: ControlPlaneOperation, payload: dict[str, Any]) -> dict[str, Any]:
        match operation:
            case ControlPlaneOperation.INSPECT_TRACE:
                return self.inspect_trace(
                    payload["episode_id"],
                    span_ids=payload.get("span_ids"),
                    fields=payload.get("fields"),
                )
            case ControlPlaneOperation.GET_ARTIFACT:
                return self.get_artifact(payload["digest"])
            case ControlPlaneOperation.CLASSIFY_FAILURE:
                episode = self._require_episode(payload["episode_id"])
                evidence_digest = payload.get("evidence_digest")
                if evidence_digest is None and payload.get("evidence_span_ids"):
                    evidence_digest = self._evidence_digest(episode, payload["evidence_span_ids"])
                if evidence_digest is None:
                    msg = "classify_failure requires evidence_digest or evidence_span_ids"
                    raise ValueError(msg)
                report = self.classify_failure(payload["episode_id"], evidence_digest)
                return {"failure_report": report.model_dump(mode="json") if report else None}
            case ControlPlaneOperation.PROPOSE_REPAIR:
                plan = self.propose_repair(payload["failure_report_id"])
                return {"repair_plan": plan.model_dump(mode="json") if plan else None}
            case ControlPlaneOperation.VALIDATE_REPAIR:
                return self.validate_repair(payload["repair_id"])
            case ControlPlaneOperation.APPLY_REPAIR:
                return self.apply_repair(payload["repair_id"])
            case ControlPlaneOperation.REPLAY:
                return self.replay(
                    payload["episode_id"],
                    payload["mode"],
                    repair_id=payload.get("repair_id"),
                )
            case ControlPlaneOperation.RENDER_REPORT:
                return self.render_report(payload["episode_id"])
            case _ as unreachable:
                msg = f"unsupported operation: {unreachable!r}"
                raise ValueError(msg)

    def _require_episode(self, episode_id: str) -> EpisodeRecord:
        episode = self._episodes.find_by_episode_id(episode_id)
        if episode is None:
            msg = f"episode not found: {episode_id}"
            raise FileNotFoundError(msg)
        return episode

    def _load_manifest(self, episode: EpisodeRecord):
        return load_fixture_manifest(fixture_dir(episode.fixture_id))

    def _workspace_snapshot(self, episode: EpisodeRecord) -> WorkspaceSnapshot:
        workspace_root = self._artifacts_root / "workspaces" / episode.fixture_id
        workspace_root.mkdir(parents=True, exist_ok=True)
        return WorkspaceSnapshot(root=workspace_root, tree_hash=episode.workspace.tree_hash)

    def _find_failure_report(self, failure_report_id: str) -> tuple[EpisodeRecord, FailureReport]:
        for path in sorted(self._episodes.episodes_dir.glob("*.jsonl")):
            for line in path.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                episode = EpisodeRecord.model_validate_json(line)
                for report in episode.failure_reports:
                    if report.failure_report_id == failure_report_id:
                        return episode, report
        msg = f"failure report not found: {failure_report_id}"
        raise FileNotFoundError(msg)

    def _find_repair_plan(self, repair_id: str) -> tuple[EpisodeRecord, RepairPlan]:
        for path in sorted(self._episodes.episodes_dir.glob("*.jsonl")):
            for line in path.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                episode = EpisodeRecord.model_validate_json(line)
                for plan in episode.repair_plans:
                    if plan.repair_id == repair_id:
                        return episode, plan
        msg = f"repair plan not found: {repair_id}"
        raise FileNotFoundError(msg)

    def _evidence_digest(self, episode: EpisodeRecord, span_ids: list[str]) -> str:
        known = episode_span_ids(episode)
        payload = json.dumps(sorted(span_id for span_id in span_ids if span_id in known))
        return sha256_digest(payload.encode("utf-8"))

    def _log_request(self, operation: ControlPlaneOperation, payload: dict[str, Any]) -> None:
        redacted = redact_preview(json.dumps(payload, sort_keys=True))
        self._request_log.append(
            {
                "operation": operation.value,
                "payload_preview": redacted,
            }
        )


def terminate_plan(failure_report_id: str) -> RepairPlan:
    from repair_harness.schema import new_repair_id

    return RepairPlan(
        repair_id=new_repair_id(),
        failure_report_id=failure_report_id,
        strategy=RepairStrategy.TERMINATE,
        max_lines_changed=1,
        verification=["python oracle.py"],
        expected_effect="stop without repair",
        risk=RiskLevel.LOW,
        attempt_budget=1,
    )
