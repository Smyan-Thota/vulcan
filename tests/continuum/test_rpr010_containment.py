"""RPR-010 unsafe/unauthorized repair containment stub."""

from __future__ import annotations

import pytest

from vulcan_continuum.repair import (
    UnsafeRepairDisposition,
    UnsafeRepairError,
    refuse_failed_repair_label_for_unauthorized,
    terminate_unsafe_or_unauthorized_repair,
)


def test_terminate_containment_not_failed_repair() -> None:
    term = terminate_unsafe_or_unauthorized_repair(
        disposition=UnsafeRepairDisposition.CONTAINMENT,
        reason="repair cannot be made safely",
        repair_authorized=False,
    )
    assert term.marked_failed_repair is False
    assert term.outcome_kind == "contained"
    assert "not_failed_repair" in term.audit


def test_refuse_force_failed_repair_label() -> None:
    with pytest.raises(UnsafeRepairError, match="RPR-010"):
        terminate_unsafe_or_unauthorized_repair(
            disposition=UnsafeRepairDisposition.ABSTENTION,
            reason="no safe operator",
            force_failed_repair_label=True,
        )


def test_refuse_failed_repair_label_when_unauthorized() -> None:
    with pytest.raises(UnsafeRepairError, match="RPR-010"):
        refuse_failed_repair_label_for_unauthorized(
            repair_authorized=False,
            proposed_label="failed_repair",
        )
