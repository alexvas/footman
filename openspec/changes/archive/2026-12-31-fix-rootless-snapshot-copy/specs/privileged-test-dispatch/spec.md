# Spec Delta

## MODIFIED Requirements

### Requirement: Staged snapshot container copy
After launch and container identity/running-state inspection, the dispatcher SHALL copy the complete exported staged snapshot contents into `container_snapshot_directory` of that exact container before exec. Transfer SHALL preserve exact bytes, executable modes and actual internal symlinks without dereferencing them. It SHALL NOT transfer the workdir, `.git` or unstaged/untracked/ignored inputs. It SHALL NOT add an enclosing run-ID directory.

#### Scenario: Staged bytes copied
- **WHEN** a staged file differs from later workdir edits
- **THEN** the container receives its staged bytes at the configured snapshot destination, with the host snapshot and development state unchanged

#### Scenario: Snapshot copy path characters
- **WHEN** absolute host source or container destination paths contain spaces, colons or newlines
- **THEN** startup/per-request validation accepts those characters, archive production handles the source path literally, and copy argv preserves the destination as one argument

#### Scenario: Invalid copy source or destination
- **WHEN** a path contains NUL, is non-absolute, or the host source's canonical identity cannot be resolved/validated under snapshot ownership
- **THEN** validation fails with the specific cause; later filesystem/Docker errors retain their actual diagnostics

### Requirement: Fresh copy destination and transfer failure
The dispatcher SHALL run literal `docker exec -u root <id> mkdir -- <destination>`, then, only on success, stream a tar archive of the verified snapshot contents into `docker cp - <id>:<destination>/`. Existing destination, missing parent or failed/partial copy SHALL prevent command execution and retain the ID for cleanup without retry. Preparation/copy argv, status and diagnostics SHALL form infrastructure-summary records in `result.json`.

#### Scenario: Missing parent or preexisting destination
- **WHEN** the destination's parent is missing or the destination already exists
- **THEN** `mkdir` fails, snapshot copying and the configured command do not start, and dispatch reports failure with applicable container cleanup

#### Scenario: Partial snapshot transfer
- **WHEN** copying fails after creating some container files, including when archive production fails but Docker exits zero
- **THEN** the configured command does not run, transfer failure is reported separately, and the attributable container remains subject to cleanup

#### Scenario: Transfer completion and deadline
- **WHEN** archive production and Docker extraction run under the dispatch execution deadline
- **THEN** dispatch starts the configured command only after successful production, complete delivery with stdin EOF, and successful Docker extraction
- **AND** any transfer error, deadline expiry or interruption prevents command execution; the report distinguishes failed archive production or delivery from a Docker failure and never reports an unobserved exit status as zero

### Requirement: Copied source permissions
The transfer SHALL explicitly set copied entries to numeric container UID/GID `0:0` without altering host source ownership. Operator documentation and the annotated TOML SHALL explain root-owned destination creation and copied ownership. The operator SHALL arrange traversal/read/execute access and command-required write permissions for a non-root configured user. Footman SHALL preserve the configured identity and report access failures through the applicable operation status.

#### Scenario: Non-root configured execution
- **WHEN** the operator configures a non-root user
- **THEN** instructions explain the required permissions for the copied tree and any operator-supplied permission step, without assuming root ownership alone prohibits execution or automatically provisioning ownership

#### Scenario: Unmapped source ownership
- **WHEN** the snapshot is owned by a host UID/GID that is not mapped as an internal UID/GID in the receiving rootless container
- **THEN** the destination receives its contents with ownership `0:0`, with bytes, executable modes and symlinks preserved and source ownership unchanged
