# Design

## Context

`ContainerExecution` currently verifies the snapshot and container, creates the destination with root `mkdir`, then invokes local-path `docker cp`. The host integration fake enforces that sequence and copy operands. `OwnedProcess` already exposes bounded `write_stdin` and `close_stdin`; the transfer should reuse that lifecycle rather than introducing an independent subprocess implementation.

## Goals / Non-Goals

Keep the verified source and exact destination contract, preserve staged bytes and modes, and handle archive production and Docker extraction as one transfer. Do not change the daemon, image, host identity mapping, exec user, launch argv, or snapshot capture semantics.

## Decisions

- **Produce the normalized archive directly.** Use an in-process streaming tar writer over the verified snapshot tree, with numeric `0:0`, empty owner/group names, and no symlink dereferencing. Walk from the verified directory capability without following directory symlinks; validate the supported snapshot entry types and preserve file modes and POSIX names. Archive relative contents under `.` without a run-ID wrapper. Do not spool a second archive, modify the host snapshot, or depend on a host `tar` executable. Keep buffer sizes bounded and do not interpolate paths into a shell command.
- **Reuse the owned process boundary.** Launch literal `docker cp - <id>:<destination>/` under `OwnedProcess`, feed bounded chunks through its stdin owner, and drain diagnostics while feeding. Use the existing absolute execution deadline, including archive traversal, backpressure, stdin EOF and child completion, with the existing cleanup budget and continuation. If filesystem work cannot settle within the deadline, retain its owners under the existing lifecycle instead of blocking publication or starting a replacement attempt. Do not independently close, signal or reap borrowed pipes or children.
- **Require end-to-end success.** Require archive finalization, full delivery, successful stdin EOF and Docker exit zero. Preserve the original producer or delivery failure even if Docker subsequently exits zero or cleanup fails; retain Docker's observed status and diagnostics separately without inventing a producer process status. Update result consumers and the fake Docker protocol together while retaining the existing `cp` operation identity. No retry or alternate transfer after a partially populated destination.

## Transfer interface

The following describes the orchestration contract, not a new public Python API. The existing dispatch/MCP entry points remain unchanged. The change's delta spec is authoritative for externally observable requirements.

```text
Inputs: verified exported snapshot capability; inspected full container ID;
        configured absolute destination; existing absolute execution deadline.
Prepare: docker exec -u root <id> mkdir -- <destination>
Copy:    docker cp - <id>:<destination>/
Stdin:   complete tar rooted at '.', numeric UID/GID 0:0, then EOF.
Success: archive finalized AND all bytes delivered AND stdin closed successfully
         AND Docker exit status observed as zero, within the execution deadline.
Failure: producer/delivery/Docker outcome and available diagnostics;
         no configured exec, no retry, same attributable ID for cleanup.
```

```text
Snapshot authority -> descriptor-owned traversal -> bounded tar chunks
                    -> OwnedProcess stdin -> Docker extraction
OwnedProcess stdout/stderr -> existing cp infrastructure collector
Unsettled work -> existing cleanup owner/continuation, not a new budget
```

The arrows describe data and responsibility, not ownership transfer to a borrowed stream. Give the archive producer a dedicated transfer owner with an independently owned source directory capability, verified against the reservation before handoff, and owned entry descriptors. `RetainedRun._finish()` closes the reservation even when execution cleanup is unsettled, so a producer that can outlive publication must not borrow the reservation's descriptors. The producer releases its own capabilities when the blocked operation returns; deadline observation must not close a descriptor underneath an active read.

Register the transfer owner with `ContainerExecution` before producer work starts. Include its actual settlement and failures in `ContainerExecution.cleanup_status`, alongside the Docker process owners. `RunSupervisor` consumes that status before deleting the snapshot and in its cleanup observation; `RetainedRun.admission_releasable` consumes the supervisor's status and confirmed container absence. This is the existing path from local settlement to admission; do not add a second release authority or equate the Docker child's exit with producer settlement. Wait for producer progress only within the shared deadline, and observe late settlement through the registered owner rather than a fresh cleanup attempt. Report Docker exit status independently of producer and delivery outcomes. A zero exit is not evidence that the producer finished. Bounded publication and actual settlement are separate observations. A source read still blocked at the execution deadline must not delay result publication beyond the existing bounds or authorize exec. Retain the snapshot and admission ownership while the read remains unsettled, even if the local Docker child has exited and the attributable container has been removed. Observe later settlement through the same owners and cleanup continuation without renewing either budget; late settlement does not rewrite the published result or itself grant authority to delete a retained snapshot.

## Risks / Trade-offs

- Slow readers or early Docker exit can race archive production. Exercise short writes, backpressure, early exit, and partial transfers, and verify independent cleanup and bounded failure publication.
- Tar writers can add an enclosing directory, dereference symlinks or alter modes. Check the actual archive in tests and verify real destination contents independently in the rootless run.
- The existing standalone probes do not exercise Footman's snapshot authority, deadline, results, or container cleanup. Do not credit them as acceptance.

## Migration Plan

No configuration migration. Build and deploy the verified candidate to the intended rootless daemon, and run the host regression against the configured jigbox image. Keep host regression, final-candidate G and HTTP P5 evidence separate. To roll back, settle resources on the same daemon before restarting the previous build; that build remains subject to the original rootless copy failure.
