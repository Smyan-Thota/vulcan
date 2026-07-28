# Continuum execution status

Updated: 2026-07-23T08:37:58Z

## Branch
`feature/vulcan-continuum-wave0` (local only — do not push unless authorized)

## Current phase
**D-005 reviewer-gate preparation** — blinded reviewer packets/scoring, process-oracle evidence, disconnected evidence-bundle trial, sealed-challenge reproduction evidence, local chaos-drill evidence, formal toolchain probe, and digest-verified clear-gate wiring complete; still **0 qualified**.

## Active slice
Reviewer-label validation, blinded randomized packet generation, and pairwise agreement analysis are implemented. Real evidence packages now exist for the process oracle, evidence completeness, sealed-challenge reproduction, local chaos drills, and formal toolchain state: `artifacts/qualification-evidence/20260723T080239Z-process_oracle_v1/`, `artifacts/qualification-evidence/20260723T081034Z-bundle_evidence_v1/`, `artifacts/qualification-evidence/20260723T082356Z-reproduction_v1/`, `artifacts/qualification-evidence/chaos-drills-v1/`, and `artifacts/qualification-evidence/20260723T083058Z-formal_model_probe_v1/`. These record complete local trials, disconnected verification/tamper rejection, and digest-verified clear-path evidence. These packages still do not clear readiness because Wave-0 production provenance, OS isolation, independent-lab governance, production chaos acceptance, model-checker execution, reviewer execution, and the remaining blockers are not satisfied.

## Latest tip
`72880e7` — incomplete formal-model evidence package landed; stub_oracle evidence package present.

## Ledger snapshot
- unimplemented: **0**
- implemented_unqualified: **186**
- qualified: **0**

## Evidence packages
- `artifacts/qualification-evidence/20260723T065251Z-stub_oracle_only/` — stub_oracle_only=`evidence_recorded`
- `artifacts/qualification-evidence/20260723T070907Z-formal_model_not_model_checked/` — formal=`incomplete`
- `artifacts/qualification-evidence/20260723T080239Z-process_oracle_v1/` — stub_oracle_only=`evidence_recorded`
- `artifacts/qualification-evidence/20260723T081034Z-bundle_evidence_v1/` — evidence_completeness_ungated=`evidence_recorded`
- `artifacts/qualification-evidence/20260723T082356Z-reproduction_v1/` — no_independent_reproduction=`evidence_recorded`
- `artifacts/qualification-evidence/chaos-drills-v1/` — no_chaos_drills=`evidence_recorded`
- `artifacts/qualification-evidence/20260723T083058Z-formal_model_probe_v1/` — formal_model_not_model_checked=`incomplete`
- `artifacts/continuum/w0_review_packets/20260723T081856Z/` — blinded W0 packets; labels absent by design
- Remaining external gates: live provider credentials, OS-enforced oracle isolation, independent-lab/production chaos governance, human reviewer execution, and a real TLC/Apalache run; local evidence for chaos/reproduction is recorded but does not qualify.

## Next when resumed
1. Give the generated blinded packets to two independent reviewers, collect complete JSON labels, and run the preregistered scorer.
2. Replace process-only oracle isolation with an independently enforced microVM/container trial and retain the disconnected verifier evidence.
3. Install Java+TLC/Apalache before re-running formal and preserve the model-checker output in a digest-verified package.
4. Re-run the local trials in the clean qualification environment after the external predicates are supplied; do not remove any `wave0_stub_refuses_clear` predicate until every production evidence predicate is met.

## Loop
**OFF** — `/tmp/vulcan_continuum_loop.sh` disabled; do not re-arm unless user asks.

## 2026-07-27 — CCR landed

Certified Causal Replay (CCR) is implemented and verified: every agent run can
be sealed into a signed (Ed25519), tamper-evident bundle that is also a
deterministic full-environment replay tape; a counterfactual fork engine
computes causal blame via drop-interventions; a pure-Python LTLf oracle judges
temporal properties as an independent process; chaos drills are judged by those
formal properties; and an anytime-valid sequential statistics gate certifies
claims only when the bound crosses. Demo: `bash scripts/run_ccr_demo.sh`.
Decision record: `docs/adr/0001-certified-causal-replay.md`. Vocabulary and
module map: `CONTEXT.md` (repo root).

What CCR does **not** clear — the six readiness blockers stand unchanged:

- **B-003 / live providers** — no live model provider credentials; CCR records
  and replays from recordings, it does not exercise a live model.
- **OS-enforced oracle isolation** — CCR's oracle boundary is process-level,
  not an OS-level sandbox (microVM/container).
- **Production chaos acceptance** — chaos drills run locally; no independently
  operated chaos program has accepted them.
- **Real TLC run** — the formal toolchain probe records TLA+ source and tool
  availability but no model-checker execution has occurred.
- **Independent-lab reproduction** — reproduction evidence is local fixture
  work, not an independently governed external lab.
- **Human reviewer labels** — blinded reviewer packets exist but no two human
  reviewers have submitted labels; reviewer agreement is unexecuted.

CCR's own honest limits: exact replay proves harness/environment determinism,
not model determinism (model responses are replayed from recordings, labeled);
process-level isolation is not OS-level isolation. These limits do not retire
any blocker above.
