# Executable delivery contract

## Scope and required outcomes

Extend acceptance tooling, not the dispatcher runtime. See [design context](design.md#context) for the baseline. Preserve exact acquired-run selection, strict scoped no-follow reconciliation (P9 supersedes recursive traversal only for opaque historical live-base entries), independently owned sentinel cleanup and strict unknown-change rejection.

Required outcomes:
- O1: Direct session Admission named mutexes provide real same-name cross-process exclusion without CPU-slot consumption or changes to existing pool callers.
- O2: One outermost mutex span protects the sole live fixed-base consumer's entire attributable lifecycle within an invocation, including final in-body reconciliation and owned teardown; its post-body accounting finalizer performs no live-base filesystem access. This is span coverage and retained attribution, not cross-invocation serialization; contention controls use case-owned keys.
- O3: Enumerated acceptance shared-path roles permit foreign directory ownership without relaxing no-follow, type, origin, containment, hash, OS access or sole-owner cleanup rules.
- O4: The operator orchestrator prepares only the two static-profile-predicted regular dist conflicts after successful image inspection, preserving external action evidence and unchanged independent helper collision refusal.
- O5: Fresh independently bound development and operator-host evidence establishes the changed behavior, including actual foreign-owned access and container readback without intervening permission repair.

Non-goals: dispatcher runtime/API/config expansion; public results/root/loader overrides; global owner-check relaxation; permissions repair; arbitrary deletion; reused unbound artifacts; new parallel flock wrapper; Agent-run Docker or remote/background host work; commits or index operations.

Constraints: direct use of the live mutex shown below; mutex before pool and reverse release; no live-key standalone contention; no newest/mtime selection; no cleanup of unknown resources. Every descriptor/stream/process has one foundation owner. Preserve operation/interruption authority over ordinary release failure, attempt independent releases once, expose sole-release failure, retain pending owners/continuations without retry or renewed budgets. Each new acquisition, transfer, wrapper and cleanup branch requires operation-plus-close, sole-close, interruption, repeated cleanup and applicable independent/handoff/concurrency controls in its own phase.

Acceptance: O1–O5 established through approved boundaries, all stage gates below satisfied, no unresolved resources or blocking questions, no skips/xfails/xpasses or narrowed G. Existing evidence is not proof of the new enhancements.

## Approved contracts and remaining prerequisites

The user explicitly approved the following decisions. These approvals settle policy, not implementation or verification; record exact phase contracts/nodes before affected work. Each slice completes RED → GREEN → INTROSPECT → VALIDATE before tests for the next slice are authored. No private test seams are implicitly authorized. The table below tracks remaining concrete prerequisites under these approved decisions.

The live mutex call is:

```python
admission.mutex("fixed_results_base", deadline=...)
```

**B1:** Implement and verify the [named mutex API and live integration contract](design.md#2-direct-admission-named-mutex-api).

**B2:** Use existing AdmissionSystem/DescriptorOps seams. Delegating recording adapters observe real external paths/identities on case-owned locks. Capture-only adapters record attempted live lock paths and stop before opening them; they prove path selection, not acquisition. The approved observation record contains worker_id (string), basetemp and namespace (absolute path plus integer device/inode), and attempted_lock_path (absolute path). Record basetemp/namespace identities independently through external filesystem observations. The capture-only stop is the test-only MutexPathCaptured exception, raised before the lock-file OS open and caught only by the identity-control driver; it carries no success/acquisition claim and is not a production API error. Use existing OS/close/time adapters for faults and real case-owned processes for exclusion/handoff. No private resolver inspection or new public path resolver.

**B3:** Execute the [shared-root UID and adapter design](design.md#4-narrow-shared-root-uid-policy). The foundation operation contract lives in specs/filesystem-descriptor-operations/spec.md; P5/P6 consume it without moving acceptance policy into that foundation. P6 first validates resource-free inputs, dependency injection and real file-effect routing under the unchanged owner-required policy; P7 then tests only the role-scoped UID-policy change. Invoke existing orchestrator CLI in disposable complete matching-input checkouts. Existing executable doubles supply external Docker/build outcomes. Use one DescriptorOps seam for filesystem effects, not AdmissionSystem or a parallel acceptance I/O abstraction. Extend DescriptorOps/PosixDescriptorOps with read, write, fsync, descriptor-relative replaceat and readlinkat using the exact P5 contract below. write accepts the memoryview slices used by existing callers without copying; readlinkat supports directory_fd=None for absolute paths. Preserve dynamic os.* delegation, raw return values/short writes/exceptions/errno and existing owner authority; add no retry, flag changes or automatic cleanup.

The approved migration scope is src/_footman_acceptance.py, scripts/verify_host_acceptance.py and scripts/run_host_acceptance.py (19 existing direct call sites for these five operations at audit time), plus necessary role-scoped acceptance test/read support and adapter compatibility updates. Route existing direct open/fstat through openat/fstat in those affected paths. Do not migrate unrelated runtime, process/server I/O, scripts/python_checks.py or generic MCP behavior, and do not consolidate build fixtures. Counts are audit context, not a coverage criterion.

P5 delivers the foundation extension before P7 consumes it; do not combine foundation-method RED with shared-UID policy RED. Protocol expansion requires foundation signature/delegation/exception tests and compatibility review: update synthetic adapters without allowing fake fds to reach real POSIX operations; add recording/fault overrides where new operations need observations; check delegating wrappers and existing OS-monkeypatch controls. No blanket suppressions or silent POSIX fallback for synthetic descriptors. Approved adapter connections: `Tooling` accepts the optional keyword-only adapter declared in B3, preserving existing root/timeout arguments and defaulting to a fresh PosixDescriptorOps when omitted. _Core reuses the adapter in its existing foundation tuple; do not add another adapter/owner set. Acceptance-specific readers/results operations receive an explicit optional adapter and thread the selected instance through their directory/leaf operations; do not mutate generic MCP p.OPS. Use the exact acceptance-support signatures in the B3 execution contract below.

The approved fault seam is a test-only Python driver in a separate process: construct a path-scoped adapter, connect it at the approved constructor/bootstrap dependency boundary, then invoke the real entry boundary. It must not replace domain methods, validator outcomes, owner implementations or inspect private state. Use the exact driver invocation and bounded adapter-selection mechanism in the B3 execution contract below; no production CLI/env injection switch. Independently run direct executable CLI controls without injection to establish production wiring. Adapters are resource-free, never release borrowed fds, and inject faults only on independently selected case-owned paths/identities; imports, unrelated evidence and independent cleanup remain real.

**B4 — approved report verification:** Verify the [dist preparation report contract](design.md#5-orchestrator-only-two-destination-dist-preparation) against the illustrative shape below:

```json
{
  "schema_version": 1,
  "root": "/absolute/selected/checkout",
  "before": [
    {"path": "/absolute/selected/checkout/dist/footman-0.1.0.tar.gz",
     "kind": 32768, "device": 2049, "inode": 12345, "size": 3,
     "sha256": "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"}
  ],
  "actions": [
    {"path": "dist/footman-0.1.0.tar.gz", "result": "removed"},
    {"path": "dist/footman-0.1.0-py3-none-any.whl", "result": "absent"}
  ],
  "after": [],
  "complete": true,
  "error": null
}
```

The example's pre-existing sdist contains the three literal bytes `abc`; the wheel is absent. Inventory kind 32768 denotes a regular file. Example identity values are illustrative, not success observations.

Check both persisted success and partial/failure observations against the design, including separate pre-action evidence publication/readback before unlink and completed report publication/readback before helper launch. The JSON values above are fixture expectations, not a separate contract or verification evidence.

**B5:** Operator confirms accessible foreign-owned paths and exclusive run window; record effective IDs/groups, owners/modes and ACL/mapping observations. Deliberate operator-only fixture ownership preparation before the measured scenario is permitted, not an in-run repair. After selecting dedicated test-owned paths and numeric target UID/GID, the Agent prepares an exact command for the operator to execute with superuser privileges on the host that contains the approved fixture checkout. Before any mutation verify the exact path/ancestry are symlink-free, the targets are attributable fixture objects and no unrelated resources are included. Limit ownership changes to named approved objects, without broad recursive chown; specify required access and read-only post-command ownership checks. Do not invent the path/UID/GID or execute privileged preparation as the Agent. Operator returns the actual command status and complete preparation/check output; record this separately from acceptance observations.

Freeze owners/permissions after preparation; no intervening chown/chmod from the start of the measured host scenario through container evidence readback. A role is established only if actual foreign ownership/access was exercised for that role. Unavailable actual access leaves cross-UID acceptance incomplete; development results may be reported separately.

**B6:** Follow the [verification and scope-transfer design](design.md#6-verification-and-scope-transfer). Executor derives and records literal phase verification commands/prerequisites from current guides before execution, updating affected entries rather than postponing the manifest until final delivery.

**B7:** Apply the [acquisition budget rule](design.md#3-separate-live-identity-from-case-owned-contention) using the measurement/selection procedure below. Preserve pool/child deadlines. Controlled contention uses case-owned keys; cross-invocation/operator exclusion remains scheduling policy.

### B7 measurement and budget-selection procedure

Run during P4 after the P1/P3 implementation is validated; no measurement result or timeout value is asserted by this plan. Before final P4 G, produce a self-contained budget record containing the candidate revision/local changes, OS/Python/tool versions, effective affinity/quota, resolved pytest workers, Admission capacity/reason, original pool/leg/cleanup bounds, exact measurement commands/raw statuses and the observations/calculation below.

1. **Confirm the no-queue premise.** Enumerate the current live-key call graph and prove one outermost holder, no nested helper acquisition and a distinct namespace per invocation. Record the exclusive real-base/operator scheduling window. Discovery of another live consumer invalidates the premise: stop budget selection and reopen the span/queue contract rather than increase the timeout silently.
2. **Register the measurement node.** Use the planned command below. Its adapter borrows existing ownership and records monotonic timestamps at request, first OS acquisition attempt, successful lock before yield, and final release completion. Include directory open/validation and lock-file open/validation in request-to-entry duration; do not move the start timestamp after setup. Record actual OS-lock outcome and cleanup independently; elapsed time alone is not acquisition proof.
3. **Measure case-owned uncontended acquisition.** Collect 30 consecutive cold-lock samples (fresh case-owned names) and 30 warm-lock samples (fresh contexts, same stable case-owned file), all in the real Admission namespace but never on the live key. The node records each complete sample and all failures; it asserts no prior contender. Run once after G/cleanup settlement without other checks, then once during a representative permitted development workload that does not touch the real results base. Record workload commands, overlap and capacity observations; do not label an unspecified load representative. Each invocation has the original predeclared measurement deadline, which cannot be renewed during acquisition; record that finite measurement envelope before launching. An expired sample is unsuccessful evidence, not a value to exclude from the sample set.
4. **Measure the live interval separately.** Run the existing single live consumer with exclusive scheduling and borrowed observations from step 2. Record actual request-to-entry, entry-to-release, pool wait, leg work and final cleanup using existing external observations; report unobservable subintervals as unavailable, not invented. Keep every original pool/leg/cleanup deadline. Full hold is diagnostic for the protected scenario and never a term in the acquisition-timeout formula.
5. **Propose a finite acquisition allowance.** Let A be the largest successful request-to-entry duration among all retained uncontended cold/warm and live observations. Propose D = A + M, rounded upward to the next 0.1 second, where M is an explicit positive scheduling margin in seconds. Explain M using the declared workload, scheduling observations and supported environment assumptions; measurements alone establish neither a bound nor fairness. Do not substitute hold time, arbitrary 120 seconds or a percentile that discards slow samples. The budget record must contain actual A, M, rounding and D before final G; missing justification blocks P4. Do not silently change a previously frozen numeric budget—record and review any replacement and rerun affected checks.
6. **Validate expiry independently.** On a case-owned key prove exact/past expiry prevents protected entry and results access, preserves original deadline/no retry budget and settles every acquired owner once. Use the approved clock/OS adapters for deterministic boundary cases; reuse the P1 real-process exclusion/handoff control for real locking rather than adding another contention test. No controlled contention/hold probe uses the live key. A timeout/error in a working acquisition or any unresolved cleanup is unsuccessful setup, not an expected passing sample.
7. **Pin and recheck.** Compute the actual live deadline once as the monotonic request-start plus D before mutex entry. Run the recorded measurement/expiry commands and C(P4) on the resulting unchanged candidate; retain complete logs/statuses and all warnings. Changed code/test/config affecting acquisition or scheduling invalidates affected measurements and checks. A slower but successful sample outside the stated assumptions triggers review, not automatic timeout inflation or dropped evidence. No finite D promises arbitrary-load immunity.

Planned node commands, registered before use and executed only in their owning P4 slice:

```sh
.venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_uncontended_acquisition_measurements -n 1 --dist worksteal --tb=short -q
.venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_original_deadline_prevents_protected_entry -n 1 --dist worksteal --tb=short -q
.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_orchestrator_unpatched_default_direct_and_loaded_legs_reconcile_exact_runs -n 1 --dist worksteal --tb=short -q
```

The first command is invoked once per declared workload mode with separate evidence; configure sample mode through the approved test-owned fixture input, not a new production CLI/env setting. Record the concrete fixture input before each run. Measurements are diagnostics, not a new performance threshold assertion. The node's behavioral assertions require real successful uncontended acquisition and complete cleanup. It must not acquire a CPU-pool slot before the mutex or queue measurement probes behind the live integration. The existing live integration is extended with observations, not duplicated as another fixed-base consumer.

B1 and B2 are approved contracts, not outstanding decisions. Their phase records must apply the semantics above; approval does not mark implementation tasks complete.

| ID | Concrete remaining prerequisite | Blocks |
| --- | --- | --- |
| B3 | Boundary contract is specified below. Before each affected RED, provide real case-owned paths/receipts and prerequisite tools for its registered scenario, and record their resolved values. Any departure from the specified signatures, driver dependencies or fault semantics requires explicit reopening approval. | Only the affected scenario execution if its concrete fixture/prerequisite is unavailable |
| B4 | Simple report contract is approved above; apply it in P8 phase records/tests, including partial failure and publication gate. No open state-machine/version decision remains; deviations require explicit reopening approval. | Not an open decision; P8 must deliver its contract tests and implementation |
| B5 | Select dedicated test-owned paths and numeric target UID/GID/access requirements; prepare the exact bounded superuser command and verification commands for operator execution on the host that contains the approved fixture checkout. Obtain actual preparation statuses/output, baseline owner/mode/ACL/mapping observations and exclusive run window. No in-scenario repair or Agent privileged/host execution. | P10 actual-host scenario; not earlier phases |
| B6 | Execute the command manifest below with resolved external paths and installed prerequisites. Planned nodes must first be authored/registered in their owning phase. If current guidance or source inventory changes, reconcile the affected manifest entries before execution, without narrowing checks. | Only checks whose concrete prerequisites/registration are unavailable |
| B7 | Execute the agreed measurement/selection procedure; deliver actual samples, workload/namespace assumptions, A/M/D calculation, expiry evidence and final-candidate recheck. No numeric result exists until the implemented P4 slice is measured. | Final VALIDATE P4 |

A contract record identifies names/signatures/types, normal results, errors, side effects, owner/cleanup authority, compatibility and approved external doubles. An undecided item blocks its tasks, not unrelated earlier phases. Any later interface/seam change requires explicit approval to reopen RED and fresh meaningful RED; never label it internal refactoring.

## B3 execution contract

### Acceptance-support injection signatures

These are planned callable contracts, not implementation evidence. Preserve existing positional parameters, defaults and return/error semantics; append the optional keyword-only adapter shown below at the listed boundaries:

```python
ops: DescriptorOps | None = None
```

```python
# src/_footman_acceptance.py
AcceptanceInputs(root: str | Path, *, ops: DescriptorOps | None = None)
Tooling(root, *, timeout_seconds=120, ops: DescriptorOps | None = None)
# tests/host_results_support.py
read_accepted_report(path, *, ops: DescriptorOps | None = None)
inventory(base, *, expected_identity=None, ops: DescriptorOps | None = None)
ResultsLedger(base, evidence, *, created_base_receipt=None,
              disposable_venv_profiles=(), quiescence=None,
              ops: DescriptorOps | None = None)
# tests/host_orchestration_support.py
prepare_default_results_base(base, *, ops: DescriptorOps | None = None)
```

`AcceptanceInputs` is a resource-free production input boundary in `src/_footman_acceptance.py`, with these public methods:

```python
read(path: str | Path) -> bytes
read_child(parent: DirectoryDescriptor, name: str) -> bytes
predict() -> tuple[Path, Path]
dist_inventory() -> list[dict[str, object]]
```

Construction stores the selected root/adapter but does no filesystem/process work. It has no deadline, command collection, process owners or shutdown. Each invoked read/inventory operation uses ordinary local foundation owners; the adapter never acquires ownership. Existing Tooling uses this same implementation for its four existing method boundaries while preserving its constructor/default timeout and command machinery. Do not copy the validator or invoke Tooling.__init__ from the orchestrator. P8 `_Core` constructs `AcceptanceInputs` as shown below after the chosen bootstrap origin checks. The four public operations remain unchanged. P8 additionally uses the private `AcceptanceInputs._inventory_held_dist` on the caller-validated, borrowed `dist` capability for attribution and the private `_footman_acceptance._dist_identity` to compute a comparison key from an already obtained `stat_result`. Neither takes ownership of the `dist` capability; `_dist_identity` performs no I/O. No other private input operation is authorized:

```python
AcceptanceInputs(root, ops=core.ops)
```

P6/P7 validate input reuse through the existing helper/tooling import boundary and route existing _Core effects through ops; they do not introduce the orchestrator validator import before its P8 refusal controls. No constructor bypass, duck-typed unbound Tooling method call or second process lifecycle is needed.

Resolve None to a fresh PosixDescriptorOps once per top-level operation/ledger or AcceptanceInputs instance, not per recursive child. Thread the same selected instance through snapshots, exact report reads, validation, preservation and attributable cleanup, including independent releases. Private helper parameter spelling is not a public contract. Keep existing return values; adapter injection grants no additional path role or cleanup authority. Explicitly supplied adapters must not be replaced using truthiness checks. Do not mutate generic MCP p.OPS or alter procfs/runtime read behavior.

### Test-only driver boundary

Planned file: `tests/acceptance_filesystem_driver.py`. Invocation from repository root:

```sh
.venv/bin/python -P tests/acceptance_filesystem_driver.py --request "$request" --observation "$observation"
```

The parent test exclusively creates request/scratch resources and supplies absolute canonical paths. Both JSON files are external to the selected prepared checkout and destructive targets. Request schema 1 has exactly: `schema_version` (integer 1, not bool), `entry` (enum below), `prepared_root` (absolute string), `argv` (list of strings), `scratch_root` (absolute string), and `faults` (list of fault records). Unknown fields/entries/operations are rejected before invoking the entry; no eval, arbitrary callable names, module names or code payloads.

Entries and calls:
- `orchestrator`: load the selected prepared root's script using the existing root-validated loader and call its real `main` with the selected arguments.
- `build_helper` / `host_runner`: load the corresponding selected-root implementation and call its real `main` with the selected arguments.
- `results_read` / `results_inventory`: argv contains exactly one supplied absolute path below scratch_root; call read_accepted_report/inventory with explicit ops.
- Ledger fault/lifecycle tests call the explicit ResultsLedger boundary directly in pytest with the same adapter contract; the driver does not invent claims or expose a general cleanup entry.

For script entries, argv must satisfy the existing CLI and allowed fixture paths. The driver is a declared test seam, not CLI equivalence or real-host proof. Direct executable controls separately test production defaults and bootstrap behavior.

Adapter connections are limited to dependency construction: the orchestrator wrapper invokes the original _bootstrap and replaces only its ops tuple element; Tooling construction supplies ops through its approved keyword while preserving original root/timeout arguments. Runner-owned PosixDescriptorOps construction may use a scoped factory returning the selected adapter. All replacements are scoped to the child invocation and restored in finally. Invoke original bootstrap/root checks and original constructors; do not replace _Core, command/policy/domain methods, owners or validator results. Do not add a second sys.path root, production CLI flag or environment injection override. The child explicitly loads declared test support, not ambient packages.

A fault record has exactly `target` (absolute fixture path), `operation` (openat/fstat/statat/listdir/read/write/fsync/replaceat/readlinkat/unlinkat/close), `occurrence` (positive integer, not bool), `effect` (foreign_uid/os_error/interrupt/short_write/replace_entry/replace_after_readback), and `parameters` (effect-specific object). Resolve fd operations through a borrowed fd-to-path/identity observation map; record the original function result independently before returning modified metadata. Never adopt or release an observed fd. Reject targets outside independently provisioned fixture roots and reject unsupported operation/effect pairs before entry invocation.

- foreign_uid: parameters `{uid: <nonnegative int>}`; only fstat/statat; change only st_uid, preserving actual type/device/inode/mode/size and all other metadata. This is policy simulation, not real Unix access proof.
- os_error: parameters `{errno: <positive int>}`; fail the selected operation with that OSError. For close, perform the actual close once, then raise; observation records the attempt even on failure. No caller retry.
- interrupt: empty parameters; raise KeyboardInterrupt at the selected operation. A close interruption also follows one actual close. Parent records interruption as unsuccessful, never converts it to success.
- short_write: parameters `{maximum_bytes: <positive int>}`; only write; delegate once on at most that prefix, returning the actual count. Do not fabricate written bytes.
- replace_entry: parameters `{replacement_path: <absolute case-owned path>}`; only a selected statat boundary strictly before the domain's final identity recheck. The approved external adapter performs one deterministic real fixture namespace replacement before delegating that observation; the domain's final check can therefore observe the mismatch. Replacing an entry inside unlinkat or after the final check is excluded: that would demand atomic compare-and-unlink/hostile-writer protection outside this contract. Target and replacement must both be within independently recorded fixture roots; record before/after identities. The domain must revalidate and refuse deletion of the replacement. No sleep/race or modification of operator evidence.

- replace_after_readback: parameters `{destination_path: <absolute case-owned dist leaf>, replacement_path: <absolute case-owned scratch file>}`; only `read` on the exact case-owned orchestrator run's `dist-preparation-before.json`. Count only positive-count reads returning EOF at that path. At the selected EOF, after delegating the read, replace the distinct regular `dist` destination with the distinct regular source under fixture scratch but outside orchestrator results, then record before/after device and inode. Exclude the request and observation paths as replacement objects. The trigger is before the final identity recheck and any unlink, never inside `unlinkat`. This test-only effect grants no owner or release authority and does not change `replace_entry/statat`.

Fault selection uses paths/identities and ordinal occurrence, never internal policy-stage counters. Parent tests declare the selected ordinal and expected OS trace independently; a fault that never fires fails the test. Nonselected operations delegate unchanged. Mutable callbacks, close authority and package-global OS monkeypatching are not inputs to this driver.

Observation schema 1 has exactly `schema_version`, `entry`, `entry_status` (integer or null if no returned status), `entry_error` (null or type/message/errno object), `events` (ordered operation/target/occurrence/outcome records), `faults_fired` (fault-list indexes), and `cleanup_complete` (boolean observed from settled test-owned resources). Record release attempt versus completion separately in event outcomes. Do not invent helper/child statuses or infer cleanup success from local main return. Driver observation publication uses its own uninjected sole-owner path, so injected domain evidence failure cannot manufacture a passing observation. Preserve original error/interruption as authoritative; observation failure remains unsuccessful. Driver returns the entry's nonzero status when available; caught ordinary operation failure returns 1, interruption is re-raised after attempted observation, and a successful entry with an expected fired fault is not automatically a passing test. Assertions belong to the parent node.

### Scenario map and exact commands

Each test provisions disposable complete-profile roots/receipts and chooses its own target paths. No production/destructive target is derived from mtime, a scan or observed success output. Every fault scenario asserts the intended fault fired, authoritative exception/result, independent releases and repeat cleanup through real owners. Extend each new acquisition/cleanup branch with operation-plus-close, sole-close, interruption and independent cleanup variants in the same owning phase.

| Node in tests/test_host_acceptance_contracts.py | Entry / resource / operation | Expected observation |
| --- | --- | --- |
| test_acceptance_shared_profile_read_allows_foreign_owner | helper/runner; selected shared checkout ancestors; fstat/statat foreign_uid | Required bytes/hash preserved; no owner-only refusal |
| test_acceptance_shared_roles_preserve_path_and_access_checks | CLI and results reads; actual unsafe entries or selected openat/read error | Nonzero refusal, no repair/downstream work; OS access failure remains failure |
| test_acceptance_shared_reads_grant_no_cleanup_authority | recursive results inventory/ledger control; prior-run tree (unchanged by P9) | Prior evidence unchanged; no unknown claim or unlink |
| test_acceptance_shared_role_release_preserves_failure_authority | all affected read/inventory roles; read plus close faults | Primary operation/interruption wins; sole-close visible; independent/repeated cleanup once-only |
| test_orchestrator_dist_preparation_preserves_partial_failure_evidence | orchestrator; exact dist basenames; second unlink error | First removal and second failure recorded; helper unattempted; unrelated files unchanged |
| test_orchestrator_refuses_replaced_dist_destination | orchestrator; selected exact destination; deterministic external replacement | Identity mismatch/refusal; replacement not deleted; no build |
| test_orchestrator_dist_preparation_release_is_once_only | orchestrator; inspected leaves/dist parent; read/close/interruption | Each acquired owner released once; authoritative failure preserved |
| test_orchestrator_dist_preparation_evidence_failure_blocks_build | orchestrator; own report/evidence; write/fsync/replaceat/read faults | Publication/readback failure blocks helper; partial actions retained when observable; no invented statuses |

Register the following exact commands before their phase's RED, without registering another complete host suite. These nodes are planned deliverables and are authored only in their owning phase, after preceding VALIDATE gates:

```sh
.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_acceptance_shared_profile_read_allows_foreign_owner -n 1 --dist worksteal --tb=short -q
.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_acceptance_shared_roles_preserve_path_and_access_checks -n 1 --dist worksteal --tb=short -q
.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_acceptance_shared_reads_grant_no_cleanup_authority -n 1 --dist worksteal --tb=short -q
.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_acceptance_shared_role_release_preserves_failure_authority -n 1 --dist worksteal --tb=short -q
.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_orchestrator_dist_preparation_preserves_partial_failure_evidence -n 1 --dist worksteal --tb=short -q
.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_orchestrator_refuses_replaced_dist_destination -n 1 --dist worksteal --tb=short -q
.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_orchestrator_dist_preparation_release_is_once_only -n 1 --dist worksteal --tb=short -q
.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_orchestrator_dist_preparation_evidence_failure_blocks_build -n 1 --dist worksteal --tb=short -q
```

For no-fault CLI, inspect/profile/validator-origin controls and existing regressions, use the existing executable/approved preload seams instead of the fault driver. The P8 preparation schema remains governed by B4; driver observations do not replace production report acceptance.

## B6 command manifest

This section specifies future commands, not executed checks or passing evidence. Run from the canonical candidate repository root unless cwd is explicitly changed. Prerequisites: Linux/POSIX, unprivileged development user, Python 3.14+, Git, uv, GNU cp, package-index access for fresh provisioning and exclusive real-base scheduling. Resolve tool versions, effective affinity/quota and Admission capacity/reason into each run's evidence. No Docker is used by these development commands. Missing prerequisites block checks, never skip/xfail them.

### Paths and status capture

Set repo to the canonical repository path and evidence to a fresh operator/runner-provisioned external verification directory, outside source/build identity roots and cleanup targets. Set build_evidence to an existing fresh child of evidence, and build_root="$build_evidence/build-root" (absent before prepare_inputs). Set wheel to "$build_root/dist/footman-0.1.0-py3-none-any.whl" for the current reviewed version; require exact predicted-output binding rather than glob selection. Set smoke="$build_evidence/venv". Record every resolved value. Existing evidence is not reused or removed. If the reviewed project version changes, update this explicit wheel path before execution.

For each command use an independent log/status pair, preserving shell status immediately:

```sh
command_to_run >"$log" 2>&1
status=$?
printf '%s\n' "$status" >"$status_file"
```

This is the capture pattern, not a literal command named command_to_run. Use the actual commands below; never pipe through a filter or overwrite prior logs. Run capture with shell errexit disabled for the command/status pair. Retain complete streams temporarily for diagnosis and publish a self-contained durable summary; no durable evidence depends solely on a temporary log path. Settle every launched process/owner. Nonzero is failure except causal RED records; no tests collected is failure. G owns its internal fast-block/group stop rules; separately required commands retain their individual statuses and first failing status.

### Prerequisite, formatting and G block

```sh
uv sync --extra dev --locked
.venv/bin/ruff format src tests host_tests scripts
scripts/check-green
uv run --locked footman --help
uv run --locked python -m footman --help
```

Resolve prerequisite failure before running dependent commands. Formatting is an explicit write step separate from G. Before each candidate use the deterministic source inventory to identify explicit/shebang-selected extensionless Python files and append their exact paths to the formatting command if present; record an empty list explicitly when none exist. Never pass shell wrappers to Ruff or treat inventory drift as permission to omit a file. G remains unscoped/read-only and runs all four fast checks and only then full pytest groups auto/8/8. Do not substitute direct group commands for G.

### Specialised commands: exact complete registrations

```mermaid
flowchart LR
    G["G passes"] --> Q["Run the specialised queue sequentially"]
    Q --> C["Wait for owned cleanup to settle"]
    C --> A["Run the sole full Admission registration alone"]
```

Admission is not an extra queue row and does not share the queue's worker allocation. The manifest below remains authoritative for the exact invocations and their grouping.

After G and owned cleanup settle, use the following sequential fallback (valid regardless of unknown/lower CPU capacity). Commands 1–13 retain the guide's queue order and worker allocations. Commands 14–20 remain independently required host-tooling/Admission registrations; do not deduplicate overlapping module coverage. Execute every independently required command even after another specialised invocation fails, preserving all statuses. No command overlaps a live-base/operator session. Admission runs alone after commands 1–19 settle.

```sh
# 1: results
.venv/bin/python -m pytest tests/test_results.py -n 1 --dist worksteal --tb=short -q
# 2: snapshot
.venv/bin/python -m pytest tests/test_snapshot.py -n 1 --dist worksteal --tb=short -q
# 3: launcher
.venv/bin/python -m pytest tests/test_launcher.py tests/test_launcher_execution.py tests/test_launcher_validation.py tests/test_launcher_copy_streams.py tests/test_launcher_faults.py tests/test_launcher_boundaries.py -n 6 --dist worksteal --tb=short -q
# 4: lifecycle
.venv/bin/python -m pytest tests/test_dispatch_lifecycle.py tests/test_dispatch_confirmation.py tests/test_dispatch_deadlines.py tests/test_dispatch_cleanup_faults.py -n 4 --dist worksteal --tb=short -q
# 5: owned stdin
.venv/bin/python -m pytest tests/test_process_stdin.py tests/test_process_lifecycle.py tests/test_process_orthogonal_results.py tests/test_process_single_collection.py -n 8 --dist worksteal --tb=short -q
# 6: foundation
.venv/bin/python -m pytest tests/test_foundation.py tests/test_foundation_ownership.py tests/test_scaffold.py -n 3 --dist worksteal --tb=short -q
# 7: reservation
.venv/bin/python -m pytest tests/test_output_reservation.py -n 1 --dist worksteal --tb=short -q
# 8: configuration
.venv/bin/python -m pytest tests/test_configuration.py tests/test_scaffold.py -n 8 --dist worksteal --tb=short -q
# 9: standalone scaffold
.venv/bin/python -m pytest tests/test_scaffold.py -n 1 --dist worksteal --tb=short -q
# 10: MCP
.venv/bin/python -m pytest tests/test_mcp_transport.py tests/test_mcp_server.py -n 8 --dist worksteal --tb=short -q
# 11: integrated acceptance/portability
.venv/bin/python -m pytest tests/test_dispatch_acceptance.py -n 8 --dist worksteal --tb=short -q
# 12: host contracts (Docker-free)
.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py -n 8 --dist worksteal --tb=short -q
# 13: observer
.venv/bin/python -m pytest tests/test_proc_observer.py -n 8 --dist worksteal --tb=short -q
# 14: orchestration
.venv/bin/python -m pytest tests/test_host_orchestration_core.py -n 8 --dist worksteal --tb=short -q
# 15: workspace
.venv/bin/python -m pytest tests/test_host_workspace.py -n 8 --dist worksteal --tb=short -q
# 16: provenance/workspace
.venv/bin/python -m pytest tests/test_host_provenance.py tests/test_host_provenance_faults.py tests/test_host_workspace.py -n 8 --dist worksteal --tb=short -q
# 17: complete host tooling
.venv/bin/python -m pytest tests/test_host_build_tooling.py tests/test_host_provenance.py tests/test_host_provenance_faults.py tests/test_host_workspace.py tests/test_host_orchestration_core.py -n 8 --dist worksteal --tb=short -q
# 18: execution/package
.venv/bin/python -m pytest tests/test_host_execution.py tests/test_host_package.py -n 8 --dist worksteal --tb=short -q
# 19: cleanup
.venv/bin/python -m pytest tests/test_host_cleanup.py -n 8 --dist worksteal --tb=short -q
# 20: Admission, after planned sole-registration replacement
.venv/bin/python -m pytest tests/test_admission_pool.py -n 8 --dist worksteal --tb=short -q
```

This change's C(Pn) deliberately requires this full current regression set for each delivered phase candidate. The baseline checks already exist; future-slice nodes are not authored early. Before 2.4 changes the registration, command 20 uses the currently registered -n 1 instead, recorded as the authoritative pre-change command, not as fallback for failing -n 8. Later candidates must use the newly registered -n 8 unless an explicit rollback is approved.

### Matching-build-input build/install smoke

Reuse existing preparation/build/install primitives; introduce no new build/root-copy implementation. The following planned command invokes the existing build/install fixture, which executes exactly bare uv build in the prepared build-input root, independently binds both successful output paths/digests, validates the archive and installs that bound wheel noneditably in a fresh external venv. It is build-input smoke, not full-source or real-host acceptance. Its 120-second original fixture envelope is unchanged.

With `repo` and `build_evidence` exported and the build root absent, save this Python block as `build-install-smoke.py` in the case-owned `build_evidence` directory outside the checkout:

```python
import os
import sys
from pathlib import Path
from tests import mcp_contract_support as preparation
from tests import mcp_wheel_support as wheel
from tests import mcp_attribution_support as attribution
from tests import mcp_provenance as io
from tests.host_acceptance_contract_support import operation_record
from tests.admission_support import AdmissionPool
repo = Path(os.environ['repo'])
evidence = Path(os.environ['build_evidence'])
before_dist = attribution.dist_identity(repo)
before_inputs = wheel.inventory(repo)
admission_directory = evidence / 'admission'
admission_directory.mkdir(mode=0o700)
pool = AdmissionPool(directory=admission_directory, capacity=1)
root = preparation.prepare_inputs(repo, evidence / 'build-root')
try:
    bound = wheel.build_and_install_contract_wheel(
        root, admission=pool, evidence_directory=evidence, timeout_seconds=120
    )
    io.write(evidence / 'build-install-binding.json', io.canonical({
        'root': str(root), 'wheel': str(bound.wheel),
        'wheel_sha256': bound.wheel_sha256,
        'sdist': str(bound.sdist), 'sdist_sha256': bound.sdist_sha256,
        'build_input_identity': bound.build_input_identity,
        'input_inventory': bound.inventory,
        'build_command': operation_record(bound.command),
        'setup_operations': [operation_record(x) for x in bound.setup_operations],
        'venv': str(bound.environment), 'support_inventory': bound.support_inventory,
        'dependency_identity': bound.dependency_identity,
    }))
finally:
    primary = sys.exception()
    post_errors = []
    for check in (
        lambda: attribution.dist_identity(repo) == before_dist,
        lambda: wheel.inventory(repo) == before_inputs,
    ):
        try:
            if not check():
                raise AssertionError('candidate dist/build-input postcheck mismatch')
        except BaseException as error:
            post_errors.append(error)
    if post_errors:
        if primary is not None:
            for error in post_errors:
                primary.add_note('postcheck: ' + repr(error))
        else:
            raise post_errors[0]
```

Run from the repository root with the candidate virtualenv after all prior verification invocations settle. Set `PYTHONPATH` for this command so the external script can import the checkout's `tests` package:

```sh
PYTHONPATH="$repo" "$repo/.venv/bin/python" "$build_evidence/build-install-smoke.py"
```

This standalone invocation uses its own recorded case-owned capacity-one AdmissionPool, not a bypass or an overlapping second pytest namespace. The existing fixture includes admission waiting in its original 120-second setup deadline. If the fixture signature changes, reconcile the command before execution, not by omitting admission. On error retain the original fixture exception/observation and postchecks, not an invented success binding. The shell captures full stdout/stderr and actual nonzero status. No glob, candidate-dist build, wheel substitution or automatic deletion is permitted.

After successful binding, independently verify the named wheel's SHA-256 against `build-install-binding.json` before every subsequent install. Save this Python block as `verify-wheel-binding.py` in the same external evidence directory:

```python
import hashlib
import os
from pathlib import Path
from tests import mcp_provenance as io
value = io.load(Path(os.environ['build_evidence']) / 'build-install-binding.json')
wheel = Path(os.environ['wheel'])
assert str(wheel) == value['wheel'], 'unbound wheel path'
assert hashlib.sha256(io.read(wheel)).hexdigest() == value['wheel_sha256'], 'wheel changed'
print(value['wheel'], value['wheel_sha256'])
```

Export `wheel` alongside `repo` and `build_evidence`, then run from the repository root and capture this command separately:

```sh
PYTHONPATH="$repo" "$repo/.venv/bin/python" "$build_evidence/verify-wheel-binding.py"
```

A failed binding/hash check blocks installation. wheel/smoke variables must match those recorded bound paths; never select newest output. From repo:

```sh
uv pip install --python "$smoke/bin/python" "$wheel" 'pytest==8.4.2' 'pytest-xdist==3.8.0'
```

The venv is already freshly created by the existing fixture; this adds only the documented installed-foundation test prerequisites and explicitly reuses the bound wheel path. Execute the following with cwd="$build_evidence" (outside checkout), capturing each command separately:

```sh
env -u PYTHONPATH "$smoke/bin/python" -P -c 'import importlib,json,pathlib,sys; names=("footman.filesystem.cleanup","footman.filesystem.streams","footman.filesystem.operations","footman.filesystem.descriptors","footman.process"); origins={name:str(pathlib.Path(importlib.import_module(name).__file__).resolve()) for name in names}; prefix=pathlib.Path(sys.argv[1]).resolve(); assert pathlib.Path(sys.prefix).resolve()==prefix, (sys.prefix,str(prefix)); assert all(pathlib.Path(path).is_relative_to(prefix) for path in origins.values()), origins; print(json.dumps({"prefix":str(prefix),"modules":origins},sort_keys=True))' "$smoke"
env -u PYTHONPATH "$smoke/bin/footman" --help
env -u PYTHONPATH "$smoke/bin/python" -m footman --help
env -u PYTHONPATH "$smoke/bin/python" -m pytest "$repo/tests/test_foundation.py" "$repo/tests/test_foundation_ownership.py" "$repo/tests/test_scaffold.py" -n 3 --dist worksteal --tb=short -q
```

Record module origins under the fresh installation, exact wheel/venv paths, build/setup command statuses, raw smoke/foundation counts and warnings. The foundation suite owns its documented independent nested installation checks; it does not establish source-scope matching for the smoke build root.

### Full-source integration, separate from build-only preparation

Use the existing registered Phase-11 suite (command 12) and explicitly retain the result for this existing node:

```sh
.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_delivered_orchestrator_integrates_real_build_loader_and_complete_suites -n 1 --dist worksteal --tb=short -q
```

Register that additional node-scoped command before its first use; no extra full-suite registration. It uses existing host_integration_support.prepare: complete source roots plus README-inclusive build inputs, synthetic HEAD distinguished from candidate revision, real bare build/loader/runner paths and external Docker simulation. It is Docker-free proof, not B5/P10. Do not substitute host_acceptance_contract_support.prepared_root's intentionally reduced source profile.

### Remaining focused phase node registrations

B3, P5 and P6 sections already give exact commands for their nodes. Add the following planned commands to testing guidance before their owning RED. These are node-scoped commands, never duplicate full-suite registrations. Create tests only when their phase is reached.

```sh
# P1 tracer and lifecycle; P2 owns the separate registration cycle
.venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_tracer_cleanup_authority -n 1 --dist worksteal --tb=short -q
.venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_excludes_peer_until_release -n 1 --dist worksteal --tb=short -q
.venv/bin/python -m pytest tests/test_green_gate.py::test_admission_suite_registration -n 1 --dist worksteal --tb=short -q
.venv/bin/python -m pytest tests/test_green_gate.py::test_admission_suite_registration_rejects_duplicate_full_commands -n 1 --dist worksteal --tb=short -q
.venv/bin/python -m pytest tests/test_green_gate.py::test_admission_suite_registration_rejects_wrong_worker_count -n 1 --dist worksteal --tb=short -q
.venv/bin/python -m pytest tests/test_green_gate.py::test_admission_suite_registration_allows_node_scoped_identity_command -n 1 --dist worksteal --tb=short -q
# Existing queue/allocation guards; independently scope their observations
.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_host_interfaces_are_registered_before_red -n 1 --dist worksteal --tb=short -q
.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_host_registration_uses_documented_allocations -n 1 --dist worksteal --tb=short -q
# P3 API and ownership (parameterized functions execute all cases)
.venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_construction_acquires_no_resources -n 1 --dist worksteal --tb=short -q
.venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_rejects_invalid_arguments_before_acquisition -n 1 --dist worksteal --tb=short -q
.venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_context_is_single_use -n 1 --dist worksteal --tb=short -q
.venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_same_process_contexts_contend_until_deadline -n 1 --dist worksteal --tb=short -q
.venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_names_and_cpu_pool_are_independent -n 1 --dist worksteal --tb=short -q
.venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_workers_select_same_namespace_without_live_open -n 2 --dist worksteal --tb=short -q
.venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_release_preserves_failure_authority -n 1 --dist worksteal --tb=short -q
.venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_cleanup_is_once_only_and_independent -n 1 --dist worksteal --tb=short -q
.venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_and_pool_share_safe_acquisition_policy -n 1 --dist worksteal --tb=short -q
# P4 integration and case-owned controls
.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_orchestrator_unpatched_default_direct_and_loaded_legs_reconcile_exact_runs -n 1 --dist worksteal --tb=short -q
.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_fixed_base_mutex_precedes_pool_and_releases_after_cleanup -n 1 --dist worksteal --tb=short -q
.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_fixed_base_acquisition_failure_prevents_base_access -n 1 --dist worksteal --tb=short -q
.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_fixed_base_span_finalizer_performs_no_access_after_release -n 1 --dist worksteal --tb=short -q
.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_fixed_base_nested_same_name_acquisition_is_detected -n 1 --dist worksteal --tb=short -q
# P8 behavior and origin controls, in addition to the B3 fault nodes
.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_orchestrator_rerun_removes_only_predicted_outputs -n 1 --dist worksteal --tb=short -q
.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_orchestrator_validates_both_outputs_before_unlink -n 1 --dist worksteal --tb=short -q
.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_orchestrator_dist_preparation_order_and_first_status -n 1 --dist worksteal --tb=short -q
.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_orchestrator_rejects_wrong_origin_acceptance_validator_before_tools -n 1 --dist worksteal --tb=short -q
.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_orchestrator_rejects_missing_or_corrupt_acceptance_validator -n 1 --dist worksteal --tb=short -q
.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_orchestrator_ignores_ambient_acceptance_validator_poison -n 1 --dist worksteal --tb=short -q
# Existing P8 regression nodes
.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_orchestrator_core_rejects_preloaded_wrong_root_before_tools_or_leg_execution -n 1 --dist worksteal --tb=short -q
.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_orchestrator_core_ignores_ambient_import_and_results_override_environment -n 1 --dist worksteal --tb=short -q
.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_orchestrator_core_repeat_reserves_fresh_evidence_without_reusing_prior_report -n 1 --dist worksteal --tb=short -q
# P9 live accounting isolation (new disposable nodes; last command already registered)
.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_fixed_base_report_selection_requires_validated_receipt -n 1 --dist worksteal --tb=short -q
.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_live_ledger_sentinel_owner_detects_in_place_report_mutation -n 1 --dist worksteal --tb=short -q
.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_loaded_invoke_does_not_descend_into_readable_opaque_history -n 1 --dist worksteal --tb=short -q
.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_live_ledger_does_not_open_opaque_prior_run -n 1 --dist worksteal --tb=short -q
.venv/bin/python -m pytest 'tests/test_host_acceptance_contracts.py::test_live_ledger_rejects_unaccounted_top_level_changes[addition]' 'tests/test_host_acceptance_contracts.py::test_live_ledger_rejects_unaccounted_top_level_changes[removal]' 'tests/test_host_acceptance_contracts.py::test_live_ledger_rejects_unaccounted_top_level_changes[identity-replacement]' -n 1 --dist worksteal --tb=short -q
.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_live_ledger_does_not_observe_opaque_interior_mutation -n 1 --dist worksteal --tb=short -q
.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_live_ledger_opaque_snapshot_lifecycle -n 1 --dist worksteal --tb=short -q
.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_orchestrator_unpatched_default_direct_and_loaded_legs_reconcile_exact_runs -n 1 --dist worksteal --tb=short -q
```

Register the new P9 commands in `docs/testing.md` before P9 RED. No already-registered command text changes. Keep `test_results_ledger_never_adopts_collisions_or_deletes_unknown_resources[mutation]` as a recursive control; do not retarget it. The separate opaque interior-mutation control explicitly opts into the same `ResultsLedger` mode as the live integration and proves this change is deliberately not observed and grants no cleanup authority. All `test_live_ledger_*` nodes use that mode on disposable bases, not a separate observer.

P10 operator command is separately recorded after image-tag approval: `scripts/verify_host_acceptance.py "$operator_image_tag"`, executed only by the operator in the approved host environment. Do not execute it as part of this development manifest. The B5 superuser fixture-preparation command remains parameter-dependent and separately approved, never inferred from this manifest.

## Phase dependency table

```mermaid
flowchart LR
    P1["P1: Mutex tracer"] --> P2["P2: Admission allocation"]
    P2 --> P3["P3: Mutex contract"]
    P3 --> P4["P4: Live span"]
    P4 --> P5["P5: DescriptorOps"]
    P5 --> P6["P6: Input wiring"]
    P6 --> P7["P7: UID roles"]
    P7 --> P8["P8: Dist preparation"]
    P8 --> P9["P9: Live accounting isolation"] --> P10["P10: Operator acceptance"]
```

The arrows show delivery order, not every inherited invariant. The table names the earlier evidence each phase consumes; for example, P8 still depends on P4's retained-evidence guarantees.

| Phase | Small behavioral slice / supported boundary | Earlier dependencies and consumed deliverables |
| --- | --- | --- |
| P1 | Minimal acquire → exclude peer → release → peer acquires, through SessionAdmission.mutex | None; delivered baseline and approved P1 contract |
| P2 | Sole full Admission-suite allocation and documentation oracle | P1 validated tracer/cleanup baseline and unchanged existing pool callers |
| P3 | Mutex input refusal, independence, identity and additional lifecycle safety through Admission API and approved external adapters | P1 validated tracer/cleanup contract; P2 validated standalone allocation/oracle |
| P4 | Full fixed-base integration interval through existing direct executable/default-loaded acceptance boundary | P3 validated exclusion, identity and lifecycle controls |
| P5 | Descriptor-relative write/sync/publish/read/link round trip through DescriptorOps | P4 validated ownership/attribution baseline; existing foundation owners and directory capabilities |
| P6 | Resource-free input boundary and injected real acceptance file effects with unchanged policy | P5 validated extended DescriptorOps/compatibility; P4 retained-evidence baseline |
| P7 | Shared foreign-owned input/result/evidence access through approved acceptance tooling invocations | P6 validated injection/driver/resource-free input boundary; P4 fixed-base lifecycle and retained-evidence invariants |
| P8 | Exact two-artifact rerun preparation through scripts/verify_host_acceptance.py <local-image-tag> | P7 validated shared input/dist role access and P4 evidence preservation |
| P9 | Isolate live accounting from historical operator contents | P8 validated preparation contract and existing protected-span/receipt controls |
| P10 | Actual no-repair shared-host rerun and exact-path container readback through operator command/report | P8 validated preparation contract, P9 validated accounting and current handoff |

Do not author tests for a later phase until the current phase VALIDATE gate passes. Within a phase start with one focused behavior test; add only that slice's required boundary/fault controls. If a slice needs another independently failing behavior cycle, split it into an additional numbered phase, update this dependency table and obtain approval before proceeding. Do not accumulate knowingly RED future tests in the current candidate.

## Shared executable stage contract

```mermaid
flowchart LR
    R["RED: demonstrate missing behavior"] --> G["GREEN: implement and pass"]
    G --> I["INTROSPECT: review and rerun affected checks"]
    I --> V["VALIDATE: verify final phase candidate"]
    V -->|"Pass"| N["Next phase may author tests"]
```

RED is evidence of a specific missing behavior, not passing verification. A failed gate blocks progression; INTROSPECT findings that reveal unmet behavior return to the owning stage.

These rules are part of every task below. R = RED, G = GREEN, I = INTROSPECT, V = VALIDATE. A task's concrete artifact and its completion criterion are stated after the arrow.

**RED gate:** approved frozen boundary/seam contract; only necessary callable/importable scaffolding with behavior explicitly absent; one focused final-behavior test through real paths; independently derived expectations; external doubles justified and approved. No internal mocks or private state inspection. Run the registered focused command with complete streams and actual nonzero status; causally attribute failure to missing behavior. Import/syntax/setup/dependency failures do not establish RED. Scaffold creation and test creation are separate tasks; never replace working behavior with a stub. Add same-slice controls before GREEN, each with its exact registered command and causal outcome.

**GREEN gate:** minimum general implementation behind the frozen contract, current slice and required regressions pass. No signature/error/ownership/seam changes, assertion weakening, skips or hard-coded examples. Deliver a generalization explanation. If contract is defective, stop and request reopening RED.

**INTROSPECT gate:** written findings/dispositions for compliance, independent test oracle, duplication, unnecessary abstractions/speculation, hidden complexity, compatibility and lifecycle/cleanup risks. Refactor internals only after GREEN; rerun the focused command after each edit and refresh affected checks. Unmet required behavior returns to its owning stage now, not deferred to final validation.

**VALIDATE gate / C(Pn):** against the final phase candidate, run the focused command, all prior behavioral node commands, full project checks and applicable build/install/specialised commands. A deliberately replaced complete-suite allocation uses its current single authoritative registration: after 2.4, rerun Admission with -n 8, not the superseded historical -n 1 command. Preserve the old command/status as historical evidence, never as a second current registration. Exact shared entry points from repository root:

```sh
uv sync --extra dev --locked
.venv/bin/ruff format src tests host_tests scripts
scripts/check-green
uv run --locked footman --help
uv run --locked python -m footman --help
```

Formatting is a separate write step before G, with extensionless Python files explicitly appended from the reviewed inventory. G accepts no scope/fix arguments: all four fast checks must be attempted; no pytest after failed fast block; full auto/8/8 groups sequentially and stop groups at first failure. Keep one complete G log with command/status/cleanup records and overall status. No skips/xfails/xpasses or plugin disabling. Specialised commands start only after G cleanup settles, use the registered counts/queue, preserve real-base exclusivity and attempt each independently required command. Build uses exactly bare `uv build` in a recorded fresh complete matching-input prepared root, never candidate dist. Install its exact digest-bound successful wheel noneditably into a fresh external venv; run both installed help forms and required foundation imports/tests outside checkout with PYTHONPATH unset. B6 blocks these operations until literal commands, roots, tool prerequisites and installed checks are recorded from the current guides; the command list above is not a substitute for that manifest.

Before RED register a concrete test node and command of this form in testing guidance and the phase record:

```sh
.venv/bin/python -m pytest <approved-existing-module>::<registered-node> -n 1 --dist worksteal --tb=short -q
```

Angle-bracket items are unresolved command inputs, not runnable shell text. Multi-worker identity controls require a separately registered node-scoped command: `.venv/bin/python -m pytest tests/test_admission_pool.py::<registered-node> -n 2 --dist worksteal --tb=short -q`. Resolve the node placeholder before execution; never register a second complete Admission-suite command or silently change the focused command. The only full Admission registration is the planned -n 8 command; extra node-scoped commands do not replace it. Apply approved B1/B2 contracts; apply the B3/B4 execution contracts and resolve B6 command inputs before execution. Regression entry points after the planned Admission registration replacement include:

```sh
.venv/bin/python -m pytest tests/test_admission_pool.py -n 8 --dist worksteal --tb=short -q
.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py -n 8 --dist worksteal --tb=short -q
```

Currently docs/testing.md registers Admission with -n 1. 2.1/2.4 plan replacement of that single registration with the -n 8 command above, not a second registration; until replacement use the existing -n 1 regression command. Preserve the thirteen-row queue and its existing allocations: Admission remains a separately required command: run it alone after G and all thirteen specialised-queue commands and their owned cleanup have settled. Its eight workers never overlap that queue's shared eight-worker allocation or operator/live-base work; no queue row or existing queue allocation is added or changed. Eight xdist workers do not themselves establish mutex contention. The host-contract command remains the existing Phase-11 registration, not real-host proof. Full current specialised coverage is not reduced to these two commands.

Every stage evidence artifact is a self-contained summary of checked revision/local changes, environment, exact commands, actual statuses/counts, significant warnings, cleanup and limitations. Capture complete stdout/stderr temporarily for diagnosis, preserving runner status (no pipeline-status loss). Evidence edits/staging alone do not invalidate checks; checked code/test/config changes require fresh applicable verification. Do not link durable summaries only to container-temporary logs. RED nonzero is never passing final evidence. Expected results below are future acceptance criteria, not observations.

## 1. P1 — Minimal named-mutex tracer bullet

Objective: two real participants sharing one namespace cannot overlap on one case-owned name; the waiting peer enters after release. Scope: valid name/deadline, ordinary exclusion/handoff and the full mandatory lifecycle fault matrix for every new tracer acquisition/cleanup branch. Exclude live fixed base, UID policy, dist and additional mutex semantics. No earlier phase dependency. The approved B1 contract and B6 command prerequisites apply.

### RED
- [x] 1.1 Record the approved B1 tracer contract → phase record applies the agreed context value, argument/result types, errors, side effects and sole release authority before test authoring; any deviation requires explicit approval to reopen the contract.
- [x] 1.2 Add only necessary callable scaffolding without new behavior → import/compile/call succeeds and absence of exclusion is explicitly documented or unimplemented; no working pool behavior is replaced.
- [x] 1.3 Create one real-process exclusion/handoff test → registered node uses direct mutex calls, case-owned name, independent ready/acquired/released observations and bounded timeouts; no inherited fd, internal mock or self-derived expected result.
- [x] 1.4 Create tracer acquisition/cleanup controls → test_named_mutex_tracer_cleanup_authority covers operation-plus-close, sole-close, interruption, repeat and independent release/handoff through existing AdmissionSystem/DescriptorOps seams; new acquisitions may not defer their first lifecycle coverage to P3. Freeze failure authority and once-only cleanup criteria with the tracer.
- [x] 1.5 Record the focused RED execution → exact registered command, complete output, actual nonzero status and explanation demonstrate missing exclusion rather than setup failure; freeze contract and criterion.


### GREEN
- [x] 1.6 Implement the minimum general same-name exclusion/handoff behavior → tracer passes for independently selected valid names using the existing Admission namespace/system, independent files and no CPU-slot acquisition; explain why no example is special-cased.
- [x] 1.7 Document direct API usage and unchanged pool compatibility → current-slice guide names exact invocation/ownership and focused plus existing Admission regression commands pass under the frozen contract.


### INTROSPECT
- [x] 1.8 Review and resolve tracer findings → disposition record covers boundary compliance, real-process oracle, sole ownership, ordinary cleanup and no parallel lock abstraction; any internal edit is followed by the focused check.

### VALIDATE
- [x] 1.9 Execute C(P1) after B6 resolution → final candidate evidence contains all mandated commands/statuses and settled cleanup, with required checks passing; no later-slice tests exist yet.

Completion: P1 RED/GREEN/INTROSPECT/VALIDATE gates pass; deliver approved API record, tracer node/command, implementation/docs and final candidate evidence.

## 2. P2 — Standalone Admission verification allocation

Objective: the documented complete Admission suite has exactly one eight-worker registration, accepts additional node-scoped identity commands and runs alone after the complete specialised schedule. Consume P1 validated tracer/lifecycle baseline. Exclude new mutex/domain behavior; preserve capacity, existing deadlines and thirteen-row queue allocations. Commands are the four Admission registration-oracle nodes and existing host queue/allocation guard nodes in B6, plus the authoritative full suite. P1 still validates with registered -n 1; the new -n 8 command becomes authoritative only in this phase's GREEN.

### RED
- [x] 2.1 Record the requested verification contract → freeze sole full -n 8 registration, standalone post-queue scheduling, permitted node-scoped -n 2 controls, capacity evidence and failure/approval policy. Eight workers do not prove contention or speedup; workers above K and nested uv children may queue within unchanged 120-second envelopes and existing 15/5/20/47-second controls.
- [x] 2.2 Create the Admission documentation oracle/controls → `test_admission_suite_registration` checks:

  ```python
  assert_registered_suite(text, ("tests/test_admission_pool.py",)) == 8
  ```

  The three named negative/positive control nodes reject any duplicate full-suite registration (-n 1/-n 8, -n 2/-n 8, repeated -n 8), reject a lone wrong count and accept an added node-scoped identity command. The duplicate-control node also exercises the existing queue guard on an independently mismatched allocation row. Expected outcomes derive from fixture text, not current parsed allocations.
- [x] 2.3 Record meaningful documentation RED → run the exact B6 node commands; the main oracle fails on current registered -n 1 for the required allocation assertion, while existing protections/fixture controls may already pass. Preserve every actual status and freeze the documentation contract; no artificial failure is required from working controls.

RED exit: exact commands registered, allocation failure causally established and contract frozen independently of mutex RED.

### GREEN
- [x] 2.4 Replace the single full Admission registration in docs/testing.md → -n 8 is authoritative, the obsolete unchanged-worker-allocation sentence explicitly distinguishes this allocation change from unchanged queue allocations, and standalone post-queue scheduling is documented. No second full registration or relaxed oracle.
- [x] 2.5 Document capacity/failure evidence requirements → record requested/resolved outer workers, effective affinity/quota, CapacityDecision capacity/reason, waits, timeout/isolation and cleanup outcomes. Queueing alone is permitted; nonzero/timeout/isolation/cleanup failure blocks acceptance, with no renewed deadlines or automatic -n 1 fallback. Correction or rollback requires recorded evidence and explicit approval where contract changes.

GREEN exit: oracle and controls pass with the frozen command, docs and scheduling policy; P1 behavior remains valid.

### INTROSPECT
- [x] 2.6 Resolve verification-contract review findings → check single registration, node-scoped exceptions, actual scope of existing host guards, worksteal resource isolation and no invented performance benefit. Rerun affected node commands after each internal edit.

INTROSPECT exit: findings resolved without weakening registration, capacity/deadline or isolation requirements.

### VALIDATE
- [x] 2.7 Execute C(P2) and the exact new full -n 8 suite alone after commands 1–19 settle → retain real statuses/counts, outer worker/capacity evidence and settled cleanup. New oracle proves Admission registration; host guards prove only their queue/host allocations. Record timings as observations, not guarantees. No nonzero result is passing verification.

Completion: all four gates pass; deliver registered oracle/controls, updated sole full command/schedule, capacity policy and final candidate evidence before P3.

## 3. P3 — Mutex refusal, independence and lifecycle safety

Objective: callers observe bounded refusal, unrelated names/pool progress, stable namespace identity and once-only failure-safe release. Consume P1 validated tracer/lifecycle contract and P2 allocation/oracle evidence. Exclude actual fixed-base access, UID and dist. Apply approved B1/B2 semantics and observation protocol in phase records before affected tests. A private resolver is not an approved observation channel.

### RED
- [x] 3.1 Record the approved B1/B2 validation, context-use and observation contracts → phase record contains exact exceptions, validation timing, timeout behavior, agreed observation schema and MutexPathCaptured stop semantics before test creation; changes require explicit approval.
- [x] 3.2 Create one focused independent-name/CPU-pool behavior test → registered node proves actual entry while another named mutex is held and unchanged pool slot behavior through supported calls, not private counters.
- [x] 3.3 Create same-slice refusal/identity/lifecycle controls → separate registered nodes cover grammar `[a-z][a-z0-9_]{0,63}`, nonnumeric/boolean/nonfinite deadlines, original deadline expiry, same-name different-provider exclusion, stable lock identity without unlink, distinct worker basetemps/same namespace without live acquisition, and operation-plus-close/sole-close/interruption/repeat/independent release for mutex and shared pool paths through approved adapters; reuse P1 handoff evidence where applicable.
- [x] 3.4 Establish meaningful RED for each missing P3 behavior → complete exact-command records distinguish assertion failure from prerequisites; already working protections receive explicit negative-control evidence rather than fabricated missing-behavior RED.

### GREEN
- [x] 3.5 Implement frozen P3 semantics while preserving P1 → shared private acquisition/validation/deadline/release mechanisms satisfy all P3 nodes and unchanged pool API/capacity/slot filenames; no new public introspection abstraction is introduced for convenience.
- [x] 3.6 Document caller-visible refusal/lifecycle and independent-session limits → guide agrees with approved contract, all current-slice controls and existing pool regressions pass.

### INTROSPECT
- [x] 3.7 Review and resolve safety/compatibility findings → record unsafe-node refusal, adapter/oracle independence, no deadline renewal, stable lock files and owner/failure authority; each refactor reruns P1/P3 affected commands.

### VALIDATE
- [x] 3.8 Execute C(P3) → P1/P3 controls, approved two-worker identity command, mandated checks and independent cleanup all pass on one final candidate.

Completion: approved complete mutex/adapter contract, refusal/identity/independence/fault evidence and current documentation; all four gates pass.

## 4. P4 — Protect the complete fixed-base lifecycle

Objective: the sole live fixed-base test uses exactly one outermost direct mutex over setup through final cleanup without losing retained-evidence attribution. The live consumer is test_orchestrator_unpatched_default_direct_and_loaded_legs_reconcile_exact_runs (unmarked, G group 1); its nested `_delivered_orchestrator_integration` call with `real_base=True` borrows the protected interval and acquires no mutex. test_delivered_orchestrator_integrates_real_build_loader_and_complete_suites calls that helper with real_base=False and is not a live-key consumer. Each invocation has its own Admission namespace, so there are no other eligible live holders in that namespace; cross-invocation/operator exclusion remains a scheduling prerequisite. Consume P3 validated API/identity/fault controls. Exclude UID/dist behavior; retain direct-leg manual two-artifact remedy. B7 blocks final acceptance; no arbitrary 120-second live mutex budget.

Existing post-body branch: tests/test_host_acceptance_contracts.py::_account_for_orchestrator_results registers live-base ledgers for this consumer, including registrations reached through its nested helper. After yield register, its fixture finalizer calls core.reconcile_reservations → ResultsLedger.finish. This is a cleanup branch of the same live consumer, not another eligible live-key holder. The fixture's two other consumers, test_direct_execution_failure_and_parsing_are_inside_receipt_reconciliation_scope and test_direct_observation_does_not_supply_orchestrator_bootstrap, use disposable tmp_path / "fixture-results" bases and never take the live key.

Frozen span boundary: retain the single direct body-level mutex through children/quiescence, the final in-body reconcile_reservations/finish disposition of every registered live ledger, sentinel cleanup and owned-base teardown. Each ledger's substantive finish attempt occurs only inside that span; already-settled repeated calls remain no-ops or re-raise the retained failure under the existing no-retry contract. On success, failure or interruption, the post-body fixture finalizer performs no live-base filesystem access, including reads/stat/inventory or mutation; it may only observe settled state or re-raise the retained failure. Failed cleanup remains unsuccessful, not certified complete or deferred for another filesystem attempt after release. Preserve original failure authority and independent once-only cleanup; no extra mutex, guard fixture/wrapper or post-release live-base filesystem work is authorized.

### RED
- [x] 4.1 Approve the existing executable/default-loaded integration seam and observable coordination contract → enumerate the post-body _account_for_orchestrator_results branch and all its live-ledger registrations, explicitly exclude its two named disposable-base consumers from live holders, and freeze the in-body settlement/no-post-release-access boundary above. Confirm one outermost acquisition before any base setup or pool slot. The nested helper acquires no mutex, including when it takes its existing pool slot; disposable real_base=False calls do not take the live key. Approve externally observable span/finalizer evidence and external process doubles without private inspection. Apply the approved B1 non-reentrant contention policy; the integration contract forbids nested same-name acquisition.
- [x] 4.2 Create focused protected-span behavior coverage → the registered existing direct/default-loaded integration observes mutex coverage from initial inventory/sentinel creation through children/quiescence, every registered live ledger's final in-body reconciliation/finish, sentinel and owned-base teardown, and observes the post-body accounting finalizer without performing its own post-release live-base access. Register test_fixed_base_span_finalizer_performs_no_access_after_release as a separate case-owned-key/disposable-base control: exercise the real accounting/finalizer path on success, operation failure, interruption and retained cleanup failure; record externally that all base filesystem accesses precede span exit and repeated finalization adds none, preserving retained failure authority without retry. A negative control deliberately attempts late access to the disposable base and must be detected by the same oracle. No private ledger-state assertion substitutes for these observations, and no new unguarded live-base test is added.
- [x] 4.3 Create P4 ordering/setup-failure controls on case-owned keys → observations prove mutex-before-pool/reverse release, bounded pool wait allowed, mutex wait under pool forbidden, independent release after pool failure and no base access after failed acquisition; lifecycle branches have the full required fault matrix. Verify through the integration boundary that the nested helper does not reacquire the live key; do not add a separate nested-contention probe.
- [x] 4.4 Record causal RED → registered current-slice commands demonstrate missing complete-span coordination without using unrelated base mutations as expected success; retain all prior evidence.

### GREEN
- [x] 4.5 Apply exactly one direct outermost mutex call to the sole live fixed-base test, leaving its nested helper mutex-free → every registered live ledger reaches its final in-body reconcile_reservations/finish disposition before sentinel/base teardown and mutex release, including failure/interruption paths; the existing post-body fixture finalizer is already settled and performs no live-base filesystem access or cleanup retry. Focused span/finalizer and ordering controls pass while exact-run receipts, P4's full inventory reconciliation (superseded by P9 solely for opaque historical live entries), strict ResultsLedger.finish rejection and original failure authority remain unchanged.
- [x] 4.6 Derive and document finite live budget → record that eligible preceding live holders are absent in the invocation namespace. Justify a finite acquisition allowance from local acquisition overhead and explicit scheduling margin, computed once independently of the pool deadline. Separately measure full hold including pool/uv/cleanup and compare with configured pool/leg/cleanup bounds plus margin; do not derive acquisition timeout from hold time or invent queue/fairness guarantees. Resolve B7 before final G.
- [x] 4.7 Document scheduling and identity/control separation → no-overlap rules remain explicit across sessions/operator activity; case-owned controls do not queue behind live integration. All contention, ordering, timeout and controlled-hold probes use case-owned keys; no live-key contention probe is added. Preserve the documented Phase-11 real-base serialization exception and its pinned text without changing registered commands.

### INTROSPECT
- [x] 4.8 Resolve coordination review findings → audit every enumerated consumer, full hold interval, lock order, original deadlines, external-mutation refusal and no unknown cleanup; rerun affected commands after each internal edit.

### VALIDATE
- [x] 4.9 Execute C(P4) with exclusive real-base scheduling → all prior controls, current integration, budget rationale and required checks pass; record acquisition failures as unsuccessful setup, never skip or passing contention proof.

Completion: approved full-span contract, enumerated protected callers, justified measured budget, docs and final evidence; four gates pass with no unexplained changes within the observed inventory; P9 supersedes recursive observation of opaque historical live entries only.

## 5. P5 — DescriptorOps file-I/O extension

Objective: a caller can write and synchronize bytes, publish by descriptor-relative replacement, read back the exact bytes and observe a symlink target through one DescriptorOps adapter, without transferring ownership to the adapter. Consume P4 validated ownership/attribution baseline. Scope: protocol, thin POSIX methods, foundation tests and necessary adapter compatibility updates only. Exclude acceptance-consumer migration, UID-policy changes, runtime/process/server/check-tool migration and new command owners. B6 supplies concrete scratch paths and prerequisites; no unresolved interface choice remains for these methods.

### Frozen interface

Protocol and PosixDescriptorOps expose identical signatures; all parameters below are positional-or-keyword, no variadic parameters or defaults except those explicitly shown. Built-in types require no new dependency.

```python
def read(self, fd: int, count: int) -> bytes: ...
def write(self, fd: int, data: bytes | bytearray | memoryview) -> int: ...
def fsync(self, fd: int) -> None: ...
def replaceat(
    self,
    src_directory_fd: int | None,
    src_name: str,
    dst_directory_fd: int | None,
    dst_name: str,
) -> None: ...
def readlinkat(self, directory_fd: int | None, name: str) -> str: ...
```

Each method makes exactly one corresponding dynamic OS call and returns its raw result:

```python
os.read(fd, count)
os.write(fd, data)
os.fsync(fd)
os.replace(src_name, dst_name,
           src_dir_fd=src_directory_fd, dst_dir_fd=dst_directory_fd)
os.readlink(name, dir_fd=directory_fd)
```

`None` directory fd preserves OS cwd/absolute-path semantics; absolute names retain OS behavior even when a directory fd is supplied. Acceptance policy must supply validated exact child basenames under held capabilities for destructive actions; this raw adapter performs no normalization, containment or authorization. String readlink inputs yield a string; byte paths and PathLike inputs are outside this typed contract.

Do not copy write buffers, aggregate short reads/writes, retry InterruptedError/BlockingIOError or any other failure, cache aliases of os functions, acquire/close descriptors, change flags or add timeout/cleanup policy. Preserve exception object, subclass, errno and chaining without wrapping. Existing methods/signatures and resource-free PosixDescriptorOps construction remain unchanged. Hashing, complete-I/O loops, synchronization order and release authority stay with callers.

### Exact phase commands

Register these node commands before RED. They name planned tests, not tests already present or executed. Tests use temporary real files and sole foundation owners for acquired descriptors; no raw-fd test cleanup bypasses ownership.

```sh
.venv/bin/python -m pytest tests/test_filesystem_descriptor_operations.py::test_descriptor_ops_file_publication_round_trip -n 1 --dist worksteal --tb=short -q
.venv/bin/python -m pytest tests/test_filesystem_descriptor_operations.py::test_descriptor_ops_extended_signatures -n 1 --dist worksteal --tb=short -q
.venv/bin/python -m pytest tests/test_filesystem_descriptor_operations.py::test_descriptor_ops_extended_delegation -n 1 --dist worksteal --tb=short -q
.venv/bin/python -m pytest tests/test_filesystem_descriptor_operations.py::test_descriptor_ops_extended_failures_are_not_retried -n 1 --dist worksteal --tb=short -q
.venv/bin/python -m pytest tests/test_filesystem_descriptor_operations.py::test_descriptor_ops_extended_fixture_cleanup_authority -n 1 --dist worksteal --tb=short -q
```

Select parameterized functions without case suffix to execute every registered case. New focused node registrations must not introduce a second complete registration for an already registered suite. Final checks also include C(P5), earlier phase commands and existing foundation lifecycle/Admission/affected acceptance regressions from B6; the five commands above do not replace G or specialised registrations.

### RED
- [x] 5.1 Record the exact interface and external OS-double contract above → phase record freezes signatures, single-call delegation, memoryview identity, raw short-I/O/errors, None/absolute-path behavior and unchanged ownership; any deviation requires explicit reopening approval before tests.
- [x] 5.2 Add only callable scaffolding for absent methods → import/compile succeeds and each new method explicitly raises NotImplementedError; leave existing operations intact and acquire no resources in scaffolding.
- [x] 5.3 Create the focused publication round-trip test → test_descriptor_ops_file_publication_round_trip exercises the real adapter and real filesystem through held directories/sole owners: literal non-ASCII/binary bytes are written with caller-owned progress loop, file fsync precedes replaceat, directory fsync follows, caller reads to EOF and independently compares literal expected bytes; readlinkat returns an independently declared relative symlink target, including the approved absolute-path/None-fd case. No production hashing/parser/mock supplies expected results.
- [x] 5.4 Create same-slice signature/delegation/fault controls → remaining registered nodes assert each method's exact signature, exactly one external OS call, unchanged memoryview argument identity, raw partial counts/EOF, forwarded dir_fd keywords, and unchanged OSError/InterruptedError/BlockingIOError/custom interruption identity with no retry/close. The OS-call doubles are approved external-boundary doubles; they do not replace adapter or owner logic.
- [x] 5.5 Establish meaningful RED → execute the five exact commands and retain all actual statuses/output. The round-trip/delegation assertions must fail because callable scaffolding explicitly lacks required behavior, not because of AttributeError/import/setup failures. Signature/protection/fixture-cleanup checks may already pass; never manufacture failures or require all five statuses to be nonzero. Document causes and freeze the contract. Include operation-plus-close, sole-close, interruption, repeated and independent cleanup controls for new test acquisition/wrapper branches through existing owners; no fake fd may reach POSIX.

RED exit: approved recorded interface/seam, callable absent-behavior scaffolding, focused behavior/control tests and causal RED evidence exist; no acceptance migration or UID-policy tests are authored in this slice.

### GREEN
- [x] 5.6 Implement thin PosixDescriptorOps methods and matching protocol declarations → all five focused commands pass through general dynamic OS delegation with unchanged old signatures and no retry/copy/owner or policy additions.
- [x] 5.7 Update adapter compatibility → inventory synthetic, inherited and delegating adapters; synthetic operations model required behavior or reject unsupported unexpected calls explicitly without POSIX fallback, recording/fault adapters observe the new calls where required, wrappers delegate correctly and existing fault controls still reach their intended boundary. Record each affected adapter and disposition; no blanket type suppressions.
- [x] 5.8 Document the extended foundation boundary → filesystem lifecycle guidance states exact new operations, borrowed-fd semantics and caller-owned policy/complete-I/O responsibilities; protocol signature/delegation coverage includes every added method and all current foundation contracts remain intact.

GREEN exit: focused commands and required current regressions pass, compatibility inventory/docs exist and the implementation generalizes to arbitrary supported OS arguments without hard-coded round-trip values.

### INTROSPECT
- [x] 5.9 Resolve foundation-extension review findings → review signature consistency, independent oracle, dynamic delegation, buffer-copy absence, exception authority, fake-fd isolation, owner cleanup and absence of domain policy or speculative APIs. Refactor only GREEN internals and rerun affected exact commands after every edit.

INTROSPECT exit: every finding has a disposition, frozen semantics are unchanged and checks pass on the resulting candidate.

### VALIDATE
- [x] 5.10 Execute C(P5) on the final foundation candidate → the five exact nodes, earlier phase commands, mandated static/full G, foundation lifecycle, Admission and affected acceptance regressions plus independent build/install checks all pass with complete statuses/counts/warnings and settled cleanup; no success is inferred from historical results.

Completion: all four gates pass; deliver frozen signatures, registered round-trip/control tests, protocol/adapter changes, compatibility inventory, updated guidance and current final-candidate evidence. Only then may P6 author adapter-wiring/input-boundary tests. P7 shared-role tests wait for P6 validation.

## 6. P6 — Resource-free inputs and acceptance adapter wiring

Objective: callers observe the real acceptance read/write/publication operations through an injected DescriptorOps, and profile predictions are available without creating a Tooling command coordinator. Consume P5 validated operations/compatibility and P4 attribution baseline. Scope: AcceptanceInputs with the signatures above, dependency scaffolding, bounded driver and routing only the approved acceptance/support paths. Preserve all existing owner-required policy, CLI/report semantics, deadlines and sole owners. Exclude foreign-owner permission changes, automatic artifact removal and new process orchestration. This phase establishes wiring before policy RED; a TypeError/missing driver is never P7 RED.

### Exact commands

Register these planned nodes before P6 RED; parameterized functions execute all variants:

```sh
.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_acceptance_inputs_predict_without_command_coordinator -n 1 --dist worksteal --tb=short -q
.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_acceptance_descriptor_adapter_drives_real_file_operations -n 1 --dist worksteal --tb=short -q
.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_acceptance_descriptor_driver_preserves_lifecycle_authority -n 1 --dist worksteal --tb=short -q
.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_acceptance_descriptor_driver_rejects_invalid_requests -n 1 --dist worksteal --tb=short -q
```

### RED
- [x] 6.1 Record the chosen public input/injection and external-driver contracts → freeze AcceptanceInputs signatures/resource-free construction, four existing Tooling compatibility boundaries, explicit reader ops signatures, dependency-only driver selection, no private/domain mocks and unchanged owner-required policy. P6 records the origin-preserving module load for these tests; P8 separately hardens adversarial validator imports.
- [x] 6.2 Add callable boundary scaffolding before behavior tests → new AcceptanceInputs methods explicitly lack behavior; optional ops parameters are accepted/stored on the existing consumers without replacing their working domain behavior. Provide the bounded driver request/entry/dependency wiring with real original constructors/bootstrap and complete owner-safe observation publication. New driver validation/acquisition/cleanup branches receive their own lifecycle tests. No shared-UID opt-out or artifact removal is implemented here.
- [x] 6.3 Create one resource-free profile tracer → test_acceptance_inputs_predict_without_command_coordinator constructs AcceptanceInputs with a recording external adapter, observes no calls during construction and obtains independently predicted paths/profile bytes through actual read/validation on invocation. It uses no Tooling command coordinator or private instance-state assertion. Scaffolding is callable; missing prediction behavior causes the intended assertion failure.
- [x] 6.4 Create same-slice wiring/driver controls → the other three nodes cover each affected consumer and operation, raw short-write progress through real complete-I/O loops, supported path-scoped errors/interruption, invalid request rejection before entry and sole-owner operation-plus-close/sole-close/repeat/independent cleanup. Expected external traces and literal bytes/paths are independently declared; an unfired fault fails the test. Do not author P7 foreign-owner or P8 deletion tests yet.
- [x] 6.5 Record causal wiring RED → run the four commands with complete output/statuses; distinguish explicitly missing new boundary/effect-routing behavior from incidental imports, TypeError, broken driver or setup failures. Existing protection/control nodes may pass. Freeze the contract only after intended behavior failures are established.

RED exit: importable/callable seam and driver, independent behavior tests, required lifecycle controls and meaningful absent-behavior RED; no domain policy has been weakened.

### GREEN
- [x] 6.6 Implement AcceptanceInputs using one shared read/profile/dist-inventory implementation → resource-free tracer passes for general reviewed profiles; existing Tooling read/read_child/predict/dist_inventory delegate without changed results/errors or duplicated validator logic. No deadline/commands/process-owner state enters AcceptanceInputs.
- [x] 6.7 Route approved acceptance effects and readers through the validated DescriptorOps → all affected open/fstat/read/write/fsync/replace/readlink calls use the selected adapter, including publication/quarantine and explicit ledger propagation, with original policy/owner authority unchanged. Real file-operation and driver lifecycle controls pass; do not mutate generic p.OPS or migrate unrelated runtime/check tooling.
- [x] 6.8 Document input/injection/driver compatibility → testing guidance records the four exact node commands, separate direct CLI versus driver evidence, bounded faults and no production override. Existing helper/runner/direct-loader regressions pass with default ops.

GREEN exit: all current nodes and required regressions pass, input reuse and dependency routing generalize without special-casing test fixtures, and no P7/P8 behavior is prematurely delivered.

### INTROSPECT
- [x] 6.9 Resolve wiring review findings → audit all scoped call sites, selected-instance propagation, no extra command owner/deadline, driver request constraints, no fake-fd POSIX leakage, untouched policy and independent cleanup evidence. Refactor only behind the frozen boundaries, rerunning affected nodes after each edit.

INTROSPECT exit: findings resolved, frozen public semantics preserved and all relevant commands pass.

### VALIDATE
- [x] 6.10 Execute C(P6) on the final wiring candidate → four exact nodes, prior-phase nodes, baseline helper/runner contracts, full G/specialised/build/install checks pass with settled cleanup and current evidence. P7 may now rely on working injection and real operation paths.

Completion: all four gates pass; deliver resource-free input boundary, fully validated adapter wiring/driver, compatibility/docs and final candidate evidence. No missing seam is accepted as UID-policy RED.

## 7. P7 — Role-scoped foreign-owner access

Objective: acceptance tooling can read/inventory authorized foreign-owned shared inputs/results/evidence while unauthorized/runtime roles retain owner-required policy. Consume P6 validated resource-free inputs, adapter wiring/driver and P4 fixed-base ownership baseline. Exclude dist deletion and real-host proof. B3/B6 apply; simulations must not be labeled actual UID access.

### RED
- [x] 7.1 Record the role-specific invocation contract on validated P6 wiring → apply existing exact signatures, role inputs, read/inventory outputs/errors, diagnostics and no-deletion authority; list Tooling profile/source/build/dist traversal, orchestrator/helper/runner, results prior-run inventory and exact evidence readers without approving generic arbitrary-path bypass.
- [x] 7.2 Create one focused end-to-end shared-profile read test → registered node invokes the approved tooling boundary with foreign-owner metadata supplied at the approved external filesystem adapter, derives expected bytes independently and traverses real policy paths.
- [x] 7.3 Create P7 role/lifecycle controls → nodes cover all listed read/inventory roles, no-follow/type/root/origin/hash/OS-access refusal, new-resource/runtime owner-required behavior, operation-plus-close/sole-close/interruption/repeat/independent cleanup, and unchanged prior evidence without cleanup authority.
- [x] 7.4 Establish and freeze P7 RED → complete commands/output/statuses causally demonstrate owner-policy refusal on otherwise accessible fixture paths, not missing OS permissions/dependencies.

### GREEN
- [x] 7.5 Implement explicit role-validated owner opt-outs → approved boundary controls pass with require_owner=False only at audited authorized directory calls; generic writes/runtime/default foundation clients retain normal policy and no repair/escalation is added.
- [x] 7.6 Update policy guidance → filesystem owner-refusal statement is qualified as default policy; testing/configuration/snapshot pins distinguish UID/GID/mode diagnostics from content identity and simulation from actual access.

### INTROSPECT
- [x] 7.7 Resolve role/authority review findings → concrete call-site audit proves no broad generic exception, prior-run deletion authority, identity weakening or new owner leak; rerun affected controls after each edit.

### VALIDATE
- [x] 7.8 Execute C(P7) → all prior phases and current role/doc/fault controls pass; actual cross-UID acceptance remains explicitly unestablished until P10.

Completion: approved scoped access contract, audited calls, controls/docs and current development evidence; four gates pass without claiming actual cross-UID proof.

## 8. P8 — Bounded two-artifact rerun preparation

Objective: operator orchestrator safely prepares exactly its predicted wheel/sdist conflicts, or stops with attributable failure and no build. Consume P7 validated shared reads/dist role and P4 retained-evidence protections. Exclude standalone-helper deletion, broad scans and real Docker execution by Agent. Apply the approved B3/B4 contracts; missing concrete fixtures or B6 commands block only affected execution.

### RED
- [x] 8.1 Approve command/report/external-adapter contract → preserve `scripts/verify_host_acceptance.py <local-image-tag>` and existing return semantics; record the approved B3 boundary and simple B4 dist_preparation schema, compatibility, partial actions, external doubles, deletion authority and publication gate; do not reopen settled report decisions without explicit approval. Record the chosen validator-import boundary: extend the existing _bootstrap pre-import and post-import origin checks to the exact module name _footman_acceptance, validate its lexical regular non-symlink src path and loaded spec origin, and import it only through the existing sole source root before image inspect, dist mutation or helper launch. Wrong-origin preload is rejected before import; ambient poison is ignored when the intended module is selected. Preserve the sole root/src entry, bootstrap_import_root report and duplicate-root guard; no second sys.path entry or duplicate profile validator. Specify rejection diagnostics for wrong origin/missing/corrupt module and exact supported preload/external-environment test seams. Use the P6 AcceptanceInputs boundary for predict(), read()/read_child() and dist_inventory(), constructed with the existing core.ops; existing Tooling uses that same implementation. This settled choice creates no Tooling coordinator and needs no constructor bypass. _Core.commands and its existing OwnedProcess path remain the sole command lifecycle authority; do not prescribe constructor bypass or introduce a second timeout envelope/owner set.
- [x] 8.2 Create one focused same-root two-conflict rerun test → approved executable boundary in a disposable complete-profile root records exact independently expected removals and fresh evidence/build; no candidate dist or operator evidence is modified.
- [x] 8.3 Create current-slice safety/lifecycle controls → nodes distinguish a fresh checkout with no dist/ (empty before/after, two absent actions, no mkdir or unlink before helper, helper allowed), an existing dist/ with absent/one/both conflicts, and inaccessible or unsafe ancestry (preparation fails and helper blocked); validate both before either unlink; symlink/dangling/directory/special/alias/unsafe-ancestry/replacement/changed-identity refusal; permission/read/hash/unlink/evidence/close/interruption/independent/repeat branches; late helper collision and unrelated artifacts unchanged. Register separate validator-import RED nodes: (1) replace the expected `src/_footman_acceptance.py` with a symlink to a valid regular Python file elsewhere in the fixture and require refusal before validator import; (2) leave the expected file intact and preload `_footman_acceptance` from a different absolute path outside the selected `root/src` but inside the fixture, with both `__file__` and `__spec__.origin` pointing to that different file, and require refusal before importing the checkout copy. Both controls require the approved existing preflight diagnostic class before inspect, unlink or helper launch. Test missing and corrupt modules separately for attributable nonzero failure with no unlink/helper and no invented child status. Do not expect refusal for replacement with another valid regular file at the same expected path: these are origin checks, not content authentication. Use only approved preload/filesystem/environment seams in disposable roots, not internal validator mocks. Add a distinct positive ambient-PYTHONPATH-poison control: ignore the poison and import the validated module from the sole intended root, rather than require refusal merely because poison exists. Rerun test_orchestrator_core_rejects_preloaded_wrong_root_before_tools_or_leg_execution and test_orchestrator_core_ignores_ambient_import_and_results_override_environment with the new import present. Record causal missing-behavior RED separately from already-working negative/positive protections.
- [x] 8.4 Create current-slice ordering/status controls → approved external observations require reserve → initial report publish/readback → successful inspect/full-ID → profile and both destination validations → `dist-preparation-before.json` publish/readback → actions/reconciliation/releases → completed report publish/readback → helper. Assert persisted validator origin, profile identity, exact predictions and before-inventory without changing the B4 schema. Separately inject pre-action publication failure and pre-action readback failure with both conflicts present: both files remain intact, no unlink is attempted and no helper launches. Separately fail post-action readback: helper stays blocked and successful removals are not rolled back. Also require no mutation on inspect/profile/config refusal, preserved UV_*/HATCH_*/uv-config parity, ordinary preparation status 1 only without earlier failure, no invented unattempted-child status and no retry/rollback.
- [x] 8.5 Record meaningful P8 RED → exact current-slice commands/output/nonzero statuses identify missing preparation/order behavior; unchanged protections get explicit negative controls; freeze approved schema and acceptance criteria.

### GREEN
- [x] 8.6 Implement exact preparation behind frozen command/report boundary → focused and safety/order controls pass using the single reviewed profile validator and sole dist capability, identity recheck before each at-most-once unlink and both external evidence gates, before unlink and before build. Preserve missing-dist inventory semantics without creating dist/ during preparation or treating unsafe/inaccessible ancestry as absent. Enforce _footman_acceptance lexical/spec/preload and post-import checks in the existing _bootstrap before inspect/mutation/helper acquisition, keeping root reporting and duplicate-root validation unchanged. Consume only the validated AcceptanceInputs prediction/read/inventory boundary; no Tooling process commands, independent deadline, second owner set or competing release authority may enter the orchestrator.
- [x] 8.7 Retarget repeat/default integration expectations → repeat test expects only two recorded removals while preserving unrelated-stale.whl/old report/fresh-directory/failure/no-leg assertions; direct-loaded test removes its manual two-unlink remedy only now, retaining old digests as expectations; unchanged helper/Phase-9/10 collision guards pass.
- [x] 8.8 Document destructive authorization and operator retention → instructions name exactly the two predicted destinations, exclusive root control, optional extra copies and unchanged helper remedies; no ownership flips or broader cleanup are authorized.

### INTROSPECT
- [x] 8.9 Resolve preparation/ownership/report review findings → audit both-entry validation, sole owner, partial failure/first-status authority, report compatibility, validator import-origin refusal and ambient-poison isolation, sole bootstrap root, AcceptanceInputs reuse versus _Core command ownership, unchanged unrelated content and no hostile-writer protection claim; rerun affected commands after each edit.

### VALIDATE
- [x] 8.10 Execute C(P8) → all prior/current behavior, doc pins, helper parity, final build/install and applicable specialised checks pass with settled cleanup and independently bound wheel.
- [x] 8.11 Publish an operator-ready handoff → record exact checked source/build inventories, revision/local changes, development wheel binding, operator command, required preparation and UID observations, prerequisites and stop point; no host work is launched.

Completion: approved executable/report contract, bounded preparation and both retargeted regressions, docs, final development evidence and handoff; four gates pass.

## 9. P9 — Isolate live accounting from historical operator contents

Objective: the unpatched fixed-base integration accepts inaccessible historical runs without traversal or mutation. Complete this development-only phase before starting P10.

### RED
- [x] 9.1 Record causal Docker-free RED → use a disposable base with an unreadable foreign prior run and show the existing observer attempts descendant access and fails. Freeze controls for unchanged fixture contents and unaccounted top-level additions, removals and identity replacements. Separately record causal RED through the real loaded `host_orchestration_support.invoke()` on a disposable base with a readable unclaimed historical child: fail on any attempt to open or descend into it, rather than depending on an OS permission denial. On GREEN observe both sides of child launch and prove the ordinary invocation remains recursive. Add a disposable sentinel mutation control: rewrite `report.json` in place with different bytes of the same length, preserving the directory and file device/inode. Show that the old sentinel owner does not report a preservation failure; on GREEN the same-mode per-mode ledger must accept the unchanged opaque identity, while the sentinel owner must reject the content change before cleanup. Add a disposable control using the live integration's report selection path: give it exactly one new directory with a readable `report.json` but no receipt. Record the old read-before-validation failure; require rejection without any open/read of that report and without claiming or deleting its directory. In the same registered control, accept a real exclusive receipt, move the claimed directory aside, and install a different directory with a readable `report.json` at the claimed name. Assert different device/inode identity and rejection before any acquisition or traversal of the replacement or opening of its report. Exercise reconciliation and independently verify that the replacement directory identity and report bytes remain intact. Claim membership alone must fail this case.

### GREEN
- [x] 9.2 Implement ledger-scoped live accounting → add one explicit keyword-only `ResultsLedger(..., opaque_unclaimed=False)` opt-in, accepting only booleans and fixed for the ledger lifetime. Enable it for the three per-mode ledgers in `test_orchestrator_unpatched_default_direct_and_loaded_legs_reconcile_exact_runs`, the `_account_for_orchestrator_results` registrations with `base == results.DEFAULT_BASE` (including the nested `real_base=True` helper), and `core.retained_results_sentinel` when used with the live default base. Only dedicated disposable P9 controls opt in outside those live consumers; all other default, disposable and patched ledgers remain recursive. Use the same scoped observation for before/after snapshots, untouched/preservation comparison, retained evidence and omitted-venv selection, and post-cleanup residue comparison. Route both `host_orchestration_support.invoke()` observations (before and after loaded launch) through the registered ledger's scoped observation when opted in; ordinary invocations retain the recursive `results_base_inventory()` path. Keep exact new-run receipt and quiescence validation authoritative: collect any required child evidence before recursively observing a new run, and never claim or traverse a novel entry solely because it appears in a name-list delta. Claimed trees retain strict recursive inspection. Classify by exact claim/receipt, never by ownership, current mode or success of an open. Compare opaque pre-existing entries by no-follow top-level name/kind/device/inode only, with no mode or symlink target. Do not openat, open_directory, list_names or read content for an opaque child even speculatively; do not repair, claim or clean it. `retained_results_sentinel`'s own claiming ledger captures the exact claimed sentinel's full no-follow inventory after successfully writing `report.json`, verifies that inventory against the same receipt before sentinel cleanup, and rejects a mismatch with an explicit sentinel-preservation failure. The base snapshot taken before sentinel creation and a recursive read only at teardown are not the sentinel baseline. Per-mode ledgers treat it as opaque. On mismatch retain the changed sentinel and still attempt independent cleanup once without replacing an existing primary failure. Fully reconcile fresh runs by exact receipt. In `test_orchestrator_unpatched_default_direct_and_loaded_legs_reconcile_exact_runs`, select the run only from a validated exclusive acquisition receipt, then verify its current no-follow directory device/inode against that receipt before opening `report.json`. Use the name delta only to reject unexpected entries, never to select a report. Use the same selection path in the disposable control. Public B3 `inventory(base, *, expected_identity=None, ops=None)` retains full recursion and existing driver effects and guards; changing it would require reopening approval. Update `docs/testing.md` at the results inventory/retained operator evidence paragraph and reconcile any P7 wording: distinguish opaque live ledgers from recursive public inventory and ordinary disposable ledgers, with dedicated same-mode disposable controls as the exception. Do not change any registered command text.

### INTROSPECT
- [x] 9.3 Verify authority and span → record the opt-in callers and demonstrate that the registered `test_live_ledger_*` disposable controls exercise the same `ResultsLedger` mode and comparison path as the unpatched live integration; do not accept a parallel test-only snapshot implementation. Audit the loaded disposable control exercises the actual `invoke()` before/after comparison path and detects even an attempted open of a readable unclaimed child. Audit the sentinel baseline and pre-cleanup comparison occur inside the mutex span and do not grant per-mode ledgers any sentinel cleanup authority. Audit that opaque observation grants no cleanup authority, new branches have operation-plus-close, sole-close, interruption, repeat and independent-cleanup controls and retain once-only release and failure precedence, and no fixed-base access occurs after mutex release.

### VALIDATE
- [x] 9.4 Execute C(P9) → demonstrate that the unpatched live fixed-base integration passes with the inaccessible operator run retained in place, run fresh unscoped G and affected receipt/ledger/span controls, and publish attributable evidence before P10. Do not chmod, move or remove retained operator evidence to produce the live demonstration; inaccessible fault fixtures remain case-owned and disposable.

Completion: all four P9 gates pass, with an intact historical live run, registered disposable and live controls, current unscoped G and durable evidence; no operator acceptance is claimed by P9.

## 10. P10 — Actual no-repair shared-host rerun acceptance

Objective: an operator-run candidate exercises actual foreign-owned shared-path operations, automatic conflict preparation and exact-path container readback without repair. Consume P8 validated command/report contract, P9 validated accounting and the current handoff plus all earlier passing phase deliverables. B5 must be resolved. This is a separate environment-dependent behavior cycle; simulations cannot satisfy it.

### RED
- [x] 10.1 Approve actual-host scenario and observation contract → operator identifies image/prerequisites, exclusive root/base window, foreign-owned paths, effective IDs/groups/mode/ACL/mapping observations, expected normal/negative outcomes, exact report readback and no-repair constraints; do not change frozen P8 command/report semantics. Record the host report creator's UID and the container reader's effective UID, accounting for UID mapping so both identify the principals on the same basis. Accept readback only if the reader has a different UID and, without privilege elevation, opens and validates the handed-off `<base>/<run_id>/report.json` directly, without listing the base or selecting a run by timestamp. Do not change permissions, ownership or ACLs between publication and readback. Mode bits alone or a successful same-UID read do not prove cross-UID access.
- [x] 10.2 Prepare the bounded ownership-setup command → after operator-approved fixture path/UID/GID selection, deliver exact privileged host command, symlink/fixture-authority prechecks, named-object mutation scope and post-command owner/mode checks; exclude unrelated checkout/evidence and broad recursive chown. No setup runs before concrete inputs and operator approval.
- [x] 10.3 Record operator-only ownership preparation → operator executes the approved command on the host and returns complete output/actual status; baseline observations confirm the intended foreign-owner roles and access. Nonzero setup status is an unsuccessful prerequisite, not behavioral RED. Freeze permissions/ownership for the measured host-to-container scenario.
- [x] 10.4 Define one operator-executable real-host acceptance scenario → literal command `scripts/verify_host_acceptance.py <operator-approved-local-image-tag>` is expanded and recorded before use, with expected two-conflict actions, normal four-case suite, four targeted negative detections and evidence preservation; expected values derive from scenario fixtures, not actual report fields.
- [x] 10.5 Obtain meaningful missing-behavior evidence if real-host behavior is absent → only operator executes; retain exact command/full output/actual nonzero status and causal analysis. If no required behavior is missing, do not manufacture RED: record the already-satisfied condition and request approval to reclassify this phase as acceptance-only before continuing. Prerequisite/access/environment failures are blockers, not behavioral RED.

### GREEN
- [x] 10.6 Correct only causally established P10 defects through a reopened approved behavior cycle → add approved Docker-free regression where possible, freeze affected contract and obtain fresh RED before implementation; rerun affected preceding validation and publish fresh handoff. If independent behavior is required, split a new phase instead of expanding this one silently.
- [x] 10.7 Obtain successful operator scenario evidence → operator supplies exact fresh run path and actual shell status, complete normal/negative streams, preparation/build bindings and cleanup observations; expected-negative nonzero statuses remain distinct from aggregate success.

### INTROSPECT
- [x] 10.8 Resolve exact-run host evidence findings read-only → independently compare current source/build inventories, wheel/install hashes, same-child provenance, raw statuses/counts/diagnostics, both artifact actions, all resources and foreign-owner observations; no newest selection, repair, deletion or invented wrapper subprocess status.

### VALIDATE
- [x] 10.9 Confirm current candidate applicability and complete acceptance → rerun C(P10) if checked code/test/config changed; require operator host aggregate status 0, normal suite passing without skips/xfails/xpasses, all four targeted negatives with actual nonzero status and intended diagnostics, complete cleanup, independent wheel bindings and actual foreign-owner operations/container readback without intervening chown/chmod. Same-owner-only evidence blocks O5.
- [x] 10.10 Publish self-contained final evidence → include command/environment/revision/local changes/status/count/warning/identity/resource observations per development versus host leg, historical failures separately, no independent-build digest equality claim and all required deliverables/limitations; no unsupported success claims.

Completion: all four gates (or explicitly approved acceptance-only reclassification), O1–O5 traceability and current attributable evidence are complete; unresolved access/resource/identity issues block closure.

## Traceability

The Admission allocation/registration row is a verification-contract deliverable outside product outcomes O1–O5 and the capability spec deltas. It is required for phase completion, not a claim of additional product behavior.

Test names/commands below are deliverables of owning RED contract tasks, not existing coverage claims. A missing approved node or exact command blocks that phase's RED execution and VALIDATE.

| Required outcome | Phase | Supported public seam | Behavioral test deliverable | Final check |
| --- | --- | --- | --- | --- |
| Verification contract: sole full Admission registration at -n 8, standalone post-queue scheduling, node-scoped extra controls | P2 | docs/testing.md registered pytest commands | 2.2 Admission oracle and fixture-text controls | B6 oracle/guard node commands + 2.7 full -n 8 suite and capacity/scheduling evidence; retained by later C(Pn) |
| O1 exclusion/handoff | P1 | SessionAdmission.mutex | 1.3 real-process tracer | registered tracer + C(P1), retained by C(P10) |
| O1 validation/independence/ownership | P3 | Admission API + approved OS adapter | 3.2/3.3 independent-name/pool, refusal and fault nodes | registered P3 controls + C(P3), retained by C(P10) |
| O2 invocation-local span coverage/retained attribution, not cross-invocation serialization | P4 | direct executable/default-loaded integration + approved observations | 4.2 live-span and case-owned post-body no-access/late-access negative controls; 4.3 ordering controls; P3 identity nodes | registered Phase-11 command + budget audit + C(P4), retained by C(P10) |
| Foundation file-I/O prerequisite for O3/O4 | P5 | DescriptorOps/PosixDescriptorOps exact file-I/O methods | 5.3 round-trip and 5.4 signature/delegation/fault nodes | five registered P5 node commands + C(P5), retained by later C(Pn) |
| Input reuse and adapter-wiring prerequisite for O3/O4 | P6 | AcceptanceInputs, Tooling/reader injection and bounded driver | four P6 behavior/driver nodes | four registered commands + C(P6), retained by later C(Pn) |
| O3 role-scoped foreign-owner reads | P7 | approved orchestrator/helper/runner/evidence boundaries | 7.2/7.3 real-policy external-metadata controls | registered P7 nodes/doc pins + C(P7); actual access P10 |
| O4 exact safe preparation and helper parity | P8 | verify_host_acceptance.py command/report | 8.2/8.3/8.4 repeat, safety, validator-origin refusal/ambient-isolation and order/status nodes | registered P8 nodes, both retargets, helper parity + C(P8) |
| O2 opaque live fixed-base accounting | P9 | default-base integration and exact receipts | 9.1 inaccessible prior-run and identity controls | 9.4 live integration + C(P9) |
| O5 actual foreign-owner no-repair rerun | P10 | operator orchestrator and exact supplied report path | approved 10.4 host scenario | 10.9 exact-run audit + current C(P10) |
| Baseline preservation and historical honesty | P1–P10 | existing pool/tooling/dispatcher commands | earlier registered controls and existing exact-run/sentinel regression | every C(Pn), final applicability/coverage record |

## Workflow follow-up

- Archive this change only after every applicable stage/phase obligation is satisfied and independent review approves closure.
