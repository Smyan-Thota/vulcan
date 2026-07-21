"""Worker adapter protocol boundary."""

from __future__ import annotations

from typing import Iterable, Protocol

from repair_harness.policy import PolicyGate
from repair_harness.schema import ArtifactManifest, Event


class WorkerAdapter(Protocol):
    def start(self, task: str, workspace: str, policy: PolicyGate) -> str: ...

    def poll_events(self, worker_run_id: str) -> Iterable[Event]: ...

    def inspect_artifacts(self, worker_run_id: str) -> ArtifactManifest: ...

    def cancel(self, worker_run_id: str, reason: str) -> None: ...

    def resume(self, worker_run_id: str, checkpoint_id: str, instruction: str) -> str: ...
