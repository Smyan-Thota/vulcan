"""RPL-004 fork base state and RPL-008 nondeterminism declaration stubs."""

from __future__ import annotations

import pytest

from vulcan_continuum.replay import (
    ForkReplayError,
    NondeterminismDisposition,
    NondeterminismEntry,
    NondeterminismError,
    NondeterminismSource,
    content_address_base_state,
    create_fork_record,
    declare_nondeterminism,
    require_fork_base_state,
    require_nondeterminism_declared,
)


def test_rpl004_fork_requires_content_addressed_base_state() -> None:
    with pytest.raises(ForkReplayError, match="RPL-004") as exc:
        require_fork_base_state(
            base_state=None,
            parent_run_id="run-parent",
            parent_trial_id="trial-parent",
        )
    assert exc.value.reason == "missing_base_state"

    base = {"files": {"main.py": "print(1)"}, "env": "test"}
    fork_base = require_fork_base_state(
        base_state=base,
        parent_run_id="run-parent",
        parent_trial_id="trial-parent",
    )
    assert fork_base.base_state_digest == content_address_base_state(base)


def test_rpl004_fork_records_divergent_inputs() -> None:
    record = create_fork_record(
        fork_run_id="run-fork-1",
        base_state={"checkpoint": "abc"},
        parent_run_id="run-parent",
        parent_trial_id="trial-parent",
        initial_divergent_inputs=({"prompt": "variant-a"},),
    )
    assert record.base.base_state_digest
    assert len(record.divergent_inputs) == 1
    assert "rpl004_fork_created" in record.audit


def test_rpl008_requires_nondeterminism_declaration() -> None:
    with pytest.raises(NondeterminismError, match="RPL-008") as exc:
        require_nondeterminism_declared(None)
    assert exc.value.reason == "missing_declaration"

    declaration = declare_nondeterminism(
        "run-semantic-1",
        entries=(
            NondeterminismEntry(
                source=NondeterminismSource.MODEL_SAMPLING,
                disposition=NondeterminismDisposition.DECLARED,
            ),
            NondeterminismEntry(
                source=NondeterminismSource.PROVIDER_STATE,
                disposition=NondeterminismDisposition.MEASURED,
            ),
        ),
    )
    payload = require_nondeterminism_declared(declaration)
    assert payload["requirement_id"] == "RPL-008"
    assert payload["dispositions"]["model_sampling"] == "declared"


def test_rpl008_refuses_unhandled_sources() -> None:
    declaration = declare_nondeterminism(
        "run-bad",
        entries=(
            NondeterminismEntry(
                source=NondeterminismSource.MODEL_SAMPLING,
                disposition=NondeterminismDisposition.UNHANDLED,
            ),
            NondeterminismEntry(
                source=NondeterminismSource.PROVIDER_STATE,
                disposition=NondeterminismDisposition.DECLARED,
            ),
        ),
    )
    with pytest.raises(NondeterminismError, match="RPL-008") as exc:
        require_nondeterminism_declared(declaration)
    assert exc.value.reason == "unhandled_sources"
