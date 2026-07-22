"""Harness ↔ adapter integration tests (ADP-003/006/007/011, RPL-001)."""

from __future__ import annotations

from pathlib import Path

import pytest

from vulcan_continuum.adapters import (
    AdapterMode,
    AdapterRegistry,
    ExactReplayTransportError,
    FixtureStore,
    InMemoryProviderTransport,
    InteractionStatus,
    LiveAdapterSession,
    ProviderFailoverError,
    RecordedAdapterSession,
    SimulatedAdapterSession,
    SimulatedResponseBank,
    extract_provider_metadata,
    load_example_manifest,
    parse_capability_manifest,
)
from vulcan_continuum.harness import (
    ContinuumTrialHarness,
    TrialHarnessError,
    plan_provider_failover,
)
from vulcan_continuum.outcomes import OutcomeKind
from vulcan_continuum.replay import ExactReplayEngine, ForbiddenProviderCallError
from vulcan_continuum.replay.exact import CAPTURED_RESPONSE_EVENT_TYPE
from vulcan_continuum.run_kinds import RunKind
from vulcan_continuum.runtime import IsolationTier, TaskRiskProfile
from vulcan_continuum.trial_intent import TrialIdRegistry, TrialIntent


def _intent(**overrides: object) -> TrialIntent:
    base = {
        "trial_id": "trial-adapter-wire-001",
        "population": "adapter-wire",
        "task_description": "adapter harness integration",
        "run_kind": RunKind.EXECUTABLE,
        "environment": "test",
        "oracle_id": "stub-oracle",
        "policy_version": "pol-stub",
        "analysis_plan_id": "plan-stub",
    }
    base.update(overrides)
    return TrialIntent(**base)


def _register_harness(tmp_path: Path) -> ContinuumTrialHarness:
    harness = ContinuumTrialHarness.register(
        intent=_intent(),
        registry=TrialIdRegistry(),
        run_id="run-adapter-wire-001",
        bundle_dir=tmp_path / "bundle",
        risk_profile=TaskRiskProfile.TRUSTED_LOW,
        isolation_tier=IsolationTier.CONTAINER,
        require_registry=False,
    )
    return harness


def test_bind_live_adapter_surfaces_adapter_mode_on_trial_results(tmp_path: Path) -> None:
    harness = _register_harness(tmp_path)
    harness.start()
    transport = InMemoryProviderTransport(
        responder=lambda _req: {"text": "ok", "provenance": "live_provider"}
    )
    session = LiveAdapterSession(session_id="live-1", transport=transport)
    harness.bind_adapter_session(session)

    result = harness.invoke_adapter({"prompt": "hi"})

    assert result.mode is AdapterMode.LIVE
    assert result.to_result_card()["ADAPTER_MODE"] == "live"
    assert len(harness.interaction_results) == 1
    assert harness.trial_result_cards[0]["ADAPTER_MODE"] == "live"
    assert harness.trial_result_cards[0]["event_type"] == "adapter.interaction"


def test_bind_recorded_adapter_surfaces_recorded_mode(tmp_path: Path) -> None:
    harness = _register_harness(tmp_path)
    harness.start()
    store = FixtureStore(fixtures={"ep1": {"text": "fixture"}})
    session = RecordedAdapterSession(session_id="rec-1", fixture_store=store)
    harness.bind_adapter_session(session)

    result = harness.invoke_adapter(fixture_name="ep1")

    assert result.mode is AdapterMode.RECORDED
    assert harness.trial_result_cards[-1]["ADAPTER_MODE"] == "recorded"


def test_capture_and_exact_replay_re_emits_without_transport(tmp_path: Path) -> None:
    harness = _register_harness(tmp_path)
    harness.start()
    transport = InMemoryProviderTransport(
        responder=lambda _req: {
            "text": "live-response",
            "provenance": "live_provider",
            "provider": "fake",
            "model": "deterministic",
        }
    )
    session = LiveAdapterSession(session_id="live-replay", transport=transport)
    harness.bind_adapter_session(session)

    harness.capture_provider_response(
        provider="fake",
        model="deterministic",
        response={"text": "captured-1"},
    )
    harness.capture_provider_response(
        provider="fake",
        model="deterministic",
        response={"text": "captured-2"},
    )

    handle = harness.begin_exact_replay()
    assert handle.mode is AdapterMode.REPLAY_EMULATED
    assert transport.open_count == 0
    assert not transport.is_open

    replay_result = harness.run_exact_replay()
    assert replay_result.captured_count == 2
    assert replay_result.mode == "exact"
    assert transport.open_count == 0

    replay_cards = [c for c in harness.trial_result_cards if c.get("status") == "re_emitted"]
    assert len(replay_cards) == 2
    assert all(c["ADAPTER_MODE"] == "replay_emulated" for c in replay_cards)


def test_exact_replay_refuses_live_invoke(tmp_path: Path) -> None:
    harness = _register_harness(tmp_path)
    harness.start()
    transport = InMemoryProviderTransport(
        responder=lambda _req: {"text": "nope", "provenance": "live_provider"}
    )
    session = LiveAdapterSession(session_id="live-blocked", transport=transport)
    harness.bind_adapter_session(session)
    harness.capture_provider_response(
        provider="fake",
        model="m1",
        response={"text": "captured"},
    )
    harness.begin_exact_replay()

    with pytest.raises(ExactReplayTransportError, match="exact replay is active"):
        harness.invoke_adapter({"prompt": "blocked"})


def test_exact_replay_engine_forbidden_callback(tmp_path: Path) -> None:
    harness = _register_harness(tmp_path)
    harness.start()
    transport = InMemoryProviderTransport()
    session = LiveAdapterSession(session_id="live-cb", transport=transport)
    harness.bind_adapter_session(session)
    harness.capture_provider_response(
        provider="fake",
        model="m1",
        response={"text": "captured"},
    )
    harness.begin_exact_replay()

    engine = ExactReplayEngine()
    with pytest.raises(ForbiddenProviderCallError, match="forbids new model/provider calls"):
        engine.forbidden_provider_callback(provider="live", model="grok")


def test_invoke_without_bound_session_fails_closed(tmp_path: Path) -> None:
    harness = _register_harness(tmp_path)
    harness.start()
    with pytest.raises(TrialHarnessError, match="not bound"):
        harness.invoke_adapter({"prompt": "x"})


def test_provider_metadata_preserved_on_interaction_result(tmp_path: Path) -> None:
    harness = _register_harness(tmp_path)
    harness.start()
    transport = InMemoryProviderTransport(
        responder=lambda _req: {
            "text": "ok",
            "provenance": "live_provider",
            "request_id": "req-abc",
            "response_id": "resp-xyz",
            "usage": {"input_tokens": 10, "output_tokens": 5},
            "timing": {"latency_ms": 42},
        }
    )
    session = LiveAdapterSession(session_id="meta-1", transport=transport)
    harness.bind_adapter_session(session)

    result = harness.invoke_adapter({"prompt": "meta"})

    assert result.provider_request_id == "req-abc"
    assert result.provider_response_id == "resp-xyz"
    assert result.usage_metadata == {"input_tokens": 10, "output_tokens": 5}
    assert result.timing_metadata == {"latency_ms": 42}
    card = result.to_result_card()
    assert card["provider_request_id"] == "req-abc"
    assert card["usage_metadata"]["input_tokens"] == 10


def test_extract_provider_metadata_helper() -> None:
    meta = extract_provider_metadata(
        {
            "request_id": "r1",
            "response_id": "s1",
            "usage": {"tokens": 3},
            "timing": {"latency_ms": 1},
        }
    )
    assert meta.provider_request_id == "r1"
    assert meta.provider_response_id == "s1"
    assert meta.usage_metadata == {"tokens": 3}
    assert meta.timing_metadata == {"latency_ms": 1}


def test_cross_provider_failover_creates_new_branch() -> None:
    decision = plan_provider_failover(
        current_branch_id="branch-alpha",
        from_provider="openai",
        to_provider="anthropic",
        reason="rate limit exhausted",
    )
    assert decision.prior_branch_id == "branch-alpha"
    assert decision.new_treatment_branch_id != "branch-alpha"
    assert "failover:anthropic" in decision.new_treatment_branch_id


def test_cross_provider_failover_refuses_silent_continuation() -> None:
    with pytest.raises(ProviderFailoverError, match="silently continue"):
        plan_provider_failover(
            current_branch_id="branch-alpha",
            from_provider="openai",
            to_provider="anthropic",
            reason="provider down",
            silent_continuation=True,
        )


def test_captured_response_events_written_to_evidence(tmp_path: Path) -> None:
    harness = _register_harness(tmp_path)
    harness.start()
    harness.capture_provider_response(
        provider="fake",
        model="m1",
        response={"text": "stored"},
    )
    assert harness.evidence_log is not None
    captured = [
        r
        for r in harness.evidence_log.records
        if r.envelope.event_type == CAPTURED_RESPONSE_EVENT_TYPE
    ]
    assert len(captured) == 1
    assert captured[0].envelope.payload["response"]["text"] == "stored"


def test_auto_capture_on_live_invoke(tmp_path: Path) -> None:
    harness = _register_harness(tmp_path)
    harness.start()
    transport = InMemoryProviderTransport(
        responder=lambda _req: {
            "text": "auto",
            "provenance": "live_provider",
            "provider": "fake",
            "model": "auto-model",
        }
    )
    session = LiveAdapterSession(session_id="auto-cap", transport=transport)
    harness.bind_adapter_session(session)

    result = harness.invoke_adapter({"prompt": "x"}, auto_capture=True)
    assert result.status is InteractionStatus.SUCCESS

    assert harness.evidence_log is not None
    captured = [
        r
        for r in harness.evidence_log.records
        if r.envelope.event_type == CAPTURED_RESPONSE_EVENT_TYPE
    ]
    assert len(captured) == 1
    assert captured[0].envelope.payload["response"]["text"] == "auto"


def test_harness_apply_provider_failover_creates_new_branch(tmp_path: Path) -> None:
    harness = _register_harness(tmp_path)
    harness.start()
    prior = harness.treatment_branch_id
    assert prior == "trial-adapter-wire-001"

    decision = harness.apply_provider_failover(
        from_provider="openai",
        to_provider="anthropic",
        reason="rate limit exhausted",
    )

    assert decision.prior_branch_id == prior
    assert decision.new_treatment_branch_id != prior
    assert harness.treatment_branch_id == decision.new_treatment_branch_id
    assert len(harness.failover_history) == 1
    assert harness.evidence_log is not None
    events = [
        r
        for r in harness.evidence_log.records
        if r.envelope.event_type == "adapter.provider.failover"
    ]
    assert len(events) == 1
    assert events[0].envelope.payload["silent_continuation"] is False


def test_harness_failover_refuses_silent_continuation(tmp_path: Path) -> None:
    harness = _register_harness(tmp_path)
    harness.start()
    with pytest.raises(ProviderFailoverError, match="silently continue"):
        harness.apply_provider_failover(
            from_provider="openai",
            to_provider="anthropic",
            reason="down",
            silent_continuation=True,
        )
    assert harness.treatment_branch_id == "trial-adapter-wire-001"
    assert harness.failover_history == ()


def test_harness_refuses_same_branch_continuation_helper(tmp_path: Path) -> None:
    harness = _register_harness(tmp_path)
    harness.start()
    harness.apply_provider_failover(
        from_provider="a",
        to_provider="b",
        reason="switch",
    )
    with pytest.raises(ProviderFailoverError, match="same treatment branch"):
        harness.continue_same_branch_after_failover()


def test_bind_requires_registry_by_default(tmp_path: Path) -> None:
    harness = ContinuumTrialHarness.register(
        intent=_intent(),
        registry=TrialIdRegistry(),
        run_id="run-registry-required",
        bundle_dir=tmp_path / "bundle-reg",
        risk_profile=TaskRiskProfile.TRUSTED_LOW,
        isolation_tier=IsolationTier.CONTAINER,
    )
    harness.start()
    session = SimulatedAdapterSession(
        session_id="no-reg",
        response_bank=SimulatedResponseBank(scripts={"ok": {"text": "x"}}),
    )
    with pytest.raises(TrialHarnessError, match="adapter registry is required"):
        harness.bind_adapter_session(session)

    harness.allow_bind_without_registry_for_unit_tests_only()
    harness.bind_adapter_session(session)
    result = harness.invoke_adapter(script_key="ok")
    assert result.mode is AdapterMode.SIMULATED


def test_registry_enforced_bind_and_invoke(tmp_path: Path) -> None:
    harness = _register_harness(tmp_path)
    harness.start()
    registry = AdapterRegistry()
    manifest = parse_capability_manifest(
        {
            "schema": "vulcan_continuum.adapter_capability_manifest.v1",
            "adapter_id": "wire_sim",
            "adapter_version": "0.0.1",
            "supports_live": False,
            "supports_recorded": False,
            "supports_simulated": True,
            "observability_coverage": {
                "provider_request_response": False,
                "usage_and_timing": False,
                "tool_calls": False,
                "streaming_partials": False,
                "capture_gaps_declared": True,
            },
            "cancellation": {"supported": False, "semantics": "n/a"},
            "tool_semantics": {"supported": False, "visibility": "none"},
            "identity_support": {
                "workload_identity": False,
                "remote_execution_identity": False,
            },
            "model_version_visibility": {
                "requested_model_recorded": False,
                "resolved_model_visible": False,
                "alias_probe_required": False,
            },
            "known_gaps": ["sim only"],
        }
    )
    registry.register(manifest)
    harness.attach_adapter_registry(registry)
    harness._require_registry = True

    with pytest.raises(TrialHarnessError, match="not registered"):
        harness.bind_adapter_session(
            SimulatedAdapterSession(
                session_id="unreg",
                response_bank=SimulatedResponseBank(scripts={"ok": {"text": "x"}}),
            ),
            adapter_id="missing",
        )

    bank = SimulatedResponseBank(scripts={"ok": {"text": "sim-wire"}})
    session = SimulatedAdapterSession(
        session_id="reg-sim",
        response_bank=bank,
        manifest=manifest,
    )
    harness.bind_adapter_session(session)
    result = harness.invoke_adapter(script_key="ok")
    assert result.mode is AdapterMode.SIMULATED
    assert harness.trial_result_cards[-1]["ADAPTER_MODE"] == "simulated"


def test_registry_refuses_live_session_when_manifest_blocks_live(tmp_path: Path) -> None:
    harness = _register_harness(tmp_path)
    harness.start()
    registry = AdapterRegistry()
    registry.register(load_example_manifest("grok_supervisor"))
    harness.attach_adapter_registry(registry)
    transport = InMemoryProviderTransport(
        responder=lambda _req: {"text": "nope", "provenance": "live_provider"}
    )
    with pytest.raises(TrialHarnessError, match="does not declare support"):
        harness.bind_adapter_session(
            LiveAdapterSession(session_id="blocked-live", transport=transport),
            adapter_id="grok_supervisor",
        )


def test_close_live_transport_and_begin_exact_replay_handoff(tmp_path: Path) -> None:
    harness = _register_harness(tmp_path)
    harness.start()
    transport = InMemoryProviderTransport(
        responder=lambda _req: {
            "text": "live",
            "provenance": "live_provider",
            "provider": "fake",
            "model": "m1",
        }
    )
    session = LiveAdapterSession(session_id="handoff", transport=transport)
    harness.bind_adapter_session(session)
    harness.invoke_adapter({"prompt": "x"}, auto_capture=True)
    assert transport.is_open

    handle = harness.close_live_transport_and_begin_exact_replay()
    assert handle.mode is AdapterMode.REPLAY_EMULATED
    assert not transport.is_open
    replay = harness.run_exact_replay()
    assert replay.captured_count == 1
    assert transport.open_count == 1  # opened once for live invoke; never reopened
