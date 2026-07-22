"""Structured command execution policy stubs (ISO-007).

Command execution MUST use structured arguments; shell interpretation is
disabled unless a separately authorized task explicitly requires it.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, Sequence

ISO007_REQUIREMENT_ID = "ISO-007"

_SHELL_MARKERS: frozenset[str] = frozenset(
    {"sh", "bash", "zsh", "fish", "cmd", "powershell", "pwsh", "/bin/sh", "/bin/bash"}
)
_SHELL_METACHAR_HINTS: tuple[str, ...] = ("|", ";", "&&", "||", "$(", "`", ">", "<")


class StructuredExecutionError(ValueError):
    """Raised when command execution would use shell interpretation (ISO-007)."""

    def __init__(self, message: str, *, reason: str) -> None:
        super().__init__(message)
        self.reason = reason
        self.requirement_id = ISO007_REQUIREMENT_ID


@dataclass(frozen=True)
class StructuredCommand:
    """Structured argv command — no shell string interpolation."""

    argv: tuple[str, ...]
    shell: bool = False
    shell_authorized: bool = False
    authorization_id: str | None = None
    requirement_id: str = ISO007_REQUIREMENT_ID


def assert_structured_command(
    command: StructuredCommand | Sequence[str] | Mapping[str, Any],
) -> StructuredCommand:
    """Fail closed unless command uses structured argv without shell (ISO-007)."""
    normalized = _normalize_command(command)
    if not normalized.argv:
        raise StructuredExecutionError(
            "ISO-007 requires non-empty structured argv",
            reason="empty_argv",
        )
    if any(not part.strip() for part in normalized.argv):
        raise StructuredExecutionError(
            "ISO-007 refuses empty argv elements",
            reason="empty_argv_element",
        )
    if normalized.shell:
        if not normalized.shell_authorized or not (normalized.authorization_id or "").strip():
            raise StructuredExecutionError(
                "ISO-007 refuses shell interpretation without separate authorization",
                reason="shell_not_authorized",
            )
        return normalized

    exe = normalized.argv[0].strip().lower()
    if exe in _SHELL_MARKERS or exe.endswith("/sh") or exe.endswith("/bash"):
        raise StructuredExecutionError(
            f"ISO-007 refuses shell interpreter executable {normalized.argv[0]!r} "
            "without shell=True + authorization",
            reason="shell_executable",
        )
    joined = " ".join(normalized.argv)
    for marker in _SHELL_METACHAR_HINTS:
        if marker in joined:
            raise StructuredExecutionError(
                f"ISO-007 refuses shell metacharacters in structured argv ({marker!r})",
                reason="shell_metacharacters",
            )
    return normalized


def refuse_shell_string_command(command: str) -> None:
    """Convenience: refuse raw shell strings as command input (ISO-007)."""
    text = command.strip()
    if not text:
        raise StructuredExecutionError(
            "ISO-007 refuses empty shell string commands",
            reason="empty_shell_string",
        )
    raise StructuredExecutionError(
        "ISO-007 refuses raw shell string commands; use StructuredCommand argv",
        reason="raw_shell_string",
    )


def _normalize_command(
    command: StructuredCommand | Sequence[str] | Mapping[str, Any],
) -> StructuredCommand:
    if isinstance(command, StructuredCommand):
        return command
    if isinstance(command, Mapping):
        argv_raw = command.get("argv") or command.get("args") or ()
        auth = command.get("authorization_id")
        return StructuredCommand(
            argv=tuple(str(x) for x in argv_raw),
            shell=bool(command.get("shell", False)),
            shell_authorized=bool(command.get("shell_authorized", False)),
            authorization_id=str(auth) if auth is not None else None,
        )
    if isinstance(command, (list, tuple)):
        return StructuredCommand(argv=tuple(str(x) for x in command), shell=False)
    raise StructuredExecutionError(
        "ISO-007 requires StructuredCommand or argv sequence",
        reason="unsupported_command_type",
    )
