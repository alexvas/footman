# Proposal

## Why

The staged snapshot is copied as container `0:0` and includes directories with mode `0700`. Tests running as container root can use it, but a configured non-root user may be unable even to traverse it, let alone edit source files or create build artifacts.

## What Changes

- Keep the normalized root-owned transfer introduced by `fix-rootless-snapshot-copy`. After a successful transfer, prepare the disposable in-container tree for the configured non-root execution identity, including the destination directory itself.
- Accept an integer UID in the existing `user` setting alongside Docker user strings, so operators can request a numeric identity directly without losing named users or group overrides.
- Preserve the configured Docker exec identity, staged bytes, mode bits, symlinks and the original host export. Leave root executions on the root-owned tree.
- Attribute identity or ownership preparation failures separately, refuse configured execution on failure, and use the existing deadline and exact-container cleanup path.
- Document the image prerequisites and verify real read/write behavior under a mapped non-root user, not just archive ownership or a successful copy status.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `privileged-test-dispatch`: Prepare a writable staged tree for non-root configured commands without changing the rootless transfer contract or host snapshot ownership.

## Impact

This is a follow-up to `fix-rootless-snapshot-copy` and assumes its streamed-copy and cleanup contract. Reconcile the shared `Copied source permissions` requirement after the prerequisite delta is incorporated; do not overwrite it with the obsolete local-path copy contract. Changes will affect container preparation, infrastructure diagnostics, operator documentation and host acceptance coverage. The existing TOML `user` key gains an integer form. No new TOML key, MCP tool parameter, host ownership change, daemon/image modification, host UID mapping, or cache/venv capture is proposed. Existing non-root deployments with their own permission preparation need to review the new ownership contract and image prerequisites; unrelated rootless-copy P3 and Pi HTTP P5 evidence are not substitutes for this acceptance.
