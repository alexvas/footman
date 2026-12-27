## Why

Host operators currently assemble and launch a temporary Footman installation by hand, and the Pi guest setup is not documented as one repeatable workflow. Provide separate deployment and launch commands and a discoverable connection guide without changing the service or its exposure boundary.

## What Changes

- Add `scripts/deploy-footman` to build from the current working tree, including local package changes, and install into a fresh temporary host directory.
- Add `scripts/start-footman` to run that installation in the foreground using explicit operator TOML.
- Document Pi Streamable HTTP configuration for a guest reaching the host, and add a Pi-discoverable project skill that points to the guide.

## Capabilities

### New Capabilities

- `host-deployment`: Temporary host installation, explicit foreground launch, and Pi guest connection setup.

### Modified Capabilities

None.

## Impact

Operator scripts, tests, `docs/mcp.md`, and a project skill. No change to MCP schemas, service binding, authorization, staged-snapshot dispatch, acceptance-wheel provenance, or the separate host HTTP change's formal acceptance.
