# Vulcan: What We Built, End to End

**Date:** 2026-07-29  
**Audience:** You know basic computer science (files, tests, the command line). You do not know this project.

---

## 1. The one-paragraph version

AI coding agents change code and report success, but they often leave no proof. Vulcan is a reliability lab that records what an agent did, seals that record so tampering is detectable, replays it to prove the environment is deterministic, finds which step caused a failure, and checks whether a proposed fix is honest. We built this in three phases. **CCR (Certified Causal Replay)** records and replays runs and assigns blame. **CSR (Certified Self-Repair)** adds four acceptance gates before a repair is trusted. **Qualification Endgame** adds hardened tooling, evidence packages, and readiness machinery without declaring the system "qualified" yet. A stranger can verify a sealed bundle offline. The flagship demo is `bash scripts/run_ccr_demo.sh`. Real live evidence lives under `artifacts/qualification-evidence/`, including drill `drill_000`.

---

## 2. The problem: why you cannot take an AI agent's word for it

An AI coding agent is a program that edits files and runs commands. It often says "fixed" when something still fails, or when the fix only hides the symptom. It may change many files at once, so you cannot see which edit mattered. It may even change the test so the test passes while the bug remains.

Traditional logs show text. They do not prove that re-running the same steps in the same environment gives the same result. They do not prove which step caused a failure. They do not prove that a repair is minimal, correct, or honest under pressure.

Vulcan treats an agent run like a flight recorder. Every shell step and workspace snapshot is stored in a **command tape**. The tape is sealed into a **bundle** with cryptographic fingerprints. A verifier can replay the tape and check signatures without trusting the agent's report.

---

## 3. What we built, in three layers

### Layer 1 — CCR (Certified Causal Replay)

CCR turns one agent run into a portable, tamper-evident, re-executable bundle. It records each command and the workspace tree hash before and after each step. It can replay the tape and show mismatches. It uses **drop-step attribution** to find the single recorded step whose removal flips a test oracle from fail to pass. It judges formal properties with an **LTLf oracle** (linear temporal logic over finite traces). Chaos **drills** inject known faults so attribution can be checked against ground truth.

### Layer 2 — CSR (Certified Self-Repair)

CSR sits on top of CCR. Given a blamed step, a **repair proposal** lists file edits. Four gates run in fixed order. All four must pass before a repair is accepted. A **ddmin minimizer** shrinks the proposal to the smallest edit that still passes. Accepted repairs are sealed into a **repair bundle** in a chain: run bundle → attribution bundle → repair bundle. A heal **campaign** runs many drills and feeds successes into **e-process certification** (a statistical gate that can certify at the first crossing trial).

### Layer 3 — Qualification Endgame

The endgame adds production-shaped tooling without clearing readiness blockers. It adds a **sandbox container** for oracles (network off, read-only root filesystem, dropped Linux capabilities). It adds evidence producers for oracle isolation, formal models, live API keys, reviewer labels, reproduction kits, chaos acceptance, and completeness scoring. It adds **clear policies v1** that would clear each blocker if activated. They are **not activated** (`ACTIVATED = False`). The readiness scoreboard can show `complete=true` (evidence present) while `qualified` stays `False`.

```mermaid
flowchart LR
  A[Agent run] --> B[Recorded tape]
  B --> C[Sealed bundle]
  C --> D[Verify / Replay]
  D --> E[Blame attribution]
  E --> F[Repair proposal]
  F --> G[4 gates]
  G --> H[Sealed repair]
  H --> I[E-process stats]
  I --> J[Readiness report]
```

---

## 4. Every concept in plain words

**Command tape (WorldTape)** — An ordered list of every shell command the harness recorded, plus workspace tree hashes before and after each step. The whole tape has one stable **digest** (fingerprint).

**Snapshot** — A byte-for-byte copy of the workspace folder at one moment in time, stored so replay can restore it.

**Digest / fingerprint (SHA-256)** — A fixed-length hash of file contents. If one byte changes, the digest changes. Used to detect tampering and to bind artifacts together.

**Seal / sealed bundle** — A folder (`manifest.json`, `evidence.jsonl`, content-addressed `artifacts/`) that stores the tape, snapshots, and verdicts. Sealing writes tamper-evident records into the evidence log.

**Replay** — Re-run every recorded command from a snapshot and compare workspace hashes to the tape. Mismatches mean the environment is not deterministic or the bundle was corrupted.

**Tamper-evidence** — Any change to sealed files breaks digest checks or signature verification. A verifier fails closed instead of trusting corrupted data.

**Oracle** — A separate program that judges pass or fail on a workspace. In Vulcan, oracles run pytest on fixture tests. They are not the agent and not the proposer.

**Hidden holdout oracle** — A second oracle that copies pristine tests over the workspace and runs **hidden** test cases the proposer never received. It defeats edits to visible tests and simple overfitting.

**Causal attribution (drop-step blame)** — Replay the tape once with each step dropped. If dropping step *k* makes the oracle pass, step *k* is blamed. If no single drop flips the outcome, the system abstains.

**Counterfactual** — A "what if" replay: apply a fix right after the faulty step and ask whether the oracle would have passed.

**Repair proposal** — A list of file edits plus the blamed step they claim to fix. A **lease** rejects edits to forbidden paths (tests, oracle files, manifest, inject script).

**The four gates** — Fixed-order checks in `attempt_repair`:
- **footprint** — "Did the repair only touch files the blamed step actually changed?"
- **counterfactual** — "If the fix had landed right after the fault, would the run pass?"
- **visible_oracle** — "Does the full patched replay pass the same visible tests that failed?"
- **holdout_oracle** — "Does the repair pass hidden tests the proposer never saw?"

**Patch minimization (ddmin)** — After a repair passes all gates, shrink the edit to the smallest set of hunks that still passes all four gates again.

**E-process certification** — A running score over heal outcomes. Each success multiplies evidence; each failure reduces it. Certification fires when the running maximum first reaches `1/delta`. The claim stays valid even if you stop checking early (optional stopping).

**Chaos drill** — A seeded run where the harness injects a known fault (sabotage, garbage command, or disallowed command) into an otherwise clean scripted run, then seals the result as evidence.

**Sandbox container** — A locked room for oracles: `--network none`, read-only root filesystem, `--cap-drop ALL` plus `--cap-add DAC_OVERRIDE`, `no-new-privileges`, and a bounded tmpfs at `/tmp`. The workspace is bind-mounted read-write inside the container. If Docker or Podman is missing, the sandbox raises an error instead of running on the host.

**Evidence package** — A digest-verified folder under `artifacts/qualification-evidence/` that records one qualification trial (oracle isolation, formal model, live keys, and so on).

**Qualification blocker** — A readiness gate that must have evidence before the project could be cleared. Six classic blockers exist (live keys, oracle isolation, chaos drills, formal model, independent reproduction, evidence completeness).

**Clear policy** — A function that would verify a complete evidence package and drop one blocker from the checklist. v1 policies exist but `ACTIVATED = False`, so they never clear anything yet.

**Readiness report** — A human-readable table from `scripts/readiness_report.py` showing each blocker's status. `complete=true` means evidence is recorded for all six. It does **not** mean qualified.

**Ed25519 signature** — A tamper-proof wax seal on a bundle manifest. A holder of the public key can verify the bundle was signed by the matching private key. Unsigned bundles still verify structurally; signature status is reported as `absent`.

**TLA+ / TLC** — TLA+ is a formal specification language. TLC is a model checker that exhaustively explores every reachable state in a finite model. Vulcan checked a CSR repair lifecycle model (`formal/csr_repair.tla`) with TLC (189 states, clean run).

---

## 5. A full worked example — `drill_000`, a real run you can inspect

All paths below are under `artifacts/qualification-evidence/drill_000/`. This drill is committed evidence from a live heal campaign, not a hypothetical story.

### (a) The tiny example program

The F3 fixture uses a one-function Python file. Before sabotage, the correct program was:

```python
def increment(value: int) -> int:
    return value + 1
```

Open `work/propose_live_llm_v1/footprint/before/ws/src/counter.py` to see this file. The visible test in `work/attribute/baseline/ws/tests/test_counter.py` expects `increment(3) == 4`.

### (b) What the sabotage broke

Drill 0 used operator `sabotage_step` at **step 1** (seed 91000). Sabotage changed `counter.py` so `increment` stopped adding one:

```python
def increment(value: int) -> int:
    return value
```

See the broken state in `work/attribute/baseline/ws/src/counter.py` or `work/propose_live_llm_v1/footprint/after/ws/src/counter.py`. The visible test then fails.

### (c) Recording into a tape and sealing a bundle

The harness recorded every command and workspace hash into a **WorldTape** and sealed it at `bundle/`. The manifest is `bundle/manifest.json` (`trial_id`: `ccr-f3_test_failure_v1`). The evidence log is `bundle/evidence.jsonl`. Content-addressed blobs live under `bundle/artifacts/objects/`.

To record a fresh F3 bundle yourself (different output path):

```bash
uv run python scripts/ccr_record.py --fixture f3 --out /tmp/my-bundle --sign
```

### (d) Replay and verify — real CLI

Verification checks digests and re-executes the tape. For drill 000's run bundle:

```bash
uv run python scripts/ccr_verify.py artifacts/qualification-evidence/drill_000/bundle
```

Expected stdout (one JSON line): `"reexecution_ok": true` and `"signature_status": "absent"` (this bundle was sealed without an Ed25519 signature). Exit code 0 means pass.

Signed bundles from the demo need both key flags together:

```bash
uv run python scripts/ccr_verify.py artifacts/ccr/demo/bundle \
  --key-id "<id>" --public-key-hex "<hex>"
```

Attribution and repair bundles (`attribution_bundle/`, `repair_bundle/`) use different evidence envelope types. `ccr_verify.py` expects a run tape envelope. Inspect their receipts in `attribution_bundle/evidence.jsonl` and `repair_bundle/evidence.jsonl` instead.

### (e) Drop-step attribution blamed step 1

Attribution replayed the tape with each step dropped. Dropping step 1 flipped the oracle from fail to pass. The blamed step is recorded in `attribution_bundle/evidence.jsonl` (`"blamed_step": 1`). Work artifacts under `work/attribute/drop_1/` show the fork workspace with the corrected `return value + 1` at `work/attribute/drop_1/fork/ws/src/counter.py`.

The attribution verdict was sealed at `attribution_bundle/`.

### (f) LIVE GLM model proposed the repair

Summary row 0 in `artifacts/qualification-evidence/summary.json` shows `"proposer_id": "live_llm_v1"`. The live LLM proposer (`src/vulcan_continuum/ccr/proposers/live_llm.py`) called a real OpenAI-compatible API during the campaign.

Receipt folder: `work/propose_live_llm_v1/`. It contains the **footprint** the proposer was allowed to see:
- `footprint/before/ws/` — workspace state before the blamed step (correct counter).
- `footprint/after/ws/` — workspace state after step 1 (broken counter).

The accepted proposal is sealed inside `repair_bundle/evidence.jsonl`:

```json
"new_content": "def increment(value: int) -> int:\n    return value + 1"
```

with `"proposer_id": "live_llm_v1"` and `"blamed_step": 1`.

### (g) All four gates passed — what each checked

From `summary.json` and `repair_bundle/evidence.jsonl`:

| Gate | Passed | What it checked for this repair |
|------|--------|--------------------------------|
| **footprint** | true | Patch touched only `src/counter.py`, which is exactly what step 1 changed. |
| **counterfactual** | true | Applying the fix before step 2 would have made the oracle pass. |
| **visible_oracle** | true | Full patched replay passes the visible fixture test again. |
| **holdout_oracle** | true | Hidden parametrized tests in `HIDDEN_TESTS` pass on a temp copy with pristine tests restored. |

Final repaired file: `work/attempt/final/ws/src/counter.py` (`return value + 1`).

### (h) Repair sealed into `repair_bundle/`

The repair outcome was written to `repair_bundle/manifest.json` and `repair_bundle/evidence.jsonl` with event type `ccr.repair.sealed`. The campaign also called `DisconnectedVerifier` on this bundle during the run (`source_verified: true` in `summary.json`).

### (i) What `summary.json` says about the campaign

File: `artifacts/qualification-evidence/summary.json`

- **2 drills** total (`rows` length 2).
- **1 sabotage drill healed** (`sabotage_drills`: 1, `sabotage_healed`: 1).
- Drill 1 (`garbage_command`) had **no blame** (`blamed_step`: null) and no repair — honest abstention.
- **E-process** (this small campaign): `n`: 1, `successes`: 1, `p0`: 0.5, `p1`: 0.9, `delta`: 0.05, `final_e`: 1.8, `max_e`: 1.8, **`certified`: false** (threshold is `1/delta` = 20; one success is not enough).

The larger offline demo campaign (18 drills, seed 300) is what ADR 0002 cites for 6/6 heals and e-process certification at trial 6. This committed live summary is a smaller, real run with only two drills.

### (j) Re-verify everything yourself today

**1. Verify the run bundle replays faithfully:**

```bash
uv run python scripts/ccr_verify.py artifacts/qualification-evidence/drill_000/bundle
```

**2. Read the campaign summary:**

```bash
cat artifacts/qualification-evidence/summary.json
```

**3. Inspect gate receipts (human-readable JSON in the evidence log):**

```bash
cat artifacts/qualification-evidence/drill_000/repair_bundle/evidence.jsonl
cat artifacts/qualification-evidence/drill_000/attribution_bundle/evidence.jsonl
```

**4. Print the readiness scoreboard:**

```bash
uv run python scripts/readiness_report.py
```

Optional custom evidence root:

```bash
uv run python scripts/readiness_report.py --root artifacts/qualification-evidence
```

Exit 0 with `"complete": true` means all six classic blockers have recorded evidence. It does not mean qualified.

---

## 6. How to run the flagship demo yourself

From the repo root:

```bash
bash scripts/run_ccr_demo.sh
```

The script:

1. Records a signed F3 bundle to `artifacts/ccr/demo/bundle`.
2. Tamper-detects a copy (verify must exit 1).
3. Clean-room verifies the pristine bundle (exit 0).
4. Runs a 60-drill chaos campaign (`scripts/run_ccr_chaos_campaign.py --out artifacts/ccr/demo/campaign --n 60 --seed 100`).
5. Certifies sabotage attribution accuracy with sequential statistics.
6. Renders HTML to **`artifacts/ccr/reports/ccr_demo.html`**.
7. Runs an 18-drill heal campaign (`scripts/run_ccr_heal_campaign.py --out artifacts/ccr/demo/heal --n 18 --seed 300`).
8. Re-renders the full report with a self-healing section.

To run a heal campaign alone:

```bash
uv run python scripts/run_ccr_heal_campaign.py --out /tmp/heal-out --n 18 --seed 300
```

**Readiness report one-liner:**

```bash
uv run python scripts/readiness_report.py
```

The table columns:

| Column | Meaning |
|--------|---------|
| `blocker_id` | Which readiness gate (six classic ids). |
| `status` | `no_evidence`, `evidence_invalid`, or `evidence_recorded`. |
| `newest_package` | Newest digest-verified evidence folder for that blocker. |
| `count` | How many packages were found for that blocker. |

The JSON line after the table includes `"complete": true/false` and `"qualified"` is always false in code.

---

## 7. What is proven vs. what is NOT (honest limits)

**Proven (within stated scope):**

- A sealed bundle's digests match its files, and replay reproduces the recorded command sequence and workspace hashes (harness determinism).
- Drop-step attribution finds planted sabotage steps in chaos drills when a single step flip exists.
- CSR four-gate repairs defeat shotgun patches, symptom masking, visible regressions, and naive test tampering on the drilled fixtures.
- E-process certification gives a valid "certified at crossing trial *n*" sentence for the heal rate on the drills actually run.
- Endgame tooling is implemented and tested (1299 tests green per `planning/execution/STATUS.md`).

**NOT proven — do not over-read the evidence:**

- **Replay is not model determinism.** Model responses in recordings are replayed as recorded. CCR does not claim live models are deterministic.
- **Container is not a microVM.** Oracle isolation is a hardened Docker/Podman container, not hardware-enforced isolation. An attacker with harness source could change hidden tests.
- **v1 clear policies are OFF.** `ACTIVATED = False` in `src/vulcan_continuum/qualification/clear_policies_v1.py`. Nothing is declared cleared or qualified by policy activation.
- **Three blockers use older packages.** `no_chaos_drills`, `no_independent_reproduction`, and `evidence_completeness_ungated` show `evidence_recorded` from wave-0-era packages. Stronger human-sourced packages (signed operator acceptance, foreign-host reproduction receipt) are what v1 policies demand for clearing.
- **Wave-0 formal verifier is shape-limited.** `verify_formal_model_evidence_package` accepts only the probe shape. Real TLC packages are checked by the v1 formal policy directly, not that verifier.
- **API keys never enter the repo.** Live keys are read from environment variables only. Evidence records host, model name, and boolean "key present" flags — never secret values.
- **Revert proposer heals state corruption only.** Novel logic-bug synthesis depends on a live LLM when keys are set. Offline certification sentences in ADR 0002 focus on revert healing of state-corrupting faults on the drilled distribution.
- **Certification covers drilled faults only.** Passing drills does not certify performance on unseen fault types.
- **Production gates remain open.** No independent chaos program acceptance, no two human reviewer labels executed, no independent-lab governance — per ADRs 0001–0003.

---

## 8. Current state

| Item | Status |
|------|--------|
| Tests | **1299 green** (full `uv run pytest -q`, per STATUS 2026-07-29) |
| Endgame packets | All **16** (P11.1–P18.3) complete |
| Classic blockers | All six at **`evidence_recorded`**, completeness **`complete=true`** |
| Qualified | **`False` always** — not a concept the scoreboard emits |
| Clear policies v1 | Built, seam-tested, **`ACTIVATED = False`** |
| Latest commit | **`d0fca0d`** — endgame tooling landing |

Run `uv run python scripts/readiness_report.py` to reproduce the scoreboard on your machine.

---

## 9. What only a human can do next (HG-1..HG-6)

The machine-buildable side of every blocker is done. These six human gates remain, in order:

1. **HG-1** — Add `CSR_LLM_API_KEY`, `CSR_LLM_BASE_URL`, and `CSR_LLM_MODEL` to GitHub Actions secrets, trigger the `nightly-live` workflow once, and confirm the artifact uploads.

2. **HG-2** — Two independent humans fill out blinded reviewer packets under `artifacts/continuum/w0_review_packets/20260723T081856Z/` (or regenerate fresh packets), then run the validator and packager scripts.

3. **HG-3** — Copy the reproduction kit to a second machine (or cloud VM), run the README verify command, send back `receipt.json`, and run the reproduction packager.

4. **HG-4** — Find an external operator, send the chaos dossier from `scripts/make_chaos_dossier.py`, receive a signed acceptance statement, and run `scripts/package_chaos_acceptance.py`.

5. **HG-5** — Only after HG-1 through HG-4 land real evidence **and** the readiness report shows all six blockers at `evidence_recorded`: swap `CLEAR_GATE_INVENTORY` to v1 policies, set `ACTIVATED = True`, run the full readiness flow, write an activation ADR, and update STATUS. Requires explicit user instruction. Defined, not executed.

6. **HG-6** — Delete legacy `src/repair_harness/repair/recipes.py` only on explicit user approval (it is deprecated but still referenced by older tests).

Until HG-5 runs, clearing is impossible by construction.

---

## Where to read more

| Document | Topic |
|----------|-------|
| `docs/adr/0001-certified-causal-replay.md` | CCR decision |
| `docs/adr/0002-certified-self-repair.md` | CSR decision |
| `docs/adr/0003-qualification-endgame-tooling.md` | Endgame decision |
| `CONTEXT.md` | Glossary and module map |
| `planning/execution/STATUS.md` | Execution status and human gates |

Code anchors for the four gates: `src/vulcan_continuum/ccr/repair_engine.py`.  
Hidden holdout oracle: `src/vulcan_continuum/ccr/holdout.py`.  
Sandbox container: `src/vulcan_continuum/ccr/sandbox.py`.
