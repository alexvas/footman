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

- Serve only MCP Streamable HTTP on an operator-selected port on `127.0.0.1`. A bind failure ends startup; there is no transport or address fallback. Update the capability purpose and operator documentation to describe HTTP and the client migration.
- Reuse one tool contract and dispatch path. Only the optional `phase` label crosses the MCP boundary; the host keeps command, image, and configuration authority. The host Docker daemon starts the test container, not the agent.
- **Executable protocol verification:** Replace the stdio-specific test adapter with real SDK client sessions over loopback HTTP to the launched server in both development and installed-wheel contexts. Preserve executable provenance, separately retained diagnostics, bounded teardown, and sole test-child ownership. Retire only stdio-specific coverage; preserve transport-independent startup, publication, disconnect, and cleanup checks.
- **Shared-host acceptance:** Exercise a real HTTP MCP client inside the intended agent container through its deployed access to host loopback. Correlate the returned outcome with the host's retained result and a distinct test-container identity, and confirm removal. Executable protocol verification on the host does not prove this topology works.

## Interfaces and lifecycle

```text
Operator CLI:          footman --config <config.toml> --port <port>
Agent MCP URL:         http://host.docker.internal:<port>/mcp
MCP tool:              run_privileged_command({"phase"?: string})
Result:                MCP tools/call result with structuredContent (below)
```

If supplied, `phase` must fully match `[a-zA-Z0-9_-]{3,20}` (3–20 ASCII characters, inclusive). It remains required only when `output_dir` uses `{phase}`. Invalid or missing required values are rejected before result reservation, progress, or Docker activity. This tightens the old label-length contract; the label still only organizes output.

The operator approved the CLI spelling and `/mcp` endpoint path. The port is an integer in the range 1–65535. No host/address selector or implicit port fallback is needed. A successful socket connection alone is not readiness: use SDK initialization and discovery against the configured URL. Report startup failures through diagnostics, not through a fallback listener.

Use the pinned SDK's Streamable HTTP integration around the existing low-level MCP server. Keep endpoint/session ownership in the service lifetime and dispatch ownership with the accepted operation, not the HTTP connection. Keep an accepted run's existing execution and cleanup budget through disconnect and shutdown; do not resubmit it. Test children remain under `OwnedProcess`; consumers of their captured diagnostics do not acquire release authority. The relocated test bootstrap's control EOF remains independent of HTTP and is not a production startup, transport, or lifetime dependency. Follow the filesystem ownership rules for any application-acquired sockets or streams; framework-managed resources must have a scoped lifecycle with no second owner.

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

The setting must be finite and strictly positive. Make omission preserve startup of existing configurations by applying the approved finite default. It does not change the execution or cleanup allowances.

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

For built-in Pi MCP, configure the server in the agent container's `~/.pi/agent/mcp.json`, or in `.pi/mcp.json` for a trusted project. Example for a host reachable on loopback port 8765:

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
