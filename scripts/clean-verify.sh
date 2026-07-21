#!/usr/bin/env bash
# Clean venv install from lockfile and run full pytest suite.
set -euo pipefail

export PATH="${HOME}/.local/bin:${PATH}"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${ROOT}"

CACHE="${ROOT}/artifacts/.cache/clean-venv"
VENV="${CACHE}/.venv"

mkdir -p "${CACHE}"

echo "[clean-verify] creating isolated venv at ${VENV}"
UV_PROJECT_ENVIRONMENT="${VENV}" uv sync --extra dev --frozen

echo "[clean-verify] running pytest"
UV_PROJECT_ENVIRONMENT="${VENV}" uv run pytest -q

echo "[clean-verify] success"
