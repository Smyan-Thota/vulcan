# Live provider-keys smoke evidence

This package records a live-LLM heal-campaign smoke run against a
configured OpenAI-compatible endpoint. The provider key, base URL, and
model are read from the process environment; the environment is NOT a
secret broker, so `secret_broker_attested=false`. This is smoke evidence
of a live call path, not a qualification decision: it does not clear
`live_provider_keys_absent`. No key material or request/response bodies
are recorded; only the base-url host, model name, proposer counts, and
boolean env-var presence flags appear here.
