# Design

## Context

`OwnedProcess._start_supervisor()` establishes the origin of the existing relative `deadline_seconds`, after child and pipe setup. That boundary is appropriate for relative callers but loses elapsed setup time when a caller converts an absolute cutoff to a duration before launch.

## Goals / Non-Goals

Support an original caller-owned cutoff without a second timer or process owner. Do not alter relative timing, stream draining, the stop policy, or cleanup settlement. Do not make the child factory interruptible or migrate MCP in this change.

## Public interface

Relevant keyword-only options on `OwnedProcess.launch()`; other options and the return type are unchanged:

```python
deadline_seconds: float | None = None
deadline_monotonic: float | None = None
```

The [process-lifecycle delta](specs/process-lifecycle/spec.md) is authoritative. The absolute value is a timestamp in the caller's `time.monotonic()` clock domain, not a duration or wall-clock time. Invalid combinations or values raise `ValueError` before acquisition, consistent with existing deadline validation. Both options are optional, and `None` leaves an option unset. When both are unset, there is no deadline-triggered automatic stop; explicit `shutdown()` still initiates the normal stop policy.

## Decisions

- Keep both deadline modes explicit and mutually exclusive. Validate the absolute timestamp as a finite `float` or an `int` within the finite float range (not `bool`) before acquiring resources. Check integer bounds exactly against `±int(sys.float_info.max)` before any float conversion. Reject out-of-range integers with `ValueError` even if rounding would produce a finite float, and reject numeric types other than `int` and `float`. Keep relative validation unchanged. An elapsed finite timestamp, including equality with the current clock, means stop is already due; it is not an invalid duration.
- Retain the absolute timestamp verbatim. At the existing supervisor check, compare it to the same monotonic clock; preserve the existing elapsed-time comparison in relative mode. Subtracting the clock before launch and forwarding the result as a relative duration would reintroduce the setup gap.
- Use the existing timeout flag, stop request, policy stages and cleanup continuation, rather than an independent watchdog or signaling path. An external hard wrapper cutoff is separate from the automatic stop threshold.

```mermaid
flowchart LR
    V[Validate deadline options] --> A[Acquire child and prepare supervision]
    A --> C{Original absolute cutoff due?}
    C -->|No| W[Continue supervision]
    W --> C
    C -->|Yes| S[Request stop through the existing owner]
    S --> P[Run the selected policy and local cleanup]
```

The diagram shows the live-child absolute mode only. Validation rejection never enters acquisition; acquisition failure follows the existing release path without starting supervision. Relative and unset modes keep their existing behavior. The stop edge initiates the same continuation as today; it does not certify cleanup completion.

## Risks / Trade-offs

A slow or blocked acquisition can still outlast the cutoff. An already-due deadline is acted on once supervision is available; this is not a promise of interruptible acquisition, exact scheduling latency, or cleanup by an enclosing deadline. Controlled-clock tests should exercise ordering and avoid assumptions about thread scheduling.

## Migration Plan

Existing callers need no changes. Once this change is verified, MCP Phase 1 can pass its original pre-stop cutoff directly and keep its independent wrapper, cleanup and reconciliation allowances. Do not mark MCP verification complete here.
