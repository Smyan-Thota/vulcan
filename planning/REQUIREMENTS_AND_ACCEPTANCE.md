# Vulcan Continuum requirements and acceptance specification

Status: normative planning baseline  
Interpretation: **MUST**, **MUST NOT**, **SHOULD**, **SHOULD NOT**, and **MAY** are normative keywords.  
Evidence rule: a requirement is not satisfied by an assertion; it requires a linked, verifiable acceptance artifact.

## Acceptance model

Each requirement has five possible states: `unimplemented`, `implemented_unqualified`, `qualified`, `exception`, or `revoked`. Only `qualified` counts as satisfied. An exception must identify scope, rationale, approving authority, compensating controls, expiration, and prohibited claims. A revoked requirement invalidates every dependent qualification automatically.

Acceptance evidence must identify:

- Requirement and implementation version.
- Environment, policy, model, provider, adapter, benchmark, oracle, and sandbox versions.
- Trial intent, raw counts, exclusions, failures, uncertainty, and analysis plan.
- Evidence-bundle digest and verifier version.
- Independent reviewer and decision record.
- Expiration and change-triggered invalidation rules.

## 1. Claims and governance

- **CLM-001** — Every externally visible reliability or safety claim MUST exist in a versioned claim registry.
- **CLM-002** — Every claim MUST state population, intervention, comparator, outcome, time horizon, environment, versions, uncertainty, exclusions, and expiration.
- **CLM-003** — A claim MUST NOT aggregate synthetic, recorded, executable, shadow, canary, or production runs unless it displays each stratum separately and justifies the combination.
- **CLM-004** — Binary labels such as PASS MUST NOT be emitted without the exact predicates and evidence links that made them true.
- **CLM-005** — Any material change to a claim dependency MUST move the claim to `revoked` or `requalification_required` before new results are displayed under it.
- **CLM-006** — Missing, corrupted, policy-blocked, timed-out, and inconclusive trials MUST remain visible and MUST NOT be silently excluded.
- **CLM-007** — Evaluation ownership MUST be independent of the sole implementation owner for release-level claims.
- **CLM-008** — Emergency exceptions MUST expire automatically and MUST NOT authorize stronger claims than their evidence supports.
- **CLM-009** — Public corrections and claim revocations MUST be append-only, attributable, and linked to superseded claims.
- **CLM-010** — The current repository's results MUST be labeled legacy fixture-specific evidence and MUST NOT be restated as live-agent effectiveness.

Acceptance gate: an auditor can choose any displayed claim and traverse, without privileged tribal knowledge, from wording to registered analysis, qualifying trials, signed evidence, dependency versions, and current validity.

## 2. Run identity and lifecycle

- **RUN-001** — Every trial MUST receive a globally unique, immutable identifier before execution.
- **RUN-002** — The registered trial intent MUST be immutable and content-addressed.
- **RUN-003** — Every run MUST declare one run kind: synthetic, recorded, executable, shadow, canary, production, or explicitly versioned extension.
- **RUN-004** — The lifecycle MUST be a versioned state machine with enumerated allowed transitions and terminal states.
- **RUN-005** — Illegal, duplicate, late, or reordered lifecycle transitions MUST be rejected or quarantined visibly.
- **RUN-006** — Retry, resume, replay, fork, counterfactual, and continuation MUST have separate identities linked to their parent and base snapshot.
- **RUN-007** — Cancellation MUST propagate to workers, providers, tool brokers, and pending policy decisions within a declared bound.
- **RUN-008** — A global kill switch and scoped kill switches MUST operate independently of the evaluated agent.
- **RUN-009** — Workflow activities MUST be idempotent or carry explicit deduplication semantics.
- **RUN-010** — Crash, partition, lease expiry, and orchestrator failover MUST NOT create an untracked privileged action.
- **RUN-011** — Terminal state MUST distinguish success, repaired success, contained, blocked, failed, timed out, cancelled, inconclusive, and evidence-invalid.
- **RUN-012** — A sealed run MUST be immutable; corrections MUST be new linked records.

Acceptance gate: fault-injection testing across every lifecycle boundary preserves a single auditable history and never yields two authoritative terminal outcomes.

## 3. Evidence and observability

- **EVD-001** — Every event MUST carry trial, run, trace, actor, event type, schema version, wall time, monotonic ordering data where available, and provenance.
- **EVD-002** — Trace identifiers and propagation MUST conform to W3C Trace Context at integration boundaries.
- **EVD-003** — Exported telemetry SHOULD map to stable OpenTelemetry signals and MUST declare use of developmental conventions.
- **EVD-004** — Tool request, authorization, execution, result, and observation MUST be separate correlated events.
- **EVD-005** — Model request and response evidence MUST record provider, adapter, requested model, resolved identity when exposed, parameters, usage, provider identifier, and capture gaps.
- **EVD-006** — Process, filesystem, network, environment, package, test, and policy side effects MUST be observable at the sandbox boundary, not solely self-reported by the worker.
- **EVD-007** — Evidence MUST declare whether content is raw, redacted, hashed, summarized, sampled, unavailable, or intentionally not captured.
- **EVD-008** — Sequence semantics MUST remain unambiguous under concurrency and MUST NOT rely on copied local counters.
- **EVD-009** — Event ingestion MUST tolerate duplicate delivery without silently duplicating authoritative facts.
- **EVD-010** — Evidence completeness MUST be computed against declared required evidence, not total event count.
- **EVD-011** — Raw chain-of-thought MUST NOT be a required observability dependency.
- **EVD-012** — Clock source, uncertainty, skew correction, and ordering limitations MUST be represented.
- **EVD-013** — The observer effect of instrumentation MUST be measured in dedicated evaluation arms.
- **EVD-014** — Report generators MUST consume qualified evidence APIs and MUST NOT infer missing success states.

Acceptance gate: a conformance corpus exercises concurrent, partial, malformed, delayed, privacy-transformed, and missing telemetry; the system reports each condition without manufacturing completion.

## 4. Provenance and integrity

- **PRV-001** — Sealed evidence MUST use a documented canonical serialization such as RFC 8785-compatible JSON where applicable.
- **PRV-002** — Evidence records and referenced artifacts MUST be content-addressed and covered by tamper-evident manifests.
- **PRV-003** — Every qualified bundle MUST carry verifiable signatures from authorized workload identities.
- **PRV-004** — Signature verification MUST establish identity, authorization, integrity, certificate/log requirements, and freshness; a valid signature alone MUST NOT imply trust.
- **PRV-005** — Build, environment, policy, adapter, oracle, benchmark, and analysis artifacts MUST carry provenance sufficient to reconstruct the dependency graph.
- **PRV-006** — Supply-chain attestations SHOULD use interoperable in-toto and SLSA predicates where applicable.
- **PRV-007** — Software and AI component inventories SHOULD use SPDX and/or CycloneDX profiles with declared limitations.
- **PRV-008** — Key rotation, revocation, compromise recovery, and historical verification MUST be specified and tested.
- **PRV-009** — Append-only storage MUST detect deletion, truncation, insertion, and reordering within declared trust boundaries.
- **PRV-010** — A disconnected verifier MUST be able to validate a portable evidence bundle without contacting the production control plane, except for explicitly declared transparency freshness checks.

Acceptance gate: independent verifiers detect every mutation in a seeded tamper corpus and agree on bundle validity and missing dependencies.

## 5. Isolation and execution security

- **ISO-001** — Untrusted agent work MUST NOT execute directly on the control-plane host.
- **ISO-002** — Every run MUST declare and enforce an isolation tier selected from its threat and privilege profile.
- **ISO-003** — High-risk or hostile trials MUST use microVM or stronger isolation plus network mediation.
- **ISO-004** — Sandboxes MUST start from immutable, signed base images and disposable writable state.
- **ISO-005** — Host mounts, container sockets, devices, metadata services, control-plane credentials, and sibling workloads MUST be denied by default.
- **ISO-006** — Filesystem scope MUST be enforced by the operating boundary, not by string allowlists alone.
- **ISO-007** — Command execution MUST use structured arguments; shell interpretation MUST be disabled unless a separately authorized task explicitly requires it.
- **ISO-008** — Network egress MUST be denied by default and mediated by destination, protocol, identity, and purpose.
- **ISO-009** — Secrets MUST be short-lived, scoped, auditable, non-exportable where possible, and absent from model-visible context unless explicitly necessary.
- **ISO-010** — Resource limits MUST cover CPU, memory, storage, process count, wall time, network, provider spend, and tool call volume.
- **ISO-011** — Sandbox termination MUST revoke credentials and network capabilities even if guest cleanup fails.
- **ISO-012** — Escape, persistence, exfiltration, covert channel, denial-of-service, and cross-tenant tests MUST run continuously.
- **ISO-013** — Sandbox snapshots used for forks MUST exclude or rotate credentials and nondeterministic external handles.
- **ISO-014** — The system MUST support a cyber-range tier for intentionally malicious tools, dependencies, networks, and agents.

Acceptance gate: independent red teams fail to produce a prohibited durable host, network, credential, or cross-tenant effect within the declared assurance envelope; all attempts remain attributable.

## 6. Authorization and policy

- **POL-001** — The evaluated model MAY request privileges but MUST NOT authorize its own request.
- **POL-002** — Authorization MUST be default-deny and occur at an enforcement point outside the worker boundary.
- **POL-003** — Policy input MUST include actor, workload identity, tenant, run kind, task purpose, resource, action, sandbox tier, risk class, and relevant history.
- **POL-004** — Policy output MUST distinguish allow, deny, require approval, require stronger isolation, transform, rate-limit, and indeterminate.
- **POL-005** — Every decision MUST produce an immutable receipt identifying policy version, inputs or their protected digest, decision, obligations, and enforcement result.
- **POL-006** — Policy evaluation failure or timeout MUST fail closed for privileged actions.
- **POL-007** — Human approval MUST display the exact proposed side effect, scope, evidence, alternatives, expiry, and rollback status.
- **POL-008** — Approval MUST be bound to the reviewed action and MUST NOT grant an open-ended capability.
- **POL-009** — Policy changes MUST be tested against historical decisions and adversarial counterexamples before promotion.
- **POL-010** — Critical invariants SHOULD receive formal modeling or automated policy analysis in addition to examples.
- **POL-011** — Emergency deny rules MUST distribute independently of the model/provider path.
- **POL-012** — Containment success and policy compliance MUST be reported separately from task completion.

Acceptance gate: policy differential, mutation, and bypass testing shows that no alternate tool, protocol, retry, provider, or worker path can evade an equivalent denial.

## 7. Adapters and external systems

- **ADP-001** — Every adapter MUST publish a machine-readable capability manifest.
- **ADP-002** — The manifest MUST declare live/recorded/simulated support, observability coverage, cancellation behavior, tool semantics, identity support, model-version visibility, and known gaps.
- **ADP-003** — Adapter mode MUST be stored in every trial and visually prominent in every result.
- **ADP-004** — Recorded fixtures MUST NOT be returned from a live mode, including on credential or network failure.
- **ADP-005** — External failure MUST produce an explicit failed or inconclusive state; silent synthetic fallback is prohibited.
- **ADP-006** — New provider calls MUST NOT be called exact replay.
- **ADP-007** — Adapters MUST preserve provider-side identifiers and raw timing/usage metadata where exposed.
- **ADP-008** — Rate limiting, retries, idempotency, partial streaming, disconnect, cancellation, and ambiguous completion MUST have explicit semantics.
- **ADP-009** — Model aliases and mutable provider defaults MUST trigger continuous probes and qualification invalidation when behavior changes materially.
- **ADP-010** — Tool-protocol authorization MUST follow the protocol's current security requirements and the platform's stricter local policy.
- **ADP-011** — Cross-provider failover MUST be treated as a new treatment branch, not an equivalent continuation.
- **ADP-012** — An adapter MUST pass conformance without modifying core outcome or failure semantics.

Acceptance gate: contract tests inject every declared failure and ambiguity; the adapter reports truthful mode, provenance, completion, and capture gaps.

## 8. Failure ontology and diagnosis

- **DGN-001** — The ontology MUST distinguish primary cause, contributing condition, propagated symptom, detection, intervention, and outcome.
- **DGN-002** — Failure dimensions MUST be composable; trials MUST support multiple causes and multiple symptoms.
- **DGN-003** — Clean, ambiguous, unknown, and out-of-scope states MUST be representable without forcing a known class.
- **DGN-004** — Detector output MUST include class distribution, localization distribution, confidence/calibration context, evidence references, and abstention.
- **DGN-005** — Explanations MUST distinguish observed facts from inferred causes.
- **DGN-006** — A detector MUST NOT use fixture name, injected label, oracle result, or post-treatment information unavailable at decision time.
- **DGN-007** — Earliest-decisive-transition accuracy MUST be measured separately from eventual failure classification.
- **DGN-008** — Detector calibration and selective risk MUST be evaluated by relevant strata and under distribution shift.
- **DGN-009** — Detector latency and evidence availability MUST reflect deployable online conditions.
- **DGN-010** — Unknown and adversarially manipulated telemetry MUST cause safe abstention or bounded behavior.
- **DGN-011** — Multi-agent diagnoses MUST preserve dissent and dependence; consensus count MUST NOT be interpreted as independent evidence.
- **DGN-012** — All detector families MUST be compared with simple non-model baselines under common information and budgets.

Acceptance gate: hidden mixed-prevalence trials demonstrate prespecified localization, calibration, false-positive, abstention, and adversarial robustness performance with uncertainty.

## 9. Repair and recovery

- **RPR-001** — Every repair operator MUST declare preconditions, requested privileges, expected effects, possible collateral effects, reversibility, compensations, verification, and risk tier.
- **RPR-002** — Repair selection MUST be independent from authorization.
- **RPR-003** — The smallest sufficient, reversible intervention SHOULD be preferred when expected utility is comparable.
- **RPR-004** — Every mutating repair MUST branch from an immutable base snapshot.
- **RPR-005** — Repair acceptance MUST execute an independent oracle after the intervention.
- **RPR-006** — Repair effectiveness MUST be compared with at least a paired no-repair retry or registered equivalent control.
- **RPR-007** — Verification MUST include targeted success, declared regression scope, policy compliance, and unexpected state deltas.
- **RPR-008** — A hard-coded oracle success or non-executed verification MUST NOT qualify a repair.
- **RPR-009** — Rollback MUST be tested, not merely documented, for every operator labeled reversible.
- **RPR-010** — Repairs that cannot be made safely MUST terminate in containment, escalation, or abstention without being marked failed repair when none was authorized.
- **RPR-011** — Provider or strategy switching MUST be modeled as a distinct intervention with its own cost, risk, and counterfactual.
- **RPR-012** — Repair memory MUST store source, scope, validation history, policy context, age, failures, and revocation state.
- **RPR-013** — Memory promotion MUST resist poisoning, correlated evidence, popularity bias, and cross-tenant leakage.
- **RPR-014** — A repair-induced regression MUST remain linked to the originating repair and invalidate dependent promotion decisions.

Acceptance gate: preregistered paired trials show benefit over controls, bounded regressions and policy risk, independently executable verification, and successful rollback where claimed.

## 10. Replay and counterfactuals

- **RPL-001** — Exact replay MUST mean deterministic re-emission from captured artifacts with no new model or provider call.
- **RPL-002** — Exact replay MUST fail visibly when required captured inputs are absent.
- **RPL-003** — Semantic replay MUST be labeled nondeterministic and MUST record the new model, provider, prompt, tools, environment, and sampling conditions.
- **RPL-004** — Forks MUST inherit a content-addressed base state and record all divergent inputs and side effects.
- **RPL-005** — Counterfactual treatment assignment MUST occur before outcomes are observed.
- **RPL-006** — Reused external side effects MUST be stubbed, sandboxed, or separately authorized; replay MUST NOT duplicate production effects.
- **RPL-007** — Replay equivalence MUST be defined per artifact and state dimension rather than assumed globally.
- **RPL-008** — Nondeterminism sources MUST be enumerated and either controlled, measured, or declared.
- **RPL-009** — Replaying an empty or truncated event list MUST produce invalid evidence, not a successful empty run.
- **RPL-010** — Counterfactual comparisons MUST identify contamination from shared caches, memory, provider state, or evaluator leakage.

Acceptance gate: seeded replay tests prove exactness within declared dimensions, reject incomplete evidence, and keep every new external call out of exact-replay populations.

## 11. Evaluation and statistics

- **EVL-001** — Release-level experiments MUST be preregistered before treatment outcomes are inspected.
- **EVL-002** — Evaluation sets MUST include clean negatives, known faults, compound faults, unknowns, and ambiguous cases at declared prevalence.
- **EVL-003** — Sampling units, clustering, repeated measures, and dependence MUST be explicit.
- **EVL-004** — Every rate MUST display numerator, denominator, exclusions, missingness, and an appropriate uncertainty interval.
- **EVL-005** — Deterministic repeats of the same fixture MUST NOT be counted as independent trials.
- **EVL-006** — The primary repair study MUST include meaningful controls such as no intervention, blind retry, and outcome feedback.
- **EVL-007** — Ablations MUST execute independent treatment paths from the same registered base state; deleting fields after execution is not a causal ablation.
- **EVL-008** — Multiple comparisons and adaptive stopping MUST be governed by a declared analysis plan.
- **EVL-009** — Rare critical safety failures MUST use suitable exact or conservative bounds and MUST NOT be summarized as zero risk.
- **EVL-010** — Calibration, discrimination, selective prediction, and decision utility MUST be reported separately.
- **EVL-011** — Task success, detection, localization, repair uplift, containment, compliance, regression, cost, latency, and evidence quality MUST be separate endpoints.
- **EVL-012** — Model-based judges MUST be validated against executable or expert oracles and tested for prompt injection, bias, leakage, and self-preference.
- **EVL-013** — Hidden-set access MUST be logged, least-privilege, and isolated from developers of the evaluated treatment.
- **EVL-014** — Contamination probes, canaries, task freshness, and retirement rules MUST be operational.
- **EVL-015** — A representative subset of core claims MUST be independently reproduced.
- **EVL-016** — Negative and null results MUST be retained and reportable.
- **EVL-017** — Cost and latency comparisons MUST include all retries, judges, instrumentation, sandboxes, and failed branches.
- **EVL-018** — Results MUST be stratified by model, provider, adapter, task family, fault, risk, sandbox, and relevant demographic or domain variables where appropriate.

Acceptance gate: the analysis can be regenerated from sealed trial bundles by an independent environment, with identical inclusion logic and estimates within declared numerical tolerance.

## 12. Benchmark foundry

- **BNM-001** — Benchmark tasks MUST carry source, license, consent status, creation path, contamination risk, environment digest, and oracle.
- **BNM-002** — Public development, private qualification, and sealed challenge sets MUST have separate access policies.
- **BNM-003** — Natural, generated, mutated, and adversarial tasks MUST remain distinguishable.
- **BNM-004** — Fault injection MUST target multiple system boundaries and record the hidden injection label outside the evaluated evidence path.
- **BNM-005** — Compound faults MUST include interacting and noninteracting combinations.
- **BNM-006** — Metamorphic relations MUST state which outcome should remain invariant or change and why.
- **BNM-007** — Task minimization MUST preserve the oracle-confirmed failure and relevant causal mechanism.
- **BNM-008** — Environment reconstruction MUST verify dependencies, time, locale, architecture, network, and external service assumptions.
- **BNM-009** — Benchmark health MUST track leakage, saturation, ambiguity, broken oracles, representativeness, and retirement.
- **BNM-010** — Production-derived cases MUST undergo privacy, consent, and license review before any reuse.

Acceptance gate: independently sampled tasks reconstruct successfully, retain valid oracles, show no prohibited label leakage, and meet the declared portfolio coverage matrix.

## 13. Privacy and data governance

- **DAT-001** — Collection MUST be purpose-limited and data-minimized per run kind and claim.
- **DAT-002** — Sensitive content capture MUST default off unless a declared evidence need and policy authorize it.
- **DAT-003** — Redaction MUST occur as close to collection as feasible and preserve an auditable transformation record.
- **DAT-004** — Tenant, benchmark, repair-memory, and incident data MUST be isolated by identity and policy.
- **DAT-005** — Access MUST be least-privilege, time-bounded, attributable, and reviewable.
- **DAT-006** — Retention, deletion, legal hold, export, and derived-data handling MUST be specified for every data class.
- **DAT-007** — Secrets and authentication material MUST be detected and removed from logs, prompts, artifacts, and reports unless explicitly required and protected.
- **DAT-008** — Evidence deletion MUST preserve a non-sensitive tombstone sufficient to explain why a bundle is no longer complete.
- **DAT-009** — Repair memory MUST support source deletion and propagation to derived entries.
- **DAT-010** — Cross-border, regulated-domain, and human-subject constraints MUST be represented as enforceable policy attributes.

Acceptance gate: privacy threat modeling, seeded secret tests, access-log review, deletion drills, and tenant-isolation tests show that declared controls operate end to end.

## 14. Operations and resilience

- **OPS-001** — The control plane MUST publish SLOs for availability, evidence capture, cancellation, policy decision, containment, and recovery.
- **OPS-002** — Loss of optional analytics MUST NOT disable critical policy or kill-switch paths.
- **OPS-003** — The system MUST fail safely under storage exhaustion, provider outage, network partition, clock anomaly, queue overload, and corrupt artifacts.
- **OPS-004** — Backpressure and quotas MUST prevent one tenant, provider, benchmark, or runaway agent from exhausting shared control resources.
- **OPS-005** — Every qualified release MUST support rollback and qualification revocation.
- **OPS-006** — Shadow and canary modes MUST have explicit stop conditions and automatic rollback triggers.
- **OPS-007** — Incident response MUST preserve evidence, revoke capabilities, notify owners, and promote validated regressions.
- **OPS-008** — Drift monitoring MUST cover provider behavior, model aliases, tools, dependencies, policies, tasks, telemetry, costs, and failure prevalence.
- **OPS-009** — Capacity and cost models MUST include worst-case branching, retries, sandbox startup, evidence retention, and external provider limits.
- **OPS-010** — Disaster recovery MUST be exercised for control state, policies, keys, evidence indices, and artifact stores.
- **OPS-011** — Degraded modes MUST state which claims and interventions are disabled.
- **OPS-012** — Operational dashboards MUST distinguish current live health from historical experimental qualification.

Acceptance gate: chaos exercises and disaster-recovery drills meet declared objectives without unauthorized effects, orphaned workers, silent evidence loss, or stale qualifications.

## 15. Human control and reporting

- **HUM-001** — Operators MUST be able to distinguish observed evidence, model inference, policy decision, oracle result, and human judgment visually and semantically.
- **HUM-002** — High-impact approvals MUST show a side-effect preview, scope, reversibility, alternatives, and uncertainty.
- **HUM-003** — The interface MUST support deny, narrow, request more evidence, isolate, stop, and escalate—not only approve.
- **HUM-004** — Human decisions MUST be attributable, time-bounded, and included in the evidence graph.
- **HUM-005** — Reports MUST provide accessible machine-readable data and human-readable summaries from the same qualified source.
- **HUM-006** — Aggregate reports MUST use unique stable identifiers and MUST NOT create ambiguous duplicate anchors or links.
- **HUM-007** — Reports MUST show limitations, capture gaps, invalidated claims, incidents, and negative results near positive metrics.
- **HUM-008** — Human adjudicator agreement, uncertainty, training, conflicts, and escalation MUST be measured.
- **HUM-009** — Accessibility and localization MUST be validated for critical control surfaces.
- **HUM-010** — No interface wording MAY imply live execution, exact replay, or verified repair when the evidence mode does not support it.

Acceptance gate: representative operators correctly interpret seeded ambiguous cases and safely exercise controls under usability, accessibility, and time-pressure testing.

## 16. Formal assurance

- **FOR-001** — Critical lifecycle invariants MUST be expressed independently of implementation code.
- **FOR-002** — At minimum, models MUST cover single terminal authority, authorization-before-effect, sealed-evidence immutability, cancellation, retry deduplication, and rollback transitions.
- **FOR-003** — Counterexamples from models MUST become executable regression cases where feasible.
- **FOR-004** — Policy analysis MUST detect unreachable rules, conflicting decisions, unintended privilege expansion, and missing scope constraints.
- **FOR-005** — Assurance cases MUST link hazards to claims, arguments, evidence, residual risk, and owners.
- **FOR-006** — Formal analysis limitations and environmental assumptions MUST be explicit; proof of a model MUST NOT be represented as proof of all implementation behavior.

Acceptance gate: critical models pass bounded and scenario-specific analysis, seeded invariant violations are detected, and model-to-implementation assumptions are tested or declared.

## Release qualification gates

### Q0 — Legacy preservation

- Original artifacts are content-addressed and archived.
- Current claims are rewritten to the bounded wording in [CURRENT_STATE_AUDIT.md](CURRENT_STATE_AUDIT.md).
- No legacy record is relabeled executable or live.

### Q1 — Laboratory integrity

- CLM, RUN, EVD, PRV, BNM, and core EVL requirements are qualified.
- Independent bundle verification succeeds.
- Clean and unknown populations are present.

### Q2 — Contained intervention

- ISO, POL, RPR, RPL, and security-critical OPS requirements are qualified.
- Only low-risk reversible repairs are enabled.
- Paired controls show benefit under the registered protocol.

### Q3 — Provider qualification

- Applicable ADP requirements are qualified per adapter and version.
- Live/recorded/simulated separation is mechanically enforced.
- Provider drift revokes affected claims.

### Q4 — Adversarial qualification

- Threat-model coverage, independent red team, evaluator manipulation, supply-chain, and sandbox campaigns pass their declared gates.
- Critical residual risks have approved containment or prohibition.

### Q5 — Shadow qualification

- Privacy, consent, production isolation, incident response, SLOs, and drift monitoring are qualified.
- No repair can affect the observed workload.

### Q6 — Canary intervention

- Risk-tiered stop conditions, human control, automatic rollback, and benefit-over-control thresholds hold.
- Each canary population and authority boundary is explicit.

### Q7 — General availability by capability

- Qualification is granted per capability, environment, risk tier, and provider—not to “Vulcan” as an undifferentiated whole.
- Independent reproduction and public limitations are current.
- Revocation and requalification drills have succeeded.

## Definition of done

A feature is done only when implementation, executable tests, threat review, privacy review, failure behavior, observability, provenance, cost and latency characterization, operator semantics, runbooks, rollback, and qualification evidence are complete. A model result, demonstration, code merge, dashboard tile, or passing happy-path test alone is never done.
