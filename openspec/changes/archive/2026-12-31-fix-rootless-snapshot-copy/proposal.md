# Proposal

## Why

On the target rootless Docker Engine 29.10.2, local-path `docker cp` attempts to apply the host snapshot UID/GID as unmapped container IDs and fails before dispatch. A streamed tar with numeric ownership `0:0` passed standalone tree-copy checks on both Alpine and the configured jigbox image.

## What Changes

- Stream the verified staged snapshot to the fresh container destination with explicit container-root ownership, without changing host ownership or the exported contents.
- Treat archive production and Docker extraction as one bounded transfer: report failures and never execute the configured command after incomplete transfer.
- Verify the resulting Footman build against the affected rootless daemon separately from shared-host MCP HTTP acceptance.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `privileged-test-dispatch`: Snapshot transfer protocol, explicit copied ownership, and failure handling for both archive production and extraction.

## Impact

Affects container preparation, owned subprocess stdin, infrastructure diagnostics, operator documentation and host acceptance tests. No Docker Engine patch, image modification, UID/GID remapping, configuration schema change, or MCP API change is planned.
