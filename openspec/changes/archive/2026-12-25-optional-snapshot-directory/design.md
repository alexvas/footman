## Context

The configuration loader currently resolves snapshot storage from a required field and checks overlap with repository and output roots. Output containment, manifest publication and reconciliation use the concrete snapshot root. `start-footman` locates an installed executable and passes only `--config`; the deployment path is not a service data directory.

## Goals / Non-Goals

- Keep explicit configurations and their persistence semantics compatible.
- Keep the generated root's authority scoped to one service invocation; no new launcher flag, runtime directory scheme, or global `/tmp` scavenger.

## Interfaces and acceptance contract

The change's delta specification defines optional host snapshot storage. The main `privileged-test-dispatch` specification remains authoritative for run isolation, exclusive reservation, bounded cleanup and container confirmation. The operator requested automatic storage under `/tmp` with service-lifetime cleanup and an explicit debugging override; neither planning approval nor this design grants permission to delete unsettled snapshots.

```text
operator TOML v1:
  snapshot_directory = "<host path>"   # optional; explicit empty/invalid still fails
  field omitted                        # automatic policy; no filesystem writes in parser

existing executable boundary:
  python -m footman --config CONFIG.TOML  ->  IPv4 loopback HTTP MCP or startup diagnostic
  MCP initialize / tools/list / existing dispatch tool  ->  unchanged schemas

storage binding passed to dispatch, output, results, and reconciliation:
  explicit  -> canonical configured root, borrowed by the application
  automatic -> canonical private root directly under /tmp, owned by this invocation
  request snapshot -> <bound-root>/<existing run_id>
```

The binding is an internal lifecycle boundary, not a new callable/configuration promise to operators. Effective policy identity excludes the random allocation suffix; keep existing explicit identity encoding. Existing result and ownership formats continue recording the actual path/root. Explicit roots are never removed by the application, and all existing run-level retention rules apply in both modes. A normal confirmed run removes its own snapshot while the service is still alive. An orderly stop removes the automatic root only after settlement and only if empty. Unconfirmed container removal, incomplete local ownership, replacement, unknown contents or sole cleanup failure must never cause a recursive deletion; report retained paths and cleanup failure independently of any primary failure. Abrupt death offers no cleanup guarantee. These rules do not add cross-service ownership adoption or an automatic retry.

## Decisions

1. **Allocate once per application, after static validation and before serving.** Represent omission as a storage policy during pure TOML validation; bind it to a canonical, exclusively created mode-0700 root under `/tmp` at the shared HTTP lifetime boundary (`run_http`, used by both direct startup and the existing bootstrap). Bind before listener acquisition so bind failure and occupied-port startup failure take the same rollback path; keep the owner through listener shutdown and request drain. Validate actual root separation before passing the same concrete path to reservation, output and reconciliation. An allocation or binding failure fails startup and releases only resources this startup acquired. Per-request tmpdirs would complicate containment, manifest attribution and reconciliation.
2. **Separate configuration identity from allocation identity.** Encode omission as a stable automatic-storage policy in effective configuration identity; preserve explicit path serialization. Continue recording the actual snapshot path in run metadata. Never use an arbitrary path read from a previous manifest as authority to adopt or delete a different service's temporary root. Preserve reporting for prior unresolved runs without treating a new root as proof that old resources disappeared. Existing ownership decoding requires an exact match against the bound root before reopening a snapshot or settling a container. Preserve that refusal on restart; an old automatic record remains operator evidence, not authority for Docker removal, snapshot reopening, record retirement, or path traversal. Report the actual known path on the owning service's retention path; a foreign record can be reported by its location without endorsing paths inside it.
3. **Use explicit ownership, not recursive context-manager destruction.** The application owns its automatic root; individual runs retain existing snapshot ownership and cleanup. Hook root finalization after admission and owned work settle, including normal stop, supported signal shutdown and startup rollback. Remove only the verified root and only when empty and settled; never sweep unknown contents, replace existing shutdown failures, or rely on a finalizer. Use a secure `/tmp` parent capability and one owner per acquired capability; hold the bound child capability with its observed identity through the application lifetime. Automatic snapshot reservation and reconciliation must remain bound to that original directory identity. Verify the canonical binding at live use boundaries, before creating a run directory or using the root to attribute or reconcile retained resources. A missing, moved or replaced automatic root must not be recreated, adopted or used as a replacement storage location. Fail the affected operation visibly without modifying unrelated storage. Holding the original capability is not enough if an existing helper reopens the path or creates missing components. Preserve existing explicit-root behavior. Remove by verified name through the parent with an empty-directory operation, never by recursive fallback. Treat missing, moved, or replaced paths conservatively; check identity at ownership boundaries without claiming an atomic compare-and-unlink guarantee against an authorized concurrent rename. Preserve primary failure/interruption and attempt independent releases once; retained work keeps its existing owners and budget. The pinned Uvicorn calls `shutdown()` inside `capture_signals()`, then restores and re-raises the captured signal. Finalize in the existing `LoopbackServer` shutdown seam after `super().shutdown(...)` completes the HTTP wait and Starlette lifespan shutdown, before that handoff. MCP's lifespan exit cancels and joins its task group; Footman shields accepted work. HTTP drain timeout cancels HTTP tasks, and forced exit can skip lifespan shutdown entirely; neither condition alone proves settlement. Require completed lifespan exit and read-only settlement observations for admission/publication and retained reconciliation owners before removing an empty root. `report_shutdown()` only logs, and `admission_releasable` governs queue reuse, not proof of snapshot cleanup or container absence. Do not treat either as a deletion verdict; keep the run/record-level authorization and the empty-root check independent. A request can hold admission while pre-execution reconciliation is still active and before its snapshot exists, so an empty root is not proof that no caller can still use it. If a started service cannot prove settlement, report the exact retained root and the reason rather than retry or extend the deadline. Conversely, a drain timeout does not permanently bar deletion if the lifespan and owned work subsequently settle within the original lifecycle. Keep a once-only outer rollback for failures before server work can acquire the binding, and a conservative reporting fallback if a live service never reaches normal shutdown. Do not use `atexit` or change the observed signal status.

## Risks / Trade-offs

- Unconfirmed cleanup, abrupt termination, or an OS removal failure can leave a root in `/tmp`; report the actual retained path whenever the application can. The OS may reclaim it; use an explicit root for durable diagnostics and existing reconciliation behavior.
- A repository or output root covering the generated location under `/tmp` can make automatic storage invalid. Refuse startup with the conflicting paths and document the explicit override.

## Migration Plan

Existing TOML needs no edits. For routine use remove `snapshot_directory` and restart. To opt back into persistent storage, set a disjoint path explicitly and restart. Review any retained temporary roots separately; never move or delete them solely because the next service starts with a new root.
