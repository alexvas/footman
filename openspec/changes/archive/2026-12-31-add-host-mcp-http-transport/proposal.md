# Proposal

## Why

An agent running in a container needs to call Footman on the host without owning the host process's stdio pipes or getting access to Docker. Footman must still run the operator-configured test command in a separate container.

## What Changes

- **BREAKING:** Replace stdio MCP with Streamable HTTP as the sole transport. Bind only to host IPv4 loopback on the port required in the operator-owned TOML (no CLI override), without application authentication.
- **BREAKING:** Restrict `phase`, when supplied, to a full match of `[a-zA-Z0-9_-]{3,20}`. Previously accepted labels shorter than 3 or longer than 20 characters now fail validation.
- Send one early progress notification for calls that request it, after reserving the result directory and before waiting for admission. It identifies the reserved run, not command execution or result publication.
- Serialize dispatch across all sessions and phases in one Footman process. The optional top-level `admission_timeout_seconds` defaults to 300 seconds. A valid call can return `admission_timed_out` without capturing a snapshot or executing the command.
- Under a one-server-per-host deployment, reconcile attributable orphaned containers and leftover snapshots at startup and before admitted dispatch, with explicit diagnostics if reconciliation cannot finish.
- Keep `run_privileged_command` and operator control of the configured command. Move executable protocol verification to real HTTP, preserving acceptance coverage and evidence attribution.
- Verify a request from inside the agent container through the host endpoint, including execution and cleanup of a distinct test container.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `privileged-test-dispatch`: Add host-loopback HTTP access and end-to-end container-to-host verification without expanding the tool's authority.

## Impact

Footman startup, MCP transport, operator documentation, and acceptance coverage. The HTTP runtime adds pinned `starlette==1.10.0` and `uvicorn==0.54.0` dependencies and updates the lockfile; fresh acceptance installs require package-index access for the pinned closure. Existing stdio clients must migrate to HTTP, and existing configurations must add `port`. The tool does not gain authority to select the command or Docker configuration.
