"""ADP-009/010 wired into live and simulated invoke paths."""

from __future__ import annotations

import pytest

from vulcan_continuum.adapters import (
    AliasDefaultProbeStub,
    FixtureStore,
    InMemoryProviderTransport,
    InteractionStatus,
    LiveAdapterSession,
    ModelAliasFingerprint,
    SimulatedAdapterSession,
    SimulatedResponseBank,
    ToolProtocolAuthStub,
)


def _fp(alias: str = "grok-4.5", resolved: str = "grok-4.5-20250701", **kw: object):
    return ModelAliasFingerprint(
        requested_alias=alias,
        resolved_model_id=resolved,
        provider_defaults=kw,
    )


def _live_session(**kwargs: object) -> LiveAdapterSession:
    transport = InMemoryProviderTransport(
        responder=lambda _req: {"text": "ok", "request_id": "req-1"},
    )
    return LiveAdapterSession(session_id="live-1", transport=transport, **kwargs)


def _sim_session(**kwargs: object) -> SimulatedAdapterSession:
    bank = SimulatedResponseBank(scripts={"s1": {"text": "sim"}})
    return SimulatedAdapterSession(
        session_id="sim-1",
        response_bank=bank,
        **kwargs,
    )


def test_live_invoke_passes_with_valid_probe_and_allowed_tools() -> None:
    probe = AliasDefaultProbeStub(adapter_id="live-1")
    probe.record_baseline(_fp(temperature=0.0))
    tool_auth = ToolProtocolAuthStub.from_lists(protocol_allow=["read_file"])
    session = _live_session(alias_probe=probe, tool_auth=tool_auth)

    result = session.invoke(
        {
            "model": "grok-4.5",
            "resolved_model_id": "grok-4.5-20250701",
            "parameters": {"temperature": 0.0},
            "tools": [{"function": {"name": "read_file"}}],
            "treatment_branch_id": "branch-a",
        }
    )

    assert result.status is InteractionStatus.SUCCESS
    assert "invoke_gates_passed" in result.audit
    assert "adp010_allow" in result.audit
    assert session.treatment_branch_id == "branch-a"
    assert session.transport.invoke_count == 1


def test_live_invoke_refuses_invalidated_probe() -> None:
    probe = AliasDefaultProbeStub(adapter_id="live-1")
    probe.record_baseline(_fp())
    probe.probe(_fp(alias="other-alias"))
    session = _live_session(alias_probe=probe, treatment_branch_id="branch-a")

    result = session.invoke(
        {
            "model": "grok-4.5",
            "resolved_model_id": "grok-4.5-20250701",
            "treatment_branch_id": "branch-a",
        }
    )

    assert result.status is InteractionStatus.FAILED
    assert "invoke_refused_adp009" in result.audit
    assert "adp009_refuse_invalidated" in result.audit
    assert session.transport.invoke_count == 0


def test_live_invoke_refuses_alias_drift_without_new_branch() -> None:
    probe = AliasDefaultProbeStub(adapter_id="live-1")
    probe.record_baseline(_fp(alias="grok-4.5"))
    session = _live_session(
        alias_probe=probe,
        treatment_branch_id="branch-a",
    )

    result = session.invoke(
        {
            "model": "grok-latest",
            "resolved_model_id": "grok-4.5-20250701",
            "treatment_branch_id": "branch-a",
        }
    )

    assert result.status is InteractionStatus.FAILED
    assert "adp009_refuse_alias_drift_without_new_branch" in result.audit
    assert session.transport.invoke_count == 0


def test_live_invoke_allows_alias_drift_with_new_treatment_branch() -> None:
    probe = AliasDefaultProbeStub(adapter_id="live-1")
    probe.record_baseline(_fp(alias="grok-4.5"))
    session = _live_session(
        alias_probe=probe,
        treatment_branch_id="branch-a",
    )

    result = session.invoke(
        {
            "model": "grok-latest",
            "resolved_model_id": "grok-4.5-20250701",
            "treatment_branch_id": "branch-b",
        }
    )

    assert result.status is InteractionStatus.SUCCESS
    assert "adp009_allow_new_treatment_branch" in result.audit
    assert session.treatment_branch_id == "branch-b"


def test_live_invoke_refuses_denied_tool_platform_stricter() -> None:
    probe = AliasDefaultProbeStub(adapter_id="live-1")
    probe.record_baseline(_fp())
    tool_auth = ToolProtocolAuthStub.from_lists(
        protocol_allow=["shell_exec"],
        platform_deny=["shell_exec"],
    )
    session = _live_session(alias_probe=probe, tool_auth=tool_auth)

    result = session.invoke(
        {
            "model": "grok-4.5",
            "resolved_model_id": "grok-4.5-20250701",
            "tool_calls": [{"function": {"name": "shell_exec"}}],
            "treatment_branch_id": "branch-a",
        }
    )

    assert result.status is InteractionStatus.FAILED
    assert "invoke_refused_adp010" in result.audit
    assert "adp010_deny_platform_stricter" in result.audit
    assert session.transport.invoke_count == 0


def test_live_invoke_never_loads_fixtures_on_gate_refusal() -> None:
    probe = AliasDefaultProbeStub(adapter_id="live-1")
    probe.record_baseline(_fp())
    store = FixtureStore(fixtures={"fallback": {"text": "fixture"}})
    session = _live_session(alias_probe=probe, treatment_branch_id="branch-a")
    session.bind_fixture_store_for_tests_only(store)

    result = session.invoke(
        {
            "model": "grok-4.5",
            "resolved_model_id": "other",
            "treatment_branch_id": "branch-a",
        }
    )

    assert result.status is InteractionStatus.FAILED
    assert store.load_count == 0


def test_simulated_invoke_wires_tool_auth_gate() -> None:
    tool_auth = ToolProtocolAuthStub.from_lists(protocol_allow=["read_file"])
    session = _sim_session(tool_auth=tool_auth)

    denied = session.invoke(
        {"tool_calls": [{"function": {"name": "unknown_tool"}}]},
        script_key="s1",
    )
    assert denied.status is InteractionStatus.FAILED
    assert "adp010_deny_unknown_tool" in denied.audit

    allowed = session.invoke(
        {"tools": [{"name": "read_file"}]},
        script_key="s1",
    )
    assert allowed.status is InteractionStatus.SUCCESS
    assert "adp010_allow_all_tools" in allowed.audit
