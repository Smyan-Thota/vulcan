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
