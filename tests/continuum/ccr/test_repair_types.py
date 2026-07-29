"""Tests for CSR repair proposal types and fail-closed lease validator (P7.1)."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from vulcan_continuum.ccr.repair_types import (
    CSR_PROPOSAL_SCHEMA,
    FORBIDDEN_PATH_PARTS,
    MAX_PATCH_BYTES,
    MAX_PATCHES,
    RepairPatch,
    RepairProposal,
    validate_proposal,
)
from vulcan_continuum.ccr.tape import CcrError

_MANIFEST = {"allowed_paths": ["src/counter.py", "tests/test_counter.py"]}
_TAPE_DIGEST = "a" * 64


def _patch(
    file_relpath: str = "src/counter.py",
    new_content: str = "def increment(value: int) -> int:\n    return value + 1\n",
) -> RepairPatch:
    return RepairPatch(file_relpath=file_relpath, new_content=new_content)


def _proposal(**overrides: object) -> RepairProposal:
    defaults: dict[str, object] = {
        "tape_digest": _TAPE_DIGEST,
        "blamed_step": 1,
        "proposer_id": "revert_v1",
        "rationale": "restore correct counter",
        "patches": (_patch(),),
    }
    defaults.update(overrides)
    return RepairProposal(**defaults)


def test_happy_path_validates() -> None:
    proposal = _proposal()
    validate_proposal(proposal, _MANIFEST)


@pytest.mark.parametrize("forbidden_part", FORBIDDEN_PATH_PARTS)
def test_forbidden_path_part_rejected(forbidden_part: str) -> None:
    if forbidden_part == "tests":
        file_relpath = "tests/test_counter.py"
    elif forbidden_part.endswith(".py") or forbidden_part.endswith(".json"):
        file_relpath = f"src/{forbidden_part}"
    else:
        file_relpath = f"{forbidden_part}/file.py"

    proposal = _proposal(patches=(_patch(file_relpath=file_relpath),))
    with pytest.raises(CcrError, match="forbidden"):
        validate_proposal(proposal, _MANIFEST)


def test_forbidden_tests_takes_precedence_over_allowlist() -> None:
    """allowed_paths lists tests/test_counter.py but 'tests' is still forbidden."""
    proposal = _proposal(patches=(_patch(file_relpath="tests/test_counter.py"),))
    with pytest.raises(CcrError, match="forbidden"):
        validate_proposal(proposal, _MANIFEST)


def test_path_traversal_rejected_at_construction() -> None:
    with pytest.raises(ValidationError, match="\\.\\."):
        RepairPatch(file_relpath="../src/counter.py", new_content="x")


def test_absolute_path_rejected_at_construction() -> None:
    with pytest.raises(ValidationError, match="relative"):
        RepairPatch(file_relpath="/src/counter.py", new_content="x")


def test_not_in_allowlist_rejected() -> None:
    proposal = _proposal(patches=(_patch(file_relpath="src/other.py"),))
    with pytest.raises(CcrError, match="allowlist"):
        validate_proposal(proposal, _MANIFEST)


def test_too_many_patches_rejected_at_construction() -> None:
    patches = tuple(_patch(file_relpath=f"src/file_{i}.py") for i in range(MAX_PATCHES + 1))
    with pytest.raises(ValidationError):
        _proposal(patches=patches)


def test_oversize_content_rejected() -> None:
    big_content = "x" * (MAX_PATCH_BYTES + 1)
    proposal = _proposal(patches=(_patch(new_content=big_content),))
    with pytest.raises(CcrError, match="bytes"):
        validate_proposal(proposal, _MANIFEST)


def test_duplicate_paths_rejected() -> None:
    patch = _patch()
    proposal = _proposal(patches=(patch, patch))
    with pytest.raises(CcrError, match="duplicate"):
        validate_proposal(proposal, _MANIFEST)


def test_proposal_digest_is_deterministic() -> None:
    proposal_a = _proposal()
    proposal_b = _proposal()
    assert proposal_a.proposal_digest() == proposal_b.proposal_digest()
    assert len(proposal_a.proposal_digest()) == 64


def test_proposal_digest_changes_when_any_field_changes() -> None:
    base = _proposal()
    base_digest = base.proposal_digest()

    changed_tape = _proposal(tape_digest="b" * 64)
    changed_step = _proposal(blamed_step=2)
    changed_proposer = _proposal(proposer_id="recorded_llm_v1")
    changed_rationale = _proposal(rationale="different reason")
    changed_patch = _proposal(
        patches=(
            _patch(new_content="def increment(value: int) -> int:\n    return value + 2\n"),
        )
    )

    assert changed_tape.proposal_digest() != base_digest
    assert changed_step.proposal_digest() != base_digest
    assert changed_proposer.proposal_digest() != base_digest
    assert changed_rationale.proposal_digest() != base_digest
    assert changed_patch.proposal_digest() != base_digest


def test_schema_version_default() -> None:
    proposal = _proposal()
    assert proposal.schema_version == CSR_PROPOSAL_SCHEMA
