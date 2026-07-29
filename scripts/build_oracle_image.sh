#!/usr/bin/env bash
# Build (or rebuild) the vulcan-ccr-oracle:1 image used as the fixed CCR oracle
# judging environment. Idempotent: safe to run repeatedly. Detects docker first,
# then podman, mirroring vulcan_continuum.ccr.sandbox.detect_runtime.
set -euo pipefail

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
repo_root="$(cd "${script_dir}/.." && pwd)"
cd "${repo_root}"

runtime=""
if command -v docker >/dev/null 2>&1; then
  runtime="docker"
elif command -v podman >/dev/null 2>&1; then
  runtime="podman"
else
  echo "error: no container runtime found (docker or podman)" >&2
  exit 1
fi

echo "building vulcan-ccr-oracle:1 with ${runtime}"
"${runtime}" build -t vulcan-ccr-oracle:1 -f docker/Dockerfile.ccr-oracle .

echo "image digest:"
"${runtime}" image inspect vulcan-ccr-oracle:1 --format '{{.Id}}'
