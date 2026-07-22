"""Continuum adapter layer tests (ADP-001..006, CLM-010 claim bridge)."""

from __future__ import annotations

from pathlib import Path

import pytest

from vulcan_continuum.adapters import (
    FIXTURE_PROVENANCE_MARKER,
    AdapterCapabilityError,
    AdapterClaimBridgeError,
    AdapterIntegrityError,
    AdapterMode,
    CapabilityManifest,
    ExactReplayTransportError,
    FixtureStore,
    InMemoryProviderTransport,
    InteractionStatus,
    LiveAdapterSession,
    ProviderFailureKind,
    ProviderTransportError,
    RecordedAdapterSession,
    emit_continuum_binary_claim_from_episode,
    format_adapter_mode_label,
    load_capability_manifest_schema,
    load_example_manifest,
    parse_capability_manifest,
    require_adapter_mode,
    validate_capability_manifest_payload,
)
from vulcan_continuum.claims import label_legacy_fixture_evidence
from vulcan_continuum.outcomes import OutcomeKind


def _minimal_manifest_payload(**overrides: object) -> dict[str, object]:
    base: dict[str, object] = {
        "schema": "vulcan_continuum.adapter_capability_manifest.v1",
        "adapter_id": "test_adapter",
        "adapter_version": "0.0.1",
        "supports_live": True,
        "supports_recorded": True,
        "supports_simulated": False,
        "observability_coverage": {
            "provider_request_response": True,
            "usage_and_timing": True,
            "tool_calls": False,
            "streaming_partials": False,
            "capture_gaps_declared": True,
        },
        "cancellation": {
            "supported": True,
            "semantics": "cancel propagates to provider within bound",
        },
        "tool_semantics": {
            "supported": False,
            "visibility": "none",
        },
        "identity_support": {
            "workload_identity": False,
            "remote_execution_identity": False,
        },
        "model_version_visibility": {
            "requested_model_recorded": True,
            "resolved_model_visible": False,
            "alias_probe_required": True,
        },
        "known_gaps": ["resolved model identity not visible"],
    }
    base.update(overrides)
    return base


# --- ADP-001/002: CapabilityManifest + JSON Schema ---


def test_capability_manifest_schema_loads() -> None:
    schema = load_capability_manifest_schema()
    assert schema["$id"] == "vulcan_continuum.adapters.capability_manifest.v1"


def test_capability_manifest_json_schema_validation_round_trip() -> None:
    payload = _minimal_manifest_payload()
    validate_capability_manifest_payload(payload)
    manifest = parse_capability_manifest(payload)
    assert isinstance(manifest, CapabilityManifest)
    assert manifest.adapter_id == "test_adapter"
    assert manifest.supports_live is True
    assert "resolved model identity not visible" in manifest.known_gaps


def test_capability_manifest_rejects_missing_known_gaps() -> None:
    payload = _minimal_manifest_payload()
    del payload["known_gaps"]
    with pytest.raises(AdapterCapabilityError, match="JSON Schema"):
        validate_capability_manifest_payload(payload)


def test_example_manifests_grok_and_composer_declare_live_blocked() -> None:
    grok = load_example_manifest("grok_supervisor")
    composer = load_example_manifest("composer_worker")
    assert grok.supports_live is False
    assert composer.supports_live is False
    assert grok.supports_recorded is True
    assert composer.supports_recorded is True
    assert grok.supports_simulated is True
    assert composer.supports_simulated is True
    assert any("live_blocked" in gap for gap in grok.known_gaps)
    assert any("live_blocked" in gap for gap in composer.known_gaps)
    # Must not wire secret env reads that print values.
    joined = " ".join(grok.known_gaps + composer.known_gaps).lower()
    assert "print" in joined or "secret broker" in joined
    assert "os.environ" not in joined


def test_example_manifest_files_exist_on_disk() -> None:
    root = Path(__file__).resolve().parents[2] / "src/vulcan_continuum/adapters/manifests"
    assert (root / "grok_supervisor.json").is_file()
    assert (root / "composer_worker.json").is_file()
    assert (root / "capability_manifest.schema.json").is_file()


# --- ADP-003: AdapterMode on every result ---


def test_adapter_mode_enum_values() -> None:
    assert AdapterMode.LIVE.value == "live"
    assert AdapterMode.RECORDED.value == "recorded"
    assert AdapterMode.SIMULATED.value == "simulated"
    assert AdapterMode.REPLAY_EMULATED.value == "replay_emulated"
    assert format_adapter_mode_label(AdapterMode.LIVE) == "ADAPTER_MODE=live"
    assert require_adapter_mode("recorded") is AdapterMode.RECORDED


def test_trial_interaction_result_requires_mode_and_labels_visually() -> None:
    transport = InMemoryProviderTransport(
        responder=lambda _req: {"text": "ok", "provenance": "live_provider"}
    )
    session = LiveAdapterSession(session_id="s1", transport=transport)
    result = session.invoke({"prompt": "hi"})
    assert result.mode is AdapterMode.LIVE
    assert result.mode_label == "ADAPTER_MODE=live"
    card = result.to_result_card()
    assert card["ADAPTER_MODE"] == "live"
    assert card["mode_label"].startswith("ADAPTER_MODE=")


# --- ADP-004/005: no silent fallback ---


def test_live_credential_failure_does_not_load_fixtures() -> None:
    store = FixtureStore(fixtures={"ep1": {"text": "recorded"}})
    transport = InMemoryProviderTransport(
        fail_with=ProviderTransportError("missing creds", kind=ProviderFailureKind.CREDENTIAL)
    )
    session = LiveAdapterSession(session_id="live-cred", transport=transport)
    session.bind_fixture_store_for_tests_only(store)

    result = session.invoke({"prompt": "x"})

    assert result.mode is AdapterMode.LIVE
    assert result.status is InteractionStatus.FAILED
    assert result.failure_kind is ProviderFailureKind.CREDENTIAL
    assert result.outcome_kind is OutcomeKind.FAILED
    assert store.load_count == 0
    assert "no_fixture_fallback" in result.audit


def test_live_network_failure_is_failed_not_recorded() -> None:
    transport = InMemoryProviderTransport(
        fail_with=ProviderTransportError("dns", kind=ProviderFailureKind.NETWORK)
    )
    session = LiveAdapterSession(session_id="live-net", transport=transport)
    result = session.invoke({"prompt": "x"})
    assert result.status is InteractionStatus.FAILED
    assert result.mode is AdapterMode.LIVE
    assert result.payload is None


def test_live_provider_failure_is_inconclusive_not_fixture() -> None:
    store = FixtureStore(fixtures={"ep1": {"text": "recorded"}})
    transport = InMemoryProviderTransport(
        fail_with=ProviderTransportError("500", kind=ProviderFailureKind.PROVIDER)
    )
    session = LiveAdapterSession(session_id="live-prov", transport=transport)
    session.bind_fixture_store_for_tests_only(store)
    result = session.invoke({"prompt": "x"})
    assert result.status is InteractionStatus.INCONCLUSIVE
    assert result.outcome_kind is OutcomeKind.INCONCLUSIVE
    assert store.load_count == 0


def test_accidental_fixture_return_in_live_raises_integrity_error() -> None:
    transport = InMemoryProviderTransport(
        responder=lambda _req: {
            "text": "oops",
            "provenance": FIXTURE_PROVENANCE_MARKER,
            "fixture_name": "ep1",
        }
    )
    session = LiveAdapterSession(session_id="live-bad", transport=transport)
    with pytest.raises(AdapterIntegrityError, match="recorded fixtures"):
        session.invoke({"prompt": "x"})


def test_live_session_rejects_fixture_store_at_construction() -> None:
    transport = InMemoryProviderTransport()
    store = FixtureStore()
    with pytest.raises(AdapterIntegrityError, match="FixtureStore"):
        LiveAdapterSession(
            session_id="bad",
            transport=transport,
            _fixture_store=store,
        )


def test_degrade_to_recorded_is_explicit_and_auditable() -> None:
    transport = InMemoryProviderTransport(
        responder=lambda _req: {"text": "live", "provenance": "live_provider"}
    )
    live = LiveAdapterSession(session_id="live-deg", transport=transport)
    store = FixtureStore(fixtures={"ep1": {"text": "from-fixture"}})

    with pytest.raises(AdapterIntegrityError, match="non-empty reason"):
        live.degrade_to_recorded("  ", fixture_store=store)

    recorded = live.degrade_to_recorded("credential revoked; operator chose recorded", fixture_store=store)
    assert isinstance(recorded, RecordedAdapterSession)
    assert recorded.mode is AdapterMode.RECORDED
    assert live.degradation_audit[0].reason.startswith("credential revoked")
    assert live.degradation_audit[0].from_mode == "live"
    assert live.degradation_audit[0].to_mode == "recorded"

    result = recorded.invoke(fixture_name="ep1")
    assert result.mode is AdapterMode.RECORDED
    assert result.mode_label == "ADAPTER_MODE=recorded"
    assert result.payload is not None
    assert result.payload["provenance"] == FIXTURE_PROVENANCE_MARKER
    assert "explicit_degrade_to_recorded" in result.audit
    assert store.load_count == 1


def test_recorded_session_loads_fixtures_intentionally() -> None:
    store = FixtureStore(fixtures={"scenario_a": {"events": [1]}})
    session = RecordedAdapterSession(session_id="rec", fixture_store=store)
    result = session.invoke(fixture_name="scenario_a")
    assert result.status is InteractionStatus.SUCCESS
    assert result.mode is AdapterMode.RECORDED
    assert store.loaded_names == ["scenario_a"]


# --- ADP-006: exact replay ≠ new calls ---


def test_begin_exact_replay_refuses_if_would_open_transport() -> None:
    transport = InMemoryProviderTransport()
    session = LiveAdapterSession(session_id="replay", transport=transport)
    with pytest.raises(ExactReplayTransportError, match="would open provider transport"):
        session.begin_exact_replay(open_provider_transport=True)


def test_begin_exact_replay_refuses_when_transport_already_open() -> None:
    transport = InMemoryProviderTransport()
    transport.open()
    session = LiveAdapterSession(session_id="replay-open", transport=transport)
    with pytest.raises(ExactReplayTransportError, match="already open"):
        session.begin_exact_replay()


def test_begin_exact_replay_forbids_subsequent_provider_invoke() -> None:
    transport = InMemoryProviderTransport(
        responder=lambda _req: {"text": "nope", "provenance": "live_provider"}
    )
    session = LiveAdapterSession(session_id="replay-ok", transport=transport)
    handle = session.begin_exact_replay()
    assert handle.mode is AdapterMode.REPLAY_EMULATED
    with pytest.raises(ExactReplayTransportError, match="must not open"):
        handle.invoke_provider({"prompt": "x"})
    with pytest.raises(ExactReplayTransportError, match="exact replay is active"):
        session.invoke({"prompt": "x"})


# --- Claim bridge / CLM-010 ---


def test_claim_bridge_refuses_pass_without_clm010() -> None:
    episode = {"fixture_id": "f3_test_failure", "harness": "legacy-v0.1", "score": 1}
    with pytest.raises(AdapterClaimBridgeError, match="CLM-010"):
        emit_continuum_binary_claim_from_episode(
            episode,
            label="PASS",
            predicates=["fixture_oracle"],
            evidence_links=["episode://f3"],
        )


def test_claim_bridge_allows_pass_with_clm010_label() -> None:
    episode = label_legacy_fixture_evidence(
        {"fixture_id": "f3_test_failure", "harness": "legacy-v0.1"},
        fixture_id="f3_test_failure",
    )
    emitted = emit_continuum_binary_claim_from_episode(
        episode,
        label="PASS",
        predicates=["legacy_fixture_oracle"],
        evidence_links=["episode://f3"],
    )
    assert emitted["label"] == "PASS"
    assert emitted["legacy_claim_id"] == "CLM-010-legacy-v0.1"
    assert emitted["live_agent_effectiveness"] is False
    assert emitted["provenance_class"] == "legacy_synthetic"


def test_claim_bridge_non_pass_without_clm010_ok() -> None:
    episode = {"fixture_id": "f1", "harness": "legacy-v0.1"}
    emitted = emit_continuum_binary_claim_from_episode(episode, label="FAIL")
    assert emitted["label"] == "FAIL"
