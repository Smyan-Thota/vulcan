# CONTEXT — Vulcan Certified Causal Replay (CCR)

Date: 2026-07-28

A glossary for the CCR vocabulary and a map of where each piece lives. Code is
the source of truth; this file carries only names, why, and where. See
`docs/adr/0001-certified-causal-replay.md` for the CCR decision record and
`docs/adr/0002-certified-self-repair.md` for the CSR decision record.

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
