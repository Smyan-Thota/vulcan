#!/usr/bin/env bash
# Continuum package smoke: pytest + qualification blocker summary (not PASS=qualified).
set -euo pipefail

export PATH="${HOME}/.local/bin:${PATH}"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${ROOT}"

echo "[continuum-verify] syncing dependencies"
uv sync --extra dev

echo "[continuum-verify] running continuum pytest suite"
uv run pytest tests/continuum/ -q --tb=line

echo "[continuum-verify] qualification readiness summary"
uv run python - <<'PY'
from vulcan_continuum.qualification import assert_not_qualified, qualification_blockers

blockers = qualification_blockers()
payload = assert_not_qualified()
print(f"qualified={payload['qualified']} status={payload['status']}")
print(f"blocker_count={payload['blocker_count']}")
for blocker in blockers:
    print(f"  - {blocker.blocker_id}: {blocker.message}")
print("[continuum-verify] NOTE: PASS here does not mean qualified; blockers must clear first.")
PY

echo "[continuum-verify] success"
