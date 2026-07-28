"""CCR intervention model (P3.1).

An ``Intervention`` is a typed description of "change one thing at step k" for
the counterfactual fork engine. ``plan_steps`` is the pure planner that turns
an intervention into a list of ``(command, marker)`` tuples over a tape's steps;
it never runs anything and never mutates the tape.

Context: src/vulcan_continuum/ccr/interventions.py — CCR intervention model.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from vulcan_continuum.ccr.tape import CcrError, WorldTape

InterventionKind = Literal["drop_step", "replace_command", "patch_file_before_step"]

_PATCH_MARKER = "patch"


class Intervention(BaseModel):
    """A single counterfactual edit applied to one step of a world tape."""

    model_config = ConfigDict(frozen=True)

    target_step: int = Field(ge=0)
    kind: InterventionKind
    replacement_command: str | None = None
    file_relpath: str | None = None
    file_content: str | None = None

    @model_validator(mode="after")
    def _validate_kind_fields(self) -> Intervention:
        kind = self.kind

        if kind == "drop_step":
            if self.replacement_command is not None:
                raise ValueError(
                    "replacement_command must be None for kind='drop_step'"
                )
            if self.file_relpath is not None or self.file_content is not None:
                raise ValueError(
                    "file_relpath and file_content must be None for "
                    "kind='drop_step'"
                )

        elif kind == "replace_command":
            if self.replacement_command is None:
                raise ValueError(
                    "replacement_command is required for "
                    "kind='replace_command'"
                )
            if self.file_relpath is not None or self.file_content is not None:
                raise ValueError(
                    "file_relpath and file_content must be None for "
                    "kind='replace_command'"
                )

        else:  # patch_file_before_step
            if self.replacement_command is not None:
                raise ValueError(
                    "replacement_command must be None for "
                    "kind='patch_file_before_step'"
                )
            if self.file_relpath is None or self.file_content is None:
                raise ValueError(
                    "file_relpath and file_content are required for "
                    "kind='patch_file_before_step'"
                )

        return self


def plan_steps(
    tape: WorldTape, iv: Intervention
) -> list[tuple[str, str | None]]:
    """Plan a tape's steps with ``iv`` applied; pure, no execution.

    Returns one ``(command, marker)`` tuple per surviving step:
      * ``drop_step`` -- step ``target_step`` is omitted entirely.
      * ``replace_command`` -- step ``target_step`` becomes
        ``(iv.replacement_command, None)``.
      * ``patch_file_before_step`` -- step ``target_step`` keeps its recorded
        command and is tagged with the ``"patch"`` marker (the executor writes
        ``iv.file_content`` to ``iv.file_relpath`` before running it).
      * every other step is ``(step.command, None)``.

    Raises ``CcrError`` if ``iv.target_step`` is out of range for ``tape``.
    """
    if iv.target_step >= len(tape.steps):
        raise CcrError(
            f"intervention target_step {iv.target_step} is out of range for "
            f"tape with {len(tape.steps)} steps"
        )

    plan: list[tuple[str, str | None]] = []
    for index, step in enumerate(tape.steps):
        if index == iv.target_step:
            if iv.kind == "drop_step":
                continue
            if iv.kind == "replace_command":
                plan.append((iv.replacement_command, None))  # type: ignore[arg-type]
                continue
            # patch_file_before_step
            plan.append((step.command, _PATCH_MARKER))
            continue
        plan.append((step.command, None))
    return plan
