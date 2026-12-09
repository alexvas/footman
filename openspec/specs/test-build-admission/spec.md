# test-build-admission Specification

## Purpose

Provide bounded, session-isolated concurrency for independent test builds and provisioning while preserving original deadlines.

## Requirements

### Requirement: Session-wide bounded capacity
Each pytest invocation SHALL establish one immutable admission capacity shared by all its workers, including replacements. Capacity SHALL be bounded by the resolved worker count and the available CPU budget rounded down with a minimum of one. Unknown CPU capacity SHALL conservatively yield one slot. Separate invocations SHALL use disjoint admission namespaces.

#### Scenario: Multiple workers share a pool
- **WHEN** workers start or a worker is replaced
- **THEN** they receive the same capacity and admission namespace

#### Scenario: Automatic worker selection
- **WHEN** xdist resolves automatic or logical worker selection, including a maximum-worker cap
- **THEN** admission capacity is bounded by the final planned worker count
- **AND** replacement workers retain the original admission decision

#### Scenario: Nondistributed execution
- **WHEN** pytest runs in nondistributed mode
- **THEN** admission uses local configuration with a worker-count bound of one

#### Scenario: Restricted or unknown CPU budget
- **WHEN** CPU affinity or an effective container quota limits capacity, or available capacity cannot be established
- **THEN** the limit respects the restriction or conservatively uses one slot, with a minimum capacity of one for fractional CPU quotas

#### Scenario: Independent sessions
- **WHEN** two pytest invocations establish their admission resources
- **THEN** each invocation's slots have distinct file identities and independent capacity

### Requirement: Free-slot admission
An admission request SHALL search the session pool for any free slot. At most the configured number of requests SHALL hold admission simultaneously. When all slots are busy, a request SHALL wait only within its original deadline. Ordering among competing callers is implementation-defined.

#### Scenario: Earlier slot is busy
- **WHEN** one slot is held and another slot is free
- **THEN** another request can enter while the first slot remains held

#### Scenario: Pool is full
- **WHEN** all K slots are held and another request arrives
- **THEN** the extra request waits for release, then may enter while the number of simultaneous admitted requests remains at most K

### Requirement: Original deadline accounting
Admission SHALL charge probing, waiting and retries to the caller's original absolute deadline. An exhausted deadline SHALL prevent entry into protected work, including exhaustion during acquisition. Build, workspace, host and cleanup allowances SHALL retain their original budgets throughout admission.

#### Scenario: Waiting spends the allowance
- **WHEN** contention consumes part of a caller's allowance
- **THEN** subsequent commands receive only the remaining allowance

#### Scenario: Exact or past exhaustion
- **WHEN** the deadline is reached before protected work begins
- **THEN** admission raises timeout before protected entry

### Requirement: Explicit pool admission
Test callers SHALL use an explicit immutable pool with deadline-bounded acquisition. Pool construction SHALL create a resource-free configuration description. Single-slot admission SHALL use capacity one. The legacy single-path admission API SHALL be removed after callers migrate; the explicit directory SHALL define pool namespace identity.

#### Scenario: Single-slot pool
- **WHEN** two independent callers acquire the same capacity-one pool
- **THEN** their protected work is mutually exclusive

#### Scenario: Resource-free construction
- **WHEN** a caller constructs a valid pool description
- **THEN** construction completes using configuration values alone, with filesystem work deferred to acquisition

### Requirement: Preserve heavy-work admission boundaries
Existing heavy-work boundaries and mandatory direct-workspace admission SHALL remain enforced, including worker-session setup before function-scoped fixtures. Existing intentional attribution-only bypasses SHALL remain explicit caller branches; acquisition SHALL require a configured pool.

#### Scenario: Missing workspace admission
- **WHEN** direct workspace provisioning receives a missing-admission configuration
- **THEN** it reports a configuration failure before provisioning

#### Scenario: Session installation precedes autouse setup
- **WHEN** a worker installation is first requested before function-scoped admission setup
- **THEN** its heavy work still enters the same session pool used by host preparation, wrapper calls, clone copies and workspace provisioning

### Requirement: Secure sole-owner resource lifecycle
Admission SHALL reject unsafe directory or slot nodes and SHALL assign exactly one filesystem owner to each acquired descriptor. All independent releases SHALL be attempted exactly once. An active operation failure or interruption SHALL retain precedence over ordinary close failures; a sole close failure SHALL remain visible. Resource owners SHALL perform explicit release, with repeat cleanup observing the original cleanup state.

#### Scenario: Busy probe and later failure
- **WHEN** a busy slot has been probed and a later probe fails or is interrupted
- **THEN** all acquired probe resources are released once and the primary failure retains precedence

#### Scenario: Unsafe slot
- **WHEN** acquisition encounters a symlink, non-regular node or wrongly owned slot
- **THEN** it terminates admission with a security failure

#### Scenario: Release and repeat cleanup
- **WHEN** protected work succeeds, fails or is interrupted and cleanup is observed again
- **THEN** each descriptor is released once, other independent releases are attempted, and repeat cleanup observes the original cleanup state

#### Scenario: Sole close failure
- **WHEN** work succeeds but releasing an admission resource fails
- **THEN** the invocation reports the close failure

### Requirement: Supported operating-system boundary
Admission SHALL support an explicitly supplied OS adapter for descriptor operations, nonblocking locking, monotonic time and waiting. The default SHALL use the real OS. Substitution SHALL occur through the explicitly supplied adapter while admission policy and filesystem owners remain active.

#### Scenario: Fault-injected acquisition
- **WHEN** a caller acquires through an adapter that reports an operation or release failure
- **THEN** the real admission path reports the specified error precedence and attempts each independent release exactly once

#### Scenario: Controlled policy time
- **WHEN** the adapter advances monotonic time while admission waits
- **THEN** the supplied monotonic observations determine deadline-governed entry

### Requirement: Explicit session named mutex
The session Admission provider SHALL expose resource-free named `mutex` contexts for named cross-process exclusion, with acquisition only on entry. Equal names in one namespace SHALL exclude each other; different names SHALL be independent. Named mutexes SHALL consume no CPU-pool capacity and SHALL preserve existing pool APIs and callers.

#### Scenario: Direct named acquisition
- **WHEN** independent callers use providers with the same namespace to enter the following context:

  ```python
  admission.mutex("fixed_results_base", deadline=...)
  ```
- **THEN** at most one caller enters its protected span; callers use this API directly without a resource-specific guard fixture/wrapper

#### Scenario: Independent names and CPU pool
- **WHEN** one named mutex is held and another name or CPU slot is requested
- **THEN** the held mutex does not occupy the other name or consume a pool slot; existing pool capacity, free-slot search, slot filenames and caller behavior remain unchanged

#### Scenario: Resource-free construction and argument refusal
- **WHEN** a provider or mutex context is constructed
- **THEN** construction is resource-free and acquisition occurs only on context entry; before OS acquisition, names must match `[a-z][a-z0-9_]{0,63}` without normalization/path separators and deadlines must be finite numeric non-boolean absolute monotonic values, otherwise refuse before protected entry

#### Scenario: Explicit argument errors
- **WHEN** a context is entered with an invalid argument
- **THEN** non-string names and nonnumeric/boolean deadlines raise TypeError, names outside the permitted string format and nonfinite deadlines raise ValueError, and expiry raises TimeoutError before protected entry; unsafe nodes retain UnsafeDescriptorError and other OS errors propagate unchanged

#### Scenario: Single-use context and non-reentrant contenders
- **WHEN** the same context object is entered again, including after failed entry or completed exit
- **THEN** RuntimeError occurs before new acquisition
- **WHEN** a separate same-name context is entered while the same process holds the lock
- **THEN** it contends against its original deadline without recursive privilege or a process-local re-entry detector; the live integration must avoid that nested acquisition

### Requirement: Admission-owned mutex namespace and identity
Named mutexes SHALL reuse the session provider's existing directory and OS adapter. One resource-free resolver SHALL map validated names to `admission-mutex-{name}.lock` inside that directory. Callers SHALL NOT independently derive per-worker paths. The lock name/inode SHALL remain stable while participants can use it.

#### Scenario: Workers resolve the same named lock
- **WHEN** a controller or worker uses session Admission
- **THEN** namespace selection remains controller `tmp_path_factory.getbasetemp()` or worker `getbasetemp().parent`, and equal names resolve to the identical absolute path across workers, including replacements

#### Scenario: Identity without live acquisition
- **WHEN** two-worker controls validate the live fixed-results key
- **THEN** they invoke the public mutex boundary with capture-only external OS adapters that record the attempted lock path and stop before opening/acquiring it, recording worker/basetemp/namespace identities without inspecting a private resolver; these observations establish path selection, not acquisition

#### Scenario: Stable file identity
- **WHEN** a mutex is released or another caller waits
- **THEN** release does not unlink/recreate the shared lock file while any participant may use it, and separate invocations retain independent admission namespaces

### Requirement: Shared admission lifecycle and original mutex deadlines
Pool and named-mutex acquisition SHALL reuse private safe acquisition/validation, OS lock/time observations, original absolute deadlines and sole-owner release mechanisms. Unsafe nodes SHALL fail closed. Every acquired descriptor SHALL have one filesystem owner; independent releases SHALL be attempted once with original operation/interruption precedence over ordinary close failures.

#### Scenario: Deadline exhausted before protected entry
- **WHEN** probing/waiting/acquisition consumes the original mutex deadline
- **THEN** timeout prevents protected entry, with no renewed allowance, while CPU/build/workspace/host/cleanup budgets retain their independent existing contracts

#### Scenario: Fault and interruption parity
- **WHEN** the supplied OS adapter injects acquisition, operation or release failures for a pool or named mutex
- **THEN** the shared real policy/owner path rejects unsafe symlink/non-regular/wrongly owned nodes, releases only acquired resources exactly once, preserves the original operation/interruption over ordinary close failure, surfaces sole-close failure and makes repeat cleanup observe original state

#### Scenario: Independent cleanup and handoff
- **WHEN** a case-owned mutex waiter takes over after release, or one independent release fails
- **THEN** recorded exclusion/handoff and cleanup observations establish one owner per descriptor, every other independent release is attempted once, and no borrowed descriptor, adapter or garbage collection becomes release authority
