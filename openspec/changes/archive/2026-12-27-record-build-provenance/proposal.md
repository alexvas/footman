# Proposal

## Why

Operators need to identify the source revision and package version of installed Footman without access to its original checkout. The standard build forms a wheel from an intermediate source distribution, so provenance observed in a Git checkout must survive that step.

## What Changes

- Include `build-info.json` in every distributable Footman wheel, with the wheel's package version, the full Git commit object ID of `HEAD` when known, and an optional `working-tree` marker for observed local changes.
- Carry the source record through the source distribution (`sdist`), so building its wheel does not lose the original checkout information.
- Use `commit: "unknown"` when provenance cannot be established, rather than failing a build just because Git metadata is unavailable.
- Expose the installed record through `footman --build-info` without requiring configuration, a source checkout, or a running service.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `host-deployment`: Extend the capability introduced by `add-host-deployment-scripts` with inspectable build provenance. Sync that baseline capability before syncing this follow-up.
- `privileged-test-dispatch`: Replace the direct backend declaration in the exact reviewed acceptance build profile with the pinned-Hatchling provenance adapter across all three independent validators. Preserve the rest of the static profile and fail-closed attribution rules.

## Impact

Affects standard and deployment packaging, the accepted build profile, and the Footman CLI. Deployment still builds on-disk source; provenance is not a frozen snapshot or a reproducibility guarantee. Does not include patches or live-run evidence, change MCP behavior, or satisfy task 5.6.
