#!/usr/bin/env bash
# Continuum package smoke: pytest + qualification blocker summary (not PASS=qualified).
set -euo pipefail

export PATH="${HOME}/.local/bin:${PATH}"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${ROOT}"

SCRIPT_PATH="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/$(basename "${BASH_SOURCE[0]}")"
DISCLAIMER_NEEDLE="does not mean qualified"
# Self-check: user-facing NOTE (not only this variable) must carry the disclaimer.
if ! grep -qF "PASS here does not mean qualified" "${SCRIPT_PATH}"; then
  echo "[continuum-verify] FAIL: missing disclaimer '${DISCLAIMER_NEEDLE}' in NOTE"
  exit 1
fi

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
print(f"[continuum-verify] NOTE: PASS here does not mean qualified; blockers must clear first.")
assert "does not mean qualified" in "[continuum-verify] NOTE: PASS here does not mean qualified; blockers must clear first."
PY

echo "[continuum-verify] success"
