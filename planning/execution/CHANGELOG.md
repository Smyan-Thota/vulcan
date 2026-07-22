# CHANGELOG

## 2026-07-22 — Wave 0 tick 30 qualification hardening (local, uncommitted)

- Wired `refuse_qualified_flag` / `finalize_unqualified_emit` into ContinuumExperiment emit paths, report cards, claim governance payloads, and formal gate returns.
- Claim model refuses `status=QUALIFIED` on direct construction (fail closed; ClaimRegistry still gates).
- `ContinuumExperiment.register` requires `claim_governance` unless `allow_without_claim_governance=True`.
- Added `scripts/continuum-verify.sh` (continuum pytest + blocker summary; PASS ≠ qualified).
- No ledger IDs marked qualified; legacy morning-demo untouched.

## 2026-07-22 — Wave 0 ledger closure (tick 28, local, uncommitted)

- HUM-010: fail-closed refuse of UI/report wording implying live execution, exact replay, or verified repair when evidence mode does not support it; wired into `human_factors/wording.py` and `reporting/report_card.py`.
- FOR-001..006: deep fail-closed formal assurance stubs under `src/vulcan_continuum/formal/` (lifecycle models, counterexample regression, policy analysis, assurance cases, limitations).
- FOR-006 CRITICAL harden (vulcan-grok review): refuse paraphrases that represent model proof as proof of all implementation behavior.
- No `qualified` claims; legacy harness untouched.

## 2026-07-22 — Wave 0 remaining items (local, uncommitted)

- ClaimRegistry content-addressed JSON persistence under `artifacts/continuum/claims/` (CLM-001); fail closed on tamper/corrupt.
- Metric catalog JSON/YAML/Markdown with five Continuum metrics + Gate W0 loader (EVL-004 foundation).
- Independence/COI policy text + loader (`policies/independence.md`, CLM-007).
- W0 reviewer agreement vignettes W0-VIG-001..006; EXP-W0-CLAIM-TAXONOMY-001 assets ready.
- No `qualified` claims; legacy harness untouched.

## 2026-07-22 — Continuum kickoff + Wave 0 slice 1 (local)

- Added planning dossier under `planning/` (preserved).
- Added project agents `.cursor/agents/vulcan-grok.md`, `vulcan-composer.md`.
- Added `planning/execution/` control plane Markdown.
- Captured legacy-v0.1 pytest baseline: 186 passed; claim boundary doc.
- Implemented `src/vulcan_continuum/` measurement constitution with fail-closed tests (37 continuum / 223 full).
- Dual-agent review: initial FAIL on overclaims → fixes → PASS for CLM-001/002/003/004/010, RUN-001/002/003/011 as `implemented_unqualified`.
- Local commit `6615eca` on `feature/vulcan-continuum-wave0` (not pushed).

Compatibility: legacy harness unchanged.
Qualification impact: nine requirements `implemented_unqualified`; none `qualified`.

## 2026-07-22T07:29:57Z — Wave 1 evidence slice 1

- Evidence envelope, hash-chained log, disconnected verifier (tip-bound after review fix).
- EVD-001/002/007/009, PRV-009/010 start → implemented_unqualified. Local only.

## 2026-07-22T07:45:08Z — Wave 1 slice 2

- Signing stub, completeness, privacy, OTLP notes. PRV-003/004 start, EVD-003/010 (+ EVD-007 deepen). Local commit only.

## 2026-07-22T07:59:11Z — Wave 2 slice 1

- Lifecycle, kill switch, capability broker, idempotency; R-007 signing bind. Local only.

## 2026-07-22T08:14:19Z — Wave 2 slice 2

- Isolation, network deny, cancellation, required kill_switch. Local only.

## 2026-07-22T08:33:51Z — Trial harness + Wave 3 foundry

- ContinuumTrialHarness; foundry populations+prevalence; review remediations. Local only.

## 2026-07-22T08:46:24Z — Diagnosis + repair ladder stubs

- DGN-004/006, RPR-001/002/004 implemented_unqualified. Local only.

## 2026-07-22T09:01:25Z — Exact replay + counterfactual + leakage harden

- RPL-001/002/003/009, RPR-006, DGN-006 residual. Local only.
