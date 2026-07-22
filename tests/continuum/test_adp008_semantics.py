"""ADP-008 explicit adapter boundary semantics tests."""

from __future__ import annotations

import pytest

from vulcan_continuum.adapters import (
    ADP008_CONDITION_REQUEST_KEY,
    AdapterConditionKind,
    AdapterConditionTerminal,
    AdapterIntegrityError,
    AdapterMode,
    AdapterSemanticsStub,
    FixtureStore,
    InMemoryProviderTransport,
    InteractionStatus,
    LiveAdapterSession,
    SimulatedAdapterSession,
    SimulatedResponseBank,
    default_adp008_policies,
)
from vulcan_continuum.outcomes import OutcomeKind


@pytest.mark.parametrize(
    "kind,expected_status,expected_outcome",
    [
        (AdapterConditionKind.RATE_LIMITED, InteractionStatus.INCONCLUSIVE, OutcomeKind.INCONCLUSIVE),
        (AdapterConditionKind.RETRY_EXHAUSTED, InteractionStatus.FAILED, OutcomeKind.FAILED),
        (
            AdapterConditionKind.IDEMPOTENCY_CONFLICT,
            InteractionStatus.INCONCLUSIVE,
            OutcomeKind.INCONCLUSIVE,
        ),
        (AdapterConditionKind.PARTIAL_STREAM, InteractionStatus.INCONCLUSIVE, OutcomeKind.INCONCLUSIVE),
        (AdapterConditionKind.DISCONNECT, InteractionStatus.FAILED, OutcomeKind.FAILED),
        (AdapterConditionKind.CANCELLATION, InteractionStatus.FAILED, OutcomeKind.CANCELLED),
        (
            AdapterConditionKind.AMBIGUOUS_COMPLETION,
            InteractionStatus.INCONCLUSIVE,
            OutcomeKind.INCONCLUSIVE,
        ),
    ],
)
def test_live_adp008_conditions_are_explicit_failed_or_inconclusive(
    kind: AdapterConditionKind,
    expected_status: InteractionStatus,
    expected_outcome: OutcomeKind,
) -> None:
    transport = InMemoryProviderTransport(
        responder=lambda _req: {"text": "should-not-run", "provenance": "live_provider"}
    )
    session = LiveAdapterSession(session_id="live-adp008", transport=transport)
    session.bind_adp008_condition_for_tests_only(kind)

    result = session.invoke({"prompt": "x"})

    assert result.mode is AdapterMode.LIVE
    assert result.status is expected_status
    assert result.outcome_kind is expected_outcome
    assert result.payload is None
    assert "no_fixture_fallback" in result.audit
    assert "no_silent_success" in result.audit
    assert transport.invoke_count == 0


@pytest.mark.parametrize("kind", list(AdapterConditionKind))
def test_simulated_adp008_conditions_never_succeed_silently(
    kind: AdapterConditionKind,
) -> None:
    bank = SimulatedResponseBank(scripts={"ok": {"text": "sim"}})
    session = SimulatedAdapterSession(session_id="sim-adp008", response_bank=bank)
    session.bind_adp008_condition_for_tests_only(kind)

    result = session.invoke({"prompt": "x"}, script_key="ok")

    assert result.mode is AdapterMode.SIMULATED
    assert result.status in (InteractionStatus.FAILED, InteractionStatus.INCONCLUSIVE)
    assert result.payload is None
    assert bank.resolve_count == 0
    assert "adp008_explicit_terminal" in result.audit


def test_live_adp008_via_request_key_without_transport_call() -> None:
    transport = InMemoryProviderTransport(
        responder=lambda _req: {"text": "nope", "provenance": "live_provider"}
    )
    session = LiveAdapterSession(session_id="live-req", transport=transport)
    result = session.invoke(
        {
            "prompt": "x",
            ADP008_CONDITION_REQUEST_KEY: AdapterConditionKind.DISCONNECT.value,
        }
    )
    assert result.status is InteractionStatus.FAILED
    assert result.failure_kind is not None
    assert transport.invoke_count == 0


def test_live_adp008_does_not_load_fixtures_on_condition() -> None:
    store = FixtureStore(fixtures={"ep1": {"text": "recorded"}})
    transport = InMemoryProviderTransport()
    session = LiveAdapterSession(session_id="live-fix", transport=transport)
    session.bind_fixture_store_for_tests_only(store)
    session.bind_adp008_condition_for_tests_only(AdapterConditionKind.RATE_LIMITED)

    result = session.invoke({"prompt": "x"})

    assert result.status is InteractionStatus.INCONCLUSIVE
    assert store.load_count == 0


def test_default_adp008_policies_cover_all_kinds() -> None:
    policies = default_adp008_policies()
    assert set(policies) == set(AdapterConditionKind)
    for policy in policies.values():
        assert policy.terminal in (
            AdapterConditionTerminal.FAILED,
            AdapterConditionTerminal.INCONCLUSIVE,
        )
        assert policy.semantics_doc
        assert policy.audit_tag.startswith("adp008_")


def test_semantics_stub_manifest_is_machine_readable() -> None:
    stub = AdapterSemanticsStub()
    manifest = stub.to_manifest_dict()
    assert manifest["requirement_id"] == "ADP-008"
    assert len(manifest["policies"]) == len(AdapterConditionKind)


def test_simulated_adp008_refuses_open_transport() -> None:
    bank = SimulatedResponseBank(scripts={"ok": {"text": "sim"}})
    session = SimulatedAdapterSession(session_id="sim-open", response_bank=bank)
    transport = InMemoryProviderTransport()
    transport.open()
    session.bind_transport_for_tests_only(transport)
    session.bind_adp008_condition_for_tests_only(AdapterConditionKind.CANCELLATION)

    with pytest.raises(AdapterIntegrityError, match="open provider transport"):
        session.invoke(script_key="ok")

    assert bank.resolve_count == 0
