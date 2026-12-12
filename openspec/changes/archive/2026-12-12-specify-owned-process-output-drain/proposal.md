# Proposal

## Why

A child can exit before the process owner has finished reading its pipes or delivering queued output. Specify the bounded drain behavior so a later refactor cannot mistake process exit for complete output collection.

## What Changes

- Record the already implemented post-exit drain guarantee for stages that wait for the child with `drain=True`.
- Keep the original deadline, explicit stream outcomes and bounded capture behavior. Do not change stdin, process ownership, default stop policy, or HTTP shutdown.

## Capabilities

### New Capabilities

- `process-lifecycle`: Bounded child-process shutdown and output collection; initially limited to post-exit draining.

### Modified Capabilities

None.

## Impact

The contract covers `src/footman/process.py`, `tests/test_process_stop_policy.py`, and `docs/process-lifecycle.md`. No API or dependency changes are proposed. The implementation and regressions already exist in the candidate; this change records and verifies their contract independently of MCP.
