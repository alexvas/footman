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
    S --> C[Run configured command]
    C --> K[Observe cleanup within existing bounds]
    K -->|Cleanup unresolved at cutoff| B[Publish unresolved-resource report without awaiting settlement]
    B --> H[Keep mutex with existing cleanup owner and continuation]
    K -->|Cleanup settled| O[Publish outcome]
    O --> U[Release mutex]
    H -->|Cleanup later confirmed| U
```

The diagram expands the admitted execution path and the two admission outcomes. Validation or reservation failure stops before the mutex. An admitted failure still follows the applicable cleanup and publication paths; the publication node includes reporting publication failure, not just successful writes. If removal cannot be confirmed by the cleanup cutoff, publish the unresolved-resource report within the existing bounds and make the result available to the first caller without waiting for later cleanup settlement. Publication can finish while admission remains closed. Later cleanup confirmation permits release after the publication attempt has finished; it does not rewrite the report. Neither result delivery nor client disconnect controls mutex release. The unresolved branch does not renew the cleanup budget.

The operator sets the admission wait budget with the optional top-level TOML key `admission_timeout_seconds`, alongside `timeout_seconds` and `cleanup_grace_seconds`. Approved default:

```toml
admission_timeout_seconds = 300
```

The setting must be finite and strictly positive. Omitting `admission_timeout_seconds` applies the approved 300-second default to otherwise valid configurations that supply the required `port`. This default does not allow pre-change configurations to start unchanged. It does not change the execution or cleanup allowances.

Progress announces a reserved run, not admission to Docker or a published result. Start the admission budget when waiting begins; it is not part of the execution budget and is not renewed. If it expires, do not capture a snapshot or invoke Docker for that run; publish an admission-timeout outcome with `return_code: null` in the reserved directory. Do not release the mutex while cleanup of an admitted run is unresolved: retain the active cleanup owner and continuation, and let waiters reach their own deadlines. Client disconnect does not release the mutex, cancel a queued wait, or replay accepted work. Reservation and early progress do not guarantee a launch: if admission stays closed through a disconnected waiter’s original deadline, retain its `admission_timed_out` report without snapshot capture or Docker activity, and do not dispatch it when admission later reopens.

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
        Note over F: If cleanup is unresolved, admission stays closed after the reply.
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
