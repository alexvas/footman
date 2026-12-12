# Proposal

## Why

Callers with an absolute shutdown timeline currently convert it to a duration before launch, but process supervision starts after acquisition. This can shift automatic stop past the caller's cutoff and consume time set aside for cleanup or reporting.

## What Changes

- Add an optional keyword-only `deadline_monotonic` to `OwnedProcess.launch()` for an absolute automatic-stop cutoff on the local monotonic clock.
- Preserve relative `deadline_seconds`, default behavior and the existing shutdown policy. The new option does not interrupt acquisition or guarantee cleanup by an external deadline.
- Leave MCP caller migration to `add-host-mcp-http-transport` Phase 1.

## Capabilities

### New Capabilities

- `process-lifecycle`: Add an absolute supervision deadline requirement to the capability also proposed independently by `specify-owned-process-output-drain`. The deltas add distinct requirements and neither implementation depends on the other's archive order.

### Modified Capabilities

None.

## Impact

`OwnedProcess.launch()`, its supervision tests, and `docs/process-lifecycle.md`. No dependency, transport, or descriptor ownership changes.
