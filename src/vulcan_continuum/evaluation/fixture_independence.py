"""Refuse counting deterministic fixture repeats as independent trials (EVL-005)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Sequence

EVL005_REQUIREMENT_ID = "EVL-005"


class FixtureIndependenceError(ValueError):
    """Raised when fixture repeats are treated as independent (fail closed)."""

    def __init__(self, message: str, *, reason: str) -> None:
        super().__init__(message)
        self.reason = reason
        self.requirement_id = EVL005_REQUIREMENT_ID


@dataclass(frozen=True)
class FixtureTrialRecord:
    """One observed trial execution keyed by fixture identity."""

    trial_id: str
    fixture_id: str
    deterministic_repeat: bool = False
    seed: str | None = None


def refuse_deterministic_fixture_repeats_as_independent(
    records: Sequence[FixtureTrialRecord] | None,
) -> None:
    """EVL-005: fail closed when deterministic repeats inflate independent trial counts."""
    if records is None:
        raise FixtureIndependenceError(
            "EVL-005 requires fixture trial records",
            reason="missing_records",
        )
    if not records:
        raise FixtureIndependenceError(
            "EVL-005 fixture trial records must be non-empty",
            reason="empty_records",
        )
    by_fixture: dict[str, list[FixtureTrialRecord]] = {}
    for record in records:
        if not record.fixture_id.strip():
            raise FixtureIndependenceError(
                "EVL-005 fixture_id is required",
                reason="missing_fixture_id",
            )
        if not record.trial_id.strip():
            raise FixtureIndependenceError(
                "EVL-005 trial_id is required",
                reason="missing_trial_id",
            )
        by_fixture.setdefault(record.fixture_id, []).append(record)

    for fixture_id, group in by_fixture.items():
        deterministic = [r for r in group if r.deterministic_repeat]
        if len(deterministic) > 1:
            raise FixtureIndependenceError(
                "EVL-005 deterministic repeats of the same fixture MUST NOT be "
                f"counted as independent trials (fixture={fixture_id!r}, "
                f"repeats={len(deterministic)})",
                reason="deterministic_repeats_as_independent",
            )
        # Same fixture + same seed ⇒ deterministic dependence even if unmarked.
        seeds = [r.seed for r in group if r.seed is not None and str(r.seed).strip()]
        if len(seeds) >= 2 and len(set(seeds)) == 1 and len(group) > 1:
            raise FixtureIndependenceError(
                "EVL-005 same-fixture same-seed repeats are not independent trials "
                f"(fixture={fixture_id!r})",
                reason="deterministic_repeats_as_independent",
            )


def count_independent_trials(
    records: Sequence[FixtureTrialRecord],
) -> dict[str, Any]:
    """EVL-005: count independent trials; collapse deterministic fixture repeats."""
    refuse_deterministic_fixture_repeats_as_independent(records)
    seen_fixtures: set[str] = set()
    independent: list[str] = []
    collapsed_repeats = 0
    for record in records:
        key = record.fixture_id.strip()
        if record.deterministic_repeat or key in seen_fixtures:
            # Non-deterministic re-draws of a fixture may still be dependent;
            # count unique fixtures as the conservative independent unit.
            if key in seen_fixtures:
                collapsed_repeats += 1
                continue
        seen_fixtures.add(key)
        independent.append(record.trial_id)
    return {
        "requirement_id": EVL005_REQUIREMENT_ID,
        "raw_trial_count": len(records),
        "independent_trial_count": len(independent),
        "collapsed_repeats": collapsed_repeats,
        "independent_trial_ids": independent,
        "fixture_ids": sorted(seen_fixtures),
    }
