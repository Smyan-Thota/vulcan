#!/usr/bin/env bash
# Run end-to-end demo and write morning artifacts.
set -euo pipefail

export PATH="${HOME}/.local/bin:${PATH}"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${ROOT}"

ARTIFACTS="${ROOT}/artifacts"
REPORTS="${ARTIFACTS}/reports"
LOGS="${ARTIFACTS}/logs"

mkdir -p "${REPORTS}" "${LOGS}" "${ARTIFACTS}/episodes"

echo "[morning-demo] syncing dependencies"
uv sync --extra dev

echo "[morning-demo] running F1-F5 demo with experiments and ablations"
uv run repair-harness demo --artifacts "${ARTIFACTS}" --repeats 3

LATEST="${REPORTS}/latest.html"
AGGREGATE="${REPORTS}/aggregate.html"
if [[ ! -s "${LATEST}" ]]; then
  echo "[morning-demo] ERROR: missing ${LATEST}" >&2
  exit 1
fi
if [[ ! -s "${AGGREGATE}" ]]; then
  echo "[morning-demo] ERROR: missing ${AGGREGATE}" >&2
  exit 1
fi

echo "[morning-demo] running targeted integration tests"
uv run pytest \
  tests/integration/test_cli.py \
  tests/integration/test_report_offline.py \
  tests/integration/test_report_consistency.py \
  tests/integration/test_episode_artifacts.py \
  tests/security/test_no_secrets_in_reports.py \
  tests/e2e/test_experiments.py \
  tests/e2e/test_ablations.py \
  -q

MORNING="${ARTIFACTS}/MORNING_REPORT.md"
PY_VERSION="$(uv run python -V 2>&1)"
UV_VERSION="$(uv --version 2>&1 || echo 'uv unavailable')"

cat > "${MORNING}" <<EOF
Overall status: PARTIAL
Demo command: bash scripts/morning-demo.sh
Test totals: see pytest output above
Completed phases: Phase 0-4 (CLI, report, runner, experiments, ablations)
Mock-verified integrations: fake worker, offline HTML report, experiment/ablation suite
Live-verified integrations: none (no provider credentials)
Blocked integrations: Grok supervisor, Composer adapter live smoke
Failed acceptance criteria: see artifacts/ACCEPTANCE_MATRIX.json for remaining gaps
Primary report: artifacts/reports/latest.html
Aggregate report: artifacts/reports/aggregate.html

## Reproduction

\`\`\`bash
export PATH="\$HOME/.local/bin:\$PATH"
cd ${ROOT}
uv sync --extra dev
bash scripts/morning-demo.sh
\`\`\`

## Runtime versions

- ${PY_VERSION}
- ${UV_VERSION}

## Security

- Report redaction patterns enforced in artifacts.py
- test_no_secrets_in_reports.py executed in this script

## Known limitations

- Semantic replay uses recorded fixtures; live semantic replay blocked without credentials
- Unconstrained repair ablation is a negative control only; policy gate enforces safety boundary

## Next action

Run full clean verification and update ACCEPTANCE_MATRIX final statuses.
EOF

echo "[morning-demo] wrote ${MORNING}"
echo "[morning-demo] success — reports at ${LATEST} and ${AGGREGATE}"
