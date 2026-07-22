"""Exact replay fail-closed tests (RPL-001/002/003/009)."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import pytest

from vulcan_continuum.evidence.bundle import BundleManifest
from vulcan_continuum.evidence.envelope import EventEnvelope
from vulcan_continuum.evidence.log import EvidenceLog
from vulcan_continuum.replay import (
    CAPTURED_RESPONSE_EVENT_TYPE,
    EvidenceInvalid,
    ExactReplayEngine,
    ForbiddenProviderCallError,
    ReplayError,
    ReplayMode,
    SemanticReplay,
    assert_exact_mode,
)
from vulcan_continuum.replay.exact import load_bundle_for_replay


def _captured_envelope(
    *,
    sequence_no: int,
    provider: str = "fake",
    model: str = "deterministic",
    response: dict[str, object] | None = None,
) -> EventEnvelope:
    return EventEnvelope.create(
        trial_id="trial_alpha",
        run_id="run_001",
        trace_id="a" * 32,
        actor="adapter.fake",
        event_type=CAPTURED_RESPONSE_EVENT_TYPE,
        wall_time=datetime(2026, 1, 1, tzinfo=timezone.utc),
        monotonic_seq=sequence_no,
        payload={
            "sequence_no": sequence_no,
            "provider": provider,
            "model": model,
            "response": response or {"text": f"recorded-{sequence_no}"},
        },
    )


def _seal_bundle(
    bundle_dir: Path,
    envelopes: list[EventEnvelope],
) -> tuple[BundleManifest, EvidenceLog]:
    log_path = bundle_dir / "evidence.jsonl"
    log = EvidenceLog(log_path)
    for envelope in envelopes:
        log.append(envelope)
    manifest = BundleManifest.from_evidence_log(
        log,
        trial_id="trial_alpha",
        run_id="run_001",
        created_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
    ).seal()
    manifest.save(bundle_dir)
    return manifest, log


def test_exact_replay_happy_path_from_sealed_bundle(tmp_path: Path) -> None:
    bundle_dir = tmp_path / "bundle"
    bundle_dir.mkdir()
    manifest, _log = _seal_bundle(
        bundle_dir,
        [
            _captured_envelope(sequence_no=1),
            _captured_envelope(sequence_no=2, response={"text": "second"}),
        ],
    )

    engine = ExactReplayEngine()
    result = engine.replay(bundle_dir)

    assert result.mode == "exact"
    assert result.captured_count == 2
    assert len(result.re_emitted) == 2
    assert result.re_emitted[0]["response"]["text"] == "recorded-1"
    assert result.re_emitted[1]["response"]["text"] == "second"
    assert result.trial_id == manifest.trial_id
    assert engine.mode is ReplayMode.EXACT


def test_exact_replay_accepts_manifest_log_pair(tmp_path: Path) -> None:
    bundle_dir = tmp_path / "bundle"
    bundle_dir.mkdir()
    manifest, log = _seal_bundle(bundle_dir, [_captured_envelope(sequence_no=1)])

    result = ExactReplayEngine().replay((manifest, log))
    assert result.mode == "exact"
    assert result.captured_count == 1


def test_empty_log_rejected(tmp_path: Path) -> None:
    log_path = tmp_path / "empty.jsonl"
    log_path.write_text("", encoding="utf-8")
    log = EvidenceLog(log_path)

    with pytest.raises(EvidenceInvalid, match="empty evidence log"):
        ExactReplayEngine().replay(log)


def test_truncated_log_rejected(tmp_path: Path) -> None:
    bundle_dir = tmp_path / "bundle"
    bundle_dir.mkdir()
    manifest, log = _seal_bundle(
        bundle_dir,
        [_captured_envelope(sequence_no=1), _captured_envelope(sequence_no=2)],
    )
    log_path = bundle_dir / manifest.evidence_log_relpath
    lines = log_path.read_text(encoding="utf-8").splitlines()
    log_path.write_text(lines[0] + "\n", encoding="utf-8")
    truncated_log = EvidenceLog(log_path)

    with pytest.raises(EvidenceInvalid, match="truncated evidence log"):
        ExactReplayEngine().replay((manifest, truncated_log))


def test_missing_captured_artifacts_rejected(tmp_path: Path) -> None:
    bundle_dir = tmp_path / "bundle"
    bundle_dir.mkdir()
    manifest, log = _seal_bundle(
        bundle_dir,
        [
            EventEnvelope.create(
                trial_id="trial_alpha",
                run_id="run_001",
                trace_id="a" * 32,
                actor="harness.worker",
                event_type="tool.request",
                wall_time=datetime(2026, 1, 1, tzinfo=timezone.utc),
                monotonic_seq=1,
                payload={"tool": "read_file"},
            ),
        ],
    )

    with pytest.raises(ReplayError, match="captured provider responses"):
        ExactReplayEngine().replay((manifest, log))


def test_incomplete_captured_payload_rejected(tmp_path: Path) -> None:
    bundle_dir = tmp_path / "bundle"
    bundle_dir.mkdir()
    manifest, log = _seal_bundle(
        bundle_dir,
        [
            EventEnvelope.create(
                trial_id="trial_alpha",
                run_id="run_001",
                trace_id="a" * 32,
                actor="adapter.fake",
                event_type=CAPTURED_RESPONSE_EVENT_TYPE,
                wall_time=datetime(2026, 1, 1, tzinfo=timezone.utc),
                monotonic_seq=1,
                payload={"sequence_no": 1, "provider": "fake"},
            ),
        ],
    )

    with pytest.raises(ReplayError, match="incomplete captured provider response"):
        ExactReplayEngine().replay((manifest, log))


def test_forbidden_provider_callback_raises() -> None:
    engine = ExactReplayEngine()
    with pytest.raises(ForbiddenProviderCallError, match="forbids new model/provider calls"):
        engine.forbidden_provider_callback(provider="live", model="grok")


def test_exact_replay_rejects_provider_callback(tmp_path: Path) -> None:
    bundle_dir = tmp_path / "bundle"
    bundle_dir.mkdir()
    _seal_bundle(bundle_dir, [_captured_envelope(sequence_no=1)])

    def live_callback(**_kwargs: object) -> dict[str, str]:
        return {"text": "live"}

    with pytest.raises(ReplayError, match="does not accept provider_callback"):
        ExactReplayEngine().replay(bundle_dir, provider_callback=live_callback)


def test_semantic_replay_labeled_nondeterministic() -> None:
    semantic = SemanticReplay()
    result = semantic.replay(
        provider="x_ai",
        model="grok-4.5",
        prompt="retry stage",
        tools=("read_file",),
        environment={"tier": "sandbox"},
        sampling={"temperature": 0.2},
    )

    assert result.mode == "semantic"
    assert result.nondeterministic is True
    assert result.would_make_new_calls is True
    assert result.conditions is not None
    assert result.conditions.provider == "x_ai"
    assert "would make new provider calls" in result.notes[0]


def test_semantic_mode_cannot_be_cast_to_exact() -> None:
    with pytest.raises(TypeError, match="cannot be cast to exact"):
        assert_exact_mode(ReplayMode.SEMANTIC)

    result = SemanticReplay().replay(provider="fake", model="fake-0")
    with pytest.raises(TypeError, match="cannot be cast to exact"):
        result.as_exact()


def test_semantic_replay_result_mode_is_immutable() -> None:
    result = SemanticReplay().replay(provider="fake", model="fake-0")
    with pytest.raises((AttributeError, TypeError, ValueError)):
        result.mode = "exact"  # type: ignore[misc]


def test_load_bundle_for_replay(tmp_path: Path) -> None:
    bundle_dir = tmp_path / "bundle"
    bundle_dir.mkdir()
    _seal_bundle(bundle_dir, [_captured_envelope(sequence_no=1)])

    manifest, log = load_bundle_for_replay(bundle_dir)
    assert manifest.trial_id == "trial_alpha"
    assert len(log.records) == 1
