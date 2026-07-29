# ADR 0002 — Certified Self-Repair (CSR)

Date: 2026-07-28

## Status

Accepted.

## Context

ADR 0001 built Certified Causal Replay (CCR): a single agent run becomes a
sealed, signed, tamper-evident bundle that is also a deterministic replay tape,
and a counterfactual fork engine attributes blame by drop-intervention. CCR
could say *which* recorded step caused a fault. It could not, on its own, say
that a proposed fix for that fault was correct, minimal, or honest under
adversarial pressure. The natural next question, asked by the same audit that
produced ADR 0001, was: can a repair be certified with the same rigor as the
replay it is judged against?

A 2025–26 research pass on agent self-repair found a cluster of documented
failure modes that any honest certification has to defeat:

- **Shotgun patches** — large diffs that touch many files, where the actually
  causal edit is buried among irrelevant ones. They pass oracles by accident
  and are hard to audit.
- **Symptom-masking** — an edit that silences the observable failure without
  removing the cause (for example, broadening an exception), so the fault
  persists structurally.
- **Regression** — a fix that repairs the target fault but breaks a previously
  passing behavior.
- **Overfit and test-tampering** — a fix that memorizes the visible test, or
  edits the test/oracle itself to pass. Recent agent-repair evaluations report
  roughly 21–25% overfit rates on held-out tests (arXiv 2511.16858), and
  reward-hacking by disabling tests has been observed in agentic coding
  benchmarks (Baker et al. 2025).

The gap in prior art (surveyed July 2026) is that no single system fuses
*counterfactual attribution-constrained repair* with *hidden-oracle
validation*, *ddmin minimization*, *e-process certification*, and *sealed
provenance*. CausalFlow (arXiv 2605.25338) does attribution-guided minimal
repair but validates only by same-instance re-execution. AgentTether
(2607.06273) localizes and repairs but accepts heuristically. The Statistical
Gödel Machine / PACE line self-edits with e-values but without localization.
Each defeats a subset of the failure modes above; none defeats all of them in
one auditable chain.

## Decision

Build **Certified Self-Repair (CSR)** on top of CCR. Treat a repair as an
intervention on a tape: the fix is applied to a recorded run and judged by
re-executing the counterfactual, so a repair inherits the same replay
determinism and the same sealed provenance as the run it repairs. CSR adds a
proposal model, four gates in fixed order, a minimizer, a sealed repair bundle,
and an e-process certification over healed drills.

1. **Repair proposal + fail-closed lease.** A `RepairProposal` is a list of
   `RepairPatch` edits plus the attribution it claims to fix. `validate_proposal`
   enforces a lease: forbidden path parts (`tests`, `oracle.py`, `manifest.json`,
   `inject_failure.py`) take precedence over the manifest allowlist, so a
   proposal that touches the tests or the oracle is rejected before any gate
   runs.
2. **Four gates, fixed order, all always evaluated** (except honest
   abstention). `attempt_repair` runs them and returns a `RepairOutcome` of
   `GateResult`s:
   - **Footprint gate** — the patched paths must be a subset of the blamed
     step's footprint (`step_footprint`), and the proposal's attribution must
     be bound to *this* tape. Defeats shotgun patches: you may only edit what
     the blamed step actually touched.
   - **Counterfactual gate** — the fix applied right after the fault, replayed
     via `replay_prefix` + `diff_workspaces`, must pass the fixture oracle.
     Defeats symptom-masking: the cause, not the symptom, must be removed.
   - **Visible oracle gate** — the patched tape re-executes and passes the
     same visible oracle that originally failed. Defeats regression.
   - **Holdout oracle gate** — `run_holdout_oracle` recopies pristine fixture
     tests over a temp copy of the workspace and runs hidden parametrized
     tests (`HIDDEN_TESTS`) the proposer never saw. Defeats overfit and
     test-tampering by construction: the proposer cannot edit tests it does
     not receive, and cannot memorize a hidden case.
   A repair is accepted iff all four pass. Foreign attribution (the proposal
   claims a step on a different tape) and abstaining attribution both fail
   closed with honest details recorded.
3. **Deterministic zero-LLM proposer.** `propose_revert` reverts the
   footprint-modified files to their pre-step content and abstains (`None`)
   on no blame, empty footprint, or non-revertible paths. This gives a
   reproducible proposer that needs no model credentials, so the certification
   can be re-run offline.
4. **ddmin minimization as causality evidence.** `minimize_proposal` reduces
   the accepted proposal to the smallest hunk set that still passes
   `attempt_repair`, re-validated through the same four gates. Minimality is
   treated as evidence that the surviving edit is causal, not coincidental.
5. **Uniform proposer interface + offline LLM-shaped adapter.**
   `RepairProposer` is the protocol and `build_repair_prompt` is the shared
   prompt builder; `RecordedLlmProposer` is an offline adapter that plays back
   a recorded OpenAI-compatible completion and requires a strict fenced
   `repair` block. A confused or malformed LLM response is an abstention,
   never a crash. The prompt never contains the words "holdout" or "hidden"
   (test-enforced), so the proposer cannot be told what it must not see.
6. **Sealed repair provenance.** `seal_repair_bundle` extends the CCR chain —
   run bundle → attribution bundle → repair bundle — with one
   `CCR_REPAIR_EVENT` envelope per sealed repair, tamper-evident and
   re-verifiable offline.
7. **Heal campaign + e-process certification.** `run_heal_campaign` runs the
   loop — drill → attribute → propose → four gates → minimize → re-run
   `attempt_repair` with the minimized proposal → seal → verify-back (source
   bundle via `certified_verify` re-execution; repair bundle via the
   disconnected verifier) — and feeds the sabotage heals to `eprocess_certify`.
   The e-process is a likelihood-ratio test martingale: a success multiplies
   the evidence by `p1/p0` and a failure by `(1-p1)/(1-p0)`; certification
   fires when the running maximum evidence `max_e` first reaches `1/delta`.

Two deliberate v1 choices, both reversible:

- **An e-process over the Hoeffding-style fixed-horizon gate.** The heal claim
  is monitored continuously across drills, and we want a single sentence
  ("certified at crossing trial *n*") that is valid under optional stopping.
  An e-process gives multiplicative evidence accumulation, exact crossing
  semantics (the claim is certified at the *first* prefix where `max_e ≥
  1/delta`), and validity under continuous monitoring by Ville's inequality.
  A fixed-horizon bound would either ignore early stopping or require a
  pre-registered *n*. This lineage is the SGM/PACE line of self-improvement
  gates; CSR reuses it for repair rather than for self-edit of the agent
  itself.
- **A revert proposer for v1, not a live LLM proposer.** Revert is
  deterministic and needs no credentials, so the certification sentence can be
  reproduced by a stranger offline. The live, human-gated LLM proposer
  (packet P8.4) is deferred. The honest limit below states exactly what this
  bounds.

## Consequences

This decision gives the chaos drills a closed loop from fault to certified
repair: a sabotaged run is drilled, blamed by CCR attribution, repaired by a
proposer, judged by four gates, minimized, sealed, and counted as evidence in
an e-process that certifies the *heal* claim under continuous monitoring. The
verified demo (18-drill campaign) shows 6/6 sabotage drills healed, every
accepted repair minimized to 1 hunk, and the e-process certifying at crossing
trial 6 with `final_e = 34.0122` (p0=0.5, p1=0.9, delta=0.05). A separate n=6
test campaign honestly does *not* certify at n=2 (`e = 3.24 < 20`), which is
the gate working as intended.

It does **not** clear Wave-0 readiness. The six blockers from ADR 0001 stand
unchanged, and CSR clears none of them:

- **B-003 / live providers** — the v1 proposer is revert, not a live model; the
  recorded-LLM adapter plays back a recording and does not exercise a live
  model.
- **OS-enforced oracle isolation** — the holdout oracle runs in-process within
  the harness boundary; it is procedural isolation, not an OS-level sandbox.
- **Production chaos acceptance** — heal drills run locally; no independently
  operated chaos program has accepted them.
- **Real TLC run** — CSR adds no formal-model execution.
- **Independent-lab reproduction** — heal evidence is local fixture work, not
  an independently governed external lab.
- **Human reviewer labels** — CSR adds no reviewer execution.

## Honest limits

The v1 revert proposer heals **state-corruption faults only**: it reverts
footprint-modified files to pre-step content, so it can remove a sabotage that
corrupted state, but it cannot synthesize a novel fix for a logic bug. Novel-bug
synthesis awaits the human-gated live LLM proposer (P8.4). The precise certified
claim is therefore *certified self-healing of state-corrupting faults* on the
drilled fault distribution — not self-healing in general.

The holdout oracle is handcrafted per fixture. Its protection is procedural and
lives within the harness boundary: the proposer is not handed the hidden tests,
and forbidden path parts block test/oracle edits. It is not a cryptographic
boundary; an attacker who controls the harness source could change `HIDDEN_TESTS`.
OS-level isolation (the open blocker above) is what would make this boundary
enforced rather than conventional.

Certification covers the *drilled* fault distribution. The e-process certifies
that the heal rate on the drills crosses the threshold; it does not certify
performance on a fault distribution the drills did not sample. The six
qualification blockers remain open — CSR adds capability, not qualification.

_Anchors:_
src/vulcan_continuum/ccr/repair_types.py::RepairProposal
src/vulcan_continuum/ccr/repair_types.py::RepairPatch
src/vulcan_continuum/ccr/repair_types.py::validate_proposal
src/vulcan_continuum/ccr/repair_types.py::FORBIDDEN_PATH_PARTS
src/vulcan_continuum/ccr/state.py::replay_prefix
src/vulcan_continuum/ccr/state.py::step_footprint
src/vulcan_continuum/ccr/state.py::diff_workspaces
src/vulcan_continuum/ccr/holdout.py::run_holdout_oracle
src/vulcan_continuum/ccr/holdout.py::HIDDEN_TESTS
src/vulcan_continuum/ccr/repair_engine.py::attempt_repair
src/vulcan_continuum/ccr/repair_engine.py::RepairOutcome
src/vulcan_continuum/ccr/repair_engine.py::GateResult
src/vulcan_continuum/ccr/proof_bundle.py::seal_repair_bundle
src/vulcan_continuum/ccr/proof_bundle.py::CCR_REPAIR_EVENT
src/vulcan_continuum/ccr/proposers/revert.py::propose_revert
src/vulcan_continuum/ccr/minimize.py::minimize_proposal
src/vulcan_continuum/ccr/proposers/protocol.py::RepairProposer
src/vulcan_continuum/ccr/proposers/protocol.py::build_repair_prompt
src/vulcan_continuum/ccr/proposers/recorded_llm.py::RecordedLlmProposer
src/vulcan_continuum/ccr/eprocess.py::eprocess_certify
src/vulcan_continuum/ccr/eprocess.py::EProcessVerdict
src/vulcan_continuum/ccr/heal_campaign.py::run_heal_campaign
src/vulcan_continuum/ccr/heal_campaign.py::HealSummary
src/vulcan_continuum/ccr/heal_campaign.py::HealRow
src/vulcan_continuum/ccr/report.py::render_full_report
