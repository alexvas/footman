# filesystem-descriptor-operations Specification

## Purpose

Provide one injectable, domain-neutral filesystem operation boundary with explicit borrowed-descriptor semantics, predictable POSIX delegation and stable ownership/error behavior for all callers.

## Requirements

### Requirement: Existing descriptor-operation compatibility
DescriptorOps and PosixDescriptorOps SHALL preserve the existing openat, close, fstat, fchmod, mkdirat, statat, listdir, unlinkat and rmdirat signatures and behavior. Adapter construction SHALL acquire no descriptors or streams. Extending the interface SHALL NOT introduce domain policy or implicit release authority.

#### Scenario: Existing callers and adapters
- **WHEN** an existing caller uses a previously supported operation
- **THEN** its parameter/default/return/error semantics remain unchanged, synthetic adapters never delegate artificial descriptors to POSIX, and inherited/delegating adapters preserve their recorded failure and release behavior

### Requirement: Borrowed-descriptor byte I/O
`DescriptorOps` and `PosixDescriptorOps` SHALL expose:

```python
def read(self, fd: int, count: int) -> bytes: ...
def write(self, fd: int, data: bytes | bytearray | memoryview) -> int: ...
def fsync(self, fd: int) -> None: ...
```

Parameters SHALL be positional-or-keyword without defaults. Each call SHALL borrow the descriptor without acquisition, flag changes or release.

#### Scenario: Reads and writes preserve OS progress
- **WHEN** a caller reads bytes or writes a supported buffer
- **THEN** the POSIX adapter makes exactly one dynamic os.read or os.write call, forwards the supplied buffer without copying, and returns the actual bytes/count, including EOF and partial progress, without completing a loop or retrying

#### Scenario: Explicit synchronization
- **WHEN** a caller requests fsync on a file or directory descriptor
- **THEN** the adapter makes exactly one dynamic os.fsync call and returns its result without adding synchronization order, rollback or cleanup policy

### Requirement: Descriptor-relative replacement and link observation
`DescriptorOps` and `PosixDescriptorOps` SHALL expose:

```python
def replaceat(
    self, src_directory_fd: int | None, src_name: str,
    dst_directory_fd: int | None, dst_name: str,
) -> None: ...
def readlinkat(self, directory_fd: int | None, name: str) -> str: ...
```

Parameters SHALL be positional-or-keyword without defaults. These operations SHALL preserve underlying OS path semantics without adding authorization.

#### Scenario: Replacement delegates directory operands
- **WHEN** replaceat is called
- **THEN** exactly one dynamic os.replace receives src_name and dst_name plus src_dir_fd=src_directory_fd and dst_dir_fd=dst_directory_fd; None and absolute names retain OS semantics, and caller policy remains responsible for validated child names, held directory capabilities and mutation authority

#### Scenario: Link target is observed without normalization
- **WHEN** readlinkat receives a string name and optional directory descriptor
- **THEN** exactly one dynamic call below returns the observed string target without normalization or following the target; `None` supports absolute-path observations such as a known procfs descriptor path:

  ```python
  os.readlink(name, dir_fd=directory_fd)
  ```

### Requirement: Raw errors and sole release authority
The POSIX adapter SHALL propagate the original OS exception object, subclass, errno and chaining without wrapping, suppression or retry. Its methods SHALL NOT add timeout envelopes, hashing, path-selection policy or automatic cleanup. Existing filesystem owners SHALL remain the sole descriptor release authorities; invoking close through an owner SHALL NOT create another owner.

#### Scenario: Failure or interruption
- **WHEN** an external operation raises OSError, InterruptedError, BlockingIOError or another interruption
- **THEN** the same failure propagates after one attempt, no suffix or operation is replayed, no borrowed descriptor is closed automatically, and complete-I/O loops and failure precedence remain with the caller and its existing owners

#### Scenario: Public file-publication round trip
- **WHEN** a caller writes and fsyncs a temporary file, replaces its destination relative to held directory descriptors, fsyncs the directory and reads the destination back
- **THEN** independently supplied bytes and link targets are observed unchanged through this operation boundary, while the caller supplies complete-I/O loops, ordering and once-only independent owner cleanup

<!-- Informative illustration: acceptance tooling as an example caller, not a filesystem interface requirement. -->

```mermaid
flowchart LR
    Tooling --> Inputs["AcceptanceInputs"]
    Core["_Core"] --> Inputs
    Inputs --> Ops["Selected DescriptorOps"]
    Tooling --> ToolCommands["Existing Tooling command lifecycle"]
    Core --> CoreCommands["Existing orchestrator command lifecycle"]
```

Only read, prediction and inventory logic is shared. `AcceptanceInputs` acquires nothing at construction and does not own either command lifecycle. The adapter does not confer access or cleanup authority: foreign-owner access remains limited to reviewed path roles, and permissions still apply.
