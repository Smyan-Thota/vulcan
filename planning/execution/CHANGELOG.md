# CHANGELOG

## 2026-07-29 — Qualification Endgame tooling landed (P11..P18)

Plan file: `~/.cursor/plans/qualification_endgame_7d41a2c9.plan.md` (16 packets,
P11.1..P18.3). Two-sided per blocker: real evidence producers + digest-verified
packages, and real fail-closed clear policies (v1) that are NOT activated. The
wave-0 refuse-always stubs stay bound. Decision record:
`docs/adr/0003-qualification-endgame-tooling.md`. No blocker is cleared; no
requirement is marked `qualified` by this landing.

- **Phase 11 (oracle isolation)** — Added `src/vulcan_continuum/ccr/sandbox.py`
  (`SandboxSpec`, `SandboxResult`, `detect_runtime`, `run_sandboxed` — hardened
  container chokepoint: `--read-only` rootfs, `no-new-privileges`, `cap-drop ALL`
  + `DAC_OVERRIDE`, bounded `/tmp` tmpfs, `--network none`, fail-closed). Added
  `docker/Dockerfile.ccr-oracle` + `scripts/build_oracle_image.sh` (pinned image
  `vulcan-ccr-oracle:1`). EDITed `src/vulcan_continuum/ccr/fork_engine.py`
  (`run_oracle_detailed`, `OracleRun`, `CCR_ORACLE_ISOLATION` container mode) and
  `src/vulcan_continuum/ccr/holdout.py` (`HoldoutVerdict.isolation`, container
  mode). Added `scripts/run_sandboxed_oracle_evidence.py`. Added tests
  `tests/continuum/ccr/test_sandbox.py`, `test_sandboxed_oracles.py`,
  `test_isolation_probes.py` (3 live escape probes + guard),
  `test_oracle_isolation_evidence.py`.
- **Phase 12 (formal)** — Added `formal/csr_repair.tla` + `formal/csr_repair.cfg`
  (189 states, TLC clean, 4 invariants) and `tests/continuum/ccr/test_formal_csr_conformance.py`
  (pins the model to `repair_engine` semantics). Added
  `scripts/run_csr_formal_evidence.py` and `tests/continuum/ccr/test_csr_formal_evidence.py`.
  KNOWN GAP: the wave-0 `verify_formal_model_evidence_package` only accepts the
  wave-0 probe shape; the v1 formal policy verifies real-TLC packages directly.
- **Phase 13 (live keys)** — EDITed `src/vulcan_continuum/ccr/heal_campaign.py`
  (`run_heal_campaign` `proposers=` param, `HealRow.proposer_id`; defaults
  unchanged). Added `src/vulcan_continuum/ccr/live_campaign.py`
  (`run_live_heal_campaign`, `write_live_keys_evidence` — host-only base url,
  key-leak-free) and `scripts/run_live_heal_campaign.py` (exit 3 no-key). Added
  `.github/workflows/ci.yml` + `.github/workflows/nightly-live.yml` (SHA-pinned
  actions, exit-3 guard, artifact upload). Added tests
  `tests/continuum/ccr/test_live_campaign.py` and
  `tests/continuum/test_ci_workflows.py`. Verified live once with GLM 5.2 via
  OpenCode Zen.
- **Phase 14 (reviewer gate tooling)** — Added `scripts/validate_reviewer_submission.py`
  (fail-closed intake, receipt JSON) and `scripts/package_reviewer_evidence.py`
  (two-reviewer package; agreement failure recorded honestly with exit 1;
  `blocker_id = "human_reviewer_labels"`, mapped to Gate W0 /
  `EXP-W0-CLAIM-TAXONOMY-001` / `EVL-W0-AGREEMENT`). Added tests
  `tests/continuum/test_reviewer_intake.py` and `tests/continuum/test_reviewer_evidence.py`.
- **Phase 15 (reproduction)** — Added `scripts/make_repro_kit.py` +
  `scripts/repro_kit_verify.py` (vendored single-file verifier: stdlib +
  `cryptography` only, no `vulcan_continuum` imports, mirrors
  `DisconnectedVerifier` + the evidence-log chain, receipt with
  `host_fingerprint`) + `scripts/package_reproduction_evidence.py` (`same_host`
  labeled honestly, `independent_host_attested` only for foreign hosts). Added
  tests `tests/continuum/ccr/test_repro_kit.py` and
  `tests/continuum/ccr/test_reproduction_evidence.py`.
- **Phase 16 (chaos acceptance)** — Added `scripts/make_chaos_dossier.py`
  (campaigns + methodology + `DOSSIER_MANIFEST` walk) and
  `scripts/package_chaos_acceptance.py` (Ed25519-signed operator acceptance
  intake, fail-closed). Added tests `tests/continuum/ccr/test_chaos_dossier.py`.
- **Phase 17 (completeness)** — Added
  `src/vulcan_continuum/qualification/completeness_gate.py`
  (`scan_evidence_packages`, `completeness_verdict`, `PackageReport`,
  `ScanResult`, `CompletenessVerdict` — `qualified` is `Literal[False]` always)
  and `scripts/readiness_report.py`. Added tests
  `tests/continuum/test_completeness_gate.py`.
- **Phase 18 (clear policies)** — Added
  `src/vulcan_continuum/qualification/clear_policies_v1.py` (six REAL
  evidence-verifying clear policies, `ACTIVATED = False`; `CLEAR_GATE_INVENTORY`
  still binds the wave-0 stubs; chaos policy re-verifies the operator signature
  in-policy; reproduction policy refuses same-host-only evidence; formal policy
  checks real-TLC shape). Added tests
  `tests/continuum/test_clear_policies_v1.py`.
- **Docs (P18.3)** — Added `docs/adr/0003-qualification-endgame-tooling.md` and
  extended `CONTEXT.md` (repo root) with the Qualification Endgame glossary,
  module/script map, and anchors. Appended a dated section to
  `planning/execution/STATUS.md` with the per-phase summary, the
  `readiness_report.py` result (all six `evidence_recorded`, `complete=true`,
  and what that does NOT mean), and the HG-1..HG-6 instructions verbatim from
  the plan file.
- Qualification impact: the readiness scoreboard is `complete=true` (all six
  classic blockers `evidence_recorded`), but `qualified` is always `False` and
  the v1 clear policies are inert. No requirement is marked `qualified`; no
  blocker is cleared. Three blockers (`no_chaos_drills`,
  `no_independent_reproduction`, `evidence_completeness_ungated`) rest on
  wave-0-era packages pending stronger human-sourced packages.
- Test count: full suite green at **1299** tests (exit 0, 0 failures). Baseline
  at plan start was 1150, so the endgame delta is **+149** tests
  (`uv run pytest --collect-only -q` per-file sum, confirmed by a full
  `uv run pytest -q` run).

## 2026-07-28 — Certified Self-Repair (CSR) landed

- Added the CSR module set under `src/vulcan_continuum/ccr/`:
  `repair_types.py` (proposal + fail-closed lease), `state.py` (replay prefix,
  blame footprint, workspace diff), `holdout.py` (hidden holdout oracle),
  `repair_engine.py` (four-gate `attempt_repair`), `minimize.py` (ddmin
  minimizer), `eprocess.py` (e-process certification gate),
  `heal_campaign.py` (drill→attribute→propose→gates→minimize→seal loop),
  and the proposer package `proposers/` (`protocol.py`, `revert.py`,
  `recorded_llm.py`).
- Extended `src/vulcan_continuum/ccr/proof_bundle.py` with `seal_repair_bundle`
  and the `CCR_REPAIR_EVENT` envelope, extending the run→attribution→repair
  provenance chain.
- Extended `src/vulcan_continuum/ccr/report.py` with `render_full_report`,
  which adds the Self-healing section (render_report unchanged).
- Added CSR scripts under `scripts/`: `run_ccr_heal_campaign.py`, and
  `run_ccr_demo.sh` now ends with a heal stage.
- Added CSR tests under `tests/continuum/ccr/` covering repair types, state
  reconstruction, holdout oracle, repair engine, repair bundle, minimize,
  revert proposer, recorded-LLM proposer, e-process, heal campaign, heal
  report, and `test_repair_gaming.py` (10 adversarial cases: test-tamper,
  oracle-tamper, traversal, overfit, shotgun, stale binding, unblamed,
  in-run test-tamper, foreign attribution, foreign abstaining — all
  rejected). Full suite green at **1150** tests (exit 0, 0 failures); CCR
  baseline was 1043, so the CSR delta is **+107** tests
  (`uv run pytest --collect-only -q` per-file sum, confirmed by a full
  `uv run pytest -q` run).
- P8.4 (live LLM proposer) landed: added `src/vulcan_continuum/ccr/proposers/live_llm.py`
  (`LiveLlmProposer`, `proposer_id = "live_llm_v1"`) — one OpenAI-compatible chat
  call per repair, no retries; env contract `CSR_LLM_API_KEY`/`GLM_API_KEY`/`KIMI_API_KEY`,
  `CSR_LLM_BASE_URL`, `CSR_LLM_MODEL`; abstains on missing key, unreachable endpoint,
  or unparseable response; key never logged or stored. Added
  `tests/continuum/ccr/test_live_llm_proposer.py` (8 tests; the one live test skips
  unless a key env var is set). Added shared parser extraction `parse_repair_completion`
  in `proposers/recorded_llm.py` (add-only). Added `httpx>=0.27.0` to `pyproject.toml`
  dependencies (uv.lock synced). Verified: one live call through OpenCode Zen
  (`glm-5.2`) produced a repair accepted by all four gates.
- Added `docs/adr/0002-certified-self-repair.md` (decision record) and
  extended `CONTEXT.md` (repo root) with the CSR glossary and module/script map.
- Appended a dated CSR section to `planning/execution/STATUS.md` stating the
  precise certified claim (certified self-healing of state-corrupting faults
  on the F3 drill distribution, 6/6, e-process crossing at trial 6) and that
  the six readiness blockers remain open; flagged
  `src/repair_harness/repair/recipes.py` as deprecated-by-replacement (not
  deleted; deletion awaits explicit user approval).
- Qualification impact: CSR is `implemented_unqualified` capability; no
  requirement is marked `qualified` by this landing, and CSR clears none of
  the six readiness blockers.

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
