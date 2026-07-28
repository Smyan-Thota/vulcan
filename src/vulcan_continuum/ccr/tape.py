"""Tape data models for Certified Causal Replay (P1.1).

A WorldTape is a deterministic replay tape: a recorded run's shell steps plus
the workspace tree hashes that bracket them. Every field is content-addressed
or hash-addressed, so ``WorldTape.tape_digest()`` is a stable fingerprint of
the whole run.

Context: src/vulcan_continuum/ccr/tape.py — CCR tape models.
"""

from __future__ import annotations

import re
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from vulcan_continuum.canonical import content_digest

CCR_TAPE_SCHEMA = "vulcan_continuum.ccr.world_tape.v1"

_HEX64_PATTERN = r"^[0-9a-f]{64}$"
Hex64 = Annotated[str, Field(pattern=_HEX64_PATTERN)]

_DURATION_RE = re.compile(r"\b\d+\.\d+s\b")


class CcrError(ValueError):
    """Raised when a CCR tape fails structural validation."""


def normalize_output(text: str) -> str:
    """Strip volatile tokens from command output.

    Durations such as ``0.03s`` are replaced with the fixed token ``X.XXs`` so
    that timing jitter does not perturb the stdout/stderr content digests.
    """
    return _DURATION_RE.sub("X.XXs", text)


class TapeStep(BaseModel):
    """A single recorded shell step in a CCR world tape (v1: commands only)."""

    model_config = ConfigDict(frozen=True)

    sequence_no: int = Field(ge=0)
    kind: Literal["command"]
    command: str = Field(min_length=1)
    cwd_relpath: str = "."
    exit_code: int
    stdout_digest: Hex64
    stderr_digest: Hex64
    pre_tree_hash: Hex64
    post_tree_hash: Hex64

    @field_validator("command")
    @classmethod
    def _strip_command(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("command must be a non-empty string")
        return value


class WorldTape(BaseModel):
    """A sealed, deterministic replay tape for one recorded run."""

    model_config = ConfigDict(frozen=True)

    schema_version: str = CCR_TAPE_SCHEMA
    fixture_id: str = Field(min_length=1)
    seed: int
    initial_snapshot_digest: Hex64
    initial_tree_hash: Hex64
    final_tree_hash: Hex64
    steps: tuple[TapeStep, ...] = ()

    @model_validator(mode="after")
    def _validate_step_invariants(self) -> WorldTape:
        if not self.steps:
            return self

        for index, step in enumerate(self.steps):
            if step.sequence_no != index:
                raise CcrError(
                    f"steps must have consecutive sequence_no starting at 0; "
                    f"step at index {index} has sequence_no {step.sequence_no}"
                )

        if self.steps[0].pre_tree_hash != self.initial_tree_hash:
            raise CcrError(
                "steps[0].pre_tree_hash must equal initial_tree_hash"
            )
        if self.steps[-1].post_tree_hash != self.final_tree_hash:
            raise CcrError(
                "steps[-1].post_tree_hash must equal final_tree_hash"
            )
        return self

    def tape_digest(self) -> str:
        """Canonical SHA-256 over the tape's JSON serialization."""
        return content_digest(self.model_dump(mode="json"))
