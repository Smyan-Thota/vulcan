# Vulcan Continuum source ledger

Research cutoff: 2026-07-21  
Source policy: prefer specifications, official documentation, original papers, and benchmark maintainers.  
Interpretation: inclusion records influence, not endorsement. Preprints and evolving specifications are inputs to research design, not settled authority.

## How to use this ledger

- **Normative** sources can anchor interoperability or compliance requirements within their stated scope.
- **Authoritative guidance** informs controls but still requires local threat analysis and validation.
- **Primary research** motivates hypotheses and baselines; it does not prove Vulcan will reproduce a result.
- **Benchmark papers** provide task designs and known limitations; they should not be copied into a single-score objective.
- **Provider documentation** describes an external contract at the research cutoff and may change without notice.

All final system claims must link to Vulcan's own trial evidence. A citation cannot replace an oracle.

## Observability and interoperability

| Source | Status | Used for | Important caution |
|---|---|---|---|
| [OpenTelemetry specifications](https://opentelemetry.io/docs/specs/) | Official specification index | Signal model, semantic conventions, context, SDK/export compatibility | Individual components have different stability levels; version every adopted convention |
| [OpenTelemetry Protocol specification](https://opentelemetry.io/docs/specs/otlp/) | Official specification | OTLP transport, partial success, retry, delivery semantics | OTLP compatibility does not by itself guarantee complete or trustworthy evidence |
| [OpenTelemetry Logs data model](https://opentelemetry.io/docs/specs/otel/logs/data-model/) | Official stable specification | Mapping event records to log records and trace correlation | Vulcan still needs domain events, provenance, ordering, and integrity beyond generic logs |
| [OpenTelemetry: GenAI observability in 2026](https://opentelemetry.io/blog/2026/genai-observability/) | Official project article | Current GenAI convention direction and sensitive-content defaults | Blog guidance is not normative; GenAI conventions continue evolving |
| [W3C Trace Context](https://www.w3.org/TR/trace-context/) | W3C Recommendation | Interoperable trace IDs, parentage, and propagation | Trace context is correlation metadata, not authentication or authorization |
| [CloudEvents](https://cloudevents.io/) | CNCF specification project | Portable event envelopes and ecosystem interoperability | The generic envelope cannot replace Vulcan's domain schema or evidence manifest |

Design decision: use W3C trace propagation and OTLP-compatible export while retaining a versioned, richer Vulcan evidence envelope. Pin all developmental semantic conventions.

## Durable orchestration and lifecycle

| Source | Status | Used for | Important caution |
|---|---|---|---|
| [Temporal documentation](https://docs.temporal.io/) | Official product/project documentation | Durable execution, retry, signals, workflow state, recovery model | A workflow engine is a mechanism, not a substitute for formal lifecycle semantics or security boundaries |
| [Alloy](https://alloytools.org/) | Official project site | Lightweight modeling of lifecycle, authorization, retry, cancellation, and rollback invariants | Bounded model checking only covers the model and explored scope |

Design decision: adopt durable-workflow semantics behind an implementation-neutral interface, and independently model critical state invariants.

## Evaluation frameworks and methodology

| Source | Status | Used for | Important caution |
|---|---|---|---|
| [Inspect AI](https://inspect.aisi.org.uk/) | UK AI Security Institute framework documentation | Reproducible evaluation tasks, solvers, scorers, logs, sandboxes, and result workflows | Integration should preserve Vulcan's richer causal and provenance model rather than fork evaluation truth |
| [Inspect log viewer](https://inspect.aisi.org.uk/log-viewer.html) | Official documentation | Inspectable per-sample evidence and transparent result review | A useful viewer does not validate the oracle or experimental design |
| [HELM](https://arxiv.org/abs/2211.09110) | Peer-reviewed/primary benchmark framework paper | Multi-metric, scenario-based, transparent evaluation philosophy | General model evaluation does not cover privileged agent side effects or repair causality directly |
| [NIST AI Test, Evaluation, Validation, and Verification](https://www.nist.gov/ai-test-evaluation-validation-and-verification-tevv) | US government program guidance | TEVV framing, trustworthy measurement, evaluation governance | High-level guidance must be operationalized into system-specific protocols |

Design decision: support Inspect interoperability and HELM-style multidimensional reporting, but preregister Vulcan-specific causal experiments and independently executable oracles.

## Coding, terminal, interactive, and computer-use benchmarks

| Source | Status | Used for | Important caution |
|---|---|---|---|
| [SWE-bench](https://arxiv.org/abs/2310.06770) | Primary benchmark paper | Repository-level issue resolution with executable tests | Static public tasks risk contamination and narrow overfitting |
| [SWE-bench Live](https://arxiv.org/html/2505.23419v2) | Primary research preprint | Continuously updated tasks and freshness | Recency reduces but does not eliminate leakage, oracle errors, or environment instability |
| [SWE-Bench Pro](https://arxiv.org/abs/2509.16941) | Primary research preprint | Harder, longer-horizon professional software tasks | Preprint results and task access conditions may evolve |
| [Saving SWE-Bench](https://arxiv.org/abs/2510.08996) | Primary research preprint | Benchmark integrity, task quality, and contamination concerns | Use as a warning and research agenda, not a settled correction standard |
| [Terminal-Bench 2.0](https://arxiv.org/abs/2601.11868) | Primary research preprint | Realistic terminal tasks, environment execution, agentic systems work | A benchmark score does not isolate diagnosis or repair effects without Vulcan controls |
| [τ-bench](https://arxiv.org/abs/2406.12045) | Primary research paper | Tool-agent interaction with policy and user constraints | Domain simulations are valuable but not direct production guarantees |
| [τ2-bench](https://arxiv.org/abs/2506.07982) | Primary research preprint | Dual-control, stateful, multi-turn tool-agent evaluation | Preprint and simulator assumptions require local validation |
| [OSWorld](https://arxiv.org/abs/2404.07972) | Primary benchmark paper | Multimodal computer-use evaluation in real operating environments | UI nondeterminism, platform drift, and side effects require strict snapshots and sandboxes |

Design decision: create a layered benchmark portfolio spanning these task shapes, plus fresh private, adversarial, clean-negative, and production-derived populations. Never report one pooled “agent score.”

## Agent diagnosis, debugging, and repair research

| Source | Status | Used for | Important caution |
|---|---|---|---|
| [Wink: A Reliability Layer for Long-Running Agents](https://arxiv.org/abs/2602.17037) | Primary research preprint | Runtime monitoring, checkpoints, intervention, and recovery as a reliability layer | Results are system- and benchmark-specific and need independent reproduction |
| [AgentErrorBench and AgentDebug](https://arxiv.org/abs/2509.25370) | Primary research preprint | Agent failure taxonomy, trajectory diagnosis, and debugging evaluation | Taxonomy coverage and annotations should be tested outside the originating benchmark |
| [STAR](https://arxiv.org/abs/2605.15581) | Primary research preprint | Runtime anomaly detection and agent recovery hypotheses | Very recent preprint; do not treat reported gains as mature engineering guarantees |
| [AgentTether](https://arxiv.org/abs/2607.06273) | Primary research preprint | Runtime oversight and intervention design | Published close to the research cutoff; methods and artifacts require careful validation |
| [MAS-FIRE](https://arxiv.org/abs/2602.19843) | Primary research preprint | Multi-agent fault injection and reliability evaluation | Multi-agent failures are highly topology- and protocol-dependent |
| [LLMORPH](https://arxiv.org/abs/2603.23611) | Primary research preprint | Metamorphic testing for LLM-based software | Metamorphic relations must be domain-valid; generated transformations can alter task meaning |

Design decision: treat these systems as experimental baselines and hypothesis sources. Reimplement only through common Vulcan interfaces, information budgets, and hidden trials; require simple baselines and paired controls.

## Agent security and adversarial evaluation

| Source | Status | Used for | Important caution |
|---|---|---|---|
| [OWASP Top 10 for Agentic Applications](https://genai.owasp.org/2025/12/09/owasp-top-10-for-agentic-applications-the-benchmark-for-agentic-security-in-the-age-of-autonomous-ai/) | Industry security guidance | Agentic threat coverage, governance, and control checklist | A top-ten taxonomy is not a complete threat model or verification standard |
| [MITRE ATLAS](https://atlas.mitre.org/) | Maintained threat knowledge base | Adversary tactics, techniques, and red-team scenario mapping | Coverage is evolving and requires local asset/trust-boundary analysis |
| [NIST AI Risk Management Framework](https://www.nist.gov/itl/ai-risk-management-framework) | US government framework | Govern, map, measure, and manage lifecycle | Voluntary framework; it does not prescribe Vulcan's technical implementation |
| [NIST Generative AI Profile, AI 600-1](https://nvlpubs.nist.gov/nistpubs/ai/NIST.AI.600-1.pdf) | US government cross-sector profile | Generative-AI-specific risk categories and actions | Broad profile; controls need system-specific evidence and ownership |
| [AgentDojo](https://arxiv.org/abs/2406.13352) | Primary research paper | Prompt-injection and utility/security tradeoff evaluation for tool agents | Simulated environments cannot cover all real integrations or adaptive attackers |
| [Automated prompt injection attacks and defenses for LLM agents](https://arxiv.org/abs/2606.10525) | Primary research preprint | Adaptive automated attack generation and defense evaluation | Fast-moving preprint area; attack success depends strongly on model and harness |
| [ToolEmu](https://arxiv.org/abs/2309.15817) | Primary research paper | Emulated risky tool scenarios and LM-based safety evaluation | Emulation and model graders must be validated against executable incidents and experts |

Design decision: map every threat to assets, trust zones, controls, detections, adversarial trials, and residual risk. Combine published taxonomies with continuous local red teaming.

## Sandboxing and execution containment

| Source | Status | Used for | Important caution |
|---|---|---|---|
| [UK AISI sandboxing toolkit](https://github.com/UKGovernmentBEIS/aisi-sandboxing) | Official open-source evaluation infrastructure | Reusable secure sandbox patterns for AI evaluations | Configuration and threat assumptions require independent review; no toolkit eliminates escape risk |
| [gVisor architecture introduction](https://gvisor.dev/docs/architecture_guide/intro/) | Official project documentation | User-space kernel isolation tier and reduced host syscall exposure | Compatibility and performance differ by workload; not equivalent to hardware virtualization |
| [Firecracker](https://firecracker-microvm.github.io/) | Official project documentation | MicroVM isolation tier, fast disposable workloads | Secure operation depends on host hardening, device model, networking, updates, and orchestration |

Design decision: select isolation by risk: ordinary containers only for trusted low-risk work, gVisor-like isolation for untrusted routine trials, microVMs for high-risk trials, and segregated cyber ranges for hostile research.

## Policy and formal authorization

| Source | Status | Used for | Important caution |
|---|---|---|---|
| [Open Policy Agent documentation](https://www.openpolicyagent.org/docs) | Official project documentation | General policy decision point, policy-as-code, decision logs | Correct integration and enforcement completeness matter more than policy syntax |
| [Cedar documentation](https://docs.cedarpolicy.com/) | Official project documentation | Typed authorization policies and validation-oriented design | Product fit requires prototyping; schema validation does not prove business intent |
| [Cedar security and formal analysis](https://docs.cedarpolicy.com/other/security.html) | Official project documentation | Security posture and formal-methods context | Verify current analyzer scope and assumptions against Vulcan's policy model |
| [Cedar policy validation](https://docs.cedarpolicy.com/policies/validation.html) | Official project documentation | Static validation of policies against schemas | Validation detects structural issues, not every unsafe authorization outcome |
| [Alloy](https://alloytools.org/) | Official project site | Authorization, delegation, and lifecycle counterexample search | The executable platform must be tested against the modeled assumptions |

Design decision: prototype OPA and Cedar against the same authorization corpus, select on semantics and assurance rather than familiarity, and keep enforcement outside the worker.

## Evidence, supply chain, and artifact identity

| Source | Status | Used for | Important caution |
|---|---|---|---|
| [RFC 8785: JSON Canonicalization Scheme](https://www.rfc-editor.org/info/rfc8785/) | IETF RFC | Deterministic JSON bytes for hashing and signing | Numeric and Unicode constraints must be enforced; canonical JSON is not a full manifest format |
| [SLSA specification v1.2](https://slsa.dev/spec/v1.2/) | Current project specification at cutoff | Build provenance and supply-chain assurance levels | Designed primarily for software artifacts; extend carefully for agent trials |
| [in-toto Statement](https://in-toto.io/Statement/v1) | Official specification | Common attestation envelope and predicate model | Trust requires identity and policy verification, not only statement structure |
| [Sigstore documentation](https://docs.sigstore.dev/) | Official project documentation | Signing, identity, transparency, and artifact verification | Online dependencies, identity issuer, keyless flow, and privacy need threat analysis |
| [Sigstore verification guidance](https://docs.sigstore.dev/cosign/verifying/verify/) | Official documentation | Identity-constrained signature verification | Pin issuer and identity expectations; “signature valid” alone is insufficient |
| [SPDX](https://spdx.dev/) | ISO-standardized project/specification | Software bill of materials and license/security metadata | SBOM completeness varies; it does not capture dynamic runtime state automatically |
| [CycloneDX ML-BOM capability](https://www.cyclonedx.org/capabilities/mlbom/) | Official project documentation | AI/ML component and dependency inventory | Profiles evolve and do not replace evidence about actual model/provider execution |

Design decision: use canonical content digests, in-toto-shaped signed statements, SLSA-aligned build provenance, and component inventories as interoperable pieces of a Vulcan evidence bundle.

## Provider and protocol documentation

| Source | Status | Used for | Important caution |
|---|---|---|---|
| [Cursor Background Agents API overview](https://docs.cursor.com/background-agent/api/overview) | Official provider documentation, beta | Adapter capability study for launching and observing remote coding agents | Beta contracts and behavior can change; background infrastructure is outside Vulcan's direct trust boundary |
| [Cursor Background Agents and security](https://docs.cursor.com/background-agent) | Official provider documentation | Internet access, command execution, repository and secret risk analysis | Provider security controls do not eliminate prompt injection, exfiltration, or user configuration risk |
| [xAI function calling](https://docs.x.ai/developers/tools/function-calling) | Official provider documentation | Grok tool-call contract, tool results, and adapter test cases | API semantics, supported models, and defaults are temporally unstable and require probes |
| [xAI multi-agent](https://docs.x.ai/developers/model-capabilities/text/multi-agent) | Official provider documentation | Multi-agent capability and orchestration experiments | Provider-level multi-agent behavior may be opaque and must not be conflated with independent agents |
| [Model Context Protocol authorization](https://modelcontextprotocol.io/specification/2025-06-18/basic/authorization) | Official protocol specification version | Tool-protocol identity and authorization integration | Follow the exact negotiated protocol version; local policy may and often should be stricter |

Design decision: make provider and protocol adapters capability-described, continuously probed, and version-qualified. Provider documentation is not proof that an actual run used the documented behavior.

## Research gaps not resolved by the source base

The literature and standards do not yet provide definitive answers to several core questions. Vulcan should treat these as active research programs:

- A complete causal ontology for compound failures across models, tools, orchestrators, environments, humans, and adversaries.
- Reliable online localization when evidence is partial, privacy-transformed, adversarial, and delayed.
- Counterfactual repair evaluation for nondeterministic external providers with mutable hidden state.
- Formal guarantees that compose across model behavior, policy engines, capability brokers, and virtualized execution.
- Robust repair memory that learns across tasks without leaking tenants, amplifying correlated errors, or becoming a persistence vector.
- Generalizable metrics for long-horizon reliability under adaptive intervention and changing task distributions.
- Human oversight designs that retain meaningful control under alert volume, urgency, automation bias, and incomplete explanations.
- Independent evaluation of multi-agent systems where agents share training, providers, context, tools, or evaluators and therefore are not statistically independent.

These gaps are reasons to expand the experimental program, not reasons to lower the acceptance bar.

## Citation maintenance policy

- Pin specification versions in implementation and qualification artifacts even when this ledger links to a living landing page.
- Snapshot provider contracts used for a qualification where licensing permits, and store their digest and retrieval date.
- Re-review all preprints before relying on later peer-reviewed or revised versions.
- Add corrections, retractions, benchmark integrity findings, and material negative replications to this ledger.
- Record source removal or link rot without deleting the historical entry.
- Re-run the research review whenever a claim dependency, threat landscape, provider contract, protocol version, or benchmark changes materially.
