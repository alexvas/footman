# Design

## Context

See `proposal.md` for motivation and baseline references. This change adds Admission coordination, role-scoped shared-UID access and bounded dist-output removal while preserving existing lifecycle, failure and provenance guarantees.

Observed implementation: `tests/admission_support.py` has immutable `AdmissionPool` and `SessionAdmission` with a shared pool, a supplied `AdmissionSystem` adapter for nonblocking flock/time, and sole foundation owners. `tests/admission_plugin.py::admission` already selects the session namespace.

The default-base integration in `tests/test_host_acceptance_contracts.py` now selects exact exclusively acquired run receipts, reconciles before/after observations and preserves a separately owned deterministic sentinel and retained operator runs; `tests/host_results_support.py::ResultsLedger.finish()` correctly rejects unknown changes.

`src/_footman_acceptance.py::Tooling.predict()` already validates the static build profile and ambient/config guards. The helper independently refuses existing predicted outputs. These are reuse boundaries, not replacements.

Preserve existing suite exclusivity and manual-collision policy until the corresponding enhancement is delivered. A candidate containing changed behavior or RED tests must pass affected full verification without excluding tests or narrowing G. Subsequent changes require fresh applicable checks and scoped source/build identity comparison, including test/support edits; actual new-feature/cross-UID acceptance requires a fresh operator leg.

## Goals / Non-Goals

**Goals:** Preserve the reviewed scope, safe lifecycle boundaries, deterministic tests and honest environment-specific evidence while giving rerun tooling its own delivery lifecycle.

**Non-Goals:** No dispatcher API/configuration expansion, new public results/loader/root override, Agent-run Docker/host execution, permissions repair, global owner-check relaxation, new release authority, untracked artifact reuse, commits or index manipulation.

Standalone build helpers and independent build/install fixtures must continue to reject existing output files without deleting or overwriting them.

## Decisions

### 1. Preserve exact-run attribution and retained evidence

Preserve exclusively acquired run/receipt selection, before/after reconciliation, deterministic separately owned sentinel preservation and relevant sole-owner cleanup regressions as baseline invariants. Do not reintroduce the total-base-size assumption, newest/mtime selection, unchecked deltas, unknown-entry deletion or relocation of operator evidence. Keep `ResultsLedger.finish()` strict.

```mermaid
flowchart LR
    Receipt["Exact acquired run receipt"] --> Reconcile["Reconcile runs against before and after inventories"]
    Inventory["Scoped no-follow observations"] --> Reconcile
    Reconcile -->|"Attributable changes only"| Preserve["Preserve unrelated entries and prior evidence"]
    Reconcile -->|"Unknown change"| Refuse["Fail without deleting the unknown entry"]
```

The receipt identifies the exact run; neither timestamps, total directory size nor a sole new name establish attribution. For the unpatched live integration, validate the exclusive acquisition receipt and verify the current no-follow directory device/inode before opening its report. Use the name delta only to reject unexpected entries. A disposable control with exactly one new unreceipted directory and a readable report must demonstrate rejection without opening the report or deleting that directory. The separately owned sentinel remains subject to its own cleanup contract.

### 2. Direct Admission named mutex API

Every fixed-base setup/inventory/acquisition/read-for-reconciliation/cleanup span directly uses:

```python
with admission.mutex("fixed_results_base", deadline=guard_deadline):
    # Initial inventory, direct/loaded legs and final reconciliation/cleanup.
    ...
```

Do not introduce a separate fixed-results guard fixture/wrapper or parallel lock implementation. Extend `tests/admission_support.py::SessionAdmission` with this named-mutex API:

```python
mutex(name: str, *, deadline: int | float) -> ContextManager[None]
```

Construction is resource-free; validate on entry before OS acquisition. Entry returns `None`. Non-string names and nonnumeric or boolean deadlines raise `TypeError`; names outside `[a-z][a-z0-9_]{0,63}` and nonfinite deadlines raise `ValueError`. Expiry raises `TimeoutError`; unsafe nodes retain `UnsafeDescriptorError`, and other OS errors propagate unchanged. Each context is single-use: re-entry after failed entry or completed exit raises `RuntimeError` before new acquisition. Reuse the provider's existing shared-pool directory/system.

Extract shared private safe lock-file acquisition/validation, `AdmissionSystem` nonblocking flock/time observations, absolute-deadline handling and sole-foundation-owner release for `AdmissionPool.acquire()` and mutex. Keep existing pool API, capacity, slot filenames, system injection, construction and callers compatible.

Mutex consumes no CPU slot and is not a capacity-one pool over CPU slot filenames.

Validate names with `[a-z][a-z0-9_]{0,63}` before OS acquisition, without separators/aliases/normalization. Validate finite numeric non-boolean absolute monotonic deadlines as for the pool.

Test same-name exclusion across providers sharing a directory, different-name independence, mutex/pool independence, invalid arguments before acquisition and lifecycle-failure parity for both users of the shared primitive.

Admission is the only namespace authority, as in `tests/admission_plugin.py::admission`:

```python
base = tmp_path_factory.getbasetemp()
directory = base.parent if hasattr(request.config, "workerinput") else base
```

One private resource-free resolver maps validated names to the first path below; the second is the live path, outside the inventoried results base:

```python
directory / f"admission-mutex-{name}.lock"
directory / "admission-mutex-fixed_results_base.lock"
```

Callers do not recompute namespace/path or use `tmp_path`/per-worker basetemp. Keep shared lock name/inode stable while participants may use it; releasing a context does not authorize unlink/recreation.

Acquire before the first base setup/inventory and sentinel creation; hold through all direct/loaded children, quiescence, ledger finish, separately owned sentinel cleanup and any owned base teardown.

There is one live-base consumer per invocation: `test_orchestrator_unpatched_default_direct_and_loaded_legs_reconcile_exact_runs` (unmarked, G group 1). Acquire exactly once at its outermost span. Its `_delivered_orchestrator_integration` call with `real_base=True` acquires no mutex and retains its existing pool acquisition under the outer holder. The standalone delivered-integration test uses `real_base=False` and is not a live-key consumer.

The consumer inventory includes the existing `_account_for_orchestrator_results` fixture's post-body branch: after `yield register`, its finalizer invokes `core.reconcile_reservations(...)` → `ResultsLedger.finish()` for registered entries, including live ledgers registered through the nested helper. This is a branch of the same live consumer, not a second live-key holder. The fixture's other consumers, `test_direct_execution_failure_and_parsing_are_inside_receipt_reconciliation_scope` and `test_direct_observation_does_not_supply_orchestrator_bootstrap`, use disposable `tmp_path / "fixture-results"` bases and do not acquire the live key.

Live fixed-base accounting opts into one keyword-only boolean, `ResultsLedger(..., opaque_unclaimed=True)`. The default is `False` and preserves recursive comparisons. Only the three per-mode live ledgers, fixed-base accounting registrations (including the nested `real_base=True` helper), the fixed-base sentinel's own ledger, and the dedicated disposable P9 controls opt in. Use the same ledger-scoped observation for before/after, preservation, retained evidence and omitted-venv selection, and final residue comparison; only exact claims authorize full recursive reads of a child in this mode. The live fixed-base integration treats pre-existing entries it does not own as opaque: enumerate direct names and compare no-follow kind/device/inode before and after, without opening a prior child, testing its owner or granting cleanup authority. Disappearance, identity replacement or an unaccounted addition is still a failure. After writing the sentinel report, the sentinel's own claiming ledger records a full no-follow inventory of that exact claimed tree. Under the same mutex, it compares against this baseline before cleanup. Its earlier base snapshot does not cover the newly created sentinel and a recursive read only at cleanup cannot detect a change. Per-mode live ledgers see the sentinel as an opaque prior entry. A disposable control changes the report bytes in place without changing either inode or file length: per-mode comparison accepts the top-level identity, while the sentinel owner reports the mismatch and retains the changed tree without suppressing independent cleanup. Fully reconcile newly acquired runs by exact receipt. Classification depends on exact claim/receipt, never child access or permission changes. Opaque entries exclude mode and symlink target and are never opened or traversed. Public `inventory()` retains its frozen B3 signature and recursive behavior. In a disposable base, assert the contents of an inaccessible, foreign-owned prior-run fixture independently of the live observer; prove no descent or mutation and reject unexpected changes to its top-level entry. Do not claim the live identity comparison proves historical file-content equality. The loaded `host_orchestration_support.invoke()` must use the registered ledger's scoped observation for both its pre-launch and post-launch snapshots; those are not independent recursive walks of the live base. Ordinary invocations retain recursive results inventory. Preserve exact receipts and quiescence as the prerequisites for inspecting new claimed trees; a new top-level name alone grants no authority. In the disposable loaded-path control, the unclaimed historical child is readable and any attempted acquisition or descent fails the control before or after launch.

Freeze the span boundary at in-body settlement and teardown: every registered live ledger reaches its final `reconcile_reservations`/`finish()` disposition inside the single body-level mutex, before sentinel cleanup, owned-base teardown and release. Each ledger's substantive finish attempt occurs only there; already-settled repetitions retain existing no-op/retained-failure semantics. After release, the fixture finalizer performs no live-base filesystem access, including reads/stat/inventory or mutation, on success, failure or interruption. It may observe settled state or re-raise the retained failure, but cannot retry filesystem work or certify failed cleanup as complete. Preserve original failure authority and once-only independent cleanup; no separate guard fixture/wrapper or additional acquisition is introduced.

Observe this boundary through approved external filesystem/coordination seams, including the actual post-body finalizer without observer-initiated live-base access after release. Its separate case-owned-key/disposable-base control exercises the real accounting/finalizer path on success, operation failure, interruption and retained cleanup failure, proving that repeated finalization adds no base access. The same oracle must detect a deliberately attempted late disposable-base access. Private ledger flags alone are not span evidence; no unguarded live-base fault control is added.

Do not wrap the helper or nest same-name acquisition: a separate open file description can conflict with the same process's outer flock. Separate same-name contexts are non-reentrant contenders against their original deadlines, including in the same process; no recursive privilege or process-local detector is added. Each context object is single-use. The integration uses a single holder regardless.

Lock order is mutex before any `admission.shared_pool.acquire(...)`, never mutex acquisition while holding a pool slot. Bounded pool waiting under mutex is explicitly allowed with its unchanged deadline. Release pool before mutex; retain mutex through final fixed-base cleanup.

Independent pool release failure cannot suppress once-only mutex release. Preserve an active operation/interruption over ordinary release failures, make sole-close failure visible and release only actually acquired resources exactly once.

The mutex does not serialize operator activity; unknown external mutations still fail closed without deletion. Separate pytest invocations retain disjoint admission namespaces; follow the documented no-overlap rules for fixed-base suites rather than claiming a session mutex serializes independent invocations.

```mermaid
sequenceDiagram
    participant T as Live test body
    participant M as Named mutex
    participant P as CPU pool
    participant F as Accounting finalizer
    T->>M: Acquire before base setup
    T->>T: Inventory and create sentinel
    T->>P: Acquire slot for nested work
    T->>T: Run direct and loaded legs and quiesce
    T->>P: Release slot before releasing mutex
    T->>T: Settle all ledgers and tear down owned resources
    T->>M: Release
    F->>F: Observe settled state or re-raise retained failure
```

The nested helper does not reacquire the mutex. After release the finalizer can observe the in-memory outcome, but it cannot read, stat, inventory or mutate the live base. The sequence shows the normal path; a pool-release failure still cannot suppress mutex release.

### 3. Separate live identity from case-owned contention

```mermaid
flowchart LR
    W1["Worker 1 basetemp"] --> Capture["Capture selected live path"]
    W2["Worker 2 basetemp"] --> Capture
    Capture --> Stop["Stop before opening the live lock"]
    A["Process A holds case-owned lock"] --> B["Process B waits on the same case key"]
    B --> Release["A releases; B enters"]
```

The upper path proves name selection, not acquisition. The lower path exercises real exclusion and handoff in the same Admission namespace without competing for the live key.

A two-worker RED identity control records worker IDs, each basetemp path/device/inode, namespace path/device/inode and absolute live lock path. Prove distinct worker basetemps select identical namespace/path through approved capture-only AdmissionSystem/DescriptorOps adapters: record the attempted external lock path and stop before opening/acquiring/contending the live lock. Invoke the public mutex boundary, not the private resolver. Capture-only observations establish path selection, not actual acquisition; case-owned delegating adapters separately observe real file identities.

Use one real-process exclusion and successful handoff control through direct mutex calls; reuse its evidence rather than duplicating real-contention probes:

```python
admission.mutex(f"fixed_results_base_{case_id}", deadline=...)
```

Timeout/failure, ordering and sole-owner/matrix-A controls use case-owned keys and approved adapters where applicable. Use the same resolver and namespace, but a distinct key/basename shared by participants, with name-valid case ID recorded before child/worker launch.

Record short bounded hold/observe/handoff budgets, ready/acquired/released observations and actual monotonic timings. Path equality alone is not a handoff proof. Do not let standalone controls queue behind or delay live integration.

All contention, ordering, timeout, controlled-hold and lifecycle-fault probes use case-owned keys. Verify that the integration never makes a nested same-name acquisition; do not add a separate nested-contention probe. Rely on the supported platform's flock contract rather than retesting it; deterministic adapter controls cover our deadline and error handling. Live coverage establishes the protected interval and retained attribution, not exclusion between independent invocations.

Record the sole-holder inventory: there are no eligible preceding live holders in the invocation namespace. To justify the acquisition budget, retain cold/warm case-owned samples under declared workloads and actual live uncontended acquisition observations; propose D as the largest retained successful request-to-entry duration plus a justified positive scheduling margin, rounded upward to 0.1 second. Record all failures rather than filtering samples. Compute the live deadline once from request-start plus D, independently of the unchanged pool deadline, without renewal. Pin actual observations, assumptions and the calculation before validation; no numeric budget is claimed in this plan.

Separately measure full hold including pool wait, all legs/real-uv work, quiescence/reconciliation and cleanup, and compare with configured pool/leg/cleanup bounds plus margin. Neither whole-group elapsed nor full hold derives an acquisition timeout without a queue. New live consumers require renewed contract/inventory review. Acquisition failure remains unsuccessful setup with no protected access.

Preserve the documented Phase-11 real-base serialization exception and its pinned text: session mutexes cannot serialize independent invocations or operators. No arbitrary-load immunity or fairness is claimed.

### 4. Narrow shared-root UID policy

```mermaid
flowchart LR
    Tooling --> Inputs["AcceptanceInputs"]
    Core["_Core"] --> Inputs
    Inputs --> Ops["Selected DescriptorOps"]
    Tooling --> ToolCommands["Existing Tooling command lifecycle"]
    Core --> CoreCommands["Existing orchestrator command lifecycle"]
```

Only read, prediction and inventory logic is shared. `AcceptanceInputs` acquires nothing at construction and does not own either command lifecycle. The adapter does not confer access or cleanup authority: foreign-owner access remains limited to reviewed path roles, and permissions still apply.

Use the `DescriptorOps` extension as the single filesystem-effects seam. Protocol and PosixDescriptorOps share these exact signatures; parameters are positional-or-keyword, with no defaults:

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

Each method performs exactly one dynamic corresponding os call. replaceat forwards directory fds as src_dir_fd/dst_dir_fd; readlinkat forwards dir_fd. None and absolute paths retain OS semantics. Use string paths; bytes/PathLike inputs are not part of the typed contract. Acceptance deletion still requires validated exact child basenames under held capabilities; adapter methods do not authorize paths.

write forwards bytes/bytearray/memoryview without copying; return raw short-I/O counts/bytes and propagate exceptions unchanged, with no retry, wrapping, flag changes, acquisition or close. Complete-I/O loops, fsync order and sole-owner release remain caller responsibilities. Do not add a parallel I/O adapter or attach acceptance I/O to AdmissionSystem.

Introduce the resource-free `AcceptanceInputs` in `src/_footman_acceptance.py`, with this constructor and public method contract:

```python
AcceptanceInputs(root: str | Path, *, ops: DescriptorOps | None = None)
read(path: str | Path) -> bytes
read_child(parent: DirectoryDescriptor, name: str) -> bytes
predict() -> tuple[Path, Path]
dist_inventory() -> list[dict[str, object]]
```

It stores root/ops without acquisition; it has no deadline, command history, process owners or shutdown. Operations create only their ordinary local foundation owners.

`Tooling` preserves its existing four method boundaries using that same implementation and receives an optional keyword-only adapter, preserving root/timeout arguments and using a fresh `PosixDescriptorOps` by default:

```python
ops: DescriptorOps | None = None
```

For dist preparation, `_Core` constructs `AcceptanceInputs` with the core adapter, never `Tooling`, for profile prediction and dist/read operations after the chosen bootstrap checks:

```python
AcceptanceInputs(root, ops=core.ops)
```

Use the existing helper/tooling import boundary for input reuse when migrating existing `_Core` effects. The new orchestrator validator import requires origin refusal controls. The validator is shared once, not copied; no constructor bypass or unbound duck-typed Tooling call is used. _Core retains its existing foundation-tuple adapter rather than receiving a second one. Acceptance-specific readers/results operations explicitly receive and propagate the chosen adapter, without changing generic MCP p.OPS.

Fault controls use an approved test-only driver in a separate process, connecting the adapter at constructor/bootstrap dependencies before invoking the real entry boundary. Use dependency-only injection and a finite path-scoped fault schema. Do not add public CLI/env injection switches, replace domain methods, stub validators or inspect private state. Direct executable controls run separately without injection to establish production wiring. Faults are limited to independently selected case-owned paths/identities; adapters acquire no release authority. Driver observations are separate from production reports and do not establish CLI equivalence, actual cross-UID access or success from an expected error. No arbitrary callable/code payload or domain-policy substitution is allowed.

Migrate only src/_footman_acceptance.py, scripts/verify_host_acceptance.py and scripts/run_host_acceptance.py, plus necessary role-scoped acceptance readers/test support and compatibility updates. Unrelated runtime, process/server I/O, check tooling and generic MCP behavior are outside scope. Synthetic adapters must never delegate fake fds to POSIX; recording/delegating adapters and existing OS fault controls require explicit compatibility checks.

The foundation boundary must already work, including signatures, single-call delegation, short-I/O/error propagation and ownership, before testing acceptance policy. Establish resource-free input reuse, constructor/reader injection and routing of existing effects under unchanged owner-required policy before changing the UID policy. Missing methods, `TypeError` or a nonfunctional driver do not demonstrate a UID-policy defect.

For acceptance tooling only, allow foreign directory ownership for physically selected shared checkout input reads/inventories (scripts/src/tests/host_tests/build inputs), fixed results ancestry/base access, exact supplied retained-evidence reads and the explicitly authorized dist capability in decision 5.

Use existing `DirectoryDescriptor` operations with explicit `require_owner=False` only at role-validated calls. Retain no-follow/type/regular-file/root/origin/containment/source/build hash and OS access checks.

No global default change, arbitrary-path exception, CLI/env bypass, recursive chown/chmod, sudo, escalation or automatic permissions repair. Record UID/GID/mode diagnostically, not as content-identity keys; missing OS access remains nonzero prerequisite/evidence failure.

Call-site inventory:
- `src/_footman_acceptance.py::Tooling.read()` (including `predict()`'s pyproject read), `inventory()` root/descendants and `dist_inventory()` root/dist. `read_child()` borrows an already role-validated capability.
- `scripts/verify_host_acceptance.py::_Core` shared-input read/inventory, fixed results setup and authorized dist access.
- `scripts/build_acceptance_wheel.py` and `scripts/run_host_acceptance.py` Tooling shared-input use, so failure is not merely moved to a child.
- `tests/host_results_support.py::_snapshot/_inventory` read-only recursive traversal for public inventory and recursive controls; P9 supersedes recursion only for opaque entries in live ledgers; `tests/host_orchestration_support.py::prepare_default_results_base`; delegated input/exact-role evidence reads.

Do not broadly change generic Tooling/_Core/support reads/writes. New run/workspace/scratch/generated resources retain exclusive acquisition, attributable receipts, normal owner validation at creation/use and sole cleanup authority.

Read access to an old shared run grants no deletion authority. Only the two authorized dist unlinks use that shared role. Runtime snapshot owner refusal/safe retention, output reservation, service/package provenance and unrelated foundation clients stay unchanged.

Implement this before dist preparation uses `Tooling.predict()`/`dist_inventory()`. Docker-free controls explicitly cover foreign-UID profile reads, source/build/dist traversal and recursive test-side prior-run inventory in the P7 controls, not just base opening. P9 retains those controls and adds opaque live-ledger controls separately.

Inject foreign-UID fstat to prove policy decisions; actual operations/no-follow/type controls use accessible fixture-owned paths without root/chown. These are simulations, not proof of Unix/group/ACL/mount mapping access.

Actual cross-UID acceptance separately requires a fresh operator host run and exact-path container readback without intervening ownership/permission repair.

Before that measured scenario, the operator may deliberately prepare foreign ownership on dedicated test-owned fixture objects. Select exact symlink-free paths, numeric UID/GID and access requirements first; the Agent then supplies a bounded command and pre/post checks for operator execution with superuser privileges on the host that contains the approved fixture checkout. No broad recursive chown, unrelated resources or Agent privileged execution. Record actual setup output/status separately; a setup failure is a prerequisite failure, not RED. Freeze ownership/permissions from measured host-run start through container readback. Record each environment's effective UID/GID, relevant groups, observed owners/modes and actual operation outcomes, with ACL/mapping details observed or unknown.

If foreign ownership/access was not actually exercised, retain cross-UID verification as pending; no same-owner or simulated result substitutes. This does not authorize Agent host execution or add root prerequisites to G.

### 5. Orchestrator-only two-destination dist preparation

```mermaid
flowchart TD
    Inspect["Successful image inspection"] --> Predict["Validate profile and predict exactly two paths"]
    Predict --> Validate["Inventory dist and validate both destinations"]
    Validate -->|"Both valid"| Remove["Record absence or unlink each authorized conflict once"]
    Remove --> Reconcile["Reconcile inventory and settle independent releases"]
    Reconcile --> Publish["Publish and read back complete report"]
    Publish -->|"Verified"| Helper["Launch helper for independent revalidation"]
    Predict -->|"Failure"| Stop["Stop; retain partial evidence where possible"]
    Validate -->|"Either invalid"| Stop
    Remove -->|"Failure"| Stop
    Reconcile -->|"Failure"| Stop
    Publish -->|"Failure"| Stop
```

An invalid second destination blocks deletion of the first. A failure after an unlink does not undo it, and a failure to publish or read back the report blocks the helper even if the in-memory report was complete.

The operator invocation authorizes one preparation of exactly the two profile-predicted outputs in the physically selected root/dist (currently `footman-0.1.0.tar.gz` and `footman-0.1.0-py3-none-any.whl`).

This explicit extension supersedes only the baseline orchestrator's manual-conflict refusal/remedy; standalone helper and Phase-9/10 collision/double-invocation parity remain unchanged. No helper bypass flag is introduced.

Pin main() order: reserve external evidence → initial report publish/readback → successful Docker image inspect/full-ID validation → profile and both destination validations → pre-action evidence publish/readback → record absence or unlink → reconcile inventories and settle releases → completed preparation report publish/readback → controlled build helper.

Root/foundation/tool prerequisites precede mutation. Nonzero inspect keeps its actual status and skips preparation/build; malformed full ID also prevents deletion.

Use the single reviewed `src/_footman_acceptance.py::Tooling.predict()` through the existing validated sole root/src bootstrap with checked module origin, no duplicate validator or second import root.

Extend existing `_bootstrap()` pre-import and post-import module-origin validation to the exact name `_footman_acceptance`. Before import, require its lexical src path to be a regular non-symlink file, check any preloaded module against that path/spec and reject wrong origin. Import it through the existing single root/src entry, then validate the selected module file/spec origin. All checks precede image inspection, dist mutation and helper launch. Keep `bootstrap_import_root`, the sole root/src entry and duplicate-root guard unchanged.

Register independent refusal controls in disposable roots. For the lexical-path control, replace the expected `src/_footman_acceptance.py` with a symlink to a valid regular Python file elsewhere in the fixture; `_bootstrap()` must reject the symlink before importing the validator. For the preload control, keep the expected file intact and preload `_footman_acceptance` from a different absolute path outside the selected `root/src` but inside the fixture, with both `__file__` and `__spec__.origin` pointing to that different file. Reject the preload before importing the checkout copy. Test missing and corrupt validator files separately. Require attributable preflight failure before inspect/unlink/helper launch, without invented child statuses. These checks establish lexical path and module origin, not content authenticity: replacement with another valid regular Python file at the same expected path is outside the refusal contract. Rejecting that case would require an independently trusted content identity verified before import; no such check is specified. Separately prove that ambient PYTHONPATH poison is ignored when the correct module is selected; ambient poison alone is not a refusal condition. Existing wrong-root Footman preload and ignore-ambient controls remain required regressions with the new import present.

Use the validated `AcceptanceInputs` prediction/read/dist-inventory implementation with `core.ops`. Keep the four public operations unchanged: the public `dist_inventory()` owns its local capability as before and delegates to the private `_inventory_held_dist` traversal. P8 alone calls that traversal with the caller-validated, borrowed `dist` capability and requests attribution metadata; the traversal does not release it. The orchestrator may also call the pure module-private `_dist_identity` on an existing `stat_result` for the final comparison, without I/O or ownership transfer. These are the only additional private input-boundary calls. Existing Tooling delegates to the same implementation while retaining its own unchanged command API for helper/runner callers. The orchestrator does not construct Tooling: `_Core.commands` and its existing `OwnedProcess` path retain sole command ownership, timeout envelopes and release authority.

Preserve static project/name/version/readme/pinned backend/default wheel configuration and ambient UV_*/HATCH_*/discovered uv-config refusals. `_Core.environment()` retains those relevant settings: parent/helper guard-parity tests must prove no unlink/build for unsupported settings/profile. Predictions never come from cwd/glob/dist scanning/newest/mtime/metadata subprocesses.

Inventory no-follow and validate BOTH predicted entries and ancestry before unlinking either. Missing entries are recorded no-ops. Preserve `AcceptanceInputs.dist_inventory()` semantics for a genuinely absent `dist/` beneath the safely validated checkout: record `before: []`, `after: []` and two `absent` actions without creating `dist/` or attempting unlink. The helper may proceed after both evidence gates. Inaccessible or unsafe ancestry is a refusal, never an empty inventory. Only stable ordinary regular files with attributable identity may be removed by exact basename through one sole dist directory capability after identity recheck, with sole owners for inspected descriptors.

Refuse symlinks including dangling ones, directories, special nodes, aliases, unsafe ancestry or changed identities before unsafe deletion/build. Foreign UID alone does not refuse the authorized shared dist role; OS access and all other checks apply.

Replacement controls mutate the fixture before the final identity recheck, so the actual check can refuse deletion. The B3 test driver may use the existing `replace_entry/statat` seam or the P8-only `replace_after_readback` seam. The latter runs after the selected positive-count EOF read of the exact case-owned `dist-preparation-before.json` and before any unlink, with a separately declared regular scratch source and regular `dist` destination. Record before/after identity without descriptor ownership or a production hook. Do not inject a replacement inside unlinkat or require protection against a namespace change after the final check: this is not atomic compare-and-unlink or hostile-writer protection.

No recursive deletion, permissions repair, hostile-writer protection claim or deletion of a detected replacement/unknown entry. Exclusive operator control of the selected root during preparation/build is a prerequisite.

After validating both destinations and before any unlink, publish `dist-preparation-before.json` in the current run's external evidence directory and read it back to verify its contents. Record the resolved root, validator module name and verified source origin, validated profile identity, exact root-relative sdist and wheel predictions in that order, and the complete before-inventory with conflict type/device/inode/size/SHA-256. Keep this pre-action record separate from the frozen `dist_preparation` object, and do not overwrite it with action results. A write or readback failure at this gate leaves both destinations untouched and blocks the helper. Retain post-action inventories and actions separately from helper pre-build/produced inventory, command/status and exact-wheel binding.

A complete report/readback is required; evidence failure blocks build. Use a distinct structured `dist_preparation` observation, not a child command/status or runner-leg preparation record. Keep top-level report `schema_version=1` and give this nested object its own `schema_version=1`. Do not reuse per-leg `preparation_outcomes` or runner reports. Historical reports lacking this object are not evidence of the new rerun contract; its semantic acceptance must be checked separately from the existing completion-envelope reader.

`dist_preparation` is `null` before preparation begins, including inspect refusal. Once preparation begins it has exactly `schema_version`, `root`, `before`, `actions`, `after`, `complete` and `error`, without a separate state machine or per-file observation-status objects.

- `root` is the resolved absolute checkout string. `before` and `after` are common no-follow inventories; preserve path/kind/hash/link information and record device, inode and size for attribution. Use `null` for unavailable inventories, retaining a failure diagnostic rather than reporting an empty list.
- `actions` is empty until valid predictions exist, then contains exactly two rows in sdist-then-wheel order. Each row contains only the exact profile-predicted root-relative `path` and a `result`, initially `not_attempted`. A validated no-op is `absent`, a successful unlink return is `removed`, and a destination validation/unlink failure is `failed`. A general profile, inventory or publication failure need not mark an unattempted unlink failed.
- `complete` is boolean and is true only after both destinations and unrelated entries have been reconciled, the after-inventory obtained and independent local releases settled without failure. On success `error` is `null`. On failure it contains exactly the string fields `stage`, `type` and `message` of the authoritative error; distinguish profile, before-inventory, validation, unlink, after-inventory, release and publication/readback failures. Do not invent child statuses or promise durable evidence if storage fails.

Validate both destinations before removal. Preserve partial actions on failure, set complete=false and record stage/type/message where evidence storage permits, with no retry or rollback. A complete=true result with error=null and reconciled inventories/releases must be successfully published/read back before helper launch; publication failure still blocks build and cannot certify success. Retain an incomplete observation with the authoritative error where possible. Successful acceptance requires two `absent` or `removed` actions, consistent inventories and successful evidence/cleanup observations.

After successful inspect, ordinary preparation refusal/read/hash/unlink/close/publication/readback failure sets `first_unexpected_status=1` only if no earlier failure exists. Preserve stage/partial actions and first failure through final publication and independent cleanup. Successful inspect status 0 is not failure. Interruptions retain original authority and termination semantics.

Skip helper/uv/install/legs on failed preparation; no status exists for an unattempted child. Attempt each unlink at most once, stop on failure/interruption, release independent owners once, and never retry/rollback/restore/continue silently.

The helper independently revalidates profile/absence/identities and still refuses late collision without another cleanup pass.

Preserve unrelated dist entries, source/index/HEAD/refs, all old runs/workspaces/evidence. Disclose bounded destructive removal of the two prior artifacts so operators retain extra copies if desired. Docker-free tests modify only disposable complete-profile roots, never candidate dist or actual operator evidence.

Cover missing dist, existing dist with none/one/both regular conflicts, inaccessible or unsafe dist ancestry, separate pre-action publication and readback failures with both prior files unchanged and no helper, post-action readback failure with no helper and no rollback, unsafe second entry before any deletion, alias/replacement-before-final-recheck/changed-identity/permission/partial-unlink/evidence failures, interruption, each attempted-once observation, late helper collision and full lifecycle matrix.

Retarget both existing tests, not only new cases:
- `test_orchestrator_core_repeat_reserves_fresh_evidence_without_reusing_prior_report`: `tests/host_orchestration_tool.py` writes both artifacts on first success. Replace whole-prepared-dist-unchanged on rerun with exactly those two removed/recorded, while `dist/unrelated-stale.whl`, old report/evidence and candidate dist stay unchanged. Keep fresh-directory/no-report-reuse, controlled build-failure status and no-leg assertions.
- `test_orchestrator_unpatched_default_direct_and_loaded_legs_reconcile_exact_runs`: remove the direct leg's test-side two-unlink remedy when this feature is implemented; keep previous bytes/digests only as expectations/evidence and make orchestrator preparation the sole removal authority. Retain the manual remedy until automatic removal is implemented and validated.

### 6. Verification and scope transfer

Reuse existing build-input preparation and the admission-protected build/install fixture for smoke coverage; full-source integration remains separate. Keep specialised registrations sequential and run the full Admission suite alone. Planned commands are not verification evidence and do not justify a new committed check runner.

Each phase's corrective RED controls precede that phase's GREEN; validate the slice before authoring the next phase's tests.

Matrix A covers every new acquisition/read/hash/unlink/report/release branch: operation-plus-close, sole-close, interruption, repeat and independent cleanup, plus handoff/concurrency where applicable. Every acquired raw fd/stream/process has exactly one appropriate foundation owner; no GC release, close retry, double owner or renewed cleanup budget.

Reconcile `docs/testing.md`, `docs/python-checks.md`, Admission guidance and configuration/snapshot contract pins. Update `docs/filesystem-lifecycle.md`'s unqualified foreign-owned-directory refusal sentence to default owner-required operations with the explicit domain opt-out, without relaxing defaults or cleanup authority. Document exact preparation actions, retained artifacts and unchanged standalone-helper remedies; do not require ownership flips.

Format Python separately before unscoped `scripts/check-green`; attempt all four fast checks, launch no pytest on failed fast block, run all three full groups sequentially only on successful prerequisites and stop at first failed group.

Retain one complete G log with raw commands/status/cleanup and overall status; no skips/xfails/xpasses, exclusions or plugin disablement.

Refresh applicable registered phase/specialised/Admission suites, independent bare build/help/fresh exact-wheel install, coverage mapping and owner/identity/preparation audit.

Preserve historical failed G/RED/owner-refusal attempts as unsuccessful history. Current checks bind the checked revision/local changes, environment and applicable source/build identities; no changed code/test/config borrows historical success.

Publish updated scoped identities/handoff, stop for a fresh operator-only host run and inspect the exact supplied path after container resumption. Bind each leg's independent successful build/wheel without demanding equal independent wheel digests. Require actual cross-UID observations separately as above.

Record the applicability of existing evidence separately from fresh enhancement checks. Final acceptance requires current mutex/UID/dist behavior and actual cross-UID proof; existing dispatcher acceptance cannot substitute.

## Risks / Trade-offs

- Session mutexes do not serialize independent pytest invocations or operator actions → preserve documented suite scheduling/exclusivity and fail unknown external changes.
- Long protected integration could exhaust arbitrary waits → measure full live hold and justify finite budget/queue assumptions; keep standalone controls off the live key.
- Shared UID opt-out could leak into deletion → enumerate roles and retain normal generated-resource/runtime owner checks and sole authority.
- Bounded artifact removal can be partial → retain external intent/actions/failure, stop without retry or rollback; never invent build status.
- Existing acceptance could be mistaken for proof of new behavior → require independent current verification for each enhancement.

## Admission suite allocation

Replace the single `tests/test_admission_pool.py` registration in `docs/testing.md` from `-n 1` to `-n 8` independently of the mutex implementation. Do not add a duplicate full-suite registration or change the existing thirteen-row queue allocations.

The requested execution contract is complete standalone Admission verification under eight worksteal workers, without changing capacity, deadlines or isolation. Run this command alone after G, all thirteen specialised-queue commands and their owned cleanup have settled. It does not share or exceed that queue's concurrent eight-worker allocation. Update the documentation sentence about unchanged allocations to distinguish the Admission change from unchanged queue allocations.

Add an Admission-specific documentation oracle using `assert_registered_suite` and negative controls rejecting any second full-suite registration, including extra `-n 1`, extra `-n 2` and duplicate `-n 8`, and a lone wrong worker count. Additional two-worker identity commands must select an explicit test node, never the whole module; a positive control must prove that node-scoped registration preserves the sole full-suite registration. Register its exact node commands before execution. Existing host queue/allocation guards do not establish Admission registration correctness; retain them for their actual scope, including a mismatched-row negative control.

Record the outer session's requested/resolved worker count, effective affinity/quota and `CapacityDecision` capacity/reason, plus observed waits and timeout/isolation outcomes. Eight workers can exceed capacity K; nested uv provisioning/build children can queue within unchanged 120-second envelopes and 15/5/20/47-second bounded controls. Do not infer capacity or coordinated contention from worker count, or assume a speedup.

Queueing alone is permitted. Timeout, isolation failure, nonzero status or incomplete cleanup blocks acceptance: preserve evidence and correct the defect or obtain explicit approval for rollback to the `-n 1` registration. No automatic fallback, renewed deadline or suppressed failure is permitted. Until the planned replacement, the existing `-n 1` registration remains authoritative.

## Migration Plan

1. Preserve the existing exact-run/sentinel behavior and retained evidence throughout delivery.
2. Validate named mutex and lifecycle behavior before relying on it in fixed-base integration. Preserve attribution and sentinel behavior; retain manual dist-remedy assertions until automatic dist preparation is validated.
3. Establish foundation file I/O and resource-free adapter wiring before changing shared-path policy or relying on it for dist preparation. Actual no-repair cross-UID acceptance requires an operator run; unavailable operator prerequisites block acceptance rather than authorize simulation as proof.
4. Complete and archive this change independently only after all its obligations pass. Relevant subsequent changes require fresh checks; no rollback deletes old evidence or repairs permissions.
