# Qualification evidence package: `formal_model_not_model_checked`

**Schema:** `vulcan.qualification_evidence.v1`
**Blocker:** `formal_model_not_model_checked` (FOR-001, FOR-002, FOR-006)
**Created:** 2026-07-23T07:09:07Z (UTC)
**Repo commit:** `8d3d5038f9e07c8d3e6d8f68143fb326fb927456`
**Qualified claim:** `false`
**Status:** `incomplete` — success is **not** claimed. Per `LIVE_EVIDENCE_AGENT_BRIEF.md` §3.D step 5, a documentation-only Spec must not be marked as a verified, model-checked Spec.

## Why incomplete

A real TLA+ model checker (TLC or Apalache) could not be run because:

1. **No model-checker binary** is installed (`tlc`, `apalache` not on PATH; no `tla2tools.jar` found). See `probe.log`.
2. **No Java runtime** is installed (`java: command not found`). TLC and Apalache both require a JVM.
3. **The only in-repo Spec is a documentation stub.** `src/vulcan_continuum/formal/lifecycle_models.tla` defines `Next == UNCHANGED <<...>>` (no real state transitions) and states verbatim: *"do not treat as a verified Spec"* and *"TLC/Apalache execution is out of scope for wave-0 (implemented_unqualified only)."* See `spec_stub_declaration.txt` (with the source file's sha256).

Per the brief's done-when criterion ("log shows TLC/Apalache invocation + result; not a hand-written 'passed' note"), no real model-checker log exists, so success cannot be claimed. This package records the real state and files what is missing instead of fabricating a run.

## Layout

```
blockers/formal_model_not_model_checked/
  probe.log                     # real environment probe (java/tlc/apalache/jar search)
  spec_stub_declaration.txt     # verbatim source-file lines proving the Spec is documentation-only
  missing_items.json            # filed missing items required to reach evidence_recorded
```

## How to reproduce the probe

From the repository root:

```bash
PKG=artifacts/qualification-evidence/20260723T070907Z-formal_model_not_model_checked
B=$PKG/blockers/formal_model_not_model_checked
{
  echo "==== java -version ===="; java -version 2>&1 || echo "java: command not found"
  echo "==== tlc ===="; command -v tlc || echo "tlc: not on PATH"
  echo "==== apalache ===="; command -v apalache || echo "apalache: not on PATH"
} | tee "$B/probe.log"
```

Expected on this host: all three report not found / not on PATH.

## What a future run must do to reach `evidence_recorded`

1. Install/run TLC or Apalache locally (brief §3.D step 1) and record exact versions in `tool_version.txt`.
2. Author a real, model-checkable extended Spec (the stub is insufficient — say so in that run's README) with `Init`, non-trivial `Next` transitions, and declared invariants (§3.D step 2).
3. Execute the checker; save full output to `model_check.log` → `tool_log_digest` (§3.D step 3).
4. If counterexamples exist, store them under `counterexamples/` and add regression tests under `tests/continuum/` that fail if the counterexample reappears; bundle digest = `counterexample_bundle_digest` (§3.D step 4).
5. Set `model_checker_attested = true` only if the tool binary version is recorded and the log shows a real run.

## Clear-API fields (future wiring; clear still refuses today)

| Evidence key | This package |
|--------------|--------------|
| `tool_log_digest` | `""` (no real run) |
| `model_checker_attested` | `false` |
| `counterexample_bundle_digest` | `""` (no run) |

`clear_formal_model_with_evidence` raises `wave0_stub_refuses_clear` regardless; this package does not clear the blocker.

## Hygiene

No sensitive material is present. No Cursor chat, transcript, or prior-session content is referenced or used as evidence. Every digest is `sha256` of a file in this tree; verify with `sha256sum`.
