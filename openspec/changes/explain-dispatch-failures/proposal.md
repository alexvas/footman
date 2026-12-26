## Why

A startup reconciliation warning reported that a Docker query had failed or was incomplete without distinguishing nonzero exit from timeout, missing EOF, or unsettled local cleanup. Operators need the observations behind an error, even when the underlying cause is unavailable.

## What Changes

- Record the diagnostic work already present in the working tree for Docker reconciliation, dispatch, cleanup helpers, and Git snapshot capture.
- Require present and future diagnostics in these paths to name the failing operation and state the concrete observed failure rather than only reporting failure or incompleteness.
- Include bounded Docker stderr in reconciliation warnings when available, without changing resource decisions or retained result formats.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `privileged-test-dispatch`: Specify actionable operator diagnostics for helper failures, including startup reconciliation.

## Impact

Service stderr and generated failure descriptions for Docker, Git, and cleanup helpers. Existing result schemas, deadlines, cleanup authority, and dispatch semantics remain unchanged.
