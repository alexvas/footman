## Why

Operators should not have to choose a host storage path for routine staged snapshots. An explicit path is still useful when debugging failures or when temporary storage is unsuitable.

## What Changes

- Make `snapshot_directory` optional in version 1 TOML. With no override, use one private application-owned temporary directory directly under `/tmp`, independent of the installation directory.
- Keep per-run snapshot cleanup and attempt to remove the temporary root at orderly application shutdown. Preserve the existing safety rule for unresolved runs: shutdown is not permission to delete snapshots whose container cleanup is unconfirmed.
- Preserve existing behavior for explicitly configured roots. Document that a crash can leave temporary data behind and that `/tmp` is not durable diagnostic storage.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `privileged-test-dispatch`: Optional snapshot storage with application-scoped temporary ownership and shutdown cleanup.

## Impact

Configuration and effective identity, server startup/shutdown, snapshot reservation and output containment, retained manifests and reconciliation, and operator examples. No launcher argument or MCP schema change.
