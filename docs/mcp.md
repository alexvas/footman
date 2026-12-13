# MCP client setup

Install Footman in the operator's Python 3.14+ environment and prepare the
[operator-owned TOML configuration](configuration.md). The service entry point
is only:

```sh
footman --config /absolute/operator/config.toml
```

The operator starts and stops the service. Configure the client for MCP Streamable
HTTP at `http://host.docker.internal:8765/mcp` from the deployed agent container
when the operator TOML sets `port = 8765`.
The service listens only on the host's IPv4 loopback address; deployment supplies
access to it. There is no stdio fallback, application authentication, or `Host`
or `Origin` validation. Do not publish or proxy the endpoint beyond the trusted
deployment boundary.

There are no `run` or `mcp` subcommands, general host-command tool, or request-level
configuration selector. MCP traffic does not use inherited stdio. Generated
diagnostics go to stderr.

## Tool arguments

Discover `run_privileged_command`. Its complete input schema is:

```json
{"type":"object","properties":{"phase":{"type":"string","pattern":"^[A-Za-z0-9_-]{3,20}$"}},"additionalProperties":false}
```

Call it with `{}` when the output template does not require a phase, or with
`{"phase":"review_2"}`. The phase is an organization label, not a command
selector. It changes neither argv nor execution identity. If `output_dir`
contains `{phase}`, `{}` is rejected. Supplied labels must contain 3–20 ASCII
letters, digits, underscores or hyphens. Invalid labels and extra fields are
rejected before output reservation, snapshot capture or Docker execution. All paths, image, command, user and budgets come from TOML.

## Startup versus request failure

Configuration loads and validates once before serving requests. Missing or
statically invalid TOML exits nonzero with stderr diagnostics, no protocol stdout
and no run output, snapshot, container or configured-command side effects.
Editing TOML has no effect on the running process: restart to load a new file.
A restart also refuses a newly invalid file.

A later reservation collision, disappeared/replaced storage path, invalid
container identity/running state or failed snapshot copy is instead a request
failure, with available retained evidence and applicable cleanup. It does not
reload configuration or justify retrying launch/copy automatically.

## Reading results

The structured tool result has `outcome`, nullable configured-command
`return_code`, and absolute paths for files actually created. Normal retained
runs include `stdoutPath`, `stderrPath`, `startupStdoutPath`,
`startupStderrPath` and `resultPath`. Read those exact host paths with an
appropriately authorized file reader. Command and startup streams stay separate
and byte-exact; the manifest contains infrastructure-operation observations,
including disclosed excerpt truncation, not additional helper-output path fields.
Missing or incomplete evidence is not reported as complete.

Every unsuccessful aggregate outcome has `isError: true`, including command
failure, timeout, unresolved cleanup and output persistence failure. Code zero
reports command execution only, not test sufficiency or repository readiness.
See [the result contract](results.md) and its sensitive-output retention policy.

Manifest publication errors also return `isError: true`, retaining the original
publication diagnostic, observed nullable command status and created paths. A
post-rename directory-sync failure can leave a visible `outcome: succeeded` in
`result.json` while publication remains unconfirmed and the invocation failed.
Visible bytes and command code zero do not prove durability or invocation
success. Footman neither rewrites/rolls back that manifest nor retries publication
or execution. One ordinary publication error does not terminate the service;
a subsequent independent request can succeed on the same connection.

Use a short connect timeout. Allow for preparation, execution, cleanup and
result publication in the MCP request timeout and any outer client deadline.
If configurable separately, allow for response silence in the HTTP read
timeout. Do not automatically repeat a disconnected or timed-out call: it may
already have executed, and disconnect is not evidence of cleanup. Catastrophic
process or host loss is not recoverable supervision; retained evidence can help
an operator reconcile known resources.

## Opt in to early run progress

Supply an MCP request `_meta.progressToken`, or use `progress_callback` with
Python's MCP `ClientSession.call_tool` to have the SDK request and route it.
After reserving the result directory, before Docker activity, Footman attempts
one matching `notifications/progress` with `progress: 0` and no `total`. Its
`message` is JSON with `run_id`, `utc_datetime`, and `output_dir`. Use those
fields to correlate the reserved host directory with the final `resultPath`
and retained report. The host path does not grant access to its contents.

This announcement confirms reservation only, not command start, success, or
cleanup. It is not a heartbeat, and delivery is not guaranteed. A failed send
does not stop accepted work. Calls without a token or without a successful
reservation do not get an announcement.

## Verification boundary

The Docker-free [Phase-9 suite](testing.md#phase-9-mcp-transport-and-server-suite)
uses the real SDK `ClientSession`, a project-owned sole-process transport,
disposable Git inputs and a Docker CLI stub. It includes a separately built,
noneditable installed-wheel client/service context. Test-only provenance and
lifecycle inputs belong to the bootstrap, never this production CLI or MCP tool.
Real Docker semantics and final host acceptance remain a separate gate.
