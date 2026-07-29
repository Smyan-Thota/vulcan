# ADR 0003 — Qualification Endgame Tooling

Date: 2026-07-29

Plan file: `~/.cursor/plans/qualification_endgame_7d41a2c9.plan.md` (16 packets,
P11.1..P18.3). This record is the docs-only sweep (P18.3) that closes the
endgame. It makes no design decisions: it names what landed, why, and where,
and records the honest limits. Predecessors: ADR 0001 (CCR) and ADR 0002 (CSR).

## Status

Accepted (tooling landed, tests green at 1299). Inert: no v1 clear policy is
activated, and no blocker is cleared. Activation is the separate human-gated
packet P18.2 (HG-5), which this plan only defines.

## Context

ADR 0001 left six readiness blockers open. Each already had a refuse-always
wave-0 clear gate bound in `CLEAR_GATE_INVENTORY`
(`src/vulcan_continuum/qualification/clear_gate_inventory.py`). CSR (ADR 0002)
added capability but cleared none of them. The endgame, set by the plan above,
is two-sided per blocker:

1. Build the real capability plus a digest-verified evidence-package producer
   (schema `vulcan.qualification_evidence.v1`, `qualified_claim=false`).
2. Build a real, fail-closed clear policy (v1) that verifies the complete
   evidence and would clear — but is NOT activated. The wave-0
   `wave0_stub_refuses_clear` stubs stay bound until a human-gated finale
   packet flips them, and only when every evidence predicate is met.

The blockers and their phases: `stub_oracle_only` (Phase 11, OS-enforced oracle
isolation), `formal_model_not_model_checked` (Phase 12, real TLC of CSR),
`live_provider_keys_absent` (Phase 13, live campaign + CI), human reviewer
labels (Phase 14, reviewer gate), `no_independent_reproduction` (Phase 15,
reproduction kit), `no_chaos_drills` (Phase 16, chaos acceptance),
`evidence_completeness_ungated` (Phase 17, completeness gate), and clear
policies v1 + activation (Phase 18).

## Decision

### Two-sided endgame: evidence producers + inert v1 clear policies

For each blocker, the machine-buildable side landed: a real evidence producer
plus a digest-verified package. The human side is left as explicit human gates
(HG-1..HG-6). The v1 clear policies (`clear_policies_v1.py`) verify real
evidence directly from the package on disk and return the readiness checklist
with the one blocker dropped — but `ACTIVATED = False`, and
`CLEAR_GATE_INVENTORY` still binds the wave-0 refuse-always stubs. A test
guards the accidental flip. "Clearing" never means "qualified"; `qualified` is
not a concept these policies produce.

### Container, not microVM, for oracle isolation

The oracle sandbox (`ccr/sandbox.py`) runs the oracle inside a network-less
container, not a microVM. The hardening posture is: `--read-only` rootfs,
`--security-opt no-new-privileges`, `--cap-drop ALL` plus `--cap-add
DAC_OVERRIDE`, a bounded `--tmpfs /tmp:rw,nosuid,nodev,size=64m`, `--network
none`, and a `rw` bind-mount of the workspace with the fixture mounted `:ro`.
Fail-closed: if no runtime or no image is found, `run_sandboxed` raises
`CcrError` rather than falling back to a bare subprocess.

The container-not-microVM choice is reversible and pragmatic: a container is
the strongest boundary that runs unchanged on the developer's colima and
Docker-Desktop setups, where a microVM would need a separate runtime install.
The `uid 0` + `DAC_OVERRIDE` posture is deliberate and tied to that same
reality: colima and Docker-Desktop map the container's uid 0 to the host user,
so a `--user` flag would break the `rw` workspace mount's write semantics. We
keep uid 0, drop every Linux capability, add back only DAC_OVERRIDE so the
workspace mount stays writable, make the rootfs read-only, and block privilege
escalation with `no-new-privileges`. This is the tested posture; it is not a
microVM boundary.

### Pinned oracle image

The sandbox pins `image = "vulcan-ccr-oracle:1"`, built from
`docker/Dockerfile.ccr-oracle` (`python:3.12-slim` + `pytest==9.1.1`) by
`scripts/build_oracle_image.sh`. The image is preflighted with `<runtime>
image inspect` before every run; a missing image raises `CcrError` naming the
build script, so docker's pull-failure surface is never the error. The image
digest is recorded into oracle evidence packages, so a verdict's
`isolation == "container"` label is bound to an immutable judge.

### Vendored-verifier reproduction kit

The reproduction kit (`scripts/make_repro_kit.py`) ships a sealed signed CCR
bundle plus a single-file verifier `scripts/repro_kit_verify.py` that is copied
into the kit. The verifier imports ONLY the standard library and
`cryptography` — no `pydantic`, no `vulcan_continuum` — so a stranger can copy
one file plus a bundle onto a second machine and confirm the evidence is
independently reproducible without the repo. It mirrors
`DisconnectedVerifier` + the evidence-log hash chain and emits a receipt with
a `host_fingerprint` (sha256 of the platform tuple). A test asserts the
vendored verdict agrees with `certified_verify` on both a clean pass and a
tampered fail.

### Honest-limits list

These limits are the point of the endgame and are recorded here so a future
reader does not mistake tooling for qualification:

- **v1 clear policies are inert.** `ACTIVATED = False` and
  `CLEAR_GATE_INVENTORY` still binds the wave-0 refuse-always stubs. No
  blocker is cleared by this landing. Activation is HG-5 (P18.2), defined but
  not executed.
- **HG-1..HG-6 are outstanding.** The machine-buildable side landed for every
  blocker; the human side has not. HG-1 (GitHub secrets + nightly dispatch),
  HG-2 (two human reviewers label), HG-3 (second-machine reproduction
  receipt), HG-4 (external chaos acceptance), HG-5 (policy activation =
  P18.2), HG-6 (delete legacy `recipes.py`) all await explicit user action.
  The verbatim per-gate instructions live in `planning/execution/STATUS.md`.
- **Container is not microVM.** The oracle boundary is a hardened container,
  not an OS-level microVM. It is the strongest boundary that runs unchanged
  on the developer's container runtimes; a microVM remains a future option.
- **Wave-0 formal verifier is shape-limited.**
  `verify_formal_model_evidence_package` in
  `qualification/model_check_clear.py` only accepts the wave-0 probe shape
  (`model/lifecycle_models.tla`, `tool_probe.json`). The P4.4 / P12.2 real-TLC
  package shape (a model-checker tool log) fails it. The v1 formal policy
  (`clear_formal_model_v1`) therefore does its own digest walk and checks the
  tool log for `"No error has been found"` directly, instead of calling the
  wave-0 verifier. This is a known gap recorded against the wave-0 verifier.
- **Reviewer gate is not a classic blocker id.** The human-reviewer gate has
  no `blocker_id` in `readiness.py`. The packager records it as
  `blocker_id = "human_reviewer_labels"` and maps it in the manifest note to
  Gate W0 / `EXP-W0-CLAIM-TAXONOMY-001` / requirement `EVL-W0-AGREEMENT`. It is
  not one of the six classic ids.
- **Three blockers rest on wave-0-era packages.** `no_chaos_drills`,
  `no_independent_reproduction`, and `evidence_completeness_ungated` currently
  show `evidence_recorded` off wave-0-era packages (`chaos-drills-v1`,
  `20260723T082356Z-reproduction_v1`, `20260723T081034Z-bundle_evidence_v1`).
  They are digest-verified, so the completeness scoreboard is `complete=true`,
  but they predate the stronger human-sourced packages the endgame producers
  emit (signed operator acceptance, independent-host receipt). The v1
  policies refuse those weaker packages where the blocker demands the stronger
  shape: the chaos policy re-verifies the operator signature in-policy, and the
  reproduction policy refuses same-host-only evidence.
- **Keys stay out of the repo.** Live provider keys are read from the process
  environment only; they are never logged, stored, or written into evidence.
  The live-keys package records only the base-url host (scheme+host, never
  path/query/userinfo), the model name, proposer counts, and boolean env-var
  presence flags. `secret_broker_attested=false` is recorded honestly: env vars
  are not a secret broker.

## Consequences

The endgame converges the readiness scoreboard to `complete=true` (all six
classic blockers at `evidence_recorded`), as reported by
`scripts/readiness_report.py`. That is a measure of evidence *presence*, not
qualification: `qualified` is always `False`, and the v1 clear policies are
inert. The remaining work is human: HG-1..HG-4 land the stronger human-sourced
packages, HG-5 flips activation, HG-6 deletes the legacy recipes file. Until
HG-5, clearing is impossible by construction.

The two-sided design keeps the human gates honest: every blocker now has a real
evidence producer and a real fail-closed policy that would clear it, so the
human gate is a deliberate flip, not a missing implementation. The inert
policies are seam-tested against real packages (the chaos policy was
seam-tested against a real P16.1 package; the reproduction policy refuses
same-host-only evidence; the formal policy checks real-TLC shape).

It does **not** clear Wave-0 readiness. The six blockers stand, now with
evidence recorded and inert policies waiting, but none cleared.

## Honest limits

See the honest-limits list in the Decision section above. The single
certified claim this landing can make is: the machine-buildable side of all
six blockers is implemented and tested (1299 tests green), the completeness
scoreboard is `complete=true`, and the v1 clear policies are real, inert, and
seam-tested. It is not a qualification claim.

_Anchors:_
src/vulcan_continuum/ccr/sandbox.py::SandboxSpec
src/vulcan_continuum/ccr/sandbox.py::run_sandboxed
src/vulcan_continuum/ccr/sandbox.py::detect_runtime
src/vulcan_continuum/ccr/fork_engine.py::run_oracle_detailed
src/vulcan_continuum/ccr/fork_engine.py::OracleRun
src/vulcan_continuum/ccr/holdout.py::run_holdout_oracle
src/vulcan_continuum/ccr/holdout.py::HoldoutVerdict
docker/Dockerfile.ccr-oracle
scripts/build_oracle_image.sh
tests/continuum/ccr/test_isolation_probes.py
src/vulcan_continuum/ccr/live_campaign.py::run_live_heal_campaign
src/vulcan_continuum/ccr/live_campaign.py::write_live_keys_evidence
scripts/make_repro_kit.py
scripts/repro_kit_verify.py
scripts/make_chaos_dossier.py
scripts/package_chaos_acceptance.py
src/vulcan_continuum/qualification/completeness_gate.py::scan_evidence_packages
src/vulcan_continuum/qualification/completeness_gate.py::completeness_verdict
src/vulcan_continuum/qualification/completeness_gate.py::CompletenessVerdict
scripts/readiness_report.py
src/vulcan_continuum/qualification/clear_policies_v1.py::ACTIVATED
src/vulcan_continuum/qualification/clear_policies_v1.py::clear_stub_oracle_v1
src/vulcan_continuum/qualification/clear_policies_v1.py::clear_live_keys_v1
src/vulcan_continuum/qualification/clear_policies_v1.py::clear_no_chaos_drills_v1
src/vulcan_continuum/qualification/clear_policies_v1.py::clear_formal_model_v1
src/vulcan_continuum/qualification/clear_policies_v1.py::clear_independent_reproduction_v1
src/vulcan_continuum/qualification/clear_policies_v1.py::clear_evidence_completeness_v1
src/vulcan_continuum/qualification/model_check_clear.py::verify_formal_model_evidence_package
