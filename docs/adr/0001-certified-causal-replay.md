# ADR 0001 — Certified Causal Replay (CCR)

Date: 2026-07-27

## Status

Accepted.

## Context

Vulcan is a reliability lab for AI coding agents. Before this decision, the
Wave-0 measurement constitution was already in place: a fail-closed claim
model, a requirement ledger, and a set of evidence packages that recorded
local trials. A mid-project audit said: stop adding more contract modules,
and instead build one real, portable evidence trial that a stranger could
verify offline.

A 2026 research pass compared existing provenance and replay tooling and
found a gap: provenance tools (which sign what ran) cannot replay a run, and
replay tools (which re-execute a run) are not signed. No off-the-shelf tool
fused a signed, sealed, re-executable record of an agent run with a causal
blame verdict and a formal property oracle. Vulcan needed that fused object
to make any future qualification claim auditable from the outside.

## Decision

Build **Certified Causal Replay (CCR)**: one fused artifact chain that turns
a single agent run into a sealed, signed, tamper-evident bundle which is also
a deterministic full-environment replay tape. CCR combines four things:

1. **Re-executable proof bundles.** A `WorldTape` records each shell step plus
   the workspace tree hashes that bracket it, all content-addressed. The tape
   and its snapshot are sealed into a bundle with an Ed25519 signature; a
   disconnected verifier re-checks integrity and `certified_verify` actually
   re-runs the tape to prove it reproduces the recorded outcome.
2. **Drop-intervention causal attribution.** A counterfactual fork engine
   replays a tape with one step dropped, replaced, or patched, and a fixture
   oracle judges each branch. `attribute_by_drop` finds the single recorded
   step whose drop flips the oracle from failing to passing.
3. **LTLf property oracle.** A pure-Python linear-temporal-logic-over-finite-
   traces evaluator (`evaluate`) judges formal properties of a tape's trace
   as an independent process, instead of ad-hoc assertions.
4. **Anytime-valid sequential statistics.** `sequential_certify` only emits a
   certification claim once a sequential lower bound crosses the threshold at
   some prefix; the crossing stands for all later outcomes, so later failures
   cannot un-certify a run.

Two deliberate v1 choices, both reversible:

- **Drop-intervention over Shapley-style attribution.** Drop-intervention is
  simpler, gives a single blamed step (not a fractional share), and is
  testable against planted ground truth (the chaos drills inject a known
  failure cause and check the blamed step matches). Shapley was deferred.
- **Pure-Python LTLf over MONA/flloat.** A from-scratch evaluator adds no Java
  or native dependency and needs no string parser (formulas are built as
  frozen dataclasses). The cost is no automaton minimization, which is fine
  for the short finite traces CCR actually judges.

## Consequences

This decision clears a path toward a portable, externally verifiable evidence
trial: a stranger with only a bundle directory and a public key can confirm a
run is untampered and re-executes to its recorded outcome, read the formal
property verdicts, and check the statistical certification sentence. It also
gives the chaos drills a formal judge (the LTLf properties) and the
attribution engine a testable correctness check (planted ground truth).

It does **not** clear Wave-0 readiness. The six blockers stand unchanged:

- **B-003 / live providers** — no live model provider credentials; CCR
  records and replays from recordings, it does not exercise a live model.
- **OS-enforced oracle isolation** — CCR's process-level oracle boundary is
  not an OS-level sandbox (microVM/container). The honest limit below states
  this explicitly.
- **Production chaos acceptance** — chaos drills run locally; no independently
  operated container/microVM/cyber-range chaos program has accepted them.
- **Real TLC run** — the formal toolchain probe records TLA+ source and
  tool availability but no model-checker execution has occurred.
- **Independent-lab reproduction** — reproduction evidence is local fixture
  work, not an independently governed external lab.
- **Human reviewer labels** — blinded reviewer packets exist but no two human
  reviewers have submitted labels; reviewer agreement is unexecuted.

## Honest limits

Exact replay proves **harness and environment determinism**, not **model
determinism**. Model responses are replayed from recordings and are labeled
as such; CCR never claims a model is deterministic from a replay alone.

Process-level isolation is **not** OS-level isolation. The LTLf oracle and the
fixture oracle run in separate Python processes with scrubbed environments,
which is stronger than in-process but is not a microVM or hardware-enforced
boundary. Any claim that depends on OS-level isolation must wait for that
boundary to exist.

_Anchors:_
src/vulcan_continuum/ccr/tape.py::WorldTape
src/vulcan_continuum/ccr/certified_verify.py::certified_verify
src/vulcan_continuum/ccr/attribution.py::attribute_by_drop
src/vulcan_continuum/ccr/ltl.py::evaluate
src/vulcan_continuum/ccr/stats.py::sequential_certify
