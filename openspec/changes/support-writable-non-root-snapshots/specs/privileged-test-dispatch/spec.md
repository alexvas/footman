# Spec Delta

## ADDED Requirements

### Requirement: Configured Docker execution identity
The existing `footman.toml` `user` field SHALL accept a TOML integer UID or a Docker user string and default to `"root"` when omitted. A standalone string is numeric only if it consists entirely of ASCII decimal digits. Standalone numeric UIDs SHALL be in the inclusive range 0–2147483647. Existing named-user and `user:group` forms SHALL remain supported.

#### Scenario: Numeric UID configuration
- **WHEN** the operator supplies a valid TOML integer UID or a standalone ASCII decimal string within range
- **THEN** every identity probe and configured command uses the same Docker `-u` argument, rendered as unsigned ASCII decimal for an integer and preserved verbatim for a string
- **AND** an explicit numeric UID zero bypasses identity probes and ownership preparation, while the name `"root"` requires an effective UID probe

#### Scenario: Named identity or group override
- **WHEN** the operator supplies an existing named user or a Docker `user:group` string
- **THEN** Footman retains the original string for Docker, including the group override, and does not interpret Unicode digits as a numeric UID or use an ambiguous or malformed token for the numeric-zero bypass

#### Scenario: Invalid numeric value or TOML type
- **WHEN** `user` is a negative TOML integer, a standalone numeric UID above the supported limit, a boolean, a float or another unsupported TOML type
- **THEN** configuration loading rejects the value before any Docker invocation

## MODIFIED Requirements

### Requirement: Configured container execution
The dispatcher SHALL execute only after launch validation, snapshot copying and required identity and ownership preparation succeed or an applicable root bypass satisfies the preparation gate. It SHALL execute in the new container as the configured user, with the normalized in-container cwd confined to the snapshot destination, never a host snapshot path. It SHALL use literal argv, closed stdin and no TTY, without inferring test organization, adding filters or provisioning identities.

#### Scenario: Configured execution
- **WHEN** launch validation and snapshot copying succeed and the required identity resolution and ownership preparation have succeeded or been bypassed under the applicable root rules
- **THEN** execution uses the returned container ID, configured user, copied staged snapshot and exact command argv

#### Scenario: Non-root preparation gate
- **WHEN** copy succeeds and the effective execution UID is nonzero
- **THEN** the command starts only after effective GID resolution and ownership preparation of the container copy both succeed

#### Scenario: Root preparation bypass
- **WHEN** the effective UID resolves to zero after successful copy, or the configuration explicitly supplies an applicable numeric UID-zero identity
- **THEN** execution does not require GID resolution or ownership preparation
- **AND** only the explicit numeric UID-zero form also bypasses UID resolution

#### Scenario: Required preparation cannot complete
- **WHEN** required identity resolution or ownership preparation fails, expires or is interrupted
- **THEN** the configured command does not start

#### Scenario: Container working directory
- **WHEN** configured execution proceeds with snapshot destination `/workspace` and configured relative working directory `subdir`
- **THEN** execution uses `/workspace/subdir`, not the host snapshot path; `.` uses `/workspace`

#### Scenario: Missing execution prerequisite
- **WHEN** the container, user, working directory or executable is unavailable
- **THEN** the run reports an execution/dispatch failure rather than a successful command

### Requirement: Copied source permissions
The transfer SHALL set copied entries to numeric container UID/GID `0:0` without changing host source ownership. After successful copy and before running a configured command with nonzero effective UID, Footman SHALL assign the container destination and every copied entry to the effective UID/GID of that command, without following symlinks or changing bytes, modes or link targets. Root execution SHALL leave the copy root-owned.

#### Scenario: Non-root configured execution
- **WHEN** the configured Docker execution identity resolves to a nonzero effective UID and its effective GID in the receiving container, and the image provides the documented prerequisites
- **THEN** the destination directory and its copied directories, regular files and symlinks have that numeric ownership before the command begins
- **AND** the command runs with the unchanged configured Docker identity and can traverse the copied `0700` directories, read and modify copied regular files and create new entries in those directories under the preserved modes

#### Scenario: Root configured execution
- **WHEN** the configured Docker execution identity has effective UID zero
- **THEN** the command runs with its unchanged configured identity on the root-owned copy, without a recursive ownership change

#### Scenario: Unmapped source ownership
- **WHEN** the host snapshot UID/GID is not a usable internal UID/GID in the receiving rootless container
- **THEN** transfer still produces the normalized container `0:0` copy, with staged bytes, executable modes and symlinks preserved and the host source unchanged
- **AND** any subsequent ownership preparation applies only to the in-container destination, not the host snapshot, host ID mapping or container ancestors

#### Scenario: Ownership preparation cannot complete
- **WHEN** the execution identity cannot be determined, or required ownership preparation fails, times out or is interrupted, including after a partial ownership change
- **THEN** the configured command does not begin and the applicable infrastructure operation retains the failure and actual observed status
- **AND** the already attributable container is reconciled by the existing cleanup path without an ownership retry, permission widening or fallback to running tests as root

#### Scenario: Operator-provided prerequisites
- **WHEN** an operator configures a non-root user
- **THEN** documentation identifies the image utilities and ownership authority required for preparation, and distinguishes the prepared staged tree from parent traversal, mount policy, caches or dependencies outside the copy, all of which remain operator responsibilities

### Requirement: Infrastructure diagnostic summary
`result.json` SHALL record inspect, mkdir, cp, attempted execution UID and GID probes, attempted snapshot ownership preparation and cleanup operations in order: argv, timestamps, status/lifecycle failure and parse diagnostics. Stream summaries SHALL select the first 4096 source bytes and publish raw Base64 excerpts with observed/retained byte counts, truncation disclosure and terminal completeness. Adapters SHALL drain within operation budgets. Unavailable observations SHALL remain explicit.

#### Scenario: Non-root preparation records
- **WHEN** successful copy is followed by successful non-root ownership preparation
- **THEN** `resolve-exec-uid`, `resolve-exec-gid` and `prepare-snapshot-ownership` appear exactly once in that order, after `cp` and before cleanup records
- **AND** the configured command starts only after those operations succeed, retains its existing separate result, and is not recorded as an infrastructure operation

#### Scenario: Named-root preparation records
- **WHEN** a named execution identity is resolved to UID zero after successful copy
- **THEN** the sole new infrastructure record is `resolve-exec-uid`, after `cp` and before cleanup

#### Scenario: Numeric-root preparation bypass
- **WHEN** a successful copy is followed by execution using an explicit numeric UID-zero identity without a probe
- **THEN** none of the three preparation records appears

#### Scenario: Preparation refuses before a later operation
- **WHEN** copy is unsuccessful or preparation fails, expires or is interrupted before a later preparation helper is attempted
- **THEN** only the attempted preparation operations are recorded in order; their actual observations, including an unavailable status for an attempted launch, are retained without adding unattempted preparation records or inventing success
- **AND** the existing ownership-verification prefix when applicable and the cleanup observations retain their existing meanings and relative order

#### Scenario: Infrastructure output exceeds summary limit
- **WHEN** an infrastructure helper emits more than 4096 bytes on a stream
- **THEN** the summary discloses truncation and byte counts, preserves its bounded excerpt and completion state, and retains the five-file output contract with full command/startup streams

#### Scenario: Interrupted infrastructure observation
- **WHEN** a helper's stream or status is unavailable or incomplete
- **THEN** its record identifies the lifecycle failure/completeness and observed bytes without inventing a full-output count or successful exit status
