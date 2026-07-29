"""CSR repair proposal types and fail-closed lease validator (P7.1).

Repair proposals describe whole-file patches bound to one tape run. The
validator enforces manifest allowlists and hard-forbidden path parts so a
proposal can never touch tests, oracle, manifest, or inject-failure surfaces.

Context: src/vulcan_continuum/ccr/repair_types.py — CSR repair types.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, field_validator

from vulcan_continuum.canonical import content_digest
from vulcan_continuum.ccr.tape import CcrError

CSR_PROPOSAL_SCHEMA = "vulcan_continuum.ccr.repair_proposal.v1"
FORBIDDEN_PATH_PARTS = ("tests", "oracle.py", "manifest.json", "inject_failure.py")
MAX_PATCHES = 3
MAX_PATCH_BYTES = 20_000

_HEX64_PATTERN = r"^[0-9a-f]{64}$"
Hex64 = Annotated[str, Field(pattern=_HEX64_PATTERN)]


class RepairPatch(BaseModel):
    """One whole-file replacement in a repair proposal."""

    model_config = ConfigDict(frozen=True)

    file_relpath: str
    new_content: str

    @field_validator("file_relpath")
    @classmethod
    def _validate_file_relpath(cls, value: str) -> str:
        if "\\" in value:
            raise ValueError("file_relpath must use POSIX separators")
        path = Path(value)
        if path.is_absolute():
            raise ValueError("file_relpath must be relative, not absolute")
        if ".." in path.parts:
            raise ValueError("file_relpath must not contain '..'")
        return value


class RepairProposal(BaseModel):
    """A bound, content-addressed repair proposal for one CSR run."""

    model_config = ConfigDict(frozen=True)

    schema_version: str = CSR_PROPOSAL_SCHEMA
    tape_digest: Hex64
    blamed_step: int = Field(ge=0)
    proposer_id: str = Field(min_length=1)
    rationale: str = ""
    patches: tuple[RepairPatch, ...] = Field(min_length=1, max_length=MAX_PATCHES)

    def proposal_digest(self) -> str:
        """Canonical SHA-256 over this proposal's JSON serialization."""
        return content_digest(self.model_dump(mode="json"))


def validate_proposal(proposal: RepairProposal, manifest: Mapping[str, object]) -> None:
    """Fail closed if the proposal violates manifest or structural lease rules."""
    allowed_raw = manifest.get("allowed_paths")
    if not isinstance(allowed_raw, list):
        raise CcrError("manifest must include allowed_paths as a list")
    allowed_paths = {str(path) for path in allowed_raw}

    patch_count = len(proposal.patches)
    if not 1 <= patch_count <= MAX_PATCHES:
        raise CcrError(
            f"proposal must contain 1..{MAX_PATCHES} patches, got {patch_count}"
        )

    seen_paths: set[str] = set()
    for patch in proposal.patches:
        if patch.file_relpath in seen_paths:
            raise CcrError(f"duplicate patch path: {patch.file_relpath}")
        seen_paths.add(patch.file_relpath)

        path_parts = Path(patch.file_relpath).parts
        for forbidden in FORBIDDEN_PATH_PARTS:
            if forbidden in path_parts:
                raise CcrError(
                    f"forbidden path part {forbidden!r} in {patch.file_relpath!r}"
                )

        if patch.file_relpath not in allowed_paths:
            raise CcrError(
                f"path {patch.file_relpath!r} is not in manifest allowlist"
            )

        content_size = len(patch.new_content.encode("utf-8"))
        if content_size > MAX_PATCH_BYTES:
            raise CcrError(
                f"patch content for {patch.file_relpath!r} exceeds "
                f"{MAX_PATCH_BYTES} bytes ({content_size})"
            )
