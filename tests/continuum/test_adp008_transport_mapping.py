"""Natural ProviderTransportError → ADP-008 condition mapping."""

from __future__ import annotations

import pytest

from vulcan_continuum.adapters import (
    AdapterConditionKind,
    AdapterMode,
    FixtureStore,
    InMemoryProviderTransport,
    InteractionStatus,
    LiveAdapterSession,
    ProviderFailureKind,
    ProviderTransportError,
    resolve_adp008_from_transport,
)
from vulcan_continuum.outcomes import OutcomeKind


@pytest.mark.parametrize(
    "exc,expected_status,expected_outcome,audit_tag",
    [
        (
            ProviderTransportError.rate_limited("429"),
            InteractionStatus.INCONCLUSIVE,
            OutcomeKind.INCONCLUSIVE,
            "adp008_rate_limited",
        ),
        (
            ProviderTransportError.disconnected("conn reset"),
            InteractionStatus.FAILED,
            OutcomeKind.FAILED,
            "adp008_disconnect",
        ),
        (
            ProviderTransportError.cancelled("user cancel"),
            InteractionStatus.FAILED,
            OutcomeKind.CANCELLED,
            "adp008_cancellation",
        ),
        (
            ProviderTransportError.ambiguous_completion("200 empty"),
            InteractionStatus.INCONCLUSIVE,
            OutcomeKind.INCONCLUSIVE,
            "adp008_ambiguous_completion",
        ),
    ],
)
def test_natural_transport_errors_map_to_adp008(
    exc: ProviderTransportError,
    expected_status: InteractionStatus,
    expected_outcome: OutcomeKind,
    audit_tag: str,
) -> None:
    store = FixtureStore(fixtures={"ep1": {"text": "recorded"}})
    transport = InMemoryProviderTransport(fail_with=exc)
    session = LiveAdapterSession(session_id="nat-adp008", transport=transport)
    session.bind_fixture_store_for_tests_only(store)

    result = session.invoke({"prompt": "x"})

    assert result.mode is AdapterMode.LIVE
    assert result.status is expected_status
    assert result.outcome_kind is expected_outcome
    assert result.payload is None
    assert audit_tag in result.audit
    assert "adp008_explicit_terminal" in result.audit
    assert "no_fixture_fallback" in result.audit
    assert store.load_count == 0
    assert any("adp008_from_natural_transport" in n for n in result.notes)


def test_network_failure_kind_maps_to_disconnect_without_explicit_condition() -> None:
    transport = InMemoryProviderTransport(
        fail_with=ProviderTransportError("dns", kind=ProviderFailureKind.NETWORK)
    )
    session = LiveAdapterSession(session_id="net-map", transport=transport)
    result = session.invoke({"prompt": "x"})
    assert result.status is InteractionStatus.FAILED
    assert result.outcome_kind is OutcomeKind.FAILED
    assert "adp008_disconnect" in result.audit
    assert result.payload is None


def test_credential_failure_does_not_invent_adp008_condition() -> None:
    transport = InMemoryProviderTransport(
        fail_with=ProviderTransportError(
            "missing creds", kind=ProviderFailureKind.CREDENTIAL
        )
    )
    session = LiveAdapterSession(session_id="cred", transport=transport)
    result = session.invoke({"prompt": "x"})
    assert result.status is InteractionStatus.FAILED
    assert result.failure_kind is ProviderFailureKind.CREDENTIAL
    assert "adp008_explicit_terminal" not in result.audit
    assert "no_fixture_fallback" in result.audit


def test_oserror_maps_to_disconnect_adp008() -> None:
    class BoomTransport:
        is_open = False
        open_count = 0

        def open(self) -> None:
            self.is_open = True
            self.open_count += 1

        def close(self) -> None:
            self.is_open = False

        def invoke(self, _request: object) -> dict[str, object]:
            raise OSError("broken pipe")

    session = LiveAdapterSession(session_id="os-err", transport=BoomTransport())  # type: ignore[arg-type]
    result = session.invoke({"prompt": "x"})
    assert result.status is InteractionStatus.FAILED
    assert "adp008_disconnect" in result.audit
    assert result.payload is None


def test_resolve_adp008_from_transport_helper() -> None:
    assert (
        resolve_adp008_from_transport(
            condition_kind=AdapterConditionKind.RATE_LIMITED,
            failure_kind="provider",
        )
        is AdapterConditionKind.RATE_LIMITED
    )
    assert (
        resolve_adp008_from_transport(condition_kind=None, failure_kind="network")
        is AdapterConditionKind.DISCONNECT
    )
    assert (
        resolve_adp008_from_transport(condition_kind=None, failure_kind="credential")
        is None
    )
