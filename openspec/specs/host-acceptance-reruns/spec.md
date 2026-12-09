# host-acceptance-reruns Specification

## Purpose

Make shared-host acceptance reruns and their development regressions safe alongside retained evidence, with narrowly authorized artifact preparation and independently attributable verification.

## Requirements

### Requirement: Exclusive fixed-base test spans
The sole live fixed-base test SHALL directly acquire its session Admission named mutex exactly once before setup/inventory, holding it through children, quiescence, final in-body ledger reconciliation and owned teardown. Nested helpers SHALL NOT reacquire it; post-body finalizers SHALL NOT access the live base. Mutex acquisition SHALL precede CPU-pool acquisition and pool release SHALL precede mutex release. Pool capacity SHALL NOT substitute for exclusion.

#### Scenario: Full protected interval
- **WHEN** a test sets up, inventories, acquires or reconciles fixed results-base resources
- **THEN** its single direct body-level named mutex covers initial inventory and sentinel creation through all direct/loaded children and quiescence, every registered live ledger's final in-body reconcile_reservations/finish disposition, sentinel cleanup and owned base teardown; this in-body settlement/teardown is the protected span boundary, without a separate guard fixture/wrapper or a new unguarded competing fixed-base test

**Illustration: Normal mutex and finalizer sequence.**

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

#### Scenario: Settled post-body accounting finalizer
- **WHEN** the existing _account_for_orchestrator_results fixture finalizes after the live test body returns or raises, including operation failure, interruption or cleanup failure
- **THEN** every registered live ledger, including registrations reached through the nested helper, has already reached its final in-body reconciliation/finish disposition under the mutex; the finalizer performs no live-base filesystem access, including reads/stat/inventory or mutation, and may only observe settled state or re-raise the retained failure without retry or a new acquisition; failed cleanup remains unsuccessful rather than certified complete
- **AND** observable-span controls include a case-owned-key/disposable-base control proving no base access after span exit on those paths and detecting deliberately attempted late access, without inspecting private ledger state or adding unguarded live-base work

#### Scenario: Pool ordering and independent release
- **WHEN** protected work uses a CPU-pool slot or acquisition/release fails
- **THEN** bounded pool waiting under mutex is permitted, mutex waiting under a held pool slot is forbidden, only acquired resources release exactly once, independent pool-release failure does not suppress mutex release, and original operation/interruption retains precedence over ordinary close failure

#### Scenario: External or independent-session activity
- **WHEN** operator activity or an independently namespaced pytest invocation changes the fixed base
- **THEN** the session mutex does not claim to serialize that activity; documented suite exclusivity remains required and unknown mutations fail closed without cleanup authority

### Requirement: Scoped live fixed-base observations

The unpatched live fixed-base integration SHALL compare unclaimed historical entries as opaque, reconcile newly acquired runs by exact receipt and check the independently claimed sentinel in full. This scope SHALL NOT change recursive inventory behavior or confer cleanup authority on historical entries.

#### Scenario: Opaque pre-existing entries in the live fixed results base
- **WHEN** the unpatched live integration observes a pre-existing entry it has not claimed by exact receipt
- **THEN** compare direct name, no-follow kind and device/inode only, omitting mode and symlink target and never acquiring or traversing the child; reject unexpected addition, removal or identity replacement without mutating the entry
- **AND** the separately claiming sentinel ledger records its full no-follow inventory after writing it and checks against that baseline before cleanup; an in-place report change with unchanged identities is accepted by the opaque per-mode comparison but reported by the sentinel owner, which retains the changed tree and still attempts independent cleanup; disposable controls explicitly exercise the same opt-in ledger mode and comparison path as the live integration and demonstrate no descent into an unreadable foreign prior run, no observation of interior changes in opaque mode, and continued detection of interior mutations in recursive mode

#### Scenario: Report selection precedes report access
- **WHEN** the unpatched live integration selects a fresh report
- **THEN** select the run from a validated exclusive acquisition receipt and verify its current no-follow directory device/inode before opening the report; use the name delta only to reject unexpected entries, and reject a sole new directory without a receipt without opening its report or deleting it
- **WHEN** a valid receipt has been accepted but the claimed directory is moved aside and a different directory with a readable report takes its name
- **THEN** reject the stale receipt before opening or traversing the replacement or opening its report, and leave the replacement and its report unchanged during reconciliation

### Requirement: Isolated mutex verification and justified wait budgets
Live-path identity controls SHALL NOT acquire the live mutex. Contention, handoff and lifecycle-fault controls SHALL use case-owned named mutexes in the same Admission namespace. Live wait budgets SHALL be finite, justified before final G and computed once; actual working acquisition failure SHALL remain unsuccessful setup without results-base access.

#### Scenario: Two-worker path identity
- **WHEN** two workers invoke Admission's public mutex boundary using capture-only external OS adapters
- **THEN** record worker IDs, distinct basetemp paths/device/inodes, namespace paths/device/inodes and identical attempted absolute live lock paths, stopping before opening/acquiring/contending that lock; do not inspect a private resolver or treat path selection as acquisition proof

#### Scenario: Case-owned exclusion and handoff
- **WHEN** controls contend or inject ordering, timeout, operation/close or interruption faults
- **THEN** use a distinct case-owned logical key shared before participants launch, record short bounded hold/observe/handoff budgets and actual ready/acquired/released timings, prove exclusion and successful handoff rather than just path equality, and never delay or queue behind the live integration

**Illustration: Live-path capture versus case-owned handoff.**

```mermaid
flowchart LR
    W1["Worker 1 basetemp"] --> Capture["Capture selected live path"]
    W2["Worker 2 basetemp"] --> Capture
    Capture --> Stop["Stop before opening the live lock"]
    A["Process A holds case-owned lock"] --> B["Process B waits on the same case key"]
    B --> Release["A releases; B enters"]
```

The upper path proves name selection, not acquisition. The lower path exercises real exclusion and handoff in the same Admission namespace without competing for the live key.

#### Scenario: No nested live acquisition
- **WHEN** the live integration calls a helper inside its protected interval
- **THEN** the helper does not acquire the live mutex, including while holding a CPU-pool slot; verification observes this integration boundary without a separate nested-contention probe

#### Scenario: Budget derivation and expiry
- **WHEN** finalizing the live acquisition allowance
- **THEN** record the sole-holder/no-queue assumption and justify a finite acquisition allowance using local acquisition overhead and explicit scheduling margin; separately measure full hold including pool waiting, all legs and cleanup against configured bounds plus margin, without deriving acquisition timeout from hold duration or claiming fairness; missing rationale leaves verification pending
- **WHEN** the resulting once-computed monotonic deadline expires
- **THEN** working acquisition fails as recorded setup error, never skip/xfail, renewed budget or protected access; no finite allowance claims arbitrary-load timeout immunity

### Requirement: Resource-free acceptance inputs and injected filesystem effects
Acceptance tooling SHALL expose reusable prediction/read/inventory operations without acquiring resources at construction or creating a command coordinator. Existing helper/runner results and errors SHALL remain compatible. Scoped filesystem effects SHALL use the supplied descriptor adapter without changing cleanup authority or production CLI options.

#### Scenario: Shared input implementation without another coordinator
- **WHEN** the orchestrator predicts build outputs or reads/inventories inputs
- **THEN** it uses the same resource-free input implementation as existing tooling, with the existing root and descriptor adapter, without a second process owner set, deadline envelope, copied validator or command history

#### Scenario: Adapter wiring precedes policy testing
- **WHEN** a test supplies the approved external filesystem adapter
- **THEN** real read/write/publication effects and unchanged owner-required refusals are observable through that adapter before role-scoped foreign-owner behavior is tested; missing signatures or broken injection do not establish policy RED

### Requirement: Role-scoped shared-path access
Acceptance tooling SHALL allow foreign directory ownership only for validated shared checkout inputs, fixed results ancestry/base, exact supplied retained evidence reads and expressly authorized dist preparation. Foundation defaults, no-follow/type/root/origin/containment/hash/OS-access checks and sole resource owners SHALL remain enforced.

#### Scenario: Shared inputs across the complete tooling chain
- **WHEN** orchestrator, helper, runner or test inventory support reads the shared checkout/profile/source/build/dist inputs or retained evidence
- **THEN** the same narrow policy permits foreign ownership at those roles, UID/GID/mode are diagnostics rather than content identity, and missing OS access remains nonzero without arbitrary-path overrides, privilege escalation, recursive chown/chmod or automatic permissions repair

#### Scenario: Read access is not deletion authority
- **WHEN** new run/workspace/scratch/generated resources or runtime snapshot/output/package paths are used
- **THEN** exclusive acquisition, normal owner validation, attributable identity and sole cleanup authority remain; shared read access grants no prior-run deletion authority, runtime safe-retention behavior stays unchanged, and only the two separately authorized dist unlinks use the shared deletion role

#### Scenario: Simulated versus actual UID acceptance
- **WHEN** Docker-free controls inject foreign-UID metadata on accessible fixture-owned paths
- **THEN** they establish decision logic and lifecycle/error behavior only, not Unix/group/ACL/mount-mapping access, and no root/sudo/chown prerequisite is added to G
- **WHEN** actual cross-UID acceptance is claimed
- **THEN** a fresh operator host run and exact-path container readback demonstrate foreign-owned shared-path operations without intervening permission/ownership repair, recording each environment's effective UID/GID, relevant groups, owners/modes and actual outcomes with ACL/mapping details observed or unknown; otherwise this verification stays pending

### Requirement: Bounded orchestrator artifact preparation
Only the operator-invoked orchestrator SHALL prepare the two exact static-profile-predicted wheel/sdist destinations before the unchanged collision-refusing helper. Successful image inspection and complete external evidence SHALL precede mutation. This explicit rerun extension SHALL NOT change standalone-helper or independent fixture collision guards.

#### Scenario: Ordering and profile parity
- **WHEN** the operator invokes host acceptance
- **THEN** reserve external evidence, publish/read back the initial report, successfully inspect/validate the full image ID, validate the single reviewed build profile and both destinations, publish and read back pre-action evidence before any unlink, then prepare dist and publish and read back the completed preparation report before launching the helper; unsupported static/ambient/config settings cause no unlink/build, predictions never use cwd/glob/dist scanning/newest/mtime, and the helper independently revalidates

#### Scenario: Validator origin before destructive preparation
- **WHEN** the orchestrator bootstraps the shared input validator
- **THEN** the existing sole-root bootstrap validates its regular non-symlink lexical path, rejects wrong-origin preload before import and checks the imported file/spec origin before image inspection, mutation or helper launch; ambient import poison does not execute when the intended module is selected, and no second import root or public override is added

**Illustration: Dist preparation and failure gates.**

```mermaid
flowchart TD
    Inspect["Successful image inspection"] --> Predict["Validate profile and predict exactly two paths"]
    Predict --> Validate["Inventory dist and validate both destinations"]
    Validate -->|"Both valid"| Before["Publish and read back pre-action evidence"]
    Before -->|"Verified"| Remove["Record absence or unlink each authorized conflict once"]
    Remove --> Reconcile["Reconcile inventory and settle independent releases"]
    Reconcile --> Publish["Publish and read back complete report"]
    Publish -->|"Verified"| Helper["Launch helper for independent revalidation"]
    Predict -->|"Failure"| Stop["Stop; retain partial evidence where possible"]
    Validate -->|"Either invalid"| Stop
    Before -->|"Failure: both files untouched"| Stop
    Remove -->|"Failure"| Stop
    Reconcile -->|"Failure"| Stop
    Publish -->|"Failure"| Stop
```

An invalid second destination blocks deletion of the first. Failure to publish or read back pre-action evidence leaves both destinations untouched and blocks the helper. Failure to publish or read back the completed report also blocks the helper, even if the in-memory report was complete; no successful unlink is undone.

#### Scenario: Both entries validated before either deletion
- **WHEN** predicted conflicts are inspected
- **THEN** validate both entries and ancestry no-follow before any unlink, record absent entries as no-ops, remove only stable ordinary regular files by exact basename through the sole dist capability after identity recheck, and refuse symlinks/dangling links/directories/special nodes/aliases/unsafe ancestry/changed identities without broad deletion, repair or hostile-writer protection claims

#### Scenario: Inventory and identity reuse with a held dist capability
- **WHEN** the orchestrator has validated and acquired `dist/` for preparation
- **THEN** reuse the same private no-follow traversal as public `AcceptanceInputs.dist_inventory()`, borrowing the sole caller-owned capability for attributed before/after inventory without transferring release authority; compute final comparison keys using the shared pure `_dist_identity` on already-obtained metadata, keeping the four public operations unchanged and adding neither a second `dist` owner nor a command coordinator

#### Scenario: Fresh checkout without dist
- **WHEN** `dist/` is genuinely absent under the safely validated checkout
- **THEN** preserve `AcceptanceInputs.dist_inventory()` missing-directory behavior: record empty before and after inventories and two `absent` actions, do not create `dist/` or attempt an unlink during preparation, and allow the helper to build after both evidence gates; inaccessible or unsafe ancestry instead fails preparation and blocks the helper

#### Scenario: Replacement before final identity recheck
- **WHEN** a destination changes before the final identity recheck
- **THEN** the observed mismatch blocks its deletion and build; no atomic compare-and-unlink or protection against a hostile namespace change after that check is claimed, and deterministic controls do not replace entries inside the unlink operation
- **WHEN** the P8 test driver uses the pre-action readback trigger instead of the existing `replace_entry/statat` seam
- **THEN** replace only the predeclared case-owned regular destination at the selected positive-count EOF read of the exact fixture's `dist-preparation-before.json`, before the final identity recheck and any unlink, and record the original and replacement identities without adding a production hook

#### Scenario: Separate preparation evidence
- **WHEN** preparation acts or fails
- **THEN** retain the resolved root, validator module name and verified source origin, validated profile identity, exact predictions and complete before-inventory (including conflict type/identity/size/SHA-256) in the external run's `dist-preparation-before.json`, published and verified by readback before any unlink; retain action results and pre/post inventory reconciliation in `dist_preparation` without adding identity fields to its frozen schema, separate from child statuses, runner preparation, helper inventories and exact successful wheel binding

#### Scenario: Simple versioned preparation result
- **WHEN** the current rerun contract is accepted
- **THEN** the top-level report remains schema_version=1 and dist_preparation is null before preparation or a separately versioned schema_version=1 object with root, common before/after inventories, two predicted path/action records, complete and error; unavailable inventories are null rather than empty, and helper launch requires complete=true, error=null and successful publication/readback

#### Scenario: Failure and interruption precedence
- **WHEN** inspect fails or yields malformed identity
- **THEN** no preparation/deletion/build occurs and an actual nonzero inspect status retains precedence
- **WHEN** ordinary preparation fails after inspect success
- **THEN** retain stage/partial actions, set the first unexpected status to 1 only if none exists, skip helper/build/install/legs without invented child statuses, and preserve first failure through independent cleanup/final publication
- **WHEN** read/hash/identity/unlink/close/evidence fails or preparation is interrupted
- **THEN** preserve the authoritative failure/interruption and actual partial actions, attempt independent releases once, never retry an unlink/preparation, rollback/restore or delete a replacement, and never continue into build

#### Scenario: Helper late collision and bounded destruction
- **WHEN** a destination appears after preparation or the standalone helper/Phase-9/10 fixtures are invoked directly
- **THEN** unchanged guards refuse any collision without deletion, replacement, bypass flag or another preparation pass
- **WHEN** a rerun removes prior artifacts
- **THEN** only the two authorized conflicts change; unrelated dist entries, source/index/HEAD/refs and all prior runs/evidence remain unchanged, instructions disclose removal and operator retention of desired copies, and exclusive control of the build root remains a prerequisite

#### Scenario: Regression retargets preserve independent contracts
- **WHEN** repeat/default direct-loaded orchestration tests adopt automatic preparation
- **THEN** repeat coverage replaces only the whole-prepared-dist-unchanged pin with exactly two recorded removals while retaining fresh evidence, old report, unrelated artifact, controlled failure status and no-leg assertions; direct coverage removes its manual two-unlink remedy, retaining prior bytes/digests solely as expectations/evidence, and candidate dist plus standalone-helper double-invocation parity remain unchanged

### Requirement: Independently attributable rerun acceptance
Rerun enhancements SHALL require fresh applicable Docker-free checks, build/install/smoke/audit and operator-only host acceptance after relevant changes. Historical failures and successes SHALL remain historical and SHALL NOT substitute for current evidence of new behavior.

#### Scenario: Current candidate verification
- **WHEN** a GREEN/INTROSPECT/VALIDATE candidate is delivered
- **THEN** format Python separately, run unscoped G with all four fast checks and only then all mandated full groups sequentially until first failure, retain complete raw commands/status/cleanup and overall status, refresh applicable registered suites and independent build/wheel evidence, and allow no skips/xfails/xpasses/exclusions or disabled policy plugin

**Illustration: Scope of the shared-host rerun change.**

```mermaid
flowchart LR
    Base["Shared results base"] --> Mutex["Protect the full results lifecycle"]
    UID["Accessible paths owned by another UID"] --> Roles["Permit only reviewed path roles"]
    Dist["Prior build artifacts remain in dist"] --> Prepare["Prepare the two predicted outputs"]
    Mutex --> Rerun["Repeatable shared-host acceptance"]
    Roles --> Rerun
    Prepare --> Rerun
```

These are three changes to acceptance tooling, not to the dispatcher runtime. The UID change does not repair permissions, and dist preparation is not a general cleanup.

#### Scenario: Host handoff and actual access
- **WHEN** changed tooling is ready
- **THEN** publish scoped source/build identities, stop for a new operator-only host run and inspect its exact supplied evidence path after container resumption; bind each environment's own successful build/wheel independently, never require equal independent wheel digests, and retain actual cross-UID proof as a separate obligation

#### Scenario: Preserve the delivered dispatcher baseline
- **WHEN** rerun enhancements extend the accepted dispatcher behavior
- **THEN** preserve exact-run selection, deterministic separately owned sentinel, retained evidence and unknown-change rejection as baseline invariants
- **WHEN** this follow-up evaluates final evidence
- **THEN** full G and affected current checks remain required without dropping tests or borrowing historical success, including source/build identity comparison for scoped test/support changes; completed dispatcher acceptance does not prove the new mutex/shared-UID/dist behavior, and fresh actual cross-UID/operator proof without intervening ownership/permission repair remains mandatory

**Illustration: Exact-run attribution.**

```mermaid
flowchart LR
    Receipt["Exact acquired run receipt"] --> Reconcile["Reconcile runs against before and after inventories"]
    Inventory["Complete inventories"] --> Reconcile
    Reconcile -->|"Attributable changes only"| Preserve["Preserve unrelated entries and prior evidence"]
    Reconcile -->|"Unknown change"| Refuse["Fail without deleting the unknown entry"]
```

The receipt identifies the exact run; neither timestamps nor total directory size establish attribution. The separately owned sentinel remains subject to its own cleanup contract.
