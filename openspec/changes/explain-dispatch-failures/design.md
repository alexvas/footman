## Context

The working-tree patch replaces a generic startup reconciliation warning with the Docker query filter, observed process and stream conditions, and a bounded stderr tail. It also adds return codes and incomplete-observation details to Docker dispatch, cleanup helper, and Git errors. A real subprocess regression exercises the warning with nonzero exit and multiline stderr; launcher fault tests distinguish timeout, incomplete lifecycle, and aborted streams. The original host warning does not establish the cause of that historical failure.

## Goals / Non-Goals

**Goals:** Make observed helper failures distinguishable in operator-facing messages and keep that expectation testable for new failure paths.

**Non-Goals:** Change recovery policy, helper ownership, deadlines, result schemas, or what counts as successful cleanup. Do not require raw helper output in client-facing errors.

## Operator-facing interfaces

```text
footman --config <operator.toml>
  Rejected reconciliation query -> warning on service stderr:
    query identity + observed failure conditions + available bounded Docker stderr
  Startup/listening and shutdown follow existing rules.

run_privileged_command([phase])
  Dispatch or cleanup helper failure -> existing unsuccessful result and
    retained diagnostics: operation + concrete observed failure or evidence
    reference. Result schema, status semantics and file locations unchanged.

SnapshotReservation.capture(repository)
  Rejected Git operation -> existing failure channel, with Git subcommand
    and observed failure where reporting a helper error; no successful tree.
```

These are semantic fields, not fixed wording. A timeout and a stream abort can both be true; a completed local helper is not proof of external cleanup. Show a negative process return code as the corresponding signal or unambiguously label it as the raw return code; never invent an exit code for a missing status.

## Decisions

- Report the failed operation and observations already available at the decision point: code or signal, timeout, lifecycle/cleanup completeness, and affected stream outcomes. Keep typed failure and interruption precedence. An unknown condition remains unknown.
- Keep reconciliation stderr bounded, labeled, and escaped onto a single physical log line. The current patch uses a 1024-byte generic process tail; before acceptance, use a reconciliation-owned excerpt of the first 1024 observed stderr bytes from the existing stream callback with `capture_limit=0`. Keep draining after the bound and do not conflate excerpt truncation with a stream that failed to reach EOF. Preserve parsing of the full stdout ID stream and never print it as part of the excerpt. Include query identity and available stderr on parser rejection and on ordinary lifecycle failures from streaming or final cleanup, not just on nonzero exits. Preserve the parser or lifecycle error as the cause and propagate interruptions without wrapping them. Before a Docker query starts, ordinary launch errors still identify the actual query filter and preserve the launch cause. Do not invent a process status or stderr excerpt. This avoids extending generic buffered capture and preserves the main spec's streaming contract for retained infrastructure excerpts. Do not change the retained result excerpt format or selection.
- Name the operation directly in newly generated dispatch and cleanup failure messages. Attribute an existing authoritative exception through its named result record rather than wrapping or mutating it. Startup attribution is in `result.json` under `startup`; other dispatch operations have named entries under `infrastructure_operations`. The existing `failure.message_base64` holds the bounded message; accompanying status and stream fields are separate observations. A named record does not substitute for operation identity in a newly generated generic error. In `verify-ownership`, distinguish an unsuccessful listing process from a successful complete listing that does not prove the exact launched identity. Neither result authorizes attribution, ownership publication as verified, or removal of an unverified container.
- Orphan recovery has no new run manifest. Its warning must report the cleanup helper and observed return code at the point the primary error is selected, not only in a later branch or a dispatch record. Preserve that primary error over ordinary release failures and keep independent confirmation observable even if Docker reports removal failure after removing the container.
- Git failures must carry the subcommand on mandatory operations, including timeout, incomplete stream collection, and an independently incomplete process lifecycle. Attribute the latter without replacing the existing retained cleanup continuation or changing exception precedence. Keep status-based opt-outs for existing optional probes and propagate typed process-control interruptions unchanged.

## Risks / Trade-offs

- A bounded excerpt may omit useful text and may contain sensitive Docker diagnostics. Label its bounds and document restricted access to host stderr; do not claim redaction or expand stderr exposure to MCP clients.
- More specific errors must not imply a root cause when only a status or incomplete observation is known, or hide an independent cleanup failure. Preserve the existing authority and retention behavior.
