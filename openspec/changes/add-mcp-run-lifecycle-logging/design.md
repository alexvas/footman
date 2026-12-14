# Design

## Context

The [privileged-test-dispatch delta](specs/privileged-test-dispatch/spec.md) is authoritative for log behavior. The HTTP tool handler validates and reserves a run, sends optional progress, then owns the call through admission and result construction under a cancellation shield. The production server already routes diagnostic logging to borrowed stderr through `DiagnosticFormatter`, which protects the test-bootstrap provenance prefix. Reuse that boundary rather than adding a log sink.

## Goals / Non-Goals

Observe the accepted call and its server-side result; do not trace each subprocess, add result fields, infer client receipt, or diagnose SDK SSE shutdown as part of this change.

## Decisions

- The acceptance boundary is successful return from `reserve_request`, not successful construction of `RetainedRun`. `_prepare_run` currently owns both steps and can return a response or propagate an interruption after reservation. Keep reservation ownership and its cleanup there; pass an HTTP-call-scoped observer into preparation, notify it immediately after reservation, and finish in the enclosing HTTP handler on result construction or controlled unwind. Do not log from the shared synchronous `execute` entry point. A partial reservation that raises is not accepted; a constructor fault after successful reservation is. On that fault the existing preparation failure path still releases the reserved output once and reports the original error; the HTTP handler emits the correlated finish from that disposition without sending progress or entering admission or dispatch. A start event does not assert that the command ran.
- Read the existing response outcome, return code and cleanup observations rather than polling Docker or the retention owner. Use null for unavailable observation; distinguish an explicitly unresolved cleanup report from a missing observation and from settled resources. Use a monotonic clock for elapsed duration. Finish only once, without waiting for delivery or late settlement. Ordinary formatting or stderr failures must not replace an active error, change the response, or lead to retry. Do not create a logging queue or a new stream owner; use the existing borrowed stderr sink and do not change its blocking characteristics.
- Put the UTC timestamp at the start of every record emitted by the service stderr handler, before the existing `footman:` diagnostic prefix. Derive it from the record creation time. Continue passing multiline content through the diagnostic prefix guard; no timestamp on continuation lines. Preserve severity filtering and direct non-logging writes, captured subprocess streams and bootstrap attestation bytes. Use a dedicated event logger enabled for INFO without globally raising verbosity or changing unrelated logger levels.

### Operator-visible interface

```text
Record: <ISO-8601 UTC timestamp ending in Z> footman: <LEVEL>: <message>
call_started message: JSON {event: "call_started", run_id, phase, command_argv}
call_finished message: JSON {event: "call_finished", run_id, elapsed_seconds,
                             outcome, return_code, cleanup}
phase: supplied phase string or null
command_argv: complete configured array of strings, preserving values and order
elapsed_seconds: nonnegative monotonic duration from accepted-call start
outcome: server outcome string or null; return_code: integer or null
cleanup: existing structured cleanup observation or null if unavailable
```

Each lifecycle event occupies exactly one physical stderr line; JSON escaping is not redaction. `call_finished` describes the observation at the result or unwind boundary, not a later cleanup update.
- Keep client timing separate: P5 compares the last matching progress notification observed by Pi with Pi's final tool result, not either server log timestamp.

## Risks / Trade-offs

- Full argv can contain credentials or sensitive data → document that it is intentionally unredacted; restrict stderr retention and log access and avoid putting secrets in argv. Do not log environment values or retained stream contents.
- Process termination can leave an unmatched start → document that a missing finish is not evidence of either failure or cleanup.

## Migration Plan

Deploy an updated Footman installation and restart through the existing service boundary. No TOML, client, or persisted result migration is required. Roll back by reinstalling the prior build and restarting.
