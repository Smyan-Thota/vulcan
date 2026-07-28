# Qualification evidence package: `formal_model_not_model_checked`

**Schema:** `vulcan.qualification_evidence.v1`
**Blocker:** `formal_model_not_model_checked` (FOR-001, FOR-002, FOR-006)
**Created:** 2026-07-28T16:05:26Z (UTC)
**Repo commit:** `44634be27fccf335e56e6e5a0d4a0bcb2ad16628`
**Qualified claim:** `false`
**Status:** `evidence_recorded` — TLC model checking completed with no invariant violations.

**Note:** Evidence package only. Does not clear readiness blockers by itself.

## Summary

This package records a real TLC model-check run against `formal/ccr_lifecycle.tla`, a finite-state model of the CCR bundle lifecycle. Both declared invariants held across all reachable states. No counterexamples were found.

## TLC outcome

| Metric | Value |
|--------|-------|
| States generated | 6 |
| Distinct states | 6 |
| Invariant violations | 0 |
| Counterexamples | none |
| Exit code | 0 |

TLC reported: `Model checking completed. No error has been found.`

## Command line

From the repository root:

```bash
/opt/homebrew/opt/openjdk/bin/java -cp formal/tools/tla2tools.jar tlc2.TLC -config formal/ccr_lifecycle.cfg formal/ccr_lifecycle.tla
```

Full stdout+stderr is in `model_check.log` (digest = `tool_log_digest` in MANIFEST.json).

## Tool versions

See `tool_version.txt` for:

- OpenJDK: `/opt/homebrew/opt/openjdk/bin/java` (26.0.2, Homebrew)
- TLC: Version 2.19 of 08 August 2024 (from `tla2tools.jar`)
- Jar URL: https://github.com/tlaplus/tlaplus/releases/latest/download/tla2tools.jar
- Jar sha256: `936a262061c914694dfd669a543be24573c45d5aa0ff20a8b96b23d01e050e88`

## Model semantics (plain words)

**States:** `RECORDING` → `SEALED` → `VERIFIED` → `FORKED`, plus terminal `REJECTED`.

**Variables:** `state` (lifecycle phase), `tampered` (boolean), `verified_ok` (boolean, set on successful verify).

**Actions:**

| Action | Precondition | Effect |
|--------|--------------|--------|
| `Seal` | `state = "RECORDING"` | → `SEALED` |
| `Tamper` | `state = "SEALED"` and not yet tampered | sets `tampered = TRUE` |
| `Verify` | `state = "SEALED"` and `~tampered` | → `VERIFIED`, `verified_ok = TRUE` |
| `VerifyReject` | `state = "SEALED"` and `tampered` | → `REJECTED` (terminal) |
| `Fork` | `state = "VERIFIED"` and `verified_ok` | → `FORKED` |

**Tampered verification rejection:** When a bundle is tampered while `SEALED`, the `Verify` action cannot fire. Instead, `VerifyReject` moves the bundle to terminal `REJECTED`. This models honest rejection — a tampered bundle never reaches an accepted/verified state.

**Invariants (checked by TLC):**

- `NoSealAfterTamper`: if `tampered` then `state` is not `VERIFIED` or `FORKED`.
- `NoForkBeforeVerify`: if `state = "FORKED"` then `verified_ok` must be true.

**Config note:** `CHECK_DEADLOCK FALSE` is set because `REJECTED` and `FORKED` are intentional terminal states.

## Relation to prior incomplete package

The prior package (`20260723T070907Z-formal_model_not_model_checked`) was marked `incomplete` because no JVM or TLC binary existed. This run satisfies all four checklist items from that package's README:

1. TLC installed and versions recorded in `tool_version.txt`.
2. Real model-checkable Spec with `Init`, non-trivial `Next`, and declared invariants.
3. Full checker output saved to `model_check.log`.
4. No counterexamples (none expected; none found).

The documentation-only stub at `src/vulcan_continuum/formal/lifecycle_models.tla` remains untouched; this is a separate, model-checkable Spec under `formal/`.

## Layout

```
README.md
tool_version.txt
model_check.log
MANIFEST.json
blockers/formal_model_not_model_checked/
  ccr_lifecycle.tla       # byte-identical copy of formal/ccr_lifecycle.tla
  ccr_lifecycle.cfg       # byte-identical copy of formal/ccr_lifecycle.cfg
```

## Clear-API fields

| Evidence key | This package |
|--------------|--------------|
| `tool_log_digest` | sha256 of `model_check.log` |
| `model_checker_attested` | `true` |
| `counterexample_bundle_digest` | `""` (no counterexamples) |

`clear_formal_model_with_evidence` still raises `wave0_stub_refuses_clear` until wired in a follow-up PR; this package does not clear the blocker by itself.

## Hygiene

No sensitive material. Every digest is sha256 of a file in this tree; verify with `shasum -a 256`.
