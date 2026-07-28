# CHANGELOG

## 2026-07-27 — Certified Causal Replay (CCR) landed

- Added the full CCR module set under `src/vulcan_continuum/ccr/`:
  `tape.py`, `snapshot.py`, `recorder.py`, `replayer.py`, `proof_bundle.py`,
  `ed25519_signing.py`, `certified_verify.py`, `interventions.py`,
  `fork_engine.py`, `attribution.py`, `ltl.py`, `properties.py`, `chaos.py`,
  `campaign.py`, `stats.py`, `report.py`.
- Refreshed `src/vulcan_continuum/ccr/__init__.py` to re-export every public
  CCR name from one import path.
- Added CCR scripts under `scripts/`: `ccr_record.py`, `ccr_verify.py`,
  `ccr_ltl_oracle.py`, `run_ccr_chaos_campaign.py`, and `run_ccr_demo.sh`
  (end-to-end demo: record, verify, attribute, campaign, report).
- Added CCR tests under `tests/continuum/ccr/` covering tape models, snapshots,
  recorder, replayer, proof bundles, Ed25519 signing, certified verify,
  interventions, fork engine, attribution, attribution bundles, LTLf,
  properties, chaos, campaign, stats, report, CLI cleanroom, process oracle,
  and loader hardening; full suite green at 1043 tests (exit 0, 0 failures).
- Added `docs/adr/0001-certified-causal-replay.md` (decision record) and
  `CONTEXT.md` (repo root glossary + module/script map).
- Appended a dated CCR section to `planning/execution/STATUS.md` stating what
  CCR does and does not clear; the six readiness blockers stand unchanged.
- Qualification impact: CCR is `implemented_unqualified` infrastructure; no
  requirement is marked `qualified` by this landing.

## 2026-07-23 — Decision milestone D-004: ledger reconciliation

- Reconciled the authoritative requirement population to 186 unique IDs.
- Corrected `STATUS.md` from 187 physical ledger rows to 186 actual requirements.
- Added `tests/continuum/test_requirement_ledger_consistency.py` to keep source IDs, ledger rows, and status counts synchronized.
- Kept all 186 requirements `implemented_unqualified`; qualified count remains 0.
- Preserved the six readiness blockers and selected W0 reviewer agreement plus a real portable evidence trial as the next gates.

## 2026-07-23 — W0 reviewer-agreement infrastructure

- Added independent reviewer-label validation, complete-set checks, pairwise field/exact agreement, disagreement retention, and preregistered threshold enforcement.
- Added focused tests for full agreement, disagreement, missing labels, and threshold refusal.
- This advances implementation infrastructure only; no reviewer agreement or qualification claim was executed.

## 2026-07-23 — W1 process-oracle evidence slice

- Added `ProcessIndependentOracle`: explicit-argv, `shell=False`, bounded subprocess execution with separate working directory, no inherited environment, verdict/log artifacts, and SHA-256 digests.
- Added `scripts/run_process_oracle_evidence.py` and generated `artifacts/qualification-evidence/20260723T080239Z-process_oracle_v1/` with verified manifest digests.
- Package status is `evidence_recorded`, `qualified_claim=false`; `stub_oracle_only` remains active because the process boundary is not an OS sandbox and clear-gate digest verification is not yet wired.

## 2026-07-23 — Oracle evidence digest verification

- Added `verify_oracle_evidence_package()` to validate manifest schema, path safety, every listed SHA-256, clear-gate digest references, and explicit `qualified_claim=false`.
- Wired package verification into the stub-oracle clear path; a verified package still refuses the Wave-0 clear until OS isolation and the remaining qualification predicates are satisfied.
- Added tamper and fail-closed tests.

## 2026-07-23 — Disconnected evidence-completeness trial

- Added `scripts/run_evidence_bundle_trial.py`, which emits an executable-kind fixture with a hash-chained event log, content-addressed repair/completeness artifacts, a declared checklist scored at `1.0`, a sealed bundle manifest, disconnected verification, and a deliberate tamper probe.
- Generated `artifacts/qualification-evidence/20260723T081034Z-bundle_evidence_v1/` with `qualified_claim=false` and explicit local-test limitations.
- Added `verify_evidence_completeness_package()` and wired package verification into the evidence clear path; all listed digests and gate references are checked, but Wave-0 still refuses to clear.
- Added regression tests for digest tamper rejection and the non-clearing behavior.

## 2026-07-23 — W0 blinded reviewer packet infrastructure

- Added reviewer-specific randomized packets that expose only prompts, IDs, source digests, and preregistered label domains; expected answers and reviewer notes are withheld.
- Added `scripts/prepare_reviewer_packets.py` and `scripts/score_reviewer_agreement.py`. Scoring requires complete independent submissions, validates label domains and reviewer identity, retains disagreements, and enforces thresholds without inferring labels.
- Added packet-set digest/blinding verification before scoring so tampered prompts, packet populations, identity metadata, or answer-field leakage fail closed.
- Added focused tests for blinding, randomization, packet manifest digests, malformed labels, and exact agreement. W0 remains unexecuted pending two human reviewers.

## 2026-07-23 — Sealed-challenge reproduction trial

- Added `scripts/run_reproduction_trial.py`, which runs a sealed challenge in a separate subprocess that receives only the fixture, compares the independently computed result to the sealed expected result, records access policy/lab evidence, and rejects a tampered expected answer.
- Generated `artifacts/qualification-evidence/20260723T082356Z-reproduction_v1/` with `qualified_claim=false`.
- Added `verify_reproduction_evidence_package()` and clear-path wiring; package integrity is verified while the local-lab limitation and Wave-0 refuse predicate remain explicit.
- Added tamper, digest, and non-clearing regression tests.

## 2026-07-23 — Local hostile-workload chaos trial

- Added `scripts/run_chaos_drill_trial.py`, exercising default-deny/revocation, self-authorization denial, kill-switch and cancellation fail-safe paths, and the full declared fail-safe trigger set.
- Generated `artifacts/qualification-evidence/chaos-drills-v1/` with policy receipts, independent-verifier output, tamper rejection, and `qualified_claim=false`.
- Added `verify_chaos_evidence_package()` and clear-path wiring plus regression tests; local evidence is retained while production chaos acceptance remains outstanding.

## 2026-07-23 — Formal-model toolchain probe

- Added `scripts/run_formal_model_probe.py`, which records the independent TLA+ source, Java/TLC/Apalache availability, checker invocation status, and counterexample-bundle state without fabricating a proof.
- Generated `artifacts/qualification-evidence/20260723T083058Z-formal_model_probe_v1/` with `qualified_claim=false`.
- Added digest verification and clear-path wiring; the formal blocker remains active with an explicit `formal_toolchain_not_ready` reason until a real checker run is retained.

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
