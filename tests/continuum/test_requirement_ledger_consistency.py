"""Measurement-constitution bookkeeping checks for the authoritative ledger."""

from __future__ import annotations

import re
from collections import Counter
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
ID_PATTERN = re.compile(
    r"\b(?:CLM|RUN|EVD|PRV|ISO|POL|ADP|DGN|RPR|RPL|EVL|BNM|DAT|OPS|HUM|FOR)-\d{3}\b"
)
LEDGER_ROW_PATTERN = re.compile(r"^\| ([A-Z]+-\d{3}) \| ([a-z_]+) \|", re.MULTILINE)
STATE_PATTERN = re.compile(r"^- (unimplemented|implemented_unqualified|qualified): \*\*(\d+)\*\*", re.MULTILINE)


def test_requirement_sources_and_ledger_have_one_row_per_id() -> None:
    source_text = (ROOT / "planning" / "REQUIREMENTS_AND_ACCEPTANCE.md").read_text(
        encoding="utf-8"
    )
    source_ids = set(ID_PATTERN.findall(source_text))

    ledger_text = (ROOT / "planning" / "execution" / "REQUIREMENT_LEDGER.md").read_text(
        encoding="utf-8"
    )
    ledger_rows = LEDGER_ROW_PATTERN.findall(ledger_text)
    ledger_ids = [requirement_id for requirement_id, _ in ledger_rows]

    assert source_ids, "the normative requirement source must contain IDs"
    assert set(ledger_ids) == source_ids
    assert len(ledger_ids) == len(source_ids)
    assert len(set(ledger_ids)) == len(ledger_ids)


def test_status_snapshot_matches_ledger_states() -> None:
    ledger_text = (ROOT / "planning" / "execution" / "REQUIREMENT_LEDGER.md").read_text(
        encoding="utf-8"
    )
    ledger_rows = LEDGER_ROW_PATTERN.findall(ledger_text)
    states = Counter(state for _, state in ledger_rows)

    status_text = (ROOT / "planning" / "execution" / "STATUS.md").read_text(
        encoding="utf-8"
    )
    status_counts = {
        state: int(count)
        for state, count in STATE_PATTERN.findall(status_text)
    }

    assert status_counts == {
        "unimplemented": states.get("unimplemented", 0),
        "implemented_unqualified": states.get("implemented_unqualified", 0),
        "qualified": states.get("qualified", 0),
    }

