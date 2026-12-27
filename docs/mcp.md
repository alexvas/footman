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
diagnostics go to stderr. Every emitted service log record starts with its
ISO 8601 UTC creation timestamp (`Z`), followed by `footman:`, the level and
message. Multiline records carry the timestamp only on the first line. Direct
stderr writes outside logging, retained subprocess streams and MCP messages do
not receive this timestamp.

## Deploy from a host checkout

On the host, put Python 3.14 (`python3.14`, with `venv` and pip) on `PATH`.
From the checkout run:

```sh
deployment=$(scripts/deploy-footman)
```

The script builds a wheel from its own checkout as it exists on disk, including
unstaged package changes, and installs it into a private virtual environment
under `${TMPDIR:-/tmp}`. Keep the source stable during the build. The build and
install need their dependencies from your configured package index or local
wheel source. Diagnostics go to stderr; only a successful deployment prints
an absolute path on stdout. It does not launch the service or replace an earlier
installation. On a build or install failure, or a controlled interruption such
as Ctrl-C, it attempts to remove only the directory for that invocation. An
uncatchable termination may leave that directory behind. Temporary storage may
be reclaimed by the host; deploy again if
needed. Remove an installation only after stopping any service using it.

The installed wheel records its package version and best-effort source
provenance in `footman/build-info.json`. A `working-tree` marker means that the
build observed local changes; the recorded commit is their base revision, not
a snapshot of the installed bytes. An `unknown` commit means the build could not
establish provenance and does not prevent deployment. Standard `uv build`
retains the same source record through its intermediate source distribution,
so rebuilding an sdist does not need the original checkout. The version always
comes from the resulting wheel's own metadata.

Inspect the selected installation without loading configuration or starting
Footman:

```sh
"$deployment/venv/bin/footman" --build-info
```

The same installation's Python also supports `-m footman --build-info`. A valid
record is printed as one JSON object, even when its `commit` is `unknown`.
A missing or invalid installed record produces a diagnostic rather than a
checkout lookup. Do not combine `--build-info` with `--config`.

## Start and stop on the host

Pass the successful deployment directory and your operator TOML explicitly:

```sh
scripts/start-footman "$deployment" /path/to/operator.toml
```

The selected installation runs in the foreground on IPv4 loopback at the port
in the TOML. Its diagnostics, exit status and signals are preserved. The script
does not rebuild, modify the TOML, or substitute another installation. Stop it
with Ctrl-C. To roll back, stop the current service, then use the same command
with the retained prior deployment and the operator TOML.

## Connect Pi from a guest

Use this example only over an existing trusted route from the guest to the host
service. Footman listens on `127.0.0.1:<operator TOML port>` on the host;
it does not bind to the guest address or provide HTTP authentication. Do not
broaden the bind or expose the service publicly to make discovery work.

On the guest, merge the `footman` entry into `mcpServers` in
`~/.pi/agent/mcp.json`, preserving other entries:

```json
{
  "mcpServers": {
    "footman": {
      "url": "http://10.0.2.2:8765/mcp"
    }
  }
}
```

Replace `8765` with the actual port from the operator TOML. `10.0.2.2`
is the example guest-to-host address, not a host bind address. The
`http://host.docker.internal:8765/mcp` example above is for the deployed agent
container, not a fallback for this guest route.

With Footman running on the host, run `pi mcp list` in the guest. Check that
`footman` is connected and lists `run_privileged_command`, without invoking it.
If discovery fails, check the configured port, the foreground service's stderr,
and the existing trusted route. Discovery does not authorize dispatch.

If a Docker reconciliation listing fails, the service warning identifies the
query filter and reports what was observed. When available, it includes an
escaped excerpt of the first 1024 stderr bytes, not the complete helper output.
The excerpt is not redacted and may contain sensitive information. Restrict
access to service stderr and limit its retention; the excerpt is not sent to
MCP clients.

Pi's optional `timeout` is in seconds per request. Progress notifications reset
that timer. Choose a timeout for the expected work and gaps between progress
notifications; increasing it does not fix an unreachable listener.

## Accepted-call logs

A successfully reserved MCP call emits a `call_started` INFO record before
progress, admission, or dispatch. Its JSON message contains the reserved run
ID, the phase (or `null`), and the full configured command argument array.
Arguments are deliberately **not redacted**. Avoid passing secrets in argv,
restrict access to service stderr, and limit its retention accordingly.

When server-side processing returns or unwinds under Footman's control,
`call_finished` uses the same run ID and reports monotonic elapsed seconds, the
observed outcome, the command return code (or `null`), and the observed cleanup
state (or `null` when unavailable). Unresolved cleanup is not settled cleanup.
A refused call that never reserved output emits neither event. Abrupt process
termination may leave a start without a finish; it proves neither the call's
outcome nor cleanup. These records do not measure client receipt. For Pi timing,
use the last matching progress notification and final tool result observed by
Pi, not the server timestamps.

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

## Admission and recovery

Only one accepted run dispatches at a time across HTTP sessions. The optional
`admission_timeout_seconds` setting defaults to 300 seconds. Budget the client
result timeout for admission waiting, execution, cleanup and publication. A run
that exhausts its admission allowance returns `admission_timed_out` with a null
return code; it creates no snapshot and submits no Docker work. Do not retry
automatically after a timeout or disconnect.

Run one Footman server per host. Footman requires valid `/etc/machine-id` and
`/proc/sys/kernel/random/boot_id` values at startup. Let Footman alone manage its
snapshot root, and never recreate a directory at a retired run path; only under
those conditions does reconciliation guarantee it will not delete a replacement.

Keep the same local Docker daemon and data store for launch, presence checks and
removal, including after Footman restarts. Restarting Docker with its store
preserved is supported. Before switching daemons or replacing the store, stop
accepting new runs and finish cleanup on the original daemon and store. If the
original store is no longer available, keep Footman stopped for the affected
deployment and preserve the snapshots and ownership records for manual resolution.
An unchanged socket path or an empty query does not establish store continuity.

## Verification boundary

The Docker-free [Phase-9 suite](testing.md#phase-9-mcp-transport-and-server-suite)
uses the real SDK `ClientSession`, a project-owned sole-process transport,
disposable Git inputs and a Docker CLI stub. It includes a separately built,
noneditable installed-wheel client/service context. Test-only provenance and
lifecycle inputs belong to the bootstrap, never this production CLI or MCP tool.
Real Docker semantics and final host acceptance remain a separate gate.
