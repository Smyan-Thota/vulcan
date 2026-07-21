# Vulcan

Self-healing agent observability harness — a local-first reliability laboratory for traces, failure detection, constrained repair, and offline evidence reports.

## Requirements

- Python 3.11+
- [uv](https://docs.astral.sh/uv/) package manager

## Install

```bash
export PATH="$HOME/.local/bin:$PATH"
cd self-repair-harness
uv sync --extra dev
```

## CLI usage

The `repair-harness` entrypoint is non-interactive with layered `--help`:

```bash
# Top-level help and examples
uv run repair-harness --help

# Run one labeled fixture (F1–F5 or alias f1…f5)
uv run repair-harness run --fixture f3_test_failure --artifacts artifacts

# Render offline HTML evidence report from canonical JSON
uv run repair-harness report --episode <ep_id> --artifacts artifacts --out artifacts/reports/one.html

# Run F1–F5 baseline demo and write latest.html + aggregate.html
uv run repair-harness demo --artifacts artifacts
```

Artifact directories are created idempotently; re-running appends new episode records.

## Scripts

```bash
# End-to-end demo + targeted tests + MORNING_REPORT.md
bash scripts/morning-demo.sh

# Clean venv from lockfile + full pytest
bash scripts/clean-verify.sh
```

## Tests

```bash
uv run pytest tests/integration/test_cli.py \
  tests/integration/test_report_offline.py \
  tests/integration/test_report_consistency.py \
  tests/integration/test_episode_artifacts.py \
  tests/security/test_no_secrets_in_reports.py -q
```

## Reports

HTML reports are self-contained (inline CSS/JS only) and derive verdicts from canonical `EpisodeRecord` JSON — not from narrative invention. Open `artifacts/reports/latest.html` via `file://` without network access.
