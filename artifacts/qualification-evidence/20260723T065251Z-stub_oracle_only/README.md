# Qualification evidence package: `stub_oracle_only`

**Schema:** `vulcan.qualification_evidence.v1`
**Blocker:** `stub_oracle_only` (RPR-005, RPR-008)
**Created:** 2026-07-23T06:52:51Z (UTC)
**Repo commit:** `bb231ea85bb491d72bd89c90307363a074d73f62`
**Qualified claim:** `false` — this package records evidence only. It does **not** clear the `stub_oracle_only` readiness blocker. While `wave0_stub_refuses_clear` remains, `clear_stub_oracle_with_evidence` raises regardless of completeness.

## What this proves

An **independent oracle outside the mutable worker boundary actually executed** (not hard-coded success) against a known repair/intervention fixture, and the verdict shape is one that RPR-008 (`refuse_hardcoded_oracle_qualification`) does **not** refuse.

## Layout

```
blockers/stub_oracle_only/
  independent_oracle.py        # oracle command (OUTSIDE worker writable root)
  predicate.py                 # oracle-owned pass criteria (OUTSIDE worker writable root)
  boundary.json                # isolation description (paths, user, network policy)
  oracle_execution.log         # full stdout/stderr of the predicate subprocess
  verdict.json                 # IndependentOracleVerdict-shaped result, derived from the run
  worker_workspace/            # MUTABLE worker boundary (only the worker writes here)
    intervention.py            # worker-produced repaired function under test
    worker_notes.json          # worker narrative (not evidence of correctness)
```

## Boundary

`boundary.json` records the resolved absolute paths and a real filesystem check
that `independent_oracle.py` and `predicate.py` are **outside** the worker
writable root (`worker_workspace/`). The oracle spawns a separate OS process
(`subprocess.run`) that imports the worker-produced intervention by path and
runs the oracle-owned predicate. The worker has no write path to the oracle,
predicate, log, or verdict files. Network policy: default-deny (no network I/O).

## How to reproduce

From the repository root:

```bash
PKG=artifacts/qualification-evidence/20260723T065251Z-stub_oracle_only
B=$PKG/blockers/stub_oracle_only
PYTHONDONTWRITEBYTECODE=1 uv run python "$B/independent_oracle.py" \
  --predicate "$B/predicate.py" \
  --intervention-dir "$B/worker_workspace" \
  --plan-id "rpr-repair-add-001" \
  --log-out "$B/oracle_execution.log" \
  --verdict-out "$B/verdict.json"
```

Expected: `verdict.json` has `execution_status="executed"`, `passed=true`,
`returncode=0`, and `oracle_execution.log` shows the predicate ran 6 cases
with no failures.

## RPR-008 shape check

```bash
uv run python - <<'PY'
import json
from pathlib import Path
from vulcan_continuum.repair.verification import (
    IndependentOracleVerdict, OracleExecutionStatus, refuse_hardcoded_oracle_qualification,
)
B = "artifacts/qualification-evidence/20260723T065251Z-stub_oracle_only/blockers/stub_oracle_only"
v = json.loads(Path(f"{B}/verdict.json").read_text())
verdict = IndependentOracleVerdict(
    plan_id=v["plan_id"],
    execution_status=OracleExecutionStatus(v["execution_status"]),
    passed=v["passed"],
    oracle_id=v["oracle_id"],
    notes=tuple(v["notes"]),
)
refuse_hardcoded_oracle_qualification(verdict)
print("RPR-008: verdict shape accepted")
PY
```

## Clear-API fields (for a future wiring PR; do not expect a clear today)

| Evidence key | Source |
|--------------|--------|
| `independent_oracle_attested` | `true` (oracle command outside worker writable root per `boundary.json`) |
| `outside_boundary_digest` | `sha256(boundary.json)` |
| `execution_log_digest` | `sha256(oracle_execution.log)` |
| `verdict_digest` (registry attempt) | `sha256(verdict.json)` |

Registry attempt fields that would need to be true for a future clear:
`execution_status="executed"`, `outside_worker_boundary=True`, non-empty
`verdict_digest`, `hardcoded_success=False`. All are satisfied by this package.

## Hygiene

No sensitive material is present in this tree. No Cursor chat, transcript,
or prior-session content is referenced or used as evidence. Every digest is
`sha256` of a file that exists in this tree; verify with `sha256sum`.
