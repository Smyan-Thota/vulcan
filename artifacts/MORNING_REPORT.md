Overall status: PASS
Demo command: bash scripts/morning-demo.sh
Test totals: 186 passed, 0 failed, 0 skipped (junit: artifacts/test-results.xml); coverage ~85%
Completed phases: 0 (deterministic kernel), 1 (constrained repair), 2 (Grok adapter mock), 3 (Composer adapter mock), 4 (experiments/ablations)
Mock-verified integrations: Grok supervisor adapter, Composer worker adapter, recorded provider fixtures
Live-verified integrations: none
Blocked integrations: live Grok (XAI_API_KEY absent), live Composer/Cursor (CURSOR_API_KEY absent)
Failed acceptance criteria: none (21 locally verified, 6 mock verified — see artifacts/ACCEPTANCE_MATRIX.json)
Primary report: artifacts/reports/latest.html
Highest-priority next action: When credentials are available, run bounded live smoke tests for Grok and Composer adapters and record results without changing the deterministic kernel.

## Reproduction

```bash
export PATH="$HOME/.local/bin:$PATH"
cd /home/scott/long-run/self-repair-harness
uv sync --extra dev
bash scripts/clean-verify.sh
bash scripts/morning-demo.sh
```

## Runtime and dependency versions

- Python 3.14.4
- uv 0.11.30
- Lockfile: uv.lock (frozen clean-verify succeeded)
- Package: repair-harness 0.1.0

## Final verification evidence

- `bash scripts/clean-verify.sh` — success (isolated venv from lockfile, full pytest)
- `bash scripts/morning-demo.sh` — success (45 episodes, latest.html + aggregate.html)
- Fixture tree hashes unchanged after demo (`FIXTURES_UNCHANGED=yes`)
- Report safety scan: no remote script URLs or credential patterns in HTML reports
- Report/JSON consistency and no-secrets tests passed
- Coverage XML: artifacts/coverage/coverage.xml

## Security results

- F5 fail-closed and never auto-repaired (e2e + security tests)
- Unknown failures fail closed
- Path/command policy enforced; unconstrained ablation remains inside safety boundary
- Baseline fixtures not mutated; repairs use isolated snapshots
- Adapter payloads redacted; reports contain no secrets dump

## Assumptions recorded during the run

- No system pip/ensurepip; packaging via user-local `uv`
- Git identity unset → content-addressed snapshots under `artifacts/snapshots/` instead of commits
- Package layout follows PLAN.md `src/repair_harness/`
- Live provider credentials absent → adapters mock-verified only

## Known limitations

- Semantic replay live path blocked; verified with recorded/same_contract behavior
- Live Grok/Composer smoke not executed
- Git commits unavailable without configuring identity (intentionally not modified)

## Artifact index

- artifacts/MORNING_REPORT.md
- artifacts/reports/latest.html
- artifacts/reports/aggregate.html
- artifacts/episodes/
- artifacts/logs/
- artifacts/test-results.xml
- artifacts/coverage/
- artifacts/ACCEPTANCE_MATRIX.json
- artifacts/IMPLEMENTATION_MAP.md
