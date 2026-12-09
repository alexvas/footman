# Test build admission delta

## ADDED Requirements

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
