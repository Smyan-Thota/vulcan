"""Adapter registry and SimulatedAdapterSession tests (ADP-001/002/003 spirit)."""

from __future__ import annotations

import pytest

from vulcan_continuum.adapters import (
    FIXTURE_PROVENANCE_MARKER,
    SIMULATED_PROVENANCE_MARKER,
    AdapterIntegrityError,
    AdapterMode,
    AdapterRegistry,
    AdapterRegistryError,
    FixtureStore,
    InMemoryProviderTransport,
    InteractionStatus,
    LiveAdapterSession,
    SimulatedAdapterSession,
    SimulatedResponseBank,
    load_example_manifest,
    parse_capability_manifest,
)


def _manifest_payload(**overrides: object) -> dict[str, object]:
    base: dict[str, object] = {
        "schema": "vulcan_continuum.adapter_capability_manifest.v1",
        "adapter_id": "sim_test_adapter",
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
        "cancellation": {
            "supported": False,
            "semantics": "simulated path has no provider cancel",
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
            "requested_model_recorded": False,
            "resolved_model_visible": False,
            "alias_probe_required": False,
        },
        "known_gaps": ["simulated-only stub"],
    }
    base.update(overrides)
    return base


def test_simulated_session_never_opens_live_transport() -> None:
    bank = SimulatedResponseBank(scripts={"ok": {"text": "sim"}})
    session = SimulatedAdapterSession(session_id="sim-1", response_bank=bank)
    transport = InMemoryProviderTransport(
        responder=lambda _req: {"text": "live", "provenance": "live_provider"}
    )
    session.bind_transport_for_tests_only(transport)

    result = session.invoke({"prompt": "x"}, script_key="ok")

    assert result.mode is AdapterMode.SIMULATED
    assert result.mode_label == "ADAPTER_MODE=simulated"
    assert result.to_result_card()["ADAPTER_MODE"] == "simulated"
    assert result.payload is not None
    assert result.payload["provenance"] == SIMULATED_PROVENANCE_MARKER
    assert transport.open_count == 0
    assert not transport.is_open
    assert "no_live_transport" in result.audit


def test_simulated_session_never_loads_recorded_fixtures() -> None:
    bank = SimulatedResponseBank(scripts={"ok": {"text": "sim"}})
    session = SimulatedAdapterSession(session_id="sim-2", response_bank=bank)
    store = FixtureStore(fixtures={"ep1": {"text": "recorded"}})
    session.bind_fixture_store_for_tests_only(store)

    result = session.invoke(script_key="ok")

    assert result.mode is AdapterMode.SIMULATED
    assert store.load_count == 0
    assert "no_fixture_fallback" in result.audit
    assert result.payload is not None
    assert result.payload["provenance"] != FIXTURE_PROVENANCE_MARKER


def test_simulated_distinct_from_live_and_recorded() -> None:
    bank = SimulatedResponseBank(scripts={"a": {"text": "sim"}})
    sim = SimulatedAdapterSession(session_id="s", response_bank=bank)
    live = LiveAdapterSession(
        session_id="l",
        transport=InMemoryProviderTransport(
            responder=lambda _req: {"text": "live", "provenance": "live_provider"}
        ),
    )
    assert sim.mode is AdapterMode.SIMULATED
    assert live.mode is AdapterMode.LIVE
    assert sim.mode is not live.mode
    assert sim.invoke(script_key="a").mode_label != live.invoke({"p": 1}).mode_label


def test_simulated_rejects_fixture_payloads_in_bank() -> None:
    bank = SimulatedResponseBank(
        scripts={"bad": {"text": "x", "provenance": FIXTURE_PROVENANCE_MARKER}}
    )
    session = SimulatedAdapterSession(session_id="sim-bad", response_bank=bank)
    with pytest.raises(AdapterIntegrityError, match="recorded fixtures"):
        session.invoke(script_key="bad")


def test_simulated_rejects_transport_at_construction() -> None:
    bank = SimulatedResponseBank()
    transport = InMemoryProviderTransport()
    with pytest.raises(AdapterIntegrityError, match="ProviderTransport"):
        SimulatedAdapterSession(
            session_id="bad",
            response_bank=bank,
            _transport=transport,
        )


def test_simulated_rejects_fixture_store_at_construction() -> None:
    with pytest.raises(AdapterIntegrityError, match="FixtureStore"):
        SimulatedAdapterSession(
            session_id="bad",
            response_bank=SimulatedResponseBank(),
            _fixture_store=FixtureStore(),
        )


def test_registry_requires_valid_manifest() -> None:
    registry = AdapterRegistry()
    with pytest.raises(AdapterRegistryError, match="invalid capability manifest"):
        registry.register_payload({"adapter_id": "incomplete"})


def test_registry_refuses_unregistered_adapter() -> None:
    registry = AdapterRegistry()
    with pytest.raises(AdapterRegistryError, match="not registered"):
        registry.require_registered("missing_adapter")


def test_registry_refuses_mode_contradiction() -> None:
    registry = AdapterRegistry()
    manifest = parse_capability_manifest(_manifest_payload(supports_simulated=True, supports_live=False))
    registry.register(manifest)
    with pytest.raises(AdapterRegistryError, match="does not declare support"):
        registry.assert_mode_compatible("sim_test_adapter", AdapterMode.LIVE)


def test_registry_allows_matching_simulated_mode() -> None:
    registry = AdapterRegistry()
    manifest = parse_capability_manifest(_manifest_payload())
    registry.register(manifest)
    assert registry.assert_bind_allowed("sim_test_adapter", AdapterMode.SIMULATED) is manifest


def test_registry_refuses_duplicate_and_no_modes() -> None:
    registry = AdapterRegistry()
    manifest = parse_capability_manifest(_manifest_payload())
    registry.register(manifest)
    with pytest.raises(AdapterRegistryError, match="already registered"):
        registry.register(manifest)
    with pytest.raises(AdapterRegistryError, match="at least one supported mode"):
        registry.register(
            parse_capability_manifest(
                _manifest_payload(
                    adapter_id="empty_modes",
                    supports_live=False,
                    supports_recorded=False,
                    supports_simulated=False,
                )
            )
        )


def test_example_manifests_register_and_block_live_bind() -> None:
    registry = AdapterRegistry()
    grok = load_example_manifest("grok_supervisor")
    registry.register(grok)
    assert "grok_supervisor" in registry
    with pytest.raises(AdapterRegistryError, match="does not declare support"):
        registry.assert_bind_allowed("grok_supervisor", AdapterMode.LIVE)
    registry.assert_bind_allowed("grok_supervisor", AdapterMode.SIMULATED)
    registry.assert_bind_allowed("grok_supervisor", AdapterMode.RECORDED)


def test_simulated_success_status() -> None:
    bank = SimulatedResponseBank(scripts={"ok": {"events": [1, 2]}})
    session = SimulatedAdapterSession(session_id="sim-ok", response_bank=bank)
    result = session.invoke(script_key="ok")
    assert result.status is InteractionStatus.SUCCESS
    assert bank.resolve_count == 1
    assert bank.resolved_keys == ["ok"]
