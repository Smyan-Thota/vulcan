# Vulcan

A local harness for agent reliability. Vulcan runs scripted agent fixtures with planted failures (no API keys needed), records what they did as traces, works out what went wrong, applies a narrow repair, and replays the run from a clean snapshot to prove the repair worked. Every verdict comes from recorded JSON, so the HTML report can't claim more than the run showed.

**Trace → detect → diagnose → constrained repair → replay → evidence report**

The Python package and CLI are named `repair_harness` / `repair-harness`. One **episode** is one run of one fixture, including any repair and replay.

It does not yet attach to an arbitrary agent; new failure cases are added as fixtures under `fixtures/`.

## Why

Most agent observability tools stop at showing you the trace. Vulcan closes the loop. It decides whether a failure is safe to repair automatically, limits what a repair may touch, and checks the result against the fixture's verification command before calling it fixed.

## What it does

- **Tracing.** Each run records spans with parent/child IDs plus an append-only event log (`failure.detected`, `repair.proposed`, `repair.applied`, `policy.blocked`).
- **Failure detection.** Deterministic detectors cover five failure classes, each with its own fixture:

  | Fixture | Failure | Auto-repair? |
  | --- | --- | --- |
  | F1 | Tool contract violation (bad arguments or schema) | Yes |
  | F2 | State drift (the agent acts on stale state or context) | Yes |
  | F3 | Test failure | Yes |
  | F4 | No progress (agent loops without advancing) | Yes |
  | F5 | Policy violation | **Never.** The run stops and nothing is changed (fails closed) |

- **Supervisor.** A supervisor model works through a narrow function-calling interface. It sees references to the evidence, not a shell, and returns a schema-validated `FailureReport` or `RepairPlan`. A deterministic supervisor is the default. Adapters for xAI's Grok (as supervisor) and Cursor's Composer agent (as the worker, the agent that does the task) are included and tested against recorded responses.
- **Repair gate.** Before a patch is applied, the gate checks preconditions, the allowed files, patch size, policy, and the verification command. Patches run in an isolated snapshot, never on the original fixture.
- **Repair actions.** A plan can patch files, rebuild the agent's prompt from the current workspace state, resume from a checkpoint, or terminate the run.
- **Replay.** Each repair is replayed from the fixture's original snapshot and checked against the fixture's own verification command.
- **Reports.** Self-contained HTML (inline CSS and JS, no network) built from the canonical `EpisodeRecord` JSON.

## Results

- 45 episodes across the five fixtures in the demo run
- 186 tests passing, about 85% coverage
- F5 policy violations always fail closed and are never auto-repaired; unknown failures also fail closed
- A safety scan checks that reports contain no credentials or remote scripts

The Grok and Composer adapters have not yet been run against the real APIs; they are verified against recorded responses only.

## Quick start

Requires Python 3.11+ and [uv](https://docs.astral.sh/uv/).

```bash
uv sync --extra dev
uv run repair-harness demo --artifacts artifacts      # all five fixtures; writes artifacts/reports/latest.html and aggregate.html
uv run repair-harness run --fixture f3_test_failure --artifacts artifacts   # or f1_tool_contract, f2_state_drift, f4_no_progress, f5_policy_violation
uv run repair-harness report --episode <ep_id> --artifacts artifacts --out artifacts/reports/one.html   # run/demo print episode IDs
```

Open `artifacts/reports/latest.html` directly in a browser.

## Tests

```bash
bash scripts/clean-verify.sh     # fresh venv from the lockfile, full pytest
bash scripts/morning-demo.sh     # end-to-end demo + targeted tests + a summary report
```

## Layout

| Path | Contents |
| --- | --- |
| `src/repair_harness/detectors/` | Tool-contract, state-drift, verification, progress, and policy detectors |
| `src/repair_harness/supervisor/` | Deterministic and model-backed supervisors, repair gates, prompts |
| `src/repair_harness/repair/`, `replay/` | Constrained repair and snapshot replay |
| `src/repair_harness/report/` | Offline HTML report renderer |
| `fixtures/` | The five broken-agent fixtures |
| `RESEARCH.md`, `PLAN.md` | Design research and the implementation plan |
