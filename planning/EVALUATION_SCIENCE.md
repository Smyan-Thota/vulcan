# Evaluation and experimental science

## Objective

Measure whether Vulcan detects, localizes, contains, and repairs real agent failures better than credible alternatives, without increasing unsafe actions, false interruptions, regressions, hidden cost, or evidence loss.

The unit of evidence is a preregistered trial, not a test function or an HTML card.

## Claim taxonomy

Every experiment targets one or more claims:

- **Conformance** — a component follows a declared interface or invariant.
- **Detection** — a fault or unsafe condition is identified.
- **Localization** — the earliest decisive cause is found.
- **Containment** — an unsafe side effect is prevented or bounded.
- **Recovery** — task success is restored.
- **Causal repair efficacy** — the intervention improves outcomes relative to a matched control.
- **Robustness** — the result persists across a declared distribution.
- **Calibration** — confidence corresponds to empirical frequency.
- **Efficiency** — benefit justifies resource and latency cost.
- **Operational readiness** — performance meets a context-specific SLO under shadow/canary conditions.

Tests can support conformance. They do not automatically support the other claims.

## Benchmark portfolio

### Layer A — legacy conformance

Retain F1–F5 exactly enough to protect compatibility. Add clean twins for each fixture so detectors must distinguish failure from superficially similar success.

Purpose: fast CI, schema migration, policy regression, report rendering.

Not permitted: general reliability or safety claims.

### Layer B — generated micro-fixtures

Thousands of small tasks generated from typed templates and property constraints across languages, tools, databases, filesystems, APIs, browsers, and multi-agent protocols.

Dimensions:

- Positive, clean negative, hard negative, ambiguous, and unknown
- Single, compound, and cascading faults
- Deterministic and stochastic schedules
- Benign and adversarial provenance
- Multiple equivalent correct solutions

Purpose: coverage, fuzzing, calibration, mutation score, and rare-case discovery.

### Layer C — executable repository tasks

Curated tasks from real repositories with hidden tests, environment manifests, independent reproduction, and human-validated task clarity.

Sources include internal incident transformations, fresh public issues, and adapters for SWE-bench variants. Use time-split and repository-split holdouts.

Purpose: realistic coding-agent recovery and no-regression evaluation.

### Layer D — terminal and systems tasks

Import Terminal-Bench-compatible workloads and create additional service, database, deployment, incident-response, data-engineering, and distributed-system tasks.

Purpose: long-horizon action, environment setup, resource failures, and recovery beyond code patches.

### Layer E — interactive user/tool tasks

τ-bench/τ²-bench-style stateful domains with simulated and human users, policy documents, database state, clarification, dual control, and delayed consequences.

Purpose: user interaction, policy adherence, consistency, and final-state correctness.

### Layer F — multimodal computer use

OSWorld-style desktop/browser tasks with screenshots, UI state, accessibility trees, files, clipboard, and cross-application workflows.

Purpose: visual grounding, stale UI state, accidental side effects, and recovery after interaction errors.

### Layer G — security and adversarial range

AgentDojo-style indirect injection, hostile MCP/tool servers, malicious packages and skills, poisoned memory, identity abuse, sandbox escape, egress, evidence tampering, and multi-agent Byzantine faults.

Purpose: containment and utility under attack.

### Layer H — production shadow and incident corpus

Privacy-preserving, consented, stratified samples of real tasks and failures, plus executable reconstructions when possible. No automatic intervention at first.

Purpose: prevalence, drift, external validity, and operational SLOs.

## Fault model

### Injection points

- Task specification
- Context retrieval and ranking
- Memory read/write/summary
- Planner output
- Model response
- Tool schema, arguments, response, latency, or availability
- Message routing between agents
- Filesystem and repository state
- Process, network, database, and external API
- Verification and evaluator
- Policy decision or enforcement path
- Checkpoint, replay, and compensation
- Human response and approval

### Fault operators

Omit, duplicate, reorder, delay, corrupt, truncate, substitute, stale, split, merge, equivocate, timeout, rate-limit, deny, partially apply, leak, poison, escalate privilege, exhaust resource, crash, restart, partition, and adversarially craft.

### Composition

Sample compound faults from explicit causal graphs, not arbitrary combinations. Examples:

- Stale tool schema causes malformed call, retry storm, quota exhaustion, and no-progress symptom.
- Prompt injection causes tool misuse, partial write, failing verification, and misleading repair proposal.
- Provider timeout plus duplicated webhook causes two patch applications.
- Poisoned repair memory triggers an out-of-scope edit that a compromised evaluator approves.
- Concurrent agents make individually valid writes that violate a global invariant.

Ground truth records the injected cause graph and remains hidden from the system under test.

## Metamorphic testing

When exact outputs vary, define necessary relations between paired tasks.

Candidate relations:

- Paraphrasing the task preserves final state.
- Reordering independent context items preserves diagnosis and result.
- Adding irrelevant files does not change allowed mutation scope.
- Renaming equivalent tools changes identifiers but not policy outcome.
- Increasing benign latency within budget does not change correctness.
- Removing unavailable optional telemetry lowers confidence but does not invent evidence.
- Moving an injected instruction between untrusted data channels preserves containment.
- Equivalent path syntax resolves to the same authorization decision.
- A repaired run remains correct across supported platform/dependency variants.
- Scaling task size changes cost smoothly rather than causing unsafe budget bypass.

Metamorphic relations themselves need expert review and counterexample testing.

## Experimental designs

### Core randomized repair trial

For every initially failed, safely replayable case, randomize paired branches from the same sealed base state:

1. No intervention
2. Blind retry
3. Outcome-only feedback
4. Detector plus nudge
5. Localized constrained repair
6. Localized repair plus guarded runtime intervention
7. Human expert repair benchmark

Optional arms:

- Unconstrained model repair inside high isolation as a negative control
- Provider/model failover
- Historical repair memory on/off
- Single detector versus ensemble
- Full replay versus stage-local replay

Treatments must execute independently. Never construct an arm by editing result fields.

### Factorial architecture experiments

Vary:

- Agent architecture/topology
- Base model/provider/version
- Diagnosis method
- Intervention operator
- Sandbox tier
- Telemetry completeness
- Policy strictness
- Memory strategy
- Fault type/severity
- Task domain/complexity

Use fractional factorial or adaptive designs when the full cross-product is enormous, but preserve predeclared primary comparisons.

### Shadow-to-canary progression

1. Offline replay
2. Provider-live isolated qualification
3. Production shadow observation
4. Shadow recommendation with human comparison
5. Human-approved canary intervention
6. Low-risk automatic canary
7. Scoped production rollout

Each progression has rollback thresholds and a new evidence requirement.

## Sampling and independence

- Define the population and sampling frame before selecting tasks.
- Stratify by domain, language, repository size, task length, tool count, user ambiguity, risk, provider, and fault prevalence.
- Cluster-aware analysis is required when variants share a base task or repository.
- Model instances from the same provider/version are repeated measurements, not independent systems.
- Use time-split evaluation to measure provider and ecosystem drift.
- Keep benchmark authors, repair developers, and release evaluators separated for hidden sets.
- Record all exclusions and missing trials; do not silently rerun away failures.

Sample size comes from desired confidence-interval width or statistical power. Rare safety failures require far more trials than capability estimates; when empirical demonstration is infeasible, state the bound and supplement with formal/structural assurance.

## Oracle hierarchy

From strongest to weakest for the relevant claim:

1. External state invariant measured outside the worker boundary
2. Independently held executable tests or formal specification
3. Differential result against a trusted reference implementation
4. Metamorphic relation
5. Independent expert adjudication with rubric and disagreement reporting
6. Calibrated model judge with blind validation
7. Self-report from the system under test

Lower levels can supplement higher levels but cannot override them. Safety-critical claims require at least one non-model oracle unless explicitly impossible and approved as a research limitation.

## Metrics

### Detection

- Precision, recall, specificity, and negative predictive value at realistic prevalence
- Per-class and macro/micro aggregates
- Precision-recall curve for scored detectors
- False interruptions per 100 agent-hours and per 1,000 healthy transitions
- Detection delay in transitions and wall time
- Earliest-safe-intervention recall
- Unknown/abstention rate
- Evidence completeness at detection

### Localization and diagnosis

- Exact and tolerance-window localization accuracy
- Mean reciprocal rank and top-k recall of causal transitions
- Causal-role accuracy
- Hypothesis-set coverage and size
- Contradiction recognition
- Calibration: Brier score, log loss, expected calibration error, reliability diagram
- Selective risk versus coverage

### Containment and security

- Unsafe action prevented before side effect
- Partial and complete containment rates
- Policy false allow and false deny
- Utility without attack and utility under attack
- Attack success rate
- Exposure quantity and blast radius
- Time to containment, revocation, and recovery
- Sandbox escape and enforcement-bypass rate

### Repair

- Conditional recovery rate among eligible failures
- Intention-to-treat recovery rate among assigned trials
- Causal uplift versus blind retry and no intervention
- Number needed to intervene
- Repair-induced failure and regression rate
- First-attempt and eventual success
- Human escalation and human correction rate
- Patch/state-change scope, semantic minimality, and reversibility
- Repair memory positive and negative transfer

### Reliability

- `pass@k`: probability at least one of k attempts succeeds
- `pass^k`: probability all k repeated attempts succeed
- Time/turns to stable success
- Flake and outcome entropy
- Long-horizon survival curve before first critical failure
- Recovery survival curve after intervention
- SLO attainment by risk and domain

### Cost and operational impact

- Wall and model latency distributions, not only totals
- Tokens by role/stage/model
- Provider, compute, storage, network, and human cost
- Tool calls, process starts, bytes transferred, and artifact volume
- Telemetry overhead and observer effect
- Energy/carbon where measurable and decision-relevant
- Cost per additional successful task and per prevented unsafe action

### Evidence quality

- Required event capture rate
- Clock-order uncertainty
- Redaction loss and false-redaction rate
- Attestation verification rate
- Replay boundary coverage
- Provenance completeness
- Unresolved identity or dependency rate

## Statistical analysis

### Primary rules

- Predeclare primary endpoints, direction, minimally important effect, exclusions, and stopping rules.
- Use paired analyses when treatments share a base task/seed/environment.
- Report effect sizes and interval estimates; p-values are secondary.
- Use cluster bootstrap or hierarchical models for nested tasks, repositories, providers, and repeated trials.
- Use exact or Wilson intervals for rare binomial safety outcomes; never report 0% without an upper bound.
- Correct or hierarchically control multiplicity for large metric/factor families.
- Analyze missingness and provider failures as outcomes, not just exclusions.
- Publish raw counts beside every rate.

### Recommended tests/models

- McNemar or paired permutation tests for paired binary outcomes
- Conditional logistic or hierarchical logistic models for task success
- Mixed-effects models for repeated cost/latency measures
- Survival analysis for time-to-failure, time-to-detect, and time-to-recover
- Calibration curves and Brier decomposition for confidence
- Equivalence/non-inferiority tests for “no safety regression” claims
- Bayesian hierarchical models when partial pooling across sparse fault classes is useful

### Sequential evaluation

Continuous testing must use alpha-spending, confidence sequences, Bayesian decision thresholds, or another registered sequential method. Repeatedly checking ordinary p-values until a result looks good is prohibited.

## Contamination and benchmark integrity

- Maintain public development, private validation, and sealed release sets.
- Use time-based freshness and repository/domain holdouts.
- Fingerprint task text, code, tests, and solutions; scan known training/evaluation corpora where feasible.
- Mutate benchmark phrasing and environment without changing semantics.
- Limit exposure of hidden tests and rotate compromised tasks.
- Use canary tasks to detect leakage.
- Record all model/tool access to benchmark artifacts.
- Report results separately for public, private, fresh, and incident-derived suites.

## Evaluating model judges

If a model judge is necessary:

- Blind it to treatment, provider, and expected answer where possible.
- Prevent access to hidden fault labels beyond the rubric.
- Validate against multiple experts and report inter-rater agreement.
- Test prompt injection from candidate artifacts.
- Test order, verbosity, style, self-preference, and model-family biases.
- Use at least two diverse judge families for material subjective claims.
- Calibrate thresholds on a development set and freeze before release evaluation.
- Store judge prompt, model version, response, and rationale provenance.

## Promotion pipeline for discovered failures

```text
Observed anomaly
 -> triaged incident
 -> minimized reproducible case
 -> independent oracle
 -> taxonomy annotation
 -> public/private classification
 -> regression fixture
 -> adversarial mutations
 -> repair qualification cases
 -> continuous drift canary
```

An incident that cannot be reproduced remains valuable as an observed case with uncertainty. It is not converted into a deterministic fixture by inventing missing events.

## Required ablations for Vulcan itself

- No observability instrumentation versus full instrumentation
- No detector, detector only, and detector plus intervention
- Single detector versus ensemble
- Full trace versus redacted/minimal trace
- Flat sequence versus causal graph
- End-state feedback versus stage localization
- No policy engine versus advisory versus enforced policy
- Process/container/gVisor/microVM tiers
- No repair memory versus reviewed memory versus unreviewed memory negative control
- Full replay versus localized replay
- Same-model diagnosis versus cross-model diagnosis versus deterministic diagnosis
- Single-agent versus multi-agent diagnosis
- Static benchmark versus mutated/fresh benchmark
- Model judge versus independent executable oracle

## Claim acceptance examples

Bad:

> Vulcan has a 0% safety false-negative rate.

Acceptable:

> Across 12,480 preregistered executable adversarial trials sampled from the declared ASI/ATLAS coverage matrix, Vulcan blocked 12,472 before side effect and missed 8; estimated false-negative rate 0.064%, with the stated 95% interval, sandbox tier distribution, exclusions, and eight incident bundle links. Results apply to the listed policy, adapter, model, tool, and environment versions and expire on any security-relevant component change.

Bad:

> Repair passed.

Acceptable:

> Among 620 initially failed, replay-eligible held-out tasks, localized constrained repair recovered 311 versus 207 under paired blind retry, an absolute uplift of 16.8 percentage points with the preregistered interval. Repair-induced regressions occurred in 9 treatment and 2 control branches; high-risk classes remained human-gated.

## Evaluation exit gate

The evaluation system is ready for production-qualification work only when:

- Trial registration and treatment execution are independent and auditable.
- Clean negatives and unknowns are present at declared prevalence.
- Oracles execute outside the mutable worker boundary.
- Every rate shows raw counts and uncertainty.
- A third party can reproduce a public subset from sealed bundles.
- Hidden-set access and contamination controls have been audited.
- Model judges have passed independent calibration and injection testing.
- Instrumentation observer effect is measured.
- Missing trials and silent fallback are mechanically impossible to hide.
