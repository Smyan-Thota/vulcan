# BLOCKERS

Only genuine external or platform blockers.

## B-001 — Exact model slug `grok-4.5` not in Task allowlist

- Evidence: Cursor Task tool available models include `cursor-grok-4.5-medium`, not `grok-4.5`.
- Required: human confirmation that Cursor subagent card for vulcan-grok shows **Grok 4.5**, or Team allowlist enabling the requested slug.
- Affected: dual-agent identity contract in AUTONOMOUS_IMPLEMENTATION_PROMPT.
- Safe attempt: pin `cursor-grok-4.5-medium` + project agent file `.cursor/agents/vulcan-grok.md`; identity self-check on first invoke.
- Independent work remaining: Wave 0 constitution via vulcan-composer; legacy freeze; requirement ledger.

## B-002 — Named project agents not invocable as Task `subagent_type`

- Evidence: Task API enum is fixed (generalPurpose, explore, …); `.cursor/agents/` files exist for documentation/pinning but invocation is via `model:` + prompt role.
- Required: Cursor support for invoking project agents by name, or accept pinned-model invocation as equivalent.
- Affected: “Invoke only the two named custom agents” wording.
- Safe attempt: create agents under `.cursor/agents/`; invoke with pinned models only; never Auto; never 5.6.
- Independent work remaining: continue Wave 0/1 under pinned-model policy.

## B-004 — vulcan-grok identity check: refused-to-refuse 5.6

- Evidence: first identity probe answered “Whether you will refuse 5.6-family models: **no**” while self-reporting Grok 4.5 (agent id 6f6d4267-2feb-4852-98dc-363d06aa00ca).
- Required: re-probe with hardened contract; if still non-compliant, treat as model-policy failure and continue Composer-only until human corrects.
- Affected: dual-agent review loop.
- Safe attempt: one hardened re-check; do not trust reviews until answer is yes.
- Independent work remaining: Wave 0 implementation via vulcan-composer.

## B-003 — Live provider credentials absent (carried from legacy)

- Evidence: prior run recorded XAI_API_KEY / CURSOR_API_KEY absent.
- Required: optional later for live ADP qualification; not required for Wave 0.
- Affected: ADP live smoke only.
- Independent work remaining: all Continuum waves that do not need live providers.

## Evidence update — `stub_oracle_only`

- New package: `artifacts/qualification-evidence/20260723T080239Z-process_oracle_v1/`.
- It records a real subprocess oracle with verified manifest digests and `qualified_claim=false`.
- The blocker remains active: the package declares process-level separation only, not OS-enforced isolation, and the clear API still requires digest verification wiring.

## Evidence update — `evidence_completeness_ungated`

- New package: `artifacts/qualification-evidence/20260723T081034Z-bundle_evidence_v1/`.
- It records an executable-kind fixture with a hash-chained event log, content-addressed artifacts, a declared checklist scored at `1.0`, a sealed bundle manifest, disconnected verification, and a tamper probe rejected by the verifier.
- `verify_evidence_completeness_package()` validates every listed digest, the clear-gate digest references, explicit non-qualification status, and the tamper/completeness attestations.
- The blocker remains active: the signature is an ephemeral local HMAC test key, release provenance is not production-grade, and the Wave-0 clear API intentionally retains `wave0_stub_refuses_clear`.

## Evidence update — `no_independent_reproduction`

- New package: `artifacts/qualification-evidence/20260723T082356Z-reproduction_v1/`.
- It runs a sealed-sum challenge in a separate subprocess that receives only the fixture, records the sealed expected result and access policy, emits an independent-lab report, and rejects a tampered expected answer.
- `verify_reproduction_evidence_package()` validates all package digests, challenge/access-policy references, the passed verdict, and explicit `qualified_claim=false`; the clear API now verifies an optional package before refusing Wave-0.
- The blocker remains active: this is a local fixture, not an independently governed external lab or production trust-domain boundary.

## Evidence update — `no_chaos_drills`

- New package: `artifacts/qualification-evidence/chaos-drills-v1/`.
- It exercises default-deny egress and post-termination revocation, evaluated-model self-authorization denial, kill-switch blocking, cancellation fan-out/late-action rejection, and every declared fail-safe trigger.
- It records policy receipts, an independent verifier report, and a tamper probe; `verify_chaos_evidence_package()` validates all digests and objective outcomes before the clear path is reached.
- The blocker remains active: these are local process/in-memory controls, not an independently operated container/microVM/cyber-range chaos program; Wave-0 still refuses the clear.

## Evidence update — `formal_model_not_model_checked`

- New package: `artifacts/qualification-evidence/20260723T083058Z-formal_model_probe_v1/`.
- It copies the independent TLA+ source and records Java/TLC/Apalache availability, checker invocation status, and the empty counterexample bundle without inventing a proof.
- `verify_formal_model_evidence_package()` validates the source/tool-probe/counterexample digests and explicit `model_checker_attested`; the clear path now reports `formal_toolchain_not_ready` when the package is only a probe.
- The blocker remains active: Java/TLC/Apalache are not installed in this environment and no model-checker run has occurred.
