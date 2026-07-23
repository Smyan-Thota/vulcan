# Vulcan Continuum completion audit — 2026-07-23

## Executive verdict

The project is substantially beyond the original five-fixture harness, but it is **not close to release qualification yet**.

The honest status is:

| View | Status |
|---|---:|
| Legacy harness baseline | Complete and reproducible locally |
| Continuum requirement inventory | 186/186 IDs represented in the ledger |
| Continuum contract/scaffold implementation | Broad; all 186 are `implemented_unqualified` |
| Automated test health | 828 tests collected and passing in the Linux environment |
| Qualified Continuum requirements | **0/186** |
| Qualification blockers | **6 active** |
| Live Grok/Cursor provider execution | Not implemented in the repository adapters |
| Production/shadow/canary readiness | Not qualified |

If “complete” means “the architecture and contract surface exists,” the project is roughly one-third complete. If “complete” means “a defensible, live, secure, independently reproducible self-repair platform,” it is **0% qualified** and remains a large implementation-and-assurance program. The distinction is intentional: the repository currently refuses to convert scaffolding, simulated runs, or passing unit tests into a release claim.

## Verification performed

I inspected the current branch, execution ledgers, implementation tree, provider manifests, qualification gates, and test suite. From the Linux repository environment:

- `uv sync --extra dev && uv run pytest -q` completed successfully.
- `uv run pytest --collect-only` reported **828 tests collected**.
- `bash scripts/continuum-verify.sh` completed successfully, but explicitly reported `qualified=False`, `status=implemented_unqualified`, and six blockers.
- The requirement ID inventory contains **186 unique IDs**. The ledger has a stale table-header count of 187 physical rows including its header, but 186 actual requirement IDs.
- The current status file says the run is **PAUSED** after Wave-0 implementation-unqualified work and evidence-package attempts.
- No source code was changed by this audit; only this Markdown report was added.

The first attempt to run `uv` through the Windows UNC path failed while manipulating `.venv`; running inside WSL succeeded. Verification should therefore be standardized on the Linux path or a clean Linux/WSL checkout, not the `\\wsl$` mounted path.

## What has genuinely been built

The current branch contains a sizable Continuum package: 173 Python files and roughly 34,203 Python source lines, plus 75 Continuum test files and roughly 14,068 test lines. That is real engineering effort, not only documentation.

### Measurement constitution and governance

- Versioned claims, claim persistence, claim corrections, claim dependencies, metric catalogs, run kinds, outcomes, and report wording exist.
- The system preserves the original harness as `legacy_synthetic`/`legacy-v0.1` rather than quietly promoting it.
- The qualification path is fail-closed: callers cannot pass an empty blocker list or directly mark a claim qualified without an evidence-backed path.
- W0 reviewer vignettes and a preregistration record exist, but reviewer agreement has not yet been executed.

### Evidence and provenance foundation

- Event envelopes, trace context parsing, sequence metadata, capture-gap types, privacy transforms, runtime emission, evidence logs, artifact stores, bundle manifests, and a disconnected verifier exist.
- Hash chains and canonicalized manifests are tested.
- Local HMAC signing is present as a test mechanism and deliberately labeled incomplete.

### Runtime, policy, repair, replay, and foundry contracts

- A state-machine-shaped trial harness, kill switches, cancellation objects, capability requests, policy receipts, network allowlist semantics, secret leases, sandbox registration, repair operators, rollback interfaces, exact/semantic replay modes, contamination checks, ontology, population/fault/metamorphic objects, diagnosis contracts, and evaluation-plan objects exist.
- The code draws clear boundaries between task completion, blocked/contained outcomes, repair, policy, and evidence validity.
- Tests cover many negative paths and contract invariants, which explains the strong 828-test result.

These are valuable foundations and should be preserved. They are not yet equivalent to the real external systems, independent oracles, durable workflows, or security enforcement that the acceptance specification requires.

## The six active release blockers

The blocker list is the most reliable completion signal because the code intentionally refuses to clear these states.

| Blocker | Why it blocks completion | Current evidence | Required exit condition |
|---|---|---|---|
| `live_provider_keys_absent` | No live qualification of provider adapters | `src/vulcan_continuum/qualification/readiness.py:74`; status/ledger; no scoped live XAI/Cursor smoke | Secure, repository-scoped credentials plus actual live smoke, provenance, failure semantics, cancellation, usage, model identity, and adapter conformance evidence |
| `stub_oracle_only` | Repair success cannot be trusted without an independent executable oracle | `readiness.py:81`; `qualification/oracle_clear.py` explicitly refuses Wave-0 clears | Oracle executes outside the mutable worker boundary, emits a verifiable verdict digest, detects hard-coded success, and passes independent-oracle acceptance trials |
| `no_chaos_drills` | Runtime safety has not been tested under worker/orchestrator/provider failure or hostile behavior | `readiness.py:88`; `qualification/chaos_drills.py` is an in-memory recording registry | Real isolated chaos/hostile workload campaign with kill-switch, cancellation, resource, network, escape, persistence, exfiltration, and cross-tenant evidence |
| `formal_model_not_model_checked` | Lifecycle and authorization invariants are not formally checked | `formal/lifecycle_models.tla:2-62` calls itself a documentation stub; evidence package records no TLC/Apalache run | Real nontrivial model, checker version, tool log, invariants, counterexample bundle, and regression links |
| `no_independent_reproduction` | No external execution has reproduced a sealed result | `qualification/reproduction_clear.py`; no independent sealed-challenge result | Clean independent environment reproduces a registered public subset and verifies bundles/analysis without privileged control-plane access |
| `evidence_completeness_ungated` | Passing tests do not yet prove every release trial is complete, signed, correlated, and independently verifiable | `readiness.py:109`; `qualification/evidence_clear.py` remains fail-closed | End-to-end sealed bundles, completeness predicate, disconnected verifier, tamper corpus, capture-gap policy, and release analysis gate all pass |

The evidence packages under `artifacts/qualification-evidence/` are correctly marked as incomplete. They document missing evidence; they do not clear blockers.

## Wave-by-wave maturity

These are capability assessments, not audited percentage claims. They describe how much of each wave is operationally real versus represented by contracts or stubs.

### Wave 0 — Measurement constitution: mostly implemented, not qualified

The claim/run/outcome taxonomy, ledger, metric catalog, legacy freeze, and fail-closed qualification behavior are present. The registered W0 reviewer-agreement experiment is not executed, and the ledger has no independent reviewer or qualification evidence populated. This wave is close to an internal baseline gate but not a release-quality measurement constitution.

### Wave 1 — Evidence fabric: partial foundation

Hash-chained logs, manifest sealing, artifact digests, capture gaps, privacy transforms, and a disconnected verifier exist. However, signing uses `LocalTestSigningKey` HMAC and explicitly leaves authorization, certificates/transparency, and freshness unchecked (`src/vulcan_continuum/evidence/signing.py:1-5, 35, 62`). EVD-006 boundary observation is represented by a stub observer that returns empty categories (`src/vulcan_continuum/runtime/sandbox_boundary.py:62`). The complete end-to-end release evidence gate remains blocked.

### Wave 2 — Durable control and isolation: policy model, not enforcement plane

The capability broker is default-deny in memory and blocks evaluated-model self-authorization (`src/vulcan_continuum/runtime/capability_broker.py:1, 95`). Structured-command checks, network allowlists, leases, cancellation, and state transitions are useful contract layers. There is no demonstrated durable workflow engine, persistent queue/lease store, crash-recovery service, gVisor/Firecracker/container runtime integration, host-level filesystem/network enforcement, or completed hostile workload campaign. In-memory policy and sandbox abstractions cannot qualify ISO/POL/OPS claims by themselves.

### Wave 3 — Foundry and evaluation: data model exists, causal program not run

Population, prevalence, vignettes, fault operators, metamorphic structures, analysis plans, contamination checks, and hidden-set interfaces exist. The registered W0 agreement experiment has no treatment outcome, and the system has not run the independent-oracle, paired-control, hidden-set, fresh-task, and reproduction program needed to support detector or repair claims. The current test suite validates contracts, not generalization.

### Wave 4 — Diagnosis: interfaces and baselines, no qualified detector

Failure ontology, detector-result contracts, leakage guards, calibration/shift objects, localization metrics, and baseline comparison modules exist. There is no evidence in the current branch of a preregistered fresh hidden evaluation demonstrating calibrated localization, abstention, OOD behavior, causal earliest-decisive-transition accuracy, or improvement over controls.

### Wave 5 — Repair/recovery: operator vocabulary, no trusted repair claim

Risk-tiered operators, snapshot requirements, control registration, rollback interfaces, containment, and repair-memory structures exist. The independent-oracle blocker means no repair result can yet be called verified. The existence of `StubIndependentOracle` and `StubRollbackTester` in tests is appropriate for contract tests but not release evidence.

### Wave 6 — Live provider ecosystem: not started in the repository

The actual adapter state is unambiguous:

- `src/vulcan_continuum/adapters/manifests/grok_supervisor.json:5-6, 39` says `supports_live: false` and “no live xAI/Grok transport.”
- `src/vulcan_continuum/adapters/manifests/composer_worker.json:5-6, 39` says `supports_live: false` and “no live Cursor Composer / Background Agents transport.”
- The Continuum `LiveAdapterSession` is a generic transport boundary tested with `InMemoryProviderTransport`; it is not an xAI or Cursor client.
- The legacy `GrokSupervisor` loads recorded fixtures even when `XAI_API_KEY` is present (`src/repair_harness/supervisor/grok.py:45-67`).
- The legacy `ComposerWorkerAdapter` loads a recorded scenario (`src/repair_harness/adapters/composer.py:101, 180`) and emits recorded harness telemetry.

Therefore, “live Grok and Composer integration” is still a major implementation workstream, not a credential-only step.

### Wave 7 — Formal and adversarial assurance: not started as assurance

The branch has threat categories, policy invariants, and a formal-model placeholder. The TLA+ file explicitly says it is not a verified Spec (`formal/lifecycle_models.tla:2-4, 62`), and the current security campaign registry can record “stub” runs. There is no qualified host escape, exfiltration, persistence, covert-channel, denial-of-service, cross-tenant, evaluator-manipulation, or supply-chain campaign.

### Wave 8 — Shadow/canary operations: not qualified

There are readiness, SLO, reporting, human-control, drift, and resilience contracts, but no qualified read-only shadow run, production-like workload boundary, canary stop rule, operator approval flow, disaster-recovery drill, or automatic rollback under realistic load.

### Wave 9 — External reproducibility: not started

The documents define a public conformance and reproduction destination. No independent reproduction has been completed, and nothing should be published or called externally reproducible yet.

## Critical implementation observations

### Passing tests are currently contract tests

The 828-test result is strong evidence that the current Python contracts are internally consistent. It is not evidence that the system can execute a live agent safely. Many modules advertise themselves as `stub`, `start`, `recording`, or `simulated`; the test suite frequently uses `InMemoryProviderTransport`, stub oracles, stub rollback testers, seeded stub campaigns, and synthetic run kinds. This is exactly why the qualification layer remains fail-closed.

### The live-provider gap is larger than credentials

Adding `XAI_API_KEY` and `CURSOR_API_KEY` would not make the adapters live. The repository needs actual provider transports, request/response schemas, tool and streaming semantics, timeout/cancellation behavior, remote identity capture, usage/rate-limit capture, secret-broker integration, network mediation, and live-vs-recorded separation tests. The manifest must change only after those capabilities are real.

### HMAC local signing is not release provenance

The current signer is useful for deterministic local tests. It does not establish workload identity, authorization, certificate/transparency requirements, key lifecycle, or freshness. A release evidence claim needs an external trust model, key rotation/revocation, signed attestations, and a verifier that checks more than cryptographic integrity.

### “Sandbox” currently means boundary contract, not OS isolation

The repository models isolation tiers and boundary observations, but does not launch a microVM, gVisor, hardened container, network namespace, or brokered host filesystem. A test that records empty boundary observations cannot prove there were no effects. ISO/EVD-006 require observing the execution boundary itself.

### Qualification gates are doing the right thing

The six refuse-always gates and `qualified=False` status are not a failure of the project. They are the most trustworthy part of the current implementation: they prevent the large contract surface and passing tests from being mistaken for evidence. Removing those gates now would make the project look farther along while making it less credible.

### Operational state is partly stale and should be reconciled

`planning/execution/STATUS.md` says “187” implemented-unqualified items, while the requirement source and ledger contain 186 unique IDs. The table has 187 physical rows only because it includes the header. This is a small bookkeeping defect, but it matters because the project is explicitly trying to make the ledger authoritative. Fix the count and add a generated consistency check before qualification.

## Recommended completion path

The next work should follow dependency order, not add more contract modules:

1. **Reconcile the ledger and freeze the baseline.** Correct the 186/187 discrepancy, execute W0 reviewer agreement, and make generated ledger/checksum consistency a required test.
2. **Build one real portable evidence trial.** Use an actual isolated worker, boundary observer, independent oracle, sealed bundle, disconnected verification, and tamper corpus end to end. This will expose integration gaps faster than adding more schemas.
3. **Implement the independent oracle boundary.** Start with executable repository/task oracles that run outside the worker, capture logs and verdict digests, and cannot see hidden treatment labels.
4. **Implement actual isolation and chaos.** Run the worker in the selected containment tier, mediate network/filesystem/process effects, attach kill/cancellation/resource limits, and run hostile workloads. Record boundary evidence rather than self-report.
5. **Implement live Grok and Composer transports.** Keep provider credentials outside the worker. Add explicit live mode, no-fallback behavior, provider metadata, cancellation, streaming/partial semantics, and adapter capability qualification.
6. **Replace the formal placeholder with a real model.** Model lifecycle, authorization-before-effect, cancellation, retries, sealing, and rollback; run TLC/Apalache (or a justified equivalent) and turn counterexamples into regression tests.
7. **Run the causal evaluation program.** Execute preregistered clean negatives, known/compound/unknown/adversarial tasks, paired no-intervention/blind-retry/outcome-feedback controls, independent oracles, uncertainty, missingness, cost, latency, and regression endpoints.
8. **Obtain independent reproduction.** Use a clean environment and sealed challenge subset; verify bundles and recompute analysis outside the implementation team’s normal environment.
9. **Only then qualify diagnosis/repair capabilities.** Qualification should be per provider, model, adapter, policy, sandbox, benchmark, and risk tier—not a global project PASS.
10. **Keep shadow/canary work last.** No production activation belongs in this autonomous run; only readiness in isolated simulations should be pursued until all critical gates clear.

## Bottom line

This is a strong **Wave-0-to-early-Wave-3 contract implementation** with a broad architecture and unusually honest gating. It is not yet a working live self-repair platform. The hard part remaining is not writing more Python modules; it is replacing the stubs with real external boundaries and then producing independent evidence that survives security review, causal evaluation, formal checks, and reproduction.

The nearest credible milestone is not “fully complete.” It is:

> One real isolated trial, with a real independent oracle, a real sealed evidence bundle, a disconnected verifier, and a hostile failure test—then a live adapter smoke for each provider.

Until that milestone exists, treat every positive result as internal contract evidence and every release/safety/repair claim as unqualified.

## Continuation addendum - 2026-07-23

The follow-on implementation loop added the missing local evidence infrastructure without changing the qualification bar:

- requirement-ledger reconciliation is now checked at 186 unique IDs;
- reviewer-specific blinded/randomized W0 packets and digest-verified scoring are ready, but no human labels were generated;
- process-oracle, disconnected evidence-completeness, sealed-challenge reproduction, and local chaos-drill packages now include tamper probes and clear-path digest verification;
- a formal-model toolchain probe records that Java/TLC/Apalache are unavailable and explicitly refuses to imply a proof.

All new packages carry `qualified_claim=false`. The authoritative readiness result remains 186 `implemented_unqualified`, 0 `qualified`, with six blockers: live credentials, OS-enforced oracle isolation, production chaos acceptance, a real model-checker run, independent-lab governance, and human reviewer execution.
