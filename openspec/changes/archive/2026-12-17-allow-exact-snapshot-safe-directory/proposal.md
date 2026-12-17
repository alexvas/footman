## Why

Snapshot capture deliberately isolates Git from user configuration. This also discards an operator's explicit `safe.directory` entry for a shared checkout, so Git may reject the configured repository as having dubious ownership.

## What Changes

- Honor an effective, exact global `safe.directory` entry for the canonical configured repository when running snapshot Git commands.
- Keep other Git configuration isolated. Do not carry over wildcard or directory-wide exceptions, and preserve Git's normal ownership check without an exact match.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `privileged-test-dispatch`: Preserve narrowly scoped operator Git trust during staged snapshot capture and export.

## Impact

Affects the host snapshot Git adapter, its tests and operator guidance. No TOML, MCP, deployment, or acceptance-builder changes. This does not grant filesystem permissions.
