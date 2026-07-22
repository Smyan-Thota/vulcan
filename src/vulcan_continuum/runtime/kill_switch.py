"""Global and scoped kill switches independent of the evaluated agent (RUN-008)."""

from __future__ import annotations

from dataclasses import dataclass, field


class KillSwitchEngagedError(RuntimeError):
    """Raised when a privileged action is attempted while a kill switch is active."""


@dataclass
class KillSwitch:
    """Fail-closed emergency stop for privileged lifecycle and mutation paths.

    Operates independently of the evaluated agent. Global engagement blocks all
    scoped targets; scoped switches block only matching ``trial_id`` or ``run_id``.
    """

    global_engaged: bool = False
    engaged_trials: set[str] = field(default_factory=set)
    engaged_runs: set[str] = field(default_factory=set)

    def engage_global(self) -> None:
        """Engage the global kill switch."""
        self.global_engaged = True

    def disengage_global(self) -> None:
        """Disengage the global kill switch."""
        self.global_engaged = False

    def engage_trial(self, trial_id: str) -> None:
        """Engage a trial-scoped kill switch."""
        if not trial_id.strip():
            raise ValueError("trial_id is required")
        self.engaged_trials.add(trial_id.strip())

    def disengage_trial(self, trial_id: str) -> None:
        self.engaged_trials.discard(trial_id.strip())

    def engage_run(self, run_id: str) -> None:
        """Engage a run-scoped kill switch."""
        if not run_id.strip():
            raise ValueError("run_id is required")
        self.engaged_runs.add(run_id.strip())

    def disengage_run(self, run_id: str) -> None:
        self.engaged_runs.discard(run_id.strip())

    def is_engaged(self, *, trial_id: str, run_id: str) -> bool:
        """Return True when any applicable kill switch is engaged (fail-closed)."""
        # Normalize like engage_* so whitespace cannot bypass scoped stops.
        trial = trial_id.strip()
        run = run_id.strip()
        if self.global_engaged:
            return True
        if trial and trial in self.engaged_trials:
            return True
        if run and run in self.engaged_runs:
            return True
        return False

    def assert_not_engaged(self, *, trial_id: str, run_id: str) -> None:
        """Raise when a privileged path is blocked by an active kill switch."""
        if self.is_engaged(trial_id=trial_id, run_id=run_id):
            raise KillSwitchEngagedError(
                f"kill switch engaged for trial={trial_id!r} run={run_id!r}"
            )
