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

## 2026-07-28 — CSR landed

Certified Self-Repair (CSR) is implemented and verified on top of CCR. A repair
is treated as an intervention on a tape, so it inherits CCR's replay
determinism and sealed provenance. CSR adds a fail-closed repair-proposal lease,
four gates in fixed order (footprint, counterfactual, visible oracle, holdout
oracle), a ddmin minimizer re-validated through the gates, a sealed repair
bundle in the run→attribution→repair provenance chain, and an e-process
certification gate over healed drills. The deterministic zero-LLM revert
proposer makes the certification sentence reproducible offline. Decision
record: `docs/adr/0002-certified-self-repair.md`. Vocabulary and module map:
`CONTEXT.md` (repo root). Demo: `bash scripts/run_ccr_demo.sh` (now ends with a
heal stage).

P8.4 follow-on: a live OpenAI-compatible GLM/Kimi proposer
(`src/vulcan_continuum/ccr/proposers/live_llm.py`, `proposer_id = "live_llm_v1"`)
is implemented behind the same proposer protocol with the env-var contract
(`CSR_LLM_API_KEY`/`GLM_API_KEY`/`KIMI_API_KEY`, `CSR_LLM_BASE_URL`,
`CSR_LLM_MODEL`); its live test is key-gated and skips without a key, and a live
call was verified accepted by all four gates on 2026-07-28.

The precise certified claim: **certified self-healing of state-corrupting
faults on the F3 drill distribution, 6/6, e-process crossing at trial 6**
(`final_e = 34.0122`, p0=0.5, p1=0.9, delta=0.05); every accepted repair
minimized to 1 hunk. A separate n=6 test campaign honestly does not certify at
n=2 (`e = 3.24 < 20`).

What CSR does **not** clear — the six readiness blockers stand unchanged and
CSR clears none of them:

- **B-003 / live providers** — a live GLM/Kimi proposer is implemented and was
  verified once live (2026-07-28), but live provider keys are absent from the
  repo and CI, so live runs are not part of the offline-certified campaign; the
  certified campaign runs the deterministic revert proposer, and the recorded
  adapter plays back recordings.
- **OS-enforced oracle isolation** — the holdout oracle is procedural isolation
  within the harness boundary, not an OS-level sandbox (microVM/container).
- **Production chaos acceptance** — heal drills run locally; no independently
  operated chaos program has accepted them.
- **Real TLC run** — CSR adds no formal-model execution.
- **Independent-lab reproduction** — heal evidence is local fixture work, not
  an independently governed external lab.
- **Human reviewer labels** — CSR adds no reviewer execution.

CSR's own honest limits: the revert proposer heals state-corruption faults
only (novel-bug synthesis is available through the live proposer when env keys
are set, but the offline certification covers revert healing of state-corruption
faults only);
holdout tests are handcrafted per fixture and the protection is procedural
within the harness boundary, not cryptographic; certification covers the drilled
fault distribution, not self-healing in general. These limits retire no
blocker above.

### Deprecated-by-replacement (not deleted)

- `src/repair_harness/repair/recipes.py` — the legacy hand-written repair recipe
  ladder is superseded by CSR's gated repair pipeline. It is **not** deleted;
  deletion awaits explicit user approval. Listed here as a deletion candidate.

## 2026-07-29 — Qualification Endgame tooling landed (P11..P18)

The Qualification Endgame plan
(`~/.cursor/plans/qualification_endgame_7d41a2c9.plan.md`) landed its 16
executable packets. The endgame is two-sided per blocker: a real evidence
producer plus a digest-verified package, and a real fail-closed clear policy
(v1) that is NOT activated. The wave-0 refuse-always stubs stay bound. Decision
record: `docs/adr/0003-qualification-endgame-tooling.md`. Vocabulary and module
map: `CONTEXT.md` (repo root).

What landed per phase:

- **Phase 11 (oracle isolation)** — `ccr/sandbox.py` hardened container sandbox
  (`--read-only` rootfs, `no-new-privileges`, `cap-drop ALL` + `DAC_OVERRIDE`,
  bounded `/tmp` tmpfs, `--network none`); pinned image `vulcan-ccr-oracle:1`
  from `docker/Dockerfile.ccr-oracle` + `scripts/build_oracle_image.sh`;
  fail-closed when no runtime/image. Container mode wired into
  `fork_engine.run_oracle_detailed` + `holdout.run_holdout_oracle` behind
  `CCR_ORACLE_ISOLATION` (process default, isolation labeled in verdicts); 3
  live escape probes + guard in `tests/continuum/ccr/test_isolation_probes.py`;
  evidence producer `scripts/run_sandboxed_oracle_evidence.py`.
- **Phase 12 (formal)** — `formal/csr_repair.tla`/`.cfg` (189 states, TLC clean,
  4 invariants) + conformance tests pinning the model to `repair_engine`
  semantics; `scripts/run_csr_formal_evidence.py` emits a P4.4-shaped package.
  KNOWN GAP: the wave-0 `verify_formal_model_evidence_package` only accepts the
  wave-0 probe shape (`model/lifecycle_models.tla`, `tool_probe.json`); the v1
  formal policy verifies real-TLC packages directly.
- **Phase 13 (live keys)** — `heal_campaign.run_heal_campaign` gained a
  `proposers=` param + `HealRow.proposer_id` (defaults unchanged);
  `ccr/live_campaign.py` (live-LLM→revert chain, `write_live_keys_evidence`
  with host-only base url, key-leak-free); `scripts/run_live_heal_campaign.py`
  (exit 3 no-key); `.github/workflows/ci.yml` + `nightly-live.yml` (SHA-pinned
  actions, exit-3 guard, artifact upload). Verified live once with GLM 5.2 via
  OpenCode Zen.
- **Phase 14 (reviewer gate tooling)** — `scripts/validate_reviewer_submission.py`
  (fail-closed intake, receipt JSON) + `scripts/package_reviewer_evidence.py`
  (two-reviewer package; agreement failure recorded honestly with exit 1;
  `blocker_id = "human_reviewer_labels"` — NOT one of the six classic ids,
  mapped to Gate W0 / `EXP-W0-CLAIM-TAXONOMY-001` / `EVL-W0-AGREEMENT`).
- **Phase 15 (reproduction)** — `scripts/make_repro_kit.py` +
  `scripts/repro_kit_verify.py` (vendored single-file verifier: stdlib +
  `cryptography` only, mirrors `DisconnectedVerifier` + the evidence-log
  chain, receipt with `host_fingerprint`) + `scripts/package_reproduction_evidence.py`
  (`same_host` labeled honestly, `independent_host_attested` only for foreign
  hosts).
- **Phase 16 (chaos acceptance)** — `scripts/make_chaos_dossier.py` (campaigns
  + methodology + `DOSSIER_MANIFEST` walk) + `scripts/package_chaos_acceptance.py`
  (Ed25519-signed operator acceptance intake, fail-closed).
- **Phase 17 (completeness)** — `qualification/completeness_gate.py` (scan +
  verdict; `qualified` is `Literal[False]` always) + `scripts/readiness_report.py`.
- **Phase 18 (clear policies)** — `qualification/clear_policies_v1.py`: six
  REAL evidence-verifying clear policies, `ACTIVATED = False`,
  `CLEAR_GATE_INVENTORY` still binds the wave-0 stubs. The chaos policy
  re-verifies the operator signature in-policy (seam-tested against a real
  P16.1 package); the reproduction policy refuses same-host-only evidence; the
  formal policy checks real-TLC shape (not the probe verifier).

### Readiness report result

`uv run python scripts/readiness_report.py` reports all six classic blockers
at `evidence_recorded`, `complete=true`, exit 0:

| blocker_id | status | newest_package |
|---|---|---|
| `live_provider_keys_absent` | `evidence_recorded` | `20260729T171630Z-live_keys_v1` |
| `stub_oracle_only` | `evidence_recorded` | `20260729T174744Z-oracle_isolation_v1` |
| `no_chaos_drills` | `evidence_recorded` | `chaos-drills-v1` |
| `formal_model_not_model_checked` | `evidence_recorded` | `20260729T172815Z-csr_formal_v1` |
| `no_independent_reproduction` | `evidence_recorded` | `20260723T082356Z-reproduction_v1` |
| `evidence_completeness_ungated` | `evidence_recorded` | `20260723T081034Z-bundle_evidence_v1` |

What this does NOT mean: `complete=true` measures evidence *presence*, not
qualification. `qualified` is always `False`. No blocker is cleared — the v1
clear policies are inert (`ACTIVATED = False`) and `CLEAR_GATE_INVENTORY` still
binds the wave-0 refuse-always stubs. Three blockers (`no_chaos_drills`,
`no_independent_reproduction`, `evidence_completeness_ungated`) rest on
wave-0-era packages pending the stronger human-sourced packages the endgame
producers emit (signed operator acceptance, independent-host receipt); the v1
policies refuse those weaker packages where the blocker demands the stronger
shape.

### Human-gate instructions (HG-1..HG-6, verbatim from the plan file)

The machine-buildable side of every blocker landed. The human side has not.
Each gate below is copied verbatim from
`~/.cursor/plans/qualification_endgame_7d41a2c9.plan.md`.

**HG-1 (human).** User adds `CSR_LLM_API_KEY` / `CSR_LLM_BASE_URL` /
`CSR_LLM_MODEL` to GitHub → repo → Settings → Secrets and variables → Actions,
then triggers `nightly-live` once via workflow_dispatch and confirms the
artifact appears.

**HG-2 (human).** Two independent humans each fill out
`artifacts/continuum/w0_review_packets/20260723T081856Z/` (or regenerate fresh
packets), producing label JSONs; user runs the validator then the packager.

**HG-3 (human).** User (or a friend/second machine/cloud VM) copies the kit
dir, runs the README command, sends back `receipt.json`; user runs the
packager.

**HG-4 (human).** User finds an external operator (colleague running the
dossier independently counts as a first step; a real chaos program is the
bar), sends the dossier, receives the signed acceptance, runs the packager.

**HG-5 (P18.2, human-gated — defined, NOT executed).** Only after HG-1..HG-4
land their real evidence AND `readiness_report.py` shows all six at
`evidence_recorded`: swap `CLEAR_GATE_INVENTORY` to the v1 policies, set
`ACTIVATED = True`, run the full readiness flow, write the activation ADR,
update STATUS/CHANGELOG ledger. Requires explicit user instruction at that
time; this plan only defines it.

**HG-6 (human).** `src/repair_harness/repair/recipes.py` (165 lines) is
deprecated-by-replacement but referenced by `repair_harness` runner/tests
(`tests/e2e/test_f1_f4_repair.py` etc.). Deletion is a scoped follow-up ONLY
on explicit user approval; until then it stays.

### Notes

- **P18.2 (activation) is defined but not executed.** It is HG-5 above. Until
  it runs, clearing is impossible by construction.
- **`recipes.py` remains deprecated-not-deleted (HG-6).** See the
  "Deprecated-by-replacement" section above; deletion awaits explicit user
  approval.
- Full suite green at **1299** tests (exit 0); the baseline at plan start was
  1150, so the endgame delta is **+149** tests
  (`uv run pytest --collect-only -q` per-file sum, confirmed by a full
  `uv run pytest -q` run).
