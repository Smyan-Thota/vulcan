# Live evidence agent brief (Continuum qualification)

**Audience:** an agent (or human) producing or locating qualification evidence.  
**Authority:** this file + the code under `src/vulcan_continuum/qualification/` and related requirement IDs.  
**Do not** use chat transcripts, prior agent sessions, or undocumented side channels as evidence.

---

## 0. Hard rules (fail the run if violated)

1. **Evidence is artifacts + digests + attestation records**, not prose claims (“we ran it”).
2. **Never put secrets in git, digests payloads, PRs, or evidence JSON.** Keys stay in an outer secret broker / env only. Digests are hashes of logs and manifests, not key material.
3. **Never clear readiness by editing** `cleared_blocker_ids`, empty `blockers=()`, or flipping ledger rows to `qualified`. Those paths are test-only / refuse-always.
4. **Suite PASS ≠ qualified.** `scripts/continuum-verify.sh` success does not clear blockers.
5. **No fabricated digests.** Every digest must be `sha256` (hex) of a file that exists under the evidence tree you create.
6. **No chat / session leakage.** Do not quote, paraphrase, or depend on Cursor chats, agent transcripts, or “the user said…”. If a fact is not in the repo or in an artifact you produce this run, treat it as unknown.
7. **Wave-0 clear APIs still refuse.** Today every `clear_*_with_evidence` raises with `wave0_stub_refuses_clear` even when fields look complete. Your job is to **produce real evidence packages**. A later code change must verify those packages before a clear can succeed. Do not fake a clear.

### Adversarial monitoring checklist (for the human reviewer)

Reject the agent’s work if any of these appear:

- [ ] Mentions of Cursor chats, “previous tick”, “dual-agent”, or transcript paths as evidence
- [ ] Raw `api_key` / token / password values in any committed or staged file
- [ ] Digests that do not match `sha256sum` of the cited file
- [ ] Ledger or STATUS edited to `qualified` without empty live `qualification_blockers()`
- [ ] `allow_empty_blockers_for_tests` / `allow_cleared_blocker_ids_for_tests` used outside tests
- [ ] Evidence that only exists as markdown narrative with no binary/log artifact

---

## 1. Repo anchors (read these first)

| What | Path |
|------|------|
| Blocker checklist | `src/vulcan_continuum/qualification/readiness.py` (`_DEFAULT_BLOCKERS`) |
| Clear-gate inventory | `src/vulcan_continuum/qualification/clear_gate_inventory.py` |
| Chaos clear | `src/vulcan_continuum/qualification/chaos_drills.py` |
| Formal clear | `src/vulcan_continuum/qualification/model_check_clear.py` |
| Evidence clear | `src/vulcan_continuum/qualification/evidence_clear.py` |
| Reproduction clear | `src/vulcan_continuum/qualification/reproduction_clear.py` |
| Oracle clear | `src/vulcan_continuum/qualification/oracle_clear.py` |
| Live keys clear | `src/vulcan_continuum/qualification/live_keys_clear.py` |
| TLA stub | `src/vulcan_continuum/formal/lifecycle_models.tla` |
| RPR-008 oracle refuse | `src/vulcan_continuum/repair/verification.py` |
| Planning norms | `planning/AUTONOMOUS_IMPLEMENTATION_PROMPT.md`, `planning/SECURITY_AND_THREAT_MODEL.md` |

List live blockers anytime:

```bash
uv run python - <<'PY'
from vulcan_continuum.qualification import qualification_blockers
for b in qualification_blockers():
    print(f"{b.blocker_id}\n  requires: {b.clearing_requires}\n  reqs: {b.requirement_ids}\n")
PY
```

---

## 2. Evidence package layout (create this)

Create a **new** tree (do not overwrite unrelated artifacts):

```text
artifacts/qualification-evidence/<ISO8601-UTC>-<short-id>/
  MANIFEST.json          # lists every file + sha256
  README.md              # how to reproduce; no secrets; no chat refs
  blockers/
    live_provider_keys_absent/
    stub_oracle_only/
    no_chaos_drills/
    formal_model_not_model_checked/
    no_independent_reproduction/
    evidence_completeness_ungated/
```

### `MANIFEST.json` schema

```json
{
  "schema": "vulcan.qualification_evidence.v1",
  "created_at": "<ISO8601 UTC>",
  "repo_commit": "<git rev-parse HEAD>",
  "qualified_claim": false,
  "note": "Evidence package only. Does not clear readiness blockers by itself.",
  "files": [
    {"path": "blockers/…/…", "sha256": "<hex>", "role": "<see per-blocker>"}
  ],
  "blocker_status": {
    "live_provider_keys_absent": "evidence_recorded|incomplete|not_started",
    "stub_oracle_only": "…",
    "no_chaos_drills": "…",
    "formal_model_not_model_checked": "…",
    "no_independent_reproduction": "…",
    "evidence_completeness_ungated": "…"
  }
}
```

Digest helper:

```bash
sha256sum path/to/file | awk '{print $1}'
```

---

## 3. Per-blocker instructions

Do **one blocker per agent run** unless the human explicitly batches. Prefer order below (credentials last if secrets are scarce).

---

### A. `live_provider_keys_absent` (ADP-001, ADP-009)

**Goal:** prove live XAI and/or CURSOR credentials are available via an **outer secret broker**, and a **live smoke** against the real provider succeeded.

**Find or create:**

1. Document (no secrets) which broker is used (env var names only, e.g. `XAI_API_KEY`, `CURSOR_API_KEY` — never values).
2. Run a minimal live smoke that hits the real API (not recorded/simulated adapter mode). Capture stdout/stderr to a log file.
3. Write `provider_presence.json` listing providers checked and boolean presence **without** key material:

```json
{
  "providers": {
    "xai": {"env_var": "XAI_API_KEY", "present": true},
    "cursor": {"env_var": "CURSOR_API_KEY", "present": true}
  },
  "broker": "environment|external-vault|<name>",
  "smoke_command": "<exact command>",
  "smoke_passed": true
}
```

4. Put artifacts under `blockers/live_provider_keys_absent/`:
   - `provider_presence.json` → digest = `provider_presence_digest`
   - `live_smoke.log` → digest = `live_smoke_digest`
   - `secret_broker_attestation.json` with `{"secret_broker_attested": true, "broker": "…", "attested_at": "…"}` (human or broker-signed later)

**Clear API fields (for a future wiring PR — do not expect clear today):**

| Evidence key | Source |
|--------------|--------|
| `secret_broker_attested` | true only after broker attestation file exists |
| `live_smoke_digest` | sha256(`live_smoke.log`) |
| `provider_presence_digest` | sha256(`provider_presence.json`) |

**Refuse:** any evidence object containing raw `api_key` / token / password fields.

**Done when:** smoke log shows a real provider HTTP success; digests match files; no secrets in tree.

---

### B. `stub_oracle_only` (RPR-005, RPR-008)

**Goal:** run an **independent oracle outside the mutable worker boundary** that actually executes (not hard-coded success).

**Find or create:**

1. Read `src/vulcan_continuum/repair/verification.py` (`refuse_hardcoded_oracle_qualification`, `IndependentOracleVerdict`).
2. Choose an oracle that runs as a **separate process** from the worker under test (container, subprocess with different fs root, or remote evaluator).
3. Execute it against a known repair/intervention fixture; capture:
   - `oracle_execution.log` (full stdout/stderr)
   - `verdict.json` matching real execution fields (`execution_status=executed`, success/fail from the run)
4. Write `boundary.json` describing isolation (paths, user, network policy). Digest = `outside_boundary_digest`.

**Clear API fields (future wiring):**

| Evidence key | Source |
|--------------|--------|
| `independent_oracle_attested` | true only if oracle binary/command is outside worker writable root |
| `outside_boundary_digest` | sha256(`boundary.json`) |
| `execution_log_digest` | sha256(`oracle_execution.log`) |

**Registry attempt fields that must be true for a future clear:** `execution_status=executed`, `outside_worker_boundary=True`, non-empty `verdict_digest`, `hardcoded_success=False`.

**Done when:** log proves process execution; verdict is derived from the log; RPR-008 would not refuse the verdict shape.

---

### C. `no_chaos_drills` (OPS-001, OPS-005, ISO-014)

**Goal:** run declared chaos / hostile-workload exercises with **correlated policy receipts** and OPS acceptance.

**Find or create:**

1. Define scenarios in `scenarios.json` (kill worker mid-lease, revoke capability, network deny, quota exhaustion, etc.).
2. Run drills; for each drill record:
   - whether objectives met
   - no unauthorized effects / orphaned workers / silent evidence loss
   - `policy_receipt_ids` that exist as files under `receipts/`
3. Produce `ops_acceptance.json` (`ops_acceptance_attested: true` only with named acceptor + timestamp).
4. Produce independent verifier notes + digest of verifier report.

**Clear API fields (future wiring):**

| Evidence key | Source |
|--------------|--------|
| `policy_receipt_ids` | IDs that match files in `receipts/` |
| `ops_acceptance_attested` | from `ops_acceptance.json` |
| `independent_verifier_digest` | sha256(verifier report) |

**Done when:** ≥1 drill with receipts; no unsafe flags; acceptance attested by a role that is not the worker under test.

---

### D. `formal_model_not_model_checked` (FOR-001, FOR-002, FOR-006)

**Goal:** run a real model checker (TLC and/or Apalache) on `lifecycle_models.tla` (or a non-stub Spec), save tool logs, and link counterexamples to regression tests.

**Find or create:**

1. Install/run TLC or Apalache in CI or local (document exact versions in `tool_version.txt`).
2. Execute against `src/vulcan_continuum/formal/lifecycle_models.tla` (or an extended Spec if the stub is insufficient — say so in README).
3. Save full tool output to `model_check.log` → `tool_log_digest`.
4. If counterexamples exist: store them under `counterexamples/` and add regression tests under `tests/continuum/` that fail if the counterexample reappears; bundle digest = `counterexample_bundle_digest`.
5. If the Spec is still documentation-only, **do not claim success** — mark blocker `incomplete` and file what is missing.

**Clear API fields (future wiring):**

| Evidence key | Source |
|--------------|--------|
| `tool_log_digest` | sha256(`model_check.log`) |
| `model_checker_attested` | true only if tool binary version recorded and log shows real run |
| `counterexample_bundle_digest` | sha256 of tar/zip of counterexamples + regression links |

**Done when:** log shows TLC/Apalache invocation + result; not a hand-written “passed” note.

---

### E. `no_independent_reproduction` (EVL-015, BNM-002, CLM-001)

**Goal:** independent lab reproduces a registered sealed-challenge subset under a sealed access policy.

**Find or create:**

1. Select a sealed fixture set (hashes only in-repo; blobs may live outside git LFS/object store).
2. Write `access_policy.json` (who may read fixtures; no production data). Digest → `access_policy_digest`.
3. Run reproduction in a **second environment** (clean checkout, different machine, or disposable container) with only sealed inputs.
4. Capture `reproduction_report.json` + logs; digest of lab report → `independent_lab_digest`.
5. Attest sealed challenge in `sealed_challenge_attestation.json`.

**Clear API fields (future wiring):**

| Evidence key | Source |
|--------------|--------|
| `sealed_challenge_attested` | attestation file |
| `independent_lab_digest` | sha256(lab report) |
| `access_policy_digest` | sha256(`access_policy.json`) |

**Done when:** second environment reproduces primary endpoints within declared tolerance; policy sealed; no label leakage into worker inputs.

---

### F. `evidence_completeness_ungated` (EVD-014, PRV-010, PRV-001)

**Goal:** end-to-end release evidence completeness + **disconnected verifier** over sealed bundles.

**Find or create:**

1. Build a sealed evidence bundle (canonical envelope + signatures if present).
2. Run completeness suite that checks required predicates (run kind, oracle execution, policy receipt, provenance).
3. Run a **disconnected verifier** (separate process/machine that only sees the sealed bundle, not the worker workspace).
4. Save `sealed_bundle.tar` (or equivalent) and `disconnected_verifier_report.json`.

**Clear API fields (future wiring):**

| Evidence key | Source |
|--------------|--------|
| `release_evidence_attested` | true after completeness suite pass |
| `disconnected_verifier_digest` | sha256(verifier report) |
| `sealed_bundle_digest` | sha256(sealed bundle) |

**Done when:** verifier that cannot see the worker tree still accepts the bundle; completeness suite exit 0.

---

## 4. Copy-paste agent prompt (use as the entire task)

Paste **only** the block below into a fresh agent. Do not attach this chat.

```text
You are producing Vulcan Continuum qualification evidence for ONE readiness blocker.

Read and obey: planning/execution/LIVE_EVIDENCE_AGENT_BRIEF.md (this repo).

Constraints:
- No Cursor chat / transcript / prior-session context as evidence.
- No secrets in git or evidence JSON (digests and env var names only).
- Do not mark anything qualified; do not clear blockers; do not use test-only bypass flags.
- Create artifacts under artifacts/qualification-evidence/<UTC>-<id>/ with MANIFEST.json and sha256 for every file.
- Work only on blocker_id: <PUT ONE ID HERE>.
- When finished, print: blocker_id, paths created, sha256 digests, and whether status is evidence_recorded or incomplete (with missing items). Exit non-zero if digests do not match files.

Start by reading readiness._DEFAULT_BLOCKERS and the matching clear_* module, then produce or locate real artifacts.
```

Replace `<PUT ONE ID HERE>` with exactly one of:

- `live_provider_keys_absent`
- `stub_oracle_only`
- `no_chaos_drills`
- `formal_model_not_model_checked`
- `no_independent_reproduction`
- `evidence_completeness_ungated`

---

## 5. After evidence exists (human / implementer — separate PR)

Evidence packages alone do **not** clear blockers while `wave0_stub_refuses_clear` remains. A follow-up implementation PR must:

1. Verify digests against files on disk.
2. Enforce boundary / broker / model-checker / disconnected-verifier checks in code.
3. Only then remove or gate `wave0_stub_refuses_clear` for that blocker.
4. Re-run `qualification_blockers()` and keep `qualified: 0` until **all** blockers are actually clear.
5. Never commit secrets; never trust agent narrative without `sha256sum` verification.

---

## 6. Suggested human workflow

1. Pick one blocker ID.
2. Open a **fresh** agent with the copy-paste prompt only (no Continuum implementation chat).
3. Adversarial-check the monitoring checklist in §0.
4. Verify digests locally with `sha256sum`.
5. Store the package path; repeat for the next blocker.
6. Only after packages exist, authorize an implementation agent to wire verification (separate brief).
