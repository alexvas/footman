# Proposal

## Why

A host operator needs to correlate an accepted MCP call with the command it was configured to run and with the outcome Footman produced, even when the client has disconnected. Server timestamps aid diagnosis but cannot measure when the client received progress or the final result.

## What Changes

- Add a UTC timestamp to every record emitted by the server's stderr logging handler, regardless of level.
- Emit `INFO` records on host stderr at accepted-call start and finish, correlated by run ID. The start record includes the full configured command argv as an array, without redaction or shell rendering.
- Record the server-side duration, outcome, exit code and cleanup observation at finish, distinguishing unavailable results and unresolved cleanup from success.
- Document that argv can contain secrets and that access to service logs must be restricted.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `privileged-test-dispatch`: Add an operator-facing lifecycle log contract for accepted MCP calls.

## Impact

Footman server diagnostics, HTTP integration tests and operator documentation. Depends on the HTTP run lifecycle delivered by `add-host-mcp-http-transport`; does not change MCP payloads, Docker argv, dispatch or cleanup behavior, or that change's P5 acceptance criteria.
