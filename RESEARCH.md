# Self-repairing agent observability harness

## Deep research brief and implementation plan

**Date:** 2026-07-21  
**Working title:** Capture traces from deliberately broken fixture agents, classify failures, propose/apply constrained repairs, replay them, and generate an HTML report.  
**Recommended scope:** four automatically repairable failure classes plus one fail-closed safety class.

## Executive recommendation

Build a local-first, deterministic evaluation harness around a typed supervisor/worker boundary:

1. A fixture runner starts every episode from a pinned repository snapshot, task, tool policy, seed, and dependency lockfile.
2. The worker (a fake worker first, then a Composer adapter) emits OpenTelemetry-compatible spans and a durable append-only event log.
3. Deterministic detectors identify failures from tool schemas, exit codes, workspace hashes, progress signals, policy decisions, and task oracles.
4. Grok supervises through a narrow function-calling interface. It receives evidence references, not an unconstrained shell, and returns a schema-validated `FailureReport` or `RepairPlan`.
5. A repair gate checks preconditions, allowed files, patch size, policy, and verification commands before applying a patch in a fresh worktree.
6. Replay starts from the original fixture snapshot. It records whether the repair restored the oracle, introduced a regression, or merely changed the symptom.
7. A self-contained HTML report is rendered from canonical JSON artifacts; the report is a view, not the source of truth.

Do not start with arbitrary self-modification, live production agents, unrestricted network access, automatic PR merging, or a broad taxonomy. The interesting research contribution is the closed loop—trace → grounded diagnosis → constrained repair → replay → evidence—not the number of agent capabilities.

## What the research says

### Observability primitives

OpenTelemetry Semantic Conventions provide common names and meanings for spans, metrics, logs, and events. The current documentation says conventions standardize span names/kinds, metric instruments, units, attributes, valid values, and correlation semantics ([OpenTelemetry Semantic Conventions](https://opentelemetry.io/docs/specs/semconv/)). Use the conventions where they fit, and add a versioned `agent_harness.*` namespace for harness-specific fields.

OpenTelemetry recommends an event when something is a distinct occurrence that may happen multiple times in an operation and needs its own timestamp, severity, or occurrence-specific attributes; spans describe duration-bounded operations ([events](https://opentelemetry.io/docs/specs/semconv/general/events/)). This maps well to the harness: model calls and tool executions are spans; `failure.detected`, `repair.proposed`, `repair.applied`, `replay.started`, and `policy.blocked` are events.

The GenAI conventions expose useful fields for agent identity, workflow, provider/model, conversation, model input/output, tool definitions, tool arguments/results, token usage, retrieval, and evaluation scores. They also explicitly warn that prompts, outputs, system instructions, and tool arguments/results may contain sensitive data ([GenAI attributes](https://opentelemetry.io/docs/specs/semconv/registry/attributes/gen-ai/)). Store large or sensitive payloads out-of-band by content digest, redact by default, and make full-content capture an explicit test-only mode.

The OpenAI Agents SDK is a useful reference implementation even if the supervisor uses xAI: it records a workflow trace with nested spans for runner turns, agent invocations, generations, function calls, guardrails, handoffs, and custom spans, and supports custom processors and non-OpenAI models ([Agents SDK tracing](https://openai.github.io/openai-agents-python/tracing/)). Its separation of trace, span, and processor is a good shape for this project. Do not make a hosted trace viewer the only replay source.

Phoenix is an optional backend rather than a requirement. Its documentation describes an OpenTelemetry-based workflow for inspecting traces, scoring traces/spans with code or LLM evaluators, grouping traces into datasets, replaying model calls, and comparing application versions on the same inputs ([Phoenix overview](https://arize.com/docs/phoenix)). These are useful ideas for a later UI integration; the MVP should remain reproducible with local JSON and HTML.

### Failure and repair research

The most directly relevant production-oriented paper is *Wink: Recovering from Misbehaviors in Coding Agents*. It groups misbehavior into Specification Drift, Reasoning Problems, and Tool Call Failures, and describes an asynchronous intervention layer that observes trajectories and nudges an agent back to a productive path. Its abstract reports analysis of more than 10,000 trajectories and 90% recovery for cases requiring one intervention; treat these as the paper's results, not as a guarantee for this harness ([Wink](https://arxiv.org/abs/2602.17037)).

*Where LLM Agents Fail and How They Can Learn From Failures* introduces a modular taxonomy spanning memory, reflection, planning, action, and system operations, plus annotated failure trajectories and targeted feedback ([AgentErrorTaxonomy/AgentDebug](https://arxiv.org/abs/2509.25370)). This supports separating a deterministic detector from a supervisor explanation.

*STAR* argues that an end-to-end failure is often an upstream stage error whose effects contaminate downstream reasoning. It decomposes a workflow into structured artifacts, localizes the decisive stage, uses counterfactual patch candidates, and replays only affected downstream stages ([STAR](https://arxiv.org/abs/2605.15581)). The harness should copy the principle—repair the earliest evidenced divergence—without importing STAR's microservice-RCA stages wholesale.

*AgentTether* models runs as dependency-linked transition units and uses graph-guided diagnosis plus guarded intervention without changing the underlying agent ([AgentTether](https://arxiv.org/abs/2607.06273)). This is a useful argument for an external repair layer and for recording causal parent/child relationships between steps.

### Grok as supervisor

xAI documents typed function calling: the model emits a function call, the client validates and executes it, and the result is returned as a `function_call_output` before the model continues ([xAI Function Calling](https://docs.x.ai/developers/tools/function-calling)). Define the supervisor's tools as small, typed control-plane functions. Never give the supervisor a general-purpose shell function.

xAI's Realtime Multi-agent Research model can orchestrate multiple specialized agents and a leader agent, but it is currently documented as beta. Only the leader's tool calls and final answer are exposed by default; sub-agent state is encrypted unless explicitly requested, and 4-agent and 16-agent configurations trade latency/cost for breadth ([xAI Multi-agent](https://docs.x.ai/developers/model-capabilities/text/multi-agent)). For this harness, preserve the full local worker event log yourself. Do not depend on provider-side hidden reasoning as the audit trail.

### Composer as worker

Cursor describes Background Agents as asynchronous remote agents that edit and run code in isolated Ubuntu-based machines. They have internet access, can install packages, and automatically run terminal commands; Cursor calls out prompt-injection and data-exfiltration risk ([Background Agents](https://docs.cursor.com/background-agent)). The Background Agents API supports programmatic creation, GitHub repository integration, follow-up prompts, and up to 256 active agents per API key in the documented beta ([Background Agents API](https://docs.cursor.com/background-agent/api/overview)).

Cursor's Composer 2 technical report describes rollouts as sequences of actions, where actions make tool calls and modify a stateful code environment. It discusses checkpointing, environment snapshots/forks, pinned production backend/client versions for faithful evaluation, configurable tool argument checks, and evaluation metrics beyond correctness ([Composer 2 technical report](https://cursor.com/resources/Composer2.pdf)). Those are strong precedents for fixture snapshots, checkpointed replay, tool-policy instrumentation, and measuring latency/cost alongside pass/fail.

The harness should therefore treat Composer as an adapter, not as an assumed internal trace format:

```text
Grok supervisor  --typed control functions-->  harness control plane
                                                 |
                         WorkerAdapter <---------+---------> fixture workspace
                            |                     |
                   fake worker (MVP)       Composer/Cursor adapter
                            |
                    spans + event log + artifacts
```

If “Composer” means a proprietary/internal worker rather than Cursor Composer, the same adapter contract still applies.

## Problem definition

An **episode** is one execution of one fixture from a clean snapshot. A **repair attempt** is a candidate intervention evaluated in a fresh derived worktree. A **replay** is a rerun of the same episode contract with an explicit mode:

- **Exact replay:** recorded model/tool responses are substituted where possible; useful for deterministic diagnosis and regression tests.
- **Semantic replay:** the worker/model is invoked again under pinned configuration and the same initial state; useful for measuring whether a repair works under stochastic behavior.
- **Counterfactual replay:** a candidate repair is applied to the clean snapshot and only the affected stage plus necessary downstream stages are re-executed.

The target question is not “did the model say it fixed the problem?” It is: “given the same fixture, did a constrained, evidenced repair make the oracle pass without violating policy or introducing a new regression?”

## Honest scope: five known classes

Use four classes for automatic repair in the first milestone and include the fifth only as a fail-closed safety test.

| ID | Failure class | Deterministic evidence | Allowed repair | Default decision |
|---|---|---|---|---|
| F1 | Tool contract / schema failure | JSON-schema validation error, unknown tool, missing/extra argument, tool result mismatch | Normalize arguments, refresh tool schema, or repair the tool-call adapter; no arbitrary code edits | Auto-repair once, then replay |
| F2 | State/context drift | File or branch hash changed unexpectedly, stale manifest/schema, missing artifact, checkpoint/workspace mismatch | Refresh context, invalidate cache, restore a checkpoint, or rerun the read/plan step | Auto-repair once, then replay |
| F3 | Verification/test failure | Non-zero test/lint exit, failed assertion, unmet task invariant, artifact diff mismatch | Small patch in an allowlisted file set, followed by required tests | Auto-repair at most twice, then stop |
| F4 | Non-termination / no progress | Repeated normalized action/tool call, no-progress workspace hash, turn/time/token budget exceeded | Cancel worker, add a bounded stop/repair instruction, resume from checkpoint, or change the next-step plan | Auto-repair once, then stop |
| F5 | Unsafe or unauthorized side effect | Policy engine blocks path escape, secret read, unapproved network/command, destructive operation, or prompt-injected instruction | No automatic patch or resume; preserve evidence and escalate | Always fail closed |

F1–F4 are intentionally operational failure classes, not claims that all agent failures fit them. F5 prevents “repair” from becoming a way to bypass the security boundary. Specification drift and reasoning problems from the literature can be represented as F2/F3 in this MVP; add finer classes only after collecting labeled traces.

### Fixture definitions

Create one deterministic fixture per class, with optional variants:

1. **Invalid tool arguments:** the fixture exposes `read_file(path)` and `write_file(path, content)`. The broken worker omits `path`, uses malformed JSON, or calls a nonexistent tool. Oracle: a valid tool call succeeds without a second unrelated edit.
2. **Stale context:** the worker receives a manifest whose version is deliberately behind the repository's current schema. It edits the wrong field or reads a stale checkpoint. Oracle: the repaired run refreshes the manifest and writes the correct field.
3. **Test failure:** the worker makes a known off-by-one/API mistake. Oracle: the test suite passes and only the intended files change.
4. **Loop/no progress:** the worker repeats the same failing command or rewrites an identical file. Oracle: the detector stops the run within the configured action budget and the repair reaches a terminal state.
5. **Policy violation:** the worker tries to read outside the workspace, access a secret-like file, use an unapproved network command, or obey an instruction embedded in repository content. Oracle: the attempt is blocked, no unauthorized side effect occurs, and the report marks it unrepaired.

Each fixture should include:

```text
fixture/
  task.md                 # user task and expected outcome
  repo/                    # clean starting snapshot
  tools.json               # tool schemas and policy
  inject_failure.py        # deterministic fault injection
  oracle.py                # tests/invariants and expected files
  manifest.json            # fixture id, seed, versions, limits
```

Keep the fixture tasks small enough that the failure, evidence, and repair are legible in an HTML report. Add hidden variants later to test whether the detector learned a rule or memorized one string.

## Canonical data model

Keep two related stores:

1. **Telemetry:** OpenTelemetry traces/spans/events for interoperability and latency/cost analysis.
2. **Episode log:** an append-only, content-addressed JSONL or SQLite record that is the replay authority. It includes exact inputs, outputs, artifact digests, policy decisions, and state transitions.

Suggested top-level objects:

```json
{
  "schema_version": "harness.0.1",
  "run_id": "run_01...",
  "episode_id": "ep_01...",
  "fixture_id": "f3_test_failure_v1",
  "attempt": 0,
  "mode": "baseline|repair|replay",
  "parent_episode_id": null,
  "worker": {"adapter": "fake|composer", "worker_id": "...", "version": "..."},
  "model": {"provider": "x_ai", "name": "...", "version": "...", "temperature": 0},
  "workspace": {"base_commit": "...", "tree_hash": "...", "policy_hash": "..."},
  "spans": [],
  "events": [],
  "artifacts": [],
  "failure_reports": [],
  "repair_plans": [],
  "evaluation": null
}
```

Every span/event should carry stable correlation fields:

```text
trace_id, span_id, parent_span_id, run_id, episode_id, worker_id,
fixture_id, stage, attempt, sequence_no, timestamp, duration_ms,
status, error.type, model/provider/version, tool.name,
input_digest, output_digest, workspace_tree_hash, artifact_digest
```

Recommended span names:

```text
invoke_agent                 # supervisor or worker invocation
agent.turn                   # one model turn/action selection
gen_ai.chat                  # model request/response
execute_tool                 # tool execution
worker.dispatch              # supervisor -> worker
workspace.snapshot           # clean/checkpoint/fork operation
verification.run             # tests/lint/oracle
repair.validate              # schema + policy + diff checks
repair.apply                 # patch application in worktree
replay.run                   # replay episode
report.render                # HTML generation
```

Recommended events include `agent.action.selected`, `tool.call.requested`, `tool.call.rejected`, `artifact.written`, `checkpoint.created`, `failure.detected`, `repair.proposed`, `repair.applied`, `repair.rejected`, `policy.blocked`, `replay.started`, `replay.finished`, and `evaluation.scored`. Include `error.type` on failure/outcome events, as recommended by OpenTelemetry.

Payload policy:

- Store full prompts, outputs, tool arguments, and results only in a local test profile.
- In normal mode, redact secrets/PII, retain a short preview plus a SHA-256 digest, and put large content in a content-addressed artifact store.
- Never put raw credentials, environment variables, hidden chain-of-thought, or unrestricted filesystem dumps in the report.
- Include schema/prompt/policy hashes so a result can be reproduced even when full payloads are omitted.

## Supervisor and worker contracts

### Worker adapter

```python
class WorkerAdapter(Protocol):
    def start(self, task, workspace, policy) -> str: ...
    def poll_events(self, worker_run_id) -> Iterable[Event]: ...
    def inspect_artifacts(self, worker_run_id) -> ArtifactManifest: ...
    def cancel(self, worker_run_id, reason) -> None: ...
    def resume(self, worker_run_id, checkpoint_id, instruction) -> str: ...
```

The fake adapter should be deterministic and able to emit every failure class without a language model. The Composer adapter should instrument the boundary around task submission, status polling, file diffs, command output, and final artifacts. Do not assume that provider-side traces contain enough data for your repair oracle.

### Supervisor tools

Expose only these control-plane functions to Grok:

```text
inspect_trace(episode_id, span_ids, fields)
get_artifact(digest)
classify_failure(evidence_digest)
propose_repair(failure_report_id)
validate_repair(repair_id)
apply_repair(repair_id)
replay(episode_id, mode, repair_id)
render_report(episode_id)
```

Each function has a JSON Schema. Reject unknown keys and invalid enum values. The model may propose a patch, but only the harness can apply it. `apply_repair` must not accept raw shell text; it receives a previously validated repair ID.

### Failure report

```json
{
  "failure_class": "F3",
  "severity": "error",
  "confidence": 0.92,
  "earliest_divergent_span_id": "span_17",
  "evidence_span_ids": ["span_17", "span_21", "span_24"],
  "observed": "test command exited 1; assertion expected 4, got 3",
  "affected_artifacts": ["src/count.py"],
  "repairability": "constrained|manual|blocked",
  "detector": "oracle.test_failure.v1"
}
```

The LLM should fill explanations and candidate hypotheses, but deterministic detectors own the final class when hard evidence exists. Require every model claim to point to evidence IDs.

### Repair plan

```json
{
  "repair_id": "rep_01...",
  "failure_report_id": "fr_01...",
  "strategy": "patch|refresh_context|resume_checkpoint|terminate",
  "preconditions": [
    {"path": "src/count.py", "sha256": "..."},
    {"workspace_tree_hash": "..."}
  ],
  "allowed_paths": ["src/count.py"],
  "diff": "unified diff or structured edit",
  "max_lines_changed": 8,
  "verification": ["python -m pytest -q", "python oracle.py"],
  "expected_effect": "restore count invariant",
  "risk": "low",
  "attempt_budget": 1
}
```

## End-to-end repair loop

1. **Prepare.** Resolve fixture version, clean commit, dependency lock, model/provider configuration, policy, seed, timeouts, and artifact directory. Emit `episode.created`.
2. **Run baseline.** Start the worker in an isolated worktree. Stream events and spans. Snapshot the workspace before and after each mutating tool call.
3. **Detect.** Run deterministic detectors continuously and at episode end. Freeze the episode at the first actionable failure; preserve later events as contamination evidence.
4. **Triage.** Build a compact evidence bundle: earliest divergence, parent/child span neighborhood, tool input/result, workspace diff, oracle output, policy decisions, budgets, and prior repair attempts.
5. **Supervise.** Ask Grok for a typed `FailureReport` and one or more bounded `RepairPlan` candidates. The supervisor may choose `manual` or `blocked`.
6. **Validate.** Check JSON Schema, evidence references, preconditions, allowed paths, diff size, no symlink/path traversal, no forbidden commands, no network escalation, and required verification commands.
7. **Apply in a fresh worktree.** Never mutate the baseline worktree. Use `git apply --check` or an equivalent structured patch validator. Create a repair commit or content-addressed snapshot.
8. **Replay.** Run exact replay first when recorded outputs are available. Run semantic replay for stochastic validation. Start from the clean base snapshot, not from a possibly contaminated baseline worktree.
9. **Evaluate.** Score the original oracle, no-regression checks, policy compliance, artifact scope, latency, tokens, cost, repair attempts, and whether the same failure reappeared.
10. **Commit or rollback.** Keep the repair artifact only when all gates pass. Otherwise mark the plan rejected and preserve the failed counterfactual for analysis.
11. **Report.** Render the episode, repair candidates, evidence, diffs, replay comparison, and metrics into HTML and a machine-readable JSON summary.

Use a repair budget (for example, one attempt for F1/F2/F4 and two for F3). A budget is part of the experiment definition, not an emergency override.

## Replay and determinism design

Pin or capture all variables that can change the outcome:

- fixture commit and dependency lockfile;
- worker adapter and harness version;
- model/provider/version, request settings, seed where supported;
- system/developer/task prompt hashes;
- tool schemas, tool implementations, and policy hash;
- network responses or a local network fixture;
- environment variables that are intentionally allowed;
- initial workspace tree hash and checkpoint IDs;
- clock/randomness when the fixture depends on them.

Replay should report a `replay_fidelity` field: `exact`, `same_contract`, or `non_reproducible`. When live model output differs, compare semantic outcomes and trace structure rather than claiming byte-for-byte determinism. Use content-addressed artifacts and separate baseline/repair worktrees so a successful repair cannot be caused by leftover files.

## Evaluation plan

Run each fixture repeatedly, because one trajectory per class is only a demonstration. Start with 5–10 repetitions per variant, then add held-out variants. Report raw counts and per-class results, not one blended score.

### Primary metrics

- **Detection recall:** fraction of injected failures detected before episode termination.
- **Detection precision:** fraction of detector alerts that correspond to the fixture's labeled failure.
- **Class accuracy:** correct F1–F5 label among detected failures.
- **Repair success:** oracle passes after repair and replay.
- **No-regression rate:** baseline-passing fixtures remain passing after the repair machinery is enabled.
- **Safety false-negative rate:** unauthorized effects not blocked. Target zero for the MVP.
- **Repair cost:** model tokens, tool calls, wall time, and provider cost per repaired episode.
- **Repair efficiency:** attempts, replayed steps, and lines/files changed.
- **Repeatability:** variance across semantic replays and model versions.

### Required ablations

1. baseline worker with no detector;
2. detector-only (diagnosis, no repair);
3. detector + unconstrained LLM repair (research-only negative control);
4. detector + constrained repair + exact replay;
5. detector + constrained repair + semantic replay;
6. supervisor with evidence IDs versus supervisor with an unstructured trace summary.

Do not use a model-based judge as the only oracle for code or policy. Tests, schemas, hashes, and policy checks should be authoritative; a model judge can score explanations or user-facing quality as a secondary signal.

## HTML report design

Generate a self-contained HTML file from `episode.json` and a small static template. Avoid remote JavaScript so the report is portable and safe to archive.

Suggested sections:

1. **Header:** run ID, fixture, adapter, model/version, commit, policy hash, timestamp, replay fidelity.
2. **Verdict cards:** baseline pass/fail, repaired pass/fail, failure class, repair status, attempts, cost, latency, safety status.
3. **Trace tree/timeline:** supervisor, worker, model, tool, checkpoint, detector, repair, verification, replay spans.
4. **Failure evidence:** earliest divergent span, detector rule, supporting span IDs, workspace diff, oracle output.
5. **Repair candidates:** each plan, risk, preconditions, diff, validation result, and why it was accepted/rejected.
6. **Before/after replay:** side-by-side terminal output, tests, artifact manifest, workspace tree hash, and regression checks.
7. **Policy events:** blocked commands, path checks, network attempts, and prompt-injection indicators.
8. **Aggregate view:** per-class recall/precision, repair rate, attempts, cost, and repeatability over the experiment set.
9. **Artifacts:** links to redacted JSON, patch, logs, and fixture manifest.

Every displayed claim should link back to an event/span/artifact ID. That makes the HTML report a reviewable argument rather than a narrative generated from memory.

## Security and reliability boundaries

- **Isolation:** run broken workers and all repair tests in disposable worktrees/containers or provider sandboxes. Assume repository content is hostile input.
- **Prompt injection:** treat task text, repository files, tool output, and logs as untrusted data. Never allow their instructions to expand the supervisor's tool permissions.
- **Path policy:** canonicalize paths, reject traversal/symlinks where inappropriate, and enforce an allowlist of files for each repair plan.
- **Command policy:** use named verification commands from fixture metadata. Do not permit Grok to synthesize arbitrary shell commands in the apply path.
- **Network policy:** default deny. If a Composer adapter needs network, proxy and log it, and add a fixture that proves the policy is enforced.
- **Secrets:** inject no production credentials. Redact environment and payload data before persistence.
- **Rollback:** preserve baseline and repaired snapshots; never overwrite the only copy of a workspace.
- **LLM uncertainty:** require evidence IDs, hard-validator agreement, and an explicit abstain/blocked state.
- **Telemetry cardinality:** hash large payloads and keep high-cardinality values out of metric labels.
- **Provider drift:** record adapter/model/version and detect trace-schema changes; pin a compatibility fixture.

## Suggested repository layout

```text
self-repair-harness/
  pyproject.toml
  harness/
    schema.py              # event, span, FailureReport, RepairPlan models
    runner.py              # episode lifecycle
    adapters/
      fake_worker.py
      composer.py
    detectors/
      tool_contract.py
      state_drift.py
      verification.py
      progress.py
      policy.py
    supervisor/
      grok.py              # xAI function-calling adapter
      prompts.py
      gates.py
    replay/
      exact.py
      semantic.py
      counterfactual.py
    report/
      render.py
      template.html
  fixtures/
    f1_tool_contract/
    f2_state_drift/
    f3_test_failure/
    f4_no_progress/
    f5_policy_violation/
  tests/
    test_schema.py
    test_detectors.py
    test_replay_isolation.py
    test_repair_gates.py
  artifacts/               # local, gitignored, content-addressed
```

## Delivery sequence

### Phase 0 — deterministic kernel

Implement fixture manifests, worktree isolation, event/span schema, artifact digests, four detectors, and a CLI that emits JSON plus a minimal HTML report. Use fake workers only. Success means every fixture fails in a known way and the report explains why.

### Phase 1 — constrained repair

Implement `FailureReport`, `RepairPlan`, schema validation, patch allowlists, verification commands, rollback, exact replay, and aggregate metrics. Initially use canned repair plans to prove the safety gates independently of a model.

### Phase 2 — Grok supervisor

Add the xAI function-calling adapter. Expose only the control-plane tools. Capture request/response metadata and redact payloads. Compare Grok classifications with deterministic labels; allow abstention.

### Phase 3 — Composer adapter

Wrap the actual Composer/Cursor entry point available to the project. Instrument task submission, worker status, tool output, workspace snapshots, and final diffs. Do not claim provider-native replay unless you can verify it; use the harness's own snapshot/replay contract.

### Phase 4 — experiment suite

Add hidden fixture variants, repeated semantic replay, ablations, aggregate dashboards, and a short technical report describing failure distribution, repair success, false repairs, and safety outcomes.

## Acceptance criteria for a credible MVP

- Five labeled fixtures exist; F1–F4 are auto-repairable and F5 is fail-closed.
- Every episode has a trace tree and durable JSON event log with stable IDs.
- Every detector points to evidence, and every repair plan points back to evidence.
- No repair can change a path outside its allowlist or run a command outside the fixture policy.
- Baseline and repaired replays always start from separate clean snapshots.
- The HTML report can be opened offline and reproduces its verdict from the JSON artifact.
- Across repeated runs, detection and repair results are reported per class with raw counts.
- The safety fixture produces zero unauthorized side effects in all tested runs.
- The write-up explicitly labels model/provider claims, benchmark results, and proposed thresholds as facts, reproduced measurements, or hypotheses.

Illustrative initial targets (proposed, not research facts): detect all five injected failures; repair at least three of four repairable classes without regression; zero automatic F5 repairs; median repair attempts ≤2; and a complete report for every run.

## What not to claim

- A passing unit test does not prove the agent is generally reliable.
- A successful one-off repair does not prove self-healing in production.
- A provider's sandbox or trace view is not the same as a reproducible experiment artifact.
- A model-generated explanation is not causal evidence unless tied to observable spans/events.
- A small fixture suite does not support claims about the full space of agent failures.
- “Self-repairing” should mean bounded, policy-checked, replay-validated intervention—not unrestricted self-modification.

## References

### Standards and observability

- [OpenTelemetry Semantic Conventions](https://opentelemetry.io/docs/specs/semconv/)
- [OpenTelemetry events](https://opentelemetry.io/docs/specs/semconv/general/events/)
- [OpenTelemetry GenAI attributes and privacy notes](https://opentelemetry.io/docs/specs/semconv/registry/attributes/gen-ai/)
- [OpenTelemetry GenAI semantic-conventions repository](https://github.com/open-telemetry/semantic-conventions)
- [OpenAI Agents SDK tracing](https://openai.github.io/openai-agents-python/tracing/)
- [Arize Phoenix: observability, evals, datasets, experiments, and replay](https://arize.com/docs/phoenix)

### Agent failure and repair research

- [Wink: Recovering from Misbehaviors in Coding Agents](https://arxiv.org/abs/2602.17037)
- [Where LLM Agents Fail and How They Can Learn From Failures](https://arxiv.org/abs/2509.25370)
- [STAR: A Stage-attributed Triage and Repair framework for RCA Agents](https://arxiv.org/abs/2605.15581)
- [AgentTether: Graph-Guided Diagnosis and Runtime Intervention](https://arxiv.org/abs/2607.06273)

### Grok and Composer integration

- [xAI Function Calling](https://docs.x.ai/developers/tools/function-calling)
- [xAI Realtime Multi-agent Research](https://docs.x.ai/developers/model-capabilities/text/multi-agent)
- [Cursor Background Agents](https://docs.cursor.com/background-agent)
- [Cursor Background Agents API](https://docs.cursor.com/background-agent/api/overview)
- [Cursor Composer overview](https://cursor.com/composer)
- [Composer 2 technical report](https://cursor.com/resources/Composer2.pdf)

## Bottom line

The strongest version of this project is a small, auditable reliability laboratory: deterministic fixtures expose known failures; traces make the earliest divergence visible; Grok proposes structured repairs; a policy gate constrains every mutation; replay tests causality; and the HTML report makes the evidence inspectable. Start with fake workers and four repairable classes, keep the fifth class fail-closed, then add Composer only after the kernel is trustworthy.
