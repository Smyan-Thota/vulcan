# CONTEXT — Vulcan Certified Causal Replay (CCR)

Date: 2026-07-29

A glossary for the CCR vocabulary and a map of where each piece lives. Code is
the source of truth; this file carries only names, why, and where. See
`docs/adr/0001-certified-causal-replay.md` for the CCR decision record,
`docs/adr/0002-certified-self-repair.md` for the CSR decision record, and
`docs/adr/0003-qualification-endgame-tooling.md` for the Qualification Endgame
tooling decision record. The endgame plan file is
`~/.cursor/plans/qualification_endgame_7d41a2c9.plan.md`.

## Glossary

- **World Tape** — a sealed, deterministic replay tape for one recorded run:
  every shell step plus the workspace tree hashes that bracket it, all
  content-addressed so the whole tape has one stable digest.
- **Proof bundle** — a portable, sealed folder that stores the tape, its
  snapshot, and per-step artifacts, bound by a manifest that is signed with
  Ed25519 and re-verifiable with no access to the original run.
- **Certified verification** — one call that proves a bundle is untampered
  (disconnected verifier + digest checks) **and** actually re-executes to the
  recorded outcome (replay with no mismatches).
- **Counterfactual fork** — replaying a sealed tape once unchanged (baseline)
  and once with one step dropped, replaced, or patched, then judging both
  branches with the fixture oracle to see whether the outcome flipped.
- **Drop-intervention** — the attribution method: drop each recorded step in
  order and find the single step whose drop flips the oracle from failing to
  passing; that step is blamed. Honest abstention (`None`) if no single drop
  flips.
- **LTLf property** — a linear-temporal-logic formula over a finite trace
  (LTLf = LTL over finite traces). CCR judges formal properties of a tape's
  trace this way instead of with ad-hoc asserts.
- **Chaos drill** — a seeded corruption of a clean scripted run (sabotage,
  garbage command, or disallowed command) sealed into its own bundle, then
  judged by the LTLf properties and the drop-attribution engine.
- **Anytime-valid bound** — a sequential statistical lower bound that, once it
  crosses a threshold at some prefix, certifies a claim for all later outcomes
  too; later failures cannot un-certify the run.

### CSR glossary

- **Repair proposal** — a list of `RepairPatch` edits plus the attribution it
  claims to fix, checked by a fail-closed lease (`validate_proposal`): forbidden
  path parts (tests, oracle, manifest, inject_failure) take precedence over
  the manifest allowlist, so a proposal that touches the tests or the oracle is
  rejected before any gate runs.
- **Blame footprint** — exactly which files the blamed step touched
  (`step_footprint`); the footprint gate requires patched paths to be a subset
  of it, so a repair may only edit what the blamed step actually changed.
- **Four gates** — the fixed-order acceptance checks in `attempt_repair`
  (footprint, counterfactual, visible oracle, holdout oracle), all always
  evaluated except honest abstention; a repair is accepted iff all four pass.
- **Holdout oracle** — pristine fixture tests recopied over a temp copy of the
  workspace plus hidden parametrized tests the proposer never saw; defeats
  test-tampering and overfit by construction (the proposer cannot edit tests it
  does not receive).
- **E-process** — a likelihood-ratio-test martingale over heal outcomes (success
  ×p1/p0, failure ×(1-p1)/(1-p0)); certification fires when the running max
  evidence first reaches 1/delta, valid under continuous monitoring (Ville).
- **Heal campaign** — the closed loop drill → attribute → propose → four gates
  → minimize → re-run → seal → verify-back, feeding sabotage heals to the
  e-process; non-sabotage drills abstain honestly (no blame, no proposal).
- **Revert proposer** — the deterministic zero-LLM proposer: reverts
  footprint-modified files to pre-step content; abstains on no blame, empty
  footprint, or non-revertible paths. Heals state-corruption faults only.
- **Recorded-LLM proposer** — an offline LLM-shaped adapter
  (`RecordedLlmProposer`) that plays back a recorded OpenAI-compatible
  completion and requires a strict fenced `repair` block; a confused LLM is an
  abstention, never a crash. The prompt never contains "holdout"/"hidden".

### Qualification Endgame glossary

- **Sandbox runner** — the container execution chokepoint (`ccr/sandbox.py`):
  runs a command inside a network-less, read-only-rootfs container with
  `cap-drop ALL` + `DAC_OVERRIDE`, `no-new-privileges`, and a bounded `/tmp`
  tmpfs. Fail-closed: no runtime or no image ⇒ `CcrError`, never a bare
  subprocess fallback.
- **Oracle image** — the fixed oracle judging environment `vulcan-ccr-oracle:1`
  (`docker/Dockerfile.ccr-oracle`, built by `scripts/build_oracle_image.sh`),
  preflighted with `image inspect` before every run so a verdict's isolation
  label is bound to an immutable judge.
- **Isolation label** — the `isolation` field on `OracleRun` and
  `HoldoutVerdict` (`"process"` or `"container"`), read from `CCR_ORACLE_ISOLATION`
  at call time; evidence can never claim isolation it did not have.
- **Escape probe** — an adversarial test (`tests/continuum/ccr/test_isolation_probes.py`)
  that builds a throwaway workspace whose oracle attempts a network egress, a
  write outside the workspace, or a read of a harness-side path, and asserts
  each attempt FAILS inside the sandbox.
- **Live campaign** — a key-gated heal campaign (`ccr/live_campaign.py`) whose
  proposer chain is live-LLM-first, revert-fallback; emits a live-keys evidence
  package recording only smoke facts (model, base-url host, proposer counts),
  never the key.
- **Reproduction kit** — a self-contained directory (`scripts/make_repro_kit.py`)
  a second machine runs offline: a sealed signed bundle, the public key, and a
  single-file vendored verifier with no `vulcan_continuum` imports.
- **Receipt** — the JSON a reproduction verifier prints on success
  (`scripts/repro_kit_verify.py`): bundle digest, verdict, host fingerprint,
  UTC. Fail-closed: every check must pass before a receipt is emitted.
- **Host fingerprint** — sha256 of the platform tuple in a reproduction
  receipt; same-machine receipts are labeled `same_host=true` (honestly
  recorded, not refused) and do NOT clear the reproduction blocker.
- **Chaos dossier** — the reviewable artifact an external operator accepts
  (`scripts/make_chaos_dossier.py`): fresh chaos + heal campaigns, their
  summaries, the e-process verdict, methodology, and a `DOSSIER_MANIFEST`
  digest walk.
- **Acceptance statement** — a signed JSON statement an external operator
  returns (`operator_name`, `dossier_manifest_digest`, `accepted: true`,
  `statement`, `signed_at`) plus an Ed25519 signature over its canonical JSON
  by the operator's key; packaged by `scripts/package_chaos_acceptance.py`.
- **Completeness verdict** — the scoreboard
  (`qualification/completeness_gate.py`): per-blocker status ∈ `no_evidence`,
  `evidence_invalid`, `evidence_recorded`; `complete` iff all six recorded;
  `qualified` is always `False`.
- **Readiness report** — the human-readable view of the completeness verdict
  (`scripts/readiness_report.py`): a per-blocker table plus the verdict JSON;
  exit 0 if complete else 1. PASS (complete) is not QUALIFIED.
- **Clear policy v1** — a real, fail-closed per-blocker policy
  (`qualification/clear_policies_v1.py`) that verifies a complete evidence
  package and returns the checklist with that one blocker dropped. Six
  functions, one per blocker. Inert until activation.
- **Activated flag** — the `ACTIVATED = False` module constant in
  `clear_policies_v1.py`; until a human-gated packet flips it AND rebinds
  `CLEAR_GATE_INVENTORY` to the v1 policies, clearing is impossible.

## Where things live — CCR modules

All under `src/vulcan_continuum/ccr/`:

- `tape.py` — the `WorldTape` and `TapeStep` data models and the tape digest.
- `snapshot.py` — byte-reproducible workspace tar snapshots and cache-safe tree hashes.
- `recorder.py` — runs a fixture/script in an isolated workspace and seals a `WorldTape`.
- `replayer.py` — restores a snapshot and re-runs a tape, reporting divergences.
- `proof_bundle.py` — seals a tape (and an attribution verdict) into a signed, verifiable bundle.
- `ed25519_signing.py` — real Ed25519 signing keys and trust store for bundle signatures.
- `certified_verify.py` — one-call crypto integrity plus faithful re-execution.
- `interventions.py` — the typed counterfactual edit model and the pure `plan_steps` planner.
- `fork_engine.py` — runs a counterfactual over a sealed tape and judges both branches.
- `attribution.py` — blinded blame by drop-intervention; abstains honestly when no flip.
- `ltl.py` — the pure-Python LTLf formula AST and `evaluate` (no parser, no native deps).
- `properties.py` — turns a tape into a proposition trace and checks the CCR properties.
- `chaos.py` — seeded chaos operators that corrupt one step of a clean scripted run.
- `campaign.py` — runs N seeded chaos drills and persists per-drill evidence plus a summary.
- `stats.py` — the anytime-valid sequential certification gate.
- `report.py` — renders the flagship self-contained HTML demo report.

## Where things live — CSR modules

All under `src/vulcan_continuum/ccr/`:

- `repair_types.py` — `RepairProposal`/`RepairPatch` models and the fail-closed lease validator `validate_proposal` (`FORBIDDEN_PATH_PARTS`).
- `state.py` — state reconstruction for repair: `replay_prefix`, `step_footprint` (the blame footprint), `diff_workspaces`.
- `holdout.py` — the hidden holdout oracle `run_holdout_oracle` and its `HIDDEN_TESTS` table.
- `repair_engine.py` — `attempt_repair` and the four-gate result models `RepairOutcome`/`GateResult`.
- `proof_bundle.py` — `seal_repair_bundle` extends the run→attribution→repair provenance chain (`CCR_REPAIR_EVENT`).
- `proposers/revert.py` — the deterministic zero-LLM `propose_revert` proposer.
- `minimize.py` — the ddmin hunk minimizer `minimize_proposal`, re-validated through `attempt_repair`.
- `proposers/protocol.py` — the `RepairProposer` protocol and shared `build_repair_prompt`.
- `proposers/recorded_llm.py` — the offline LLM-shaped adapter `RecordedLlmProposer`.
- `eprocess.py` — the e-process certification gate `eprocess_certify` and `EProcessVerdict`.
- `heal_campaign.py` — `run_heal_campaign` and the `HealSummary`/`HealRow` models.
- `report.py` — `render_full_report` adds the Self-healing section (render_report unchanged).

## Where things live — CCR scripts

All under `scripts/`:

- `ccr_record.py` — record a fixture run and seal a CCR bundle.
- `ccr_verify.py` — disconnected verify (and certified re-execution) of a CCR bundle.
- `ccr_ltl_oracle.py` — run the LTLf property oracle over a sealed bundle.
- `run_ccr_chaos_campaign.py` — run a full seeded chaos campaign and write its summary.
- `run_ccr_demo.sh` — the end-to-end CCR demo (record, verify, attribute, campaign, report).
- `run_chaos_drill_trial.py` — single chaos-drill evidence trial.
- `run_evidence_bundle_trial.py` — disconnected evidence-completeness trial.
- `run_reproduction_trial.py` — sealed-challenge reproduction trial.
- `run_process_oracle_evidence.py` — process-oracle isolation evidence trial.
- `run_formal_model_probe.py` — formal-model toolchain probe (TLA+/TLC/Apalache).
- `prepare_reviewer_packets.py` — generate blinded reviewer packets.
- `score_reviewer_agreement.py` — score reviewer-label agreement.
- `clean-verify.sh` — clean venv from lockfile plus full pytest.
- `continuum-verify.sh` — continuum pytest plus blocker summary (PASS is not QUALIFIED).
- `morning-demo.sh` — legacy morning demo plus targeted tests.

## Where things live — CSR scripts

All under `scripts/`:

- `run_ccr_heal_campaign.py` — run a seeded heal campaign and write its summary.
- `run_ccr_demo.sh` — now ends with a heal stage after the CCR demo (record, verify, attribute, campaign, report, heal).

## Where things live — Qualification Endgame modules

- `src/vulcan_continuum/ccr/sandbox.py` — the container sandbox chokepoint:
  `SandboxSpec`, `run_sandboxed`, `detect_runtime` (fail-closed, pinned image).
- `src/vulcan_continuum/ccr/fork_engine.py` — `run_oracle_detailed` and
  `OracleRun` carry the `isolation` label; container mode routes through the
  sandbox behind `CCR_ORACLE_ISOLATION`.
- `src/vulcan_continuum/ccr/holdout.py` — `run_holdout_oracle` and
  `HoldoutVerdict` carry the `isolation` label; container mode routes through
  the sandbox behind `CCR_ORACLE_ISOLATION`.
- `src/vulcan_continuum/ccr/live_campaign.py` — `run_live_heal_campaign`
  (live-LLM-first, revert-fallback chain) and `write_live_keys_evidence`
  (host-only base url, key-leak-free).
- `src/vulcan_continuum/qualification/completeness_gate.py` —
  `scan_evidence_packages`, `completeness_verdict`, `CompletenessVerdict`
  (the scoreboard; `qualified` always `False`).
- `src/vulcan_continuum/qualification/clear_policies_v1.py` — six real
  per-blocker clear policies + `ACTIVATED = False`; inert, seam-tested.
- `src/vulcan_continuum/qualification/model_check_clear.py` —
  `verify_formal_model_evidence_package`, the wave-0 formal verifier (shape-
  limited to the probe package; the v1 formal policy does its own digest walk).
- `formal/csr_repair.tla` / `formal/csr_repair.cfg` — the CSR repair-lifecycle
  TLA+ spec (189 states, TLC clean, 4 invariants).

## Where things live — Qualification Endgame scripts

All under `scripts/`:

- `build_oracle_image.sh` — build the pinned `vulcan-ccr-oracle:1` image.
- `run_sandboxed_oracle_evidence.py` — produce the oracle-isolation evidence
  package (container mode, `boundary.json`, `verdict.json`, `oracle_execution.log`).
- `run_csr_formal_evidence.py` — produce the CSR formal (real-TLC) evidence
  package in the P4.4 shape.
- `run_live_heal_campaign.py` — run a key-gated live heal campaign and write
  its evidence (exit 3 no-key).
- `validate_reviewer_submission.py` — fail-closed reviewer-label intake
  validator (emits a receipt JSON).
- `package_reviewer_evidence.py` — package two validated reviewer submissions
  + the agreement report (`blocker_id = "human_reviewer_labels"`, mapped to
  Gate W0 / `EXP-W0-CLAIM-TAXONOMY-001` / `EVL-W0-AGREEMENT`).
- `make_repro_kit.py` — build the self-contained reproduction kit.
- `repro_kit_verify.py` — the vendored single-file verifier (stdlib +
  `cryptography` only, no `vulcan_continuum` imports); copied into the kit.
- `package_reproduction_evidence.py` — validate returned receipts and package
  reproduction evidence (`same_host` labeled honestly, `independent_host_attested`
  only for foreign hosts).
- `make_chaos_dossier.py` — emit the reviewable chaos dossier (campaigns +
  methodology + `DOSSIER_MANIFEST` walk).
- `package_chaos_acceptance.py` — validate an Ed25519-signed operator
  acceptance statement into an evidence package (fail-closed).
- `readiness_report.py` — print the completeness scoreboard table + verdict
  JSON (exit 0 if complete else 1).
- `.github/workflows/ci.yml` — full suite on push/PR (SHA-pinned actions,
  `CCR_ORACLE_ISOLATION=process`).
- `.github/workflows/nightly-live.yml` — nightly key-gated live campaign
  (SHA-pinned actions, exit-3 guard, artifact upload).

_Anchors:_
src/vulcan_continuum/ccr/tape.py::WorldTape
src/vulcan_continuum/ccr/certified_verify.py::certified_verify
src/vulcan_continuum/ccr/attribution.py::attribute_by_drop
src/vulcan_continuum/ccr/ltl.py::evaluate
src/vulcan_continuum/ccr/stats.py::sequential_certify
src/vulcan_continuum/ccr/campaign.py::run_campaign
src/vulcan_continuum/ccr/repair_types.py::validate_proposal
src/vulcan_continuum/ccr/repair_engine.py::attempt_repair
src/vulcan_continuum/ccr/holdout.py::run_holdout_oracle
src/vulcan_continuum/ccr/minimize.py::minimize_proposal
src/vulcan_continuum/ccr/proposers/revert.py::propose_revert
src/vulcan_continuum/ccr/proposers/recorded_llm.py::RecordedLlmProposer
src/vulcan_continuum/ccr/eprocess.py::eprocess_certify
src/vulcan_continuum/ccr/heal_campaign.py::run_heal_campaign
src/vulcan_continuum/ccr/report.py::render_full_report
src/vulcan_continuum/ccr/sandbox.py::run_sandboxed
src/vulcan_continuum/ccr/sandbox.py::SandboxSpec
src/vulcan_continuum/ccr/sandbox.py::detect_runtime
src/vulcan_continuum/ccr/fork_engine.py::run_oracle_detailed
src/vulcan_continuum/ccr/fork_engine.py::OracleRun
src/vulcan_continuum/ccr/holdout.py::HoldoutVerdict
src/vulcan_continuum/ccr/live_campaign.py::run_live_heal_campaign
src/vulcan_continuum/ccr/live_campaign.py::write_live_keys_evidence
src/vulcan_continuum/qualification/completeness_gate.py::scan_evidence_packages
src/vulcan_continuum/qualification/completeness_gate.py::completeness_verdict
src/vulcan_continuum/qualification/completeness_gate.py::CompletenessVerdict
src/vulcan_continuum/qualification/clear_policies_v1.py::ACTIVATED
src/vulcan_continuum/qualification/clear_policies_v1.py::clear_stub_oracle_v1
src/vulcan_continuum/qualification/clear_policies_v1.py::clear_live_keys_v1
src/vulcan_continuum/qualification/clear_policies_v1.py::clear_no_chaos_drills_v1
src/vulcan_continuum/qualification/clear_policies_v1.py::clear_formal_model_v1
src/vulcan_continuum/qualification/clear_policies_v1.py::clear_independent_reproduction_v1
src/vulcan_continuum/qualification/clear_policies_v1.py::clear_evidence_completeness_v1
src/vulcan_continuum/qualification/model_check_clear.py::verify_formal_model_evidence_package
