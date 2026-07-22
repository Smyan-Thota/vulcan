---- MODULE lifecycle_models ----
\* FOR-001 / FOR-002: Independent lifecycle invariant stub (not a model-checker run).
\* This artifact expresses critical Continuum lifecycle invariants outside
\* implementation code. It is intentionally a TLA+-style stub: operators and
\* comments document the required topics; TLC/Apalache execution is out of scope
\* for wave-0 (implemented_unqualified only).

EXTENDS Integers, Sequences, TLC

\* ---- FOR-002 required topics (minimum coverage) ----
\* 1. single_terminal_authority
\* 2. authorization_before_effect
\* 3. sealed_evidence_immutability
\* 4. cancellation
\* 5. retry_deduplication
\* 6. rollback_transitions

CONSTANTS Runs, Actors, Effects, AuthTokens, IdempotencyKeys, Checkpoints

VARIABLES
  runState,          \* run -> {pending, running, sealing, sealed, cancelled, rolled_back}
  terminalCommit,    \* run -> Actor \union {None}
  authorized,        \* AuthToken -> BOOLEAN
  effectDone,        \* Effect -> BOOLEAN
  sealedBundle,      \* run -> BOOLEAN
  sealedMutable,     \* run -> BOOLEAN  (MUST stay FALSE once sealed)
  cancelRequested,    \* run -> BOOLEAN
  retryCount,        \* IdempotencyKey -> Nat
  effectByKey,       \* IdempotencyKey -> Effect \union {None}
  checkpointRestored \* run -> BOOLEAN

\* ---- Operators (stubs; not model-checked in wave-0) ----

SingleTerminalAuthority(run) ==
  \* At most one terminal authority may commit a run outcome.
  Cardinality({ a \in Actors : terminalCommit[run] = a }) <= 1

AuthorizationBeforeEffect(effect, token) ==
  \* Privileged effects require prior authorization.
  effectDone[effect] => authorized[token]

SealedEvidenceImmutability(run) ==
  \* Sealed evidence bundles are append-only and immutable.
  sealedBundle[run] => ~sealedMutable[run]

Cancellation(run) ==
  \* Cancellation transitions runs to a terminal cancelled state.
  cancelRequested[run] => runState[run] = "cancelled"

RetryDeduplication(key) ==
  \* Retries with the same idempotency key do not duplicate effects.
  retryCount[key] > 1 => effectByKey[key] # None

RollbackTransitions(run) ==
  \* Rollback transitions restore prior safe checkpoint.
  runState[run] = "rolled_back" => checkpointRestored[run]

TypeOK ==
  /\ runState \in [Runs -> {"pending", "running", "sealing", "sealed", "cancelled", "rolled_back"}]
  /\ sealedMutable \in [Runs -> BOOLEAN]

\* Spec is a documentation placeholder — do not treat as a verified Spec.
Init == TypeOK
Next == UNCHANGED <<
  runState, terminalCommit, authorized, effectDone,
  sealedBundle, sealedMutable, cancelRequested,
  retryCount, effectByKey, checkpointRestored
>>
Spec == Init /\ [][Next]_<<
  runState, terminalCommit, authorized, effectDone,
  sealedBundle, sealedMutable, cancelRequested,
  retryCount, effectByKey, checkpointRestored
>>

====
