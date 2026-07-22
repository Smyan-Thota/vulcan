# OTLP mapping notes (EVD-003)

**Status:** developmental / non-stable. Vulcan Continuum evidence is the
authoritative sealed record. OpenTelemetry Protocol (OTLP) export is an
interoperability projection and MUST declare developmental semantic
conventions until pinned and qualified.

## Purpose

Map continuum `EventEnvelope` records onto OTLP signals so collectors and
backends can observe runs without treating OTLP as the integrity root.

## Signal mapping (developmental)

| Continuum concept | OTLP signal | Notes |
| --- | --- | --- |
| Trial / run correlation (`trial_id`, `run_id`, W3C `trace_id`) | Trace context on **spans** | Propagate W3C `traceparent`; continuum `trace_id` aligns with 16-byte trace id |
| Long-running unit of work (adapter call, tool session) | **Span** | One span per bounded operation; child spans for nested tool/model calls |
| Discrete evidence facts (`EventEnvelope`) | Span **events** and/or OTLP **logs** | Prefer span events when tightly bound to an active span; use logs for append-only evidence export |
| Metrics (`evidence_completeness`, latency, cost) | OTLP **metrics** | Export aggregates only after qualification rules; never invent completion |
| Capture gap (`CaptureGap`) | Span/log attribute `vulcan.capture_gap` | Values: `raw`, `redacted`, `hashed`, `summarized`, `sampled`, `unavailable`, `not_captured` |
| Content digest | Attribute `vulcan.content_digest` | High-cardinality bodies stay in content-addressed artifacts; OTLP carries digests |
| Actor / provenance | Resource + instrumentation scope attributes | `vulcan.actor`, `vulcan.provenance.*` |

## Spans

- Create a root **span** per trial run with attributes `vulcan.trial_id` and
  `vulcan.run_id`.
- Nested tool and model operations become child **spans** sharing the W3C
  trace. Span names SHOULD be stable low-cardinality verbs (for example
  `tool.execute`, `model.generate`), not free-form prompts.
- Span status maps from continuum outcomes only when an independent oracle or
  verifier has decided; unknown remains unset / `Unset`, never synthetic OK.

## Events

- Continuum `event_type` maps to span event name or log record
  `event_name`.
- Payload bodies are **not** copied wholesale into OTLP when classified
  sensitive. Emit `vulcan.content_digest` and `vulcan.capture_gap` instead.
- Duplicate delivery of the same envelope MUST NOT create duplicate
  authoritative facts; exporters SHOULD be idempotent on `content_digest`.

## Developmental convention declaration

Exporters MUST set:

- `vulcan.otel.convention_status` = `developmental`
- `vulcan.otel.mapping_version` = `vulcan_continuum.otlp_mapping.v0`
- Semantic convention schema URL only when an official GenAI / tooling
  convention version is explicitly pinned

GenAI message content conventions remain unstable; default content capture
OFF. Prefer digests, redacted previews, and capture-gap declarations.

## Non-goals (this document)

- OTLP is not a substitute for signed portable bundles or
  `DisconnectedVerifier`.
- This file does not qualify production export or claim stable OTel GenAI
  compliance.
