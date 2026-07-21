# Implementation Map

Maps every PLAN.md acceptance criterion to an owner and verification command.
Updated continuously by the supervising minder.

## Authority

1. Safety restrictions in minder prompt
2. PLAN.md
3. RESEARCH.md
4. Conservative implementation judgment

## Assumptions (recorded for MORNING_REPORT)

- Python 3.14 via `uv` for packaging/tests; no system pip/ensurepip.
- No live provider credentials (`XAI_API_KEY`, `CURSOR_API_KEY` absent) → adapters mock-verified.
- Git identity unset → content-addressed snapshots under `artifacts/snapshots/` instead of commits.
- Package layout follows PLAN.md `src/repair_harness/` (not RESEARCH.md `harness/`).
- Semantic replay live path blocked; contract verified with recorded fixtures.

## Ownership (non-overlapping)

| Worker | Owns | Must not edit |
|--------|------|---------------|
| A | `schema.py`, `artifacts.py`, `telemetry.py`, episode store helpers, related unit tests | fixtures/, detectors/, repair/, replay/, adapters/, report/ |
| B | `fixtures/**`, `detectors/**`, `adapters/fake_worker.py`, detector/fixture tests | schema.py, repair/, replay/, supervisor/grok.py, composer.py |
| C | `repair/**`, `replay/**`, `policy.py`, `workspace.py`, repair/replay tests | schema.py (read-only), fixtures/, adapters/, report/ |
| D | `adapters/base.py`, `adapters/composer.py`, `supervisor/**`, adapter tests | fixtures/, detectors/, repair recipes, report templates |
| E | `cli.py`, `runner.py`, `report/**`, scripts/, e2e/security/report tests, metrics | schema.py (read-only after freeze), fixture repo content |

## Phase → criteria

### Phase 0 — Deterministic kernel
- AC-P0-01 … AC-P0-08

### Phase 1 — Constrained repair
- AC-P1-01 … AC-P1-07

### Phase 2 — Grok adapter
- AC-P2-01 … AC-P2-03

### Phase 3 — Composer adapter
- AC-P3-01 … AC-P3-03

### Phase 4 — Experiments
- AC-P4-01 … AC-P4-02

### Final verification
- AC-FV-01 … AC-FV-04

## Batch plan

1. **Batch 0 (A alone):** freeze schemas + failing acceptance tests + JSONL/artifacts.
2. **Batch 1 (B + E + partial C stubs):** fixtures/detectors/fake worker; CLI/report skeleton; workspace isolation stubs.
3. **Batch 2 (C + E):** repair recipes, replay, e2e F1–F5; integrate runner.
4. **Batch 3 (D):** Grok + Composer adapters with mocks.
5. **Batch 4 (E):** experiments, ablations, aggregate report, demo scripts.
6. **Minder:** integrate, clean-verify, morning report.

## Verification commands (canonical)

```bash
export PATH="$HOME/.local/bin:$PATH"
cd /home/scott/long-run/self-repair-harness
uv sync
uv run pytest -q --junitxml=artifacts/test-results.xml
bash scripts/morning-demo.sh
bash scripts/clean-verify.sh
```
