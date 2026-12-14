# Design

## Context

The host starts Footman with a fixed operator configuration and already has access to Docker. The agent runs in a separate container whose deployment provides access to host loopback. An ordinary Docker bridge container's own loopback does not imply that access.

### Deployment and authority

```mermaid
flowchart LR
    subgraph Agent[Agent container]
        Client[MCP client]
    end
    subgraph Host[Docker host]
        Footman[Footman on 127.0.0.1:port]
        Config[Operator configuration]
        Docker[Host Docker daemon]
        subgraph Test[Separate test container]
            Command[Configured test command]
        end
    end
    Client -->|Streamable HTTP at /mcp| Footman
    Config -->|Selects image and command| Footman
    Footman -->|Launch, execute, remove| Docker
    Docker -->|Manages| Command
```

The agent uses `host.docker.internal` over its deployment's existing access to **host** loopback. The deployment supplies that reachability; provisioning it is outside this change. The agent does not receive Docker access. The arrow to Docker describes authority over the test container, not an HTTP request forwarded into it.

## Goals / Non-Goals

- Enable the agent to call the host MCP service without acquiring a Docker socket or host execution interface.
- Preserve tool semantics, test-container lifecycle, and the generic owned child stdin API.
- Do not retain a stdio MCP mode or add a non-loopback listener or application authentication. Provisioning the agent's host-loopback access is outside this change.

## Decisions

- Serve only MCP Streamable HTTP on `127.0.0.1` at the port required by the top-level `port` key in the operator's TOML. A bind failure ends startup; there is no transport or address fallback. Update the capability purpose and operator documentation to describe HTTP and the client migration.
- Reuse one tool contract and dispatch path. Only the optional `phase` label crosses the MCP boundary; the host keeps command, image, and configuration authority. The host Docker daemon starts the test container, not the agent.
- **Executable protocol verification:** Replace the stdio-specific test adapter with real SDK client sessions over loopback HTTP to the launched server in both development and installed-wheel contexts. Preserve executable provenance, separately retained diagnostics, bounded teardown, and sole test-child ownership. Retire only stdio-specific coverage; preserve transport-independent startup, publication, disconnect, and cleanup checks.
- **Shared-host acceptance:** Exercise a real HTTP MCP client inside the intended agent container through its deployed access to host loopback. Correlate the returned outcome with the host's retained result and a distinct test-container identity, and confirm removal. Executable protocol verification on the host does not prove this topology works.

## Interfaces and lifecycle

```text
Operator CLI:          footman --config <config.toml>
Agent MCP URL:         http://host.docker.internal:<port>/mcp
MCP tool:              run_privileged_command({"phase"?: string})
Result:                MCP tools/call result with structuredContent (below)
```

If supplied, `phase` must fully match `[a-zA-Z0-9_-]{3,20}` (3–20 ASCII characters, inclusive). It remains required only when `output_dir` uses `{phase}`. Invalid or missing required values are rejected before result reservation, progress, or Docker activity. This tightens the old label-length contract; the label still only organizes output.

The operator-approved CLI takes the configuration path; the same operator-owned TOML must supply a top-level `port` integer in the range 1–65535 (for example, `port = 8765`). Missing, non-integer or out-of-range values fail configuration validation before binding. There is no default, CLI or environment override, or host/address selector. The configured port is fixed until restart. A successful socket connection alone is not readiness: use SDK initialization and discovery against the configured URL. Report startup failures through diagnostics, not through a fallback listener.

Pin Starlette (`starlette==1.10.0`) and Uvicorn (`uvicorn==0.54.0`) as runtime dependencies and keep `pyproject.toml` and `uv.lock` in sync. Fresh isolated installs require package-index access for the pinned closure; existing build-profile and wheel-identity checks still apply.

Use the pinned SDK's Streamable HTTP integration around the existing low-level MCP server. Keep endpoint/session ownership in the service lifetime and dispatch ownership with the accepted operation, not the HTTP connection. Keep an accepted run's existing execution and cleanup budget through disconnect and shutdown; do not resubmit it. Test children remain under `OwnedProcess`; consumers of their captured diagnostics do not acquire release authority. The relocated test bootstrap's control EOF remains independent of HTTP and is not a production startup, transport, or lifetime dependency. Follow the filesystem ownership rules for any application-acquired sockets or streams; framework-managed resources must have a scoped lifecycle with no second owner.

The production entrypoint (or the relocated bootstrap in its test process) owns application shutdown. `OwnedProcess` owns the managed child's signaling and reaping through its launch-selected `StopPolicy`. During `serve()`, Uvicorn temporarily handles SIGINT/SIGTERM to stop accepting connections and drain HTTP tasks. It restores the prior handlers and re-delivers captured signals; that handoff must continue the same shutdown, not start a second cleanup or budget.

The HTTP server in `footman.server` owns a fixed `HTTP_DRAIN_TIMEOUT_SECONDS = 5` and passes it explicitly as `uvicorn.Config(timeout_graceful_shutdown=HTTP_DRAIN_TIMEOUT_SECONDS)`. It is not a TOML key and is not derived from `StopPolicy` or per-run cleanup settings. Uvicorn closes listeners at shutdown onset, requests connection shutdown, and pauses for 0.1 seconds before the graceful wait. The five-second cap bounds that wait, not the entire shutdown; `None` leaves the wait unbounded, and `0` gives no grace at that point. For managed shutdown, the launcher independently budgets the five-second wait plus the initial delay, remaining shutdown work, and its local-cleanup reserve when selecting the stop stage. The launcher's total deadline still governs; the HTTP cap neither changes it nor grants additional per-run time. Drain expiry may end HTTP tasks but must not cancel or replay accepted work, reset its existing execution or cleanup allowances, or imply settlement. Retain a settled outcome or explicitly report unresolved cleanup under the same owner and continuation. Forced termination is a last resort, not evidence of run completion or cleanup.

### HTTP test launch budgets

The shared HTTP launcher used by development, wheel and relocated tests takes an explicit launch-selected `StopPolicy` and total `grace_seconds`, not the legacy timeout-fraction heuristic. The planned HTTP fixture policy has one 13-second first stage (5 seconds of HTTP grace + 0.1 seconds of initial delay + 5 seconds of child-side bootstrap settlement + 2.9 seconds for remaining shutdown work) and a separate 2-second parent-side `local_cleanup_seconds` reserve, for 15 seconds of total stop grace. Use that 15-second stop grace only for launches that can carry accepted work. Require `timeout_seconds >= startup + planned pre-stop work + pre-stop margin + grace_seconds`, with `timeout_seconds - grace_seconds` as the pre-stop window. Phase 1 depends on verified delivery of [`add-owned-process-absolute-deadline`](../archive/2026-12-12-add-owned-process-absolute-deadline/proposal.md). Compute the pre-stop cutoff from the original launch origin and window (or use the already recorded cutoff), then pass it as `OwnedProcess.launch(deadline_monotonic=...)`. Do not convert it to relative `deadline_seconds` before acquisition: setup time must not shift automatic stop later. Apply the same rule to each managed parent wrapper's own pre-stop cutoff, keeping its cleanup reserve and any outer reconciliation deadline separate. The existing 10-second single-operation bound is a reference, not a multiplier for the launcher timeout.

| HTTP fixture | Pre-stop window | Stop grace | Total launcher timeout | Parent helper wait |
| --- | --- | --- | --- | --- |
| Ordinary development, wheel and host probe | 20 s: 8 s startup + 10 s protocol + 2 s margin | 15 s | 35 s | 60 s (wheel only) |
| Wheel lifetime control | 37 s: 20 s service lifetime + 15 s exit observation + 2 s pre-stop margin | 15 s | 52 s | 77 s |
| Startup/refusal and occupied-port probes that cannot accept work | Preserve the existing 5 s observation window | 2 s: 1 s first stage + 1 s parent-local reserve | 7 s | — |
| P2 disconnect and managed-stop controls | 45 s: 8 s startup + 2 s call + 25 s execution + 5 s run cleanup + 5 s observation margin | 15 s | 60 s | — |
| Relocated portability | 60 s from launch to the original service deadline | 15 s | 75 s from launch | At least 75 s + helper startup, teardown/reporting and parent reconciliation margin |

A dash means this table does not specify a separate parent helper wait.

For the wheel lifetime control, record one absolute monotonic service deadline 20 seconds after the parent starts the helper launch. This covers helper and service startup (8 seconds), SDK discovery (up to 10 seconds), and 2 seconds of margin. Require discovery before that deadline, then observe that the service exits in response to the deadline, not before it. Allow up to 15 seconds after the same deadline for drain and exit observation (through launch origin + 35 seconds). Verify on the original monotonic timeline that automatic launcher stop cannot start before launch origin + 37 seconds, leaving a two-second margin and a separate 15-second stop grace. Bound helper teardown and reporting by the 77-second parent wait. Independently observe exit by the 35-second cutoff, before any launcher shutdown and while the control stdin writer is still open. Do not use a fixed post-discovery sleep, close stdin to elicit exit, or start a fresh deadline after discovery. A launcher stop or parent expiry does not satisfy the lifetime control.

At the enclosing helper boundary, require `parent_wait_seconds >= helper startup + leg total launcher timeout + helper teardown/report write + margin`. Budget 60 seconds for ordinary wheel helpers and 77 seconds for lifetime helpers (25 seconds of enclosing allowance in each case); verify the allowance covers the actual startup and teardown path. The relocated parent must budget at least 75 seconds plus helper startup, report/teardown and parent reconciliation margin. These parent waits must cover the original child deadlines, not renew them; report wrapper expiry separately from a reported leg failure or outcome. Recheck the aggregate host preflight/smokes and dispatch/cleanup windows against the 35-second probe rather than treating the probe timeout as the whole host budget.

When a leg observes the run's own cutoffs without requesting service stop, require `pre_stop_window >= child startup + call overhead + run execution limit + run cleanup_grace + hold/observation margin`, with a positive margin so the automatic stop cutoff falls strictly after the full action envelope. Count holds during execution or cleanup inside their respective budgets. Verify actual deadline ordering and observe the retained outcome or explicit unresolved state before automatic stop.

For P2, keep the action limits at 25 s execution and 5 s cleanup and the in-flight client bound at 25 s. Observe settlement independently of that client bound. Use the 15-second hold to outlast the first stop stage in the disconnect control only. The separate managed-stop control intentionally requests stop during accepted work; arrange release or an explicit unresolved-state observation without renewing or prematurely truncating the run's original allowances and before escalation. Validate reachability rather than assuming the 2.9-second allowance covers arbitrary runs: arrange the controlled release or unresolved observation to fit the selected stage and the original action budgets. If another stage is selected, its allowance must also fit inside total grace.

For the relocated leg, preserve the 60-second absolute service lifetime, the 5-second bootstrap settlement allowance (also its validation cap), and the separate 10/2-second action limits. Bootstrap settlement runs inside the relocated child after `serve()` unwinds and includes terminal journal publication and close. Its five seconds are a budget allocation within the first stage, not a timeout enforced by `journal.finish()` or a second parent-side window. Verify the orderly path stays within the allocation and the first-stage deadline. Set the transport deadline to the absolute service deadline plus 15 seconds: the 13-second first stage plus the 2-second parent-local reserve. Reserve the full 15 seconds at the pre-stop cutoff so normal transport work cannot consume shutdown time. The outer deadline must cover the transport deadline and any additional parent-owned reconciliation and cleanup; derive remaining time from the original absolute deadlines at each handoff, never from a fresh budget. The 15-second margin is not an extension of the bootstrap's service lifetime or the run's allowance. The helper must reject an expired deadline and require exact agreement with the recorded service deadline plus 15 seconds. If an additional remaining-time sanity guard is retained, allow at most 80 seconds (the original 75-second total plus at most 5 seconds of pre-established startup margin); never compute an effective deadline by adding that window to the helper's current time.

### Disconnect and managed shutdown

```mermaid
sequenceDiagram
    participant C as SDK client
    participant L as Launcher / OwnedProcess
    participant H as Uvicorn / HTTP
    participant S as Application shutdown handler
    participant R as Accepted-work owner

    C->>H: Call the MCP tool
    H->>R: Accept dispatch
    Note over R: Original execution and cleanup allowances stay in force
    alt Client disconnects after acceptance
        C->>H: Close the connection
        Note over L,H: No stop stage and no signal to the child
        Note over H,R: No cancellation or replay of accepted work
    else Launcher requests managed stop after acceptance
        L->>H: Signal via the launch-selected stop stage
        Note over L: Overall stop deadline includes a local-cleanup reserve
        par HTTP shutdown and signal handoff
            H->>H: Close listeners and request connection shutdown
            H->>H: Pause 0.1 s, then wait up to 5 s for HTTP drain
            H->>S: Restore prior handlers and re-deliver the captured signal
            Note over S: Continue the same shutdown without a new budget
        and Accepted work and cleanup
            Note over R: Existing owner and continuation remain responsible
        end
    end
    Note over R: Observe a retained outcome or explicit unresolved cleanup
    Note over L,R: Process exit or forced escalation does not prove settlement
```

For a managed SIGTERM stop, verify listener closure and HTTP drain (or expiry of the fixed drain cap), and independently observe a retained run outcome or explicit unresolved cleanup under the existing owner and deadlines. In a direct launch with the default SIGTERM disposition, Uvicorn's re-delivery after application shutdown terminates the process by signal: the expected reaped `OwnedProcess.returncode` is `-signal.SIGTERM`, not `0`. In the relocated bootstrap, the restored handler converts that signal to `SystemExit(0)` and allows terminal journal publication; expect a reaped `0` and a valid `service-returned` record. Both paths must reach the expected disposition before first-stage expiry without forced escalation. A journal publication fault must instead yield an explicit failure or unresolved state. Neither process status nor the journal alone proves run settlement.

## MCP tool result

The HTTP transport preserves the existing `tools/call` result. For a dispatch outcome, `result.structuredContent` is a JSON object with this shape (`?` means optional):

```text
{
  outcome: string,
  return_code: integer | null,
  stdoutPath?: string,
  stderrPath?: string,
  startupStdoutPath?: string,
  startupStderrPath?: string,
  resultPath?: string,
  diagnostics?: object
}
```

`return_code` is the configured command's exit code, or `null` if no exit code is available. `outcome` separately identifies execution, dispatch, timeout, cleanup or publication outcomes. Path keys identify the corresponding retained artifacts and are present only when reported by the existing reservation/publication contract. They are absolute paths on the host, not URLs or permission to read the files. Do not inline stdout or stderr; preserve the existing diagnostic metadata and the JSON text copy of the structured object in `result.content`.

The MCP result's `isError` is separate from `structuredContent` and retains existing tool-error semantics. JSON-RPC protocol errors use the outer `error` envelope instead of a command result. Do not add `status` or `mcp_error` aliases or change how the existing server classifies errors. `resultPath`, when available, points to the retained report used to correlate the early notification with the final run; the notification itself is not part of `structuredContent`.

### Failure categories

| Failure | Run semantics | How the client learns about it |
|---|---|---|
| Invalid `phase`, missing required `phase`, extra arguments or unknown tool | Rejected before reservation, progress or dispatch; no run result. | For a well-formed `tools/call` rejected by SDK tool validation or the tool handler, read `result.isError: true` and the text in `result.content`; do not expect `structuredContent`. |
| Admission wait expires | No snapshot or Docker operation for that run; retained paths where available. | `result.isError: true`; read `structuredContent.outcome: "admission_timed_out"` and `return_code: null`. |
| Command exits nonzero | A command failure, not a protocol failure. | `result.isError: true`; read `structuredContent.outcome: "command_failed"` and the actual `return_code`. |
| Execution budget expires | Distinct from admission timeout. A command exit code may be unavailable. | `result.isError: true`; read `structuredContent.outcome: "timed_out"` and `return_code` (integer or `null`). |
| Snapshot/export, Docker launch/inspect/copy/exec infrastructure, or cleanup failure | `dispatch_failed` where selected by existing precedence; a zero exit code does not prove success. | `result.isError: true`; read `structuredContent.outcome`, `diagnostics`, and `resultPath` when available. Consult the retained report for detailed infrastructure and cleanup evidence if it is accessible. |
| Results reservation, writing or publication fails | `output_failed` where selected by existing precedence; paths may be incomplete and publication is not implied. | `result.isError: true`; read `structuredContent.outcome`, available paths, and `diagnostics`, including publication status. |
| Server-side interruption | `interrupted` may be retained on the host; delivery is not guaranteed. | Do not rely on a structured interruption response. If the call ends without a result, reconcile via the retained report when accessible, using the earlier run identity if received. |
| Invalid JSON-RPC message or rejected HTTP request | Protocol or transport rejection, not a structured run outcome. | Inspect the outer JSON-RPC `error` when present, or the HTTP error status reported by the client. Neither is `result.isError`. |
| Connection refused, dropped connection or client deadline | No final tool result; the failure alone does not establish whether dispatch occurred. | The MCP client reports a network/stream error or its own timeout, not a server run outcome. Use any previously received run identity to check retained evidence; do not retry automatically. |

Keep existing outcome precedence and tool-error semantics; a publication failure must not be disguised as a successfully retained admission-timeout report.

## Early run notification

After validating the `tools/call` and exclusively reserving its results directory, but before invoking Docker, send one MCP `notifications/progress` notification if the caller supplied a `progressToken`. Use the identity already allocated for that run, not a connection or session timestamp. The initial notification uses `progress: 0`, omits `total`, and encodes this JSON object as the `message` string:

```json
{"run_id":"<UUIDv7 encoded in lowercase Crockford Base32>","utc_datetime":"<timestamp used in path expansion>","output_dir":"<reserved results directory>"}
```

Use the existing run-identity encoding: `run_id` encodes all 128 bits of the allocated UUIDv7 as exactly 26 lowercase Crockford Base32 characters, retaining leading zeroes. `utc_datetime` comes from that same UUIDv7's timestamp. Echo the request's progress token through the SDK. No token means no notification; failed validation or reservation must not announce a run. Send before continuing to Docker, without waiting for a client acknowledgment or treating delivery as guaranteed. If the client disconnects after acceptance, notification delivery failure does not cancel or replay the run. The directory is a host path; this message does not grant access to it. The notification is neither the final result nor a heartbeat. The agent must expose progress notifications to use it.

## Serial dispatch admission

Use one process-wide mutex shared across MCP sessions and `phase` values. It does not coordinate separate Footman processes or reuse test-build admission locks.

```mermaid
flowchart TD
    V[Validate request] --> R[Reserve results directory]
    R --> P{Progress requested?}
    P -->|Yes| N[Send initial progress]
    P -->|No| W[Wait for process-wide mutex]
    N --> W
    W -->|Admission deadline expires| T[Publish admission timeout without Docker]
    W -->|Acquired| S[Capture snapshot]
    S --> D[Attempt Docker startup]
    D -->|Startup succeeds| C[Run configured command]
    D -->|Startup fails and creation remains unproven| F[Attempt publication of startup failure and preserve pending ownership]
    F -->|Local execution and cleanup helpers settle| U[Release mutex without awaiting container absence]
    D -->|Verified ID and label but durable created publication fails| E[Skip configured command and preserve snapshot and ownership record]
    E --> A[Original owner attempts removal by exact ID within existing budget]
    A --> K[Observe cleanup within existing bounds]
    D -->|Other startup failure| K
    C --> K
    K -->|Known container removal unconfirmed at cutoff| B[Publish unresolved-resource report without awaiting settlement]
    B --> H[Keep mutex with existing cleanup owner and continuation]
    K -->|Helpers settled and any known container confirmed absent| O[Attempt result publication]
    O --> X[Release mutex]
    H -->|Container absence and helper settlement confirmed| X
```

The diagram expands the admitted execution path and the two admission outcomes. Validation or reservation failure stops before the mutex. An admitted failure still follows the applicable cleanup and publication paths; the publication node includes reporting publication failure, not just successful writes. If removal of a known container cannot be confirmed by the cleanup cutoff, publish the unresolved-resource report within the existing bounds and make the result available to the first caller without waiting for later cleanup settlement. Publication can finish while admission remains closed. Later confirmation of container absence and settlement of the existing cleanup and execution helper owners permits release after the publication attempt has finished. A retained snapshot alone does not block admission: it remains on disk, is not counted as deleted, and is not removed by the late admission-release path; a later admitted run may reconcile it before dispatch. Late settlement does not rewrite the report. Neither result delivery nor client disconnect controls mutex release. The unresolved branch does not renew the cleanup budget.

The operator sets the admission wait budget with the optional top-level TOML key `admission_timeout_seconds`, alongside `timeout_seconds` and `cleanup_grace_seconds`. Approved default:

```toml
admission_timeout_seconds = 300
```

The setting must be finite and strictly positive. Omitting `admission_timeout_seconds` applies the approved 300-second default to otherwise valid configurations that supply the required `port`. This default does not allow pre-change configurations to start unchanged. It does not change the execution or cleanup allowances.

Progress announces a reserved run, not admission to Docker or a published result. Start the admission budget when waiting begins; it is not part of the execution budget and is not renewed. If it expires, do not capture a snapshot or invoke Docker for that run; publish an admission-timeout outcome with `return_code: null` in the reserved directory. If removal of a known container is unconfirmed, retain the mutex with the active cleanup owner and continuation, and let waiters reach their own deadlines. After failed startup with creation unproven, release admission after the publication attempt and local helper settlement, without waiting for proof of container absence. Client disconnect does not release the mutex, cancel a queued wait, or replay accepted work. Reservation and early progress do not guarantee a launch: if admission stays closed through a disconnected waiter’s original deadline, retain its `admission_timed_out` report without snapshot capture or Docker activity, and do not dispatch it when admission later reopens.

### Reconcile orphaned resources and previous-run leftovers

```mermaid
flowchart TD
    A[Server startup before accepting requests] --> M[Acquire server admission mutex]
    M --> R[Bounded resource reconciliation]
    B[Incoming request] --> L{Admission acquired?}
    L -->|Deadline expired| T[Publish admission timeout without reconciliation]
    L -->|Yes, hold mutex| R
    R --> I{Valid ownership on this OS and verified resource identity?}
    I -->|No| N[Leave untouched]
    I -->|Yes| C{Different boot, confirmed inactive PID,<br/>or current server's settled previous run?}
    C -->|No or uncertain| N
    C -->|Yes| P{Container creation settled or never submitted?}
    P -->|Unproven| W
    P -->|Yes| D{Associated container absence confirmed?}
    D -->|Not yet| E[Attempt container removal and confirm absence]
    E -->|Confirmed absent| S[Remove verified snapshot if present]
    D -->|Yes, including snapshot-only leftovers| S
    E -->|Failed or unconfirmed| W[Keep associated snapshot and emit diagnostics]
    S -->|Removal failed| W
    S -->|Done| F{More candidates within allowance?}
    N --> F
    W --> F
    F -->|Yes| I
    F -->|No| G{Entry point}
    G -->|Startup| U[Release server admission mutex]
    U --> H[Start accepting requests]
    G -->|Admitted request| J[Dispatch new run under the same mutex]
```

Enforce the reconciliation allowance cooperatively: do not interrupt filesystem calls already in progress. Remove a snapshot with `shutil.rmtree` after verifying its root binding and satisfying the applicable container absence and helper settlement conditions. Check the remaining allowance immediately before each `rmtree` call, not before individual unlinks or directory removals inside it. A call that has started may run past the deadline; do not start another deletion in that pass after expiry. On `rmtree` failure, including `RecursionError`, diagnose the failure, retain any ownership record, and do not report the snapshot as deleted or try to restore partially deleted contents. A reconciliation deletion failure does not prevent startup or admitted dispatch and does not end the pass: continue with independent candidates while the original allowance remains. If a results entry disappears after listing but before inspection, diagnose and skip that entry rather than aborting the traversal. Do not treat a vanished entry as authorization to remove an unmatched snapshot. A record retired by the current pass is already processed and must not be inspected again during child traversal. A separate traversal mutex serializes directory scans; if the mutex cannot be acquired within the remaining allowance, fail the scan with diagnostics. If the allowance expires, report failed reconciliation and proceed to startup or dispatch without starting further cleanup work or keeping admission blocked on account of the failure. Prior reports remain unchanged on every path.

Deploy one Footman server per host; MCP clients may run in separate containers. All Docker launch, presence checks and removal for Footman resources must use the same local daemon and data store, including across Footman restarts. Restarting `dockerd` with its data store preserved is supported; changing the daemon or replacing its store while any Footman resources still require cleanup is unsupported. The operator is responsible for this deployment invariant. Before switching daemons or replacing the store, stop accepting new runs and finish cleanup against the original daemon and store. If the original store is already unavailable, keep Footman stopped for the affected deployment until the operator resolves the outstanding resources manually; preserve the old snapshots and ownership records in the meantime. Neither an unchanged socket path nor an empty query proves continuity. Footman does not detect daemon or store replacement and has no operator mismatch flag. The server identifies each resource owner by the stable OS installation UUID, the OS boot UUID, and the head Footman server PID. Add a per-run UUIDv7 encoded in lowercase Crockford Base32. Put the composite ID on containers as Docker labels and in Footman-controlled metadata outside each snapshot directory. Keep the output/report identity distinct from the resource ownership ID. No PID namespace identifier or process start timestamp is needed under this deployment contract; reuse of a PID in the same boot is not distinguished.

Resolve host identity once during HTTP server construction through an injected provider. The production default reads the installation UUID from `/etc/machine-id`, the boot UUID from `/proc/sys/kernel/random/boot_id`, and the head server PID from the current process. Missing or invalid identity prevents HTTP startup with a diagnostic. The test bootstrap can inject a stable simulated installation and boot identity with its actual PID, without changing system files. The provider is an internal construction dependency, not a CLI, TOML or environment override.

At container creation, insert exactly one Footman-owned `--label=io.footman.resource-owner=<composite-id>` as the last Docker option immediately before `--`. Substitute the configured image ID literally and preserve every operator option and command argument verbatim and in order. Startup validates the operator template before any injection: ordinary operator labels are allowed, the reserved key is rejected whether or not a value is supplied, and `--label-file` is rejected because its contents could bypass reserved-key validation. The label uses the same composite ID as the external snapshot metadata; no host snapshot path is added to the launch argv.

Create each snapshot directory exclusively relative to the verified snapshot root. The direct child name in `<snapshot_directory>/<run_id>` identifies the run. Record the directory device/inode through the owned capability. Sync the snapshot directory and then its parent to persist the snapshot directory entry. If any of these directories were newly created, also sync the parents needed to make their paths durable, from the new entries up to an already durable ancestor. Only then atomically publish `snapshot-owner.json` beside `result.json` in the reserved run output directory: sync the temporary record before rename, then sync the containing directory and the parents needed to persist any newly created output path entries. This separate ownership record binds the verified snapshot root, exact child name, device/inode and composite run ID. Docker launch is authorized only after both durability sequences succeed. A visible record after an interrupted publication is not proof that launch was authorized; later removal still requires independently verifying the entire binding and container absence. Only a complete, validated publication authorizes later deletion. A crash before directory creation grants no deletion authority; a crash after creation but before durable publication can leave an unverified directory, which later passes diagnose and preserve rather than adopt. A failed publication stops this run before Docker launch; in-process rollback uses only the original live owner and existing cleanup budget.

For example, suppose `/srv/footman/snapshots` and `/srv/footman/results` already exist durably, but the two `run-a` directories are new:

1. Create `snapshots/run-a` exclusively. Then sync `snapshots/run-a` and `snapshots`, in that order.
2. Write and sync a temporary ownership record in `results/run-a`. Rename it to `snapshot-owner.json`, then sync `results/run-a` and `results`, in that order.
3. Only after those syncs succeed may Footman launch Docker. If it crashes after the rename but before the last sync, Docker launch was not authorized. On restart, if the record is missing or does not match the live snapshot directory, preserve the snapshot and diagnose it. If the full binding survived, it may be reconciled only after independently confirming container absence.

For relocated and host acceptance, use a bounded test-only observation point after durable ownership publication and before normal cleanup can retire the record (the pre-launch boundary suffices). The acceptance observer reads the actual `snapshot-owner.json` and independently verifies the live directory binding without following symlinks. Retain the checked record and observed identity in separate acceptance evidence bound to the exact run. Compare that evidence to the independently observed Docker launch argv and require the exact ownership label and placement; neither the argv nor the final report supplies the expected ownership value. The observer does not take cleanup ownership, suppress retirement, require extra production fields, or change the operator command. Missing or inconsistent evidence fails acceptance.

Persist a monotonic `container` state in `snapshot-owner.json` using the same durable publication mechanism:

| `container.state` | `container.id` | Evidence and transition |
| --- | --- | --- |
| `not_submitted` | `null` | Initial publication. Docker launch is not authorized. |
| `creation_pending` | `null` | Durably publish before submitting the run's only `docker run`. The request may not have been sent, may still be in flight, or may already have produced a container. |
| `created` | Full 64-character lowercase hexadecimal Docker ID | Durably publish only after verifying on the daemon that exactly one container matches the ownership label and matches the bound ID. This establishes creation, not current presence or removal. |

Recovery may advance `creation_pending` to `created` using the same exact-label and full-ID verification, including a container that appears after an empty query. An empty query, multiple matches, client exit or timeout, launch error, or old PID absence cannot settle creation or reset it to `not_submitted`. If the server crashes after publishing `creation_pending` but before submission, or Docker rejects the launch and no container can be verified, the state may remain pending indefinitely. Preserve the snapshot and record and diagnose without blocking unrelated dispatch or replaying the old run. After `created`, independently confirm absence of the saved container ID and settlement of known cleanup owners before deleting the associated snapshot or retiring the record.

Report Docker startup failure in `result.json` with the available startup exit status and diagnostics, independently of creation state. If the live owner proves the Docker client process never started, it may roll back using its original owner and budget without resetting the durable state. Otherwise, if creation remains pending after startup failure, preserve the snapshot and record and diagnose. Release admission after the result publication attempt and settlement of all existing execution and cleanup helpers; unproven creation alone after failed startup does not keep admission closed. Subsequent reconciliation may check for late creation without replaying the run. This exception does not release admission while a known container's absence or local helper settlement remains unconfirmed.

If the live run verifies the full container ID and exact ownership label but durable publication of `created` fails, do not start the configured command. Report the publication failure and preserve the snapshot and ownership record. The original live cleanup owner still attempts to remove the verified container by its exact ID within the existing cleanup budget; do not leave it running merely to preserve evidence. Reopen admission only after the report publication attempt, confirmed absence of that container and settlement of local helpers. Do not rewrite the record to `creation_pending` or infer durable `created` from the live observation or subsequent removal. Failure before `os.replace` leaves `creation_pending`; an empty recovery query then preserves both artifacts with diagnostics. Failure syncing the containing directory after `os.replace` can leave a visible but unconfirmed `created`. A later reconciliation pass must securely reopen the record, validate the full snapshot binding and saved full container ID, and re-establish record durability by syncing the verified record and containing directory before deleting the snapshot or retiring the record. If the saved ID is present, verify its exact ownership label before attempting removal. Independently confirm absence of the saved ID and settlement of any known cleanup owners before deleting the snapshot or retiring the record. On mismatch, uncertainty, or failed sync, preserve both artifacts and diagnose within the existing reconciliation allowance.

The guarantee against deleting a replacement directory applies only when Footman alone manages the snapshot root and no external process recreates a directory at a retired run path. This is an operator deployment requirement: device and inode values can be reused and do not prove continuity if an external process recreates the directory. For later deletion, reopen through verified directory capabilities without following symlinks, match the root, direct child, and device/inode, and use the verified capability for removal rather than reopening an unchecked path. A missing directory is already absent; a replacement or incomplete record is not owned for deletion. Find `snapshot-owner.json` by scanning from the current configured results root without following symlinks and within the reconciliation allowance. Discovery is best effort: if the results root changed or the record disappeared, diagnose and preserve a snapshot that cannot be attributed. A labeled container without a matching ownership record is also preserved with diagnostics, even if its label identifies an orphan. Removing it could destroy the creation evidence needed by a `creation_pending` record outside the current results root. Continue startup or dispatch. On normal run finalization or during a later reconciliation pass, retire the ownership record only after confirming snapshot and associated container absence and settlement of their cleanup owners. Interruption after removal but before record retirement leaves a record that a later pass can recheck without deleting a replacement. If absence is unconfirmed or unlinking the ownership record fails, diagnose and leave the record in place. If unlink succeeds but syncing the containing directory fails, report that retirement durability is unconfirmed and continue without recreating the record. Never alter `result.json` on account of record retirement or late cleanup.

Only consider attributable Footman resources with valid metadata on the same OS installation. A different boot identifies an orphan regardless of PID. On the current boot, a different PID identifies an orphan only if the process is confirmed inactive. The current server PID with a different run UUID identifies a previous-run leftover, provided no existing cleanup owner still uses the resource. A live or unobservable owner, invalid metadata, or an unverified snapshot directory identity is not permission to delete. `snapshot_deleted: false` is a historical observation, not authorization to delete a path.

At startup acquire the server admission mutex before inspecting or cleaning up resources, and release it after reconciliation before accepting requests. Reconcile again under the same mutex before each admitted run creates a snapshot or invokes Docker for its own dispatch. No reconciliation is performed by a request that expires waiting for admission. Each reconciliation pass has one fixed five-second monotonic allowance, starting after acquisition of the admission mutex and immediately before inspection. The allowance is shared by enumeration, ownership checks, removal, absence confirmation and local helper settlement; it is not renewed per resource and has no TOML setting. It neither consumes the admitted run's `timeout_seconds` nor extends an earlier run's cleanup budget or takes over an active continuation. Other requests' `admission_timeout_seconds` continue to elapse while reconciliation holds the mutex. For an attributable container and snapshot belonging to the same old run, confirm container absence before deleting the snapshot. If removal or confirmation fails, retain the associated snapshot, emit explicit diagnostics and continue serving or dispatching. A snapshot-only failure is likewise diagnostic, not a dispatch veto. Do not rewrite prior reports.

If a reconciliation helper is still unsettled at cutoff, keep its original owner and continuation in a server-owned registry keyed by the exact resource identities involved (including the associated snapshot when relevant). Publish that retention before releasing the reconciliation scope. The five-second cutoff ends waiting, not ownership: do not restart cleanup, renew a deadline, signal or reap outside the owner, or allow later passes to start conflicting operations on those resources. Later passes observe the existing owner and skip and diagnose pending identities; after verified settlement they may reconcile any remaining resource using fresh identity and absence checks, without retrying releases on the old owner. Unrelated dispatch may continue. On server shutdown, retain and report incomplete settlement using the existing lifecycle policy; do not claim cleanup from process exit alone. The registry is process-local: after a crash or restart the new server does not inherit helper ownership, and the old PID's absence does not prove Docker finished a removal. Under the startup admission mutex, revalidate an attributable orphan against its exact container ID and ownership label. If that container is still present, the new pass may request removal of that exact ID within its own reconciliation allowance. Independently confirm absence before deleting any associated snapshot. On failure or uncertainty, preserve the snapshot, diagnose, and continue. This is resource reconciliation, not replay of the old request or configured command.

Live-run finalization uses the same single `shutil.rmtree` call on the verified snapshot root, not a separate recursive walker. Preserve the applicable container absence, helper settlement, and retention checks. Where a live cleanup deadline applies, use the original remaining allowance and check it immediately before calling `rmtree`. Do not start an expired removal or interrupt a removal already in progress. If the call returns after cutoff, diagnose the overrun without renewing the budget. Diagnose removal failures, including `RecursionError`, and continue independent finalization and result publication. A failed removal does not count as deletion and does not authorize retiring an existing `snapshot-owner.json`; retain any remaining snapshot contents without rollback or a retry in the same finalization. Do not delete the results directory, logs, or report as part of snapshot removal.

## Client timeouts and manual acceptance

Keep `tools/call` synchronous. A short connect timeout is appropriate for host loopback. Where separately configurable, set the HTTP read timeout above the maximum interval without response data. Set the MCP request timeout and any outer agent deadline above the full server budget for mutex waiting, preparation, execution, cleanup and publication, with margin. **Waiting for the mutex alone can exhaust the client's result deadline**, even when the test command fits the execution budget. Initial progress does not extend a hard deadline; a client that rearms its request timer on progress can still time out during later silence. If a client cannot accommodate that budget, long runs are not supported with that client under this contract. A timeout does not prove that accepted work stopped; do not automatically retry. SSE heartbeats, a stdio proxy and asynchronous job handles are outside this change.

```mermaid
sequenceDiagram
    participant A as Agent MCP client
    participant F as Host Footman
    participant T as Test container
    A->>F: tools/call run_privileged_command
    Note over A,F: Connect timeout ends after connection setup.<br/>Read timeout and call deadline still apply.
    F->>T: Run operator-configured command
    alt Client remains connected
        T-->>F: Command outcome
        F->>F: Publish settled or unresolved outcome at cleanup cutoff or earlier
        F-->>A: MCP tool result
        Note over F: If removal of the launched container is unconfirmed, admission stays closed after the reply.
    else Client deadline expires after container launch
        Note over A,F: Client stops waiting. No automatic retry.
        T-->>F: Command outcome or server-side timeout
        F->>F: Continue cleanup and publication within existing bounds
    end
```

This shows disconnect **after container launch**, not while waiting for admission. It does not imply that HTTP timeout sends a cancellation message or that the server can reply to a client that has gone away. A command outcome and confirmed cleanup are separate observations; unsuccessful or unresolved cleanup remains explicit. No interim heartbeat is required by this design.

Verify long waits once in shared-host phase validation with the actual agent MCP client. Record its ordinary finite MCP request timeout as the comparison baseline and configure a larger timeout for the measured run. Use an operator-controlled command that fits the configured client and server budgets but leaves a measured interval from the last matching progress notification to the final tool result longer than the ordinary MCP request timeout. This demonstrates completion with the enlarged MCP timer; it does not measure an HTTP read timeout. Require the result and independently confirmed removal of the test container. Keep this manual scenario outside all automated pytest collection; keep short disconnect/cleanup coverage automated.

## Configure the agent's MCP client (Pi)

For built-in Pi MCP, configure the server in the agent container's `~/.pi/agent/mcp.json`, or in `.pi/mcp.json` for a trusted project. Example when the operator TOML contains `port = 8765`:

```json
{
  "mcpServers": {
    "footman": {
      "url": "http://host.docker.internal:8765/mcp",
      "exposure": "direct",
      "timeout": 4200
    }
  }
}
```

`4200` is an example in seconds, not a Footman default: calculate it from the deployed admission, preparation, execution, cleanup and publication allowances plus margin. In installed Pi 1.6.1, the default MCP request timeout is 60 seconds; direct calls request progress and display its message as an interim tool update. Pi resets its request timer on matching progress, but the single initial notification does not cover later silence. Check outer agent deadlines separately. Use `/reload` after changing configuration and `/mcp` to verify exposure; from the actual agent session call the direct tool and observe progress and final outcome separately. Source inspection establishes client capability, not deployed connectivity or delivery to model context. The long manual run remains the deployment check.

## Risks / Trade-offs

- Loopback is a reachability boundary, not caller authentication. Any client with access to host loopback can invoke the configured operation. Do not publish or proxy the endpoint beyond that boundary. Footman does not validate `Host` or `Origin` and does not provide HTTP-header-based DNS-rebinding protection. Skipping `Origin` validation is a deliberate departure from the Streamable HTTP security requirement; loopback binding does not replace it.
- HTTP disconnect and service shutdown must not bypass the existing dispatch cleanup obligations. Keep resource ownership with the host dispatch lifecycle rather than the requesting client. Verify disconnect during an accepted run that outlasts the default process stop grace but fits the existing execution and cleanup bounds: no early stop, no retry, and no renewed cleanup budget. An unresolved outcome remains explicit; disconnect is not evidence of cleanup.
