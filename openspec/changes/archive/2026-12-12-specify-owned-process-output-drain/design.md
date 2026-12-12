# Design

## Context

The candidate already makes `OwnedProcess` wait for readers and an active streaming collector after child exit in an opted-in drain stage. The process owner remains responsible for both pipes and child cleanup; an HTTP server's own graceful drain is independent.

## Goals / Non-Goals

**Goals:** Preserve final output within the existing stage budget and distinguish EOF from incomplete collection.

**Non-Goals:** Migrate other `OwnedProcess` contracts, change public APIs, change default stop behavior, or require full unbounded capture.

## Decisions

- Combine child exit and drain completion as separate conditions within the same stop stage. Keep the existing local cleanup reserve and continuation.
- Keep streaming delivery active during the bounded drain. An active drain supersedes the pre-stop post-exit reader cutoff without changing the stage deadline. Without a streaming caller, expose configured capture tails rather than blocking on a consumer; the bounded internal spool is not a capture or replay guarantee.
- Keep the normative contract in `process-lifecycle` and the API explanation in `docs/process-lifecycle.md`. The existing dispatch specs still own stdin and domain-specific evidence requirements.

### Drain after child exit

```mermaid
flowchart TD
    A[Stop stage observes child exit] --> B{Stage waits for child and drain is enabled?}
    B -->|No| C[Continue cleanup without an extra drain wait]
    B -->|Yes| D[Continue reading stdout and stderr until the original stage deadline]
    D --> E{Active streaming collector?}
    E -->|Yes| F[Deliver queued chunks before each stream's terminal notification]
    E -->|No| G[Expose bounded capture tails without waiting for a consumer]
    F --> H{Drain completed within the stage?}
    G --> H
    H -->|Yes| I[Preserve actual stream outcomes]
    H -->|No| L{Another stage allows draining?}
    L -->|Yes| D
    L -->|No| J[At local cleanup cancel unfinished reading and mark pending streams ABORTED]
    I --> K[Continue local cleanup with the reserved budget once the policy ends]
    J --> K
    C --> K
```

Child exit is not EOF. The diagram shows the drain decision after exit; each stage uses its original cap and the remaining policy budget. Ending a stage does not itself cancel readers. Keeping the collector loop open across an empty queue during draining is defensive scheduling behavior, not a separate observable requirement; the contract is delivery of queued output before the terminal notification within the existing budget.

## Risks / Trade-offs

A descendant can keep a pipe open and a consumer can fall behind. The stage cap bounds both waits; expiry does not create a new budget. Verify the clean and expired cases separately so child exit cannot stand in for EOF.
