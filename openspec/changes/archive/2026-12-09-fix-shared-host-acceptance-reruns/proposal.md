# Proposal

## Why

Host/container UID differences and predictable build outputs make safe host reruns require manual ownership changes or artifact removal. Acceptance tooling needs coordinated fixed-base access, narrowly scoped shared-path access and safe removal of the two predicted build outputs while preserving retained evidence.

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

## What Changes

- Add direct named-mutex coordination across each complete fixed-base test span without a separate guard fixture/wrapper, preserving exact-run attribution and unknown-change rejection as baseline behavior:

  ```python
  admission.mutex("fixed_results_base", deadline=...)
  ```
- Add named mutexes to the existing Admission provider using shared private acquisition/validation/deadline/release mechanisms with the CPU pool, but independent lock files and no CPU-slot consumption. Separate live-path identity from case-owned contention controls; justify acquisition allowance from acquisition observations and scheduling margin, measuring full hold separately.
- Extend DescriptorOps with thin read/write/fsync/replaceat/readlinkat operations under the dedicated filesystem-descriptor-operations contract and a separately validated foundation slice. Route only the approved acceptance tooling paths through this seam and update adapter compatibility; unrelated runtime/check-tool migration and build-fixture consolidation remain out of scope.
- Validate acceptance adapter wiring and a resource-free AcceptanceInputs boundary before shared-UID policy tests. Reuse its single prediction/read/inventory implementation from Tooling and the orchestrator, without a second command coordinator or timeout envelope.
- Permit foreign directory ownership only for enumerated acceptance shared-input/results/evidence roles and authorized dist preparation, without changing filesystem defaults, runtime cleanup, OS access checks or ownership/deletion authority.
- In the operator-invoked orchestrator, remove only the two validated, profile-predicted wheel/sdist outputs, if present, after successful image inspection and before rebuilding through the unchanged collision-refusing helper. Validate both destinations and publish/read back external pre-action evidence before removing either; publish/read back the completed preparation report before launching the helper. Leave unrelated files unchanged and treat a genuinely missing `dist/` as a no-op without creating it during preparation.
- Replace the single full Admission-suite registration with eight worksteal workers, scheduled alone after G and the thirteen-command specialised queue settle. Add `tests/test_green_gate.py::test_admission_suite_registration` to enforce exactly one full registration with eight workers; additional two-worker identity commands are node-scoped. This is a verification-contract deliverable, not an additional product capability or spec-delta requirement.
- Require fresh Docker-free verification and a new operator-only host run/readback for changed tooling; simulated UID decisions do not prove actual cross-UID access.

## Capabilities

### New Capabilities

- `filesystem-descriptor-operations`: Public borrowed-descriptor file-I/O and namespace operation contract, including exact signatures, raw POSIX delegation, compatibility and unchanged ownership.
- `host-acceptance-reruns`: Safe shared-host reruns, retained-evidence test isolation, narrow shared-path access, bounded orchestrator-only dist preparation and independently attributable acceptance evidence.

### Modified Capabilities

- `privileged-test-dispatch`: Scope unpatched live test reconciliation of unclaimed historical runs to direct no-follow identity checks; retain recursive evidence checks for test-owned resources and the public inventory.
- `test-build-admission`: Add explicit named mutex contexts to session Admission, reusing its OS/lifecycle mechanisms and namespace while preserving CPU-pool behavior and callers.

## Impact

Affected areas include `src/footman/filesystem/operations.py`, foundation adapter contract/compatibility tests, the bounded acceptance filesystem test driver, `tests/admission_support.py`, `tests/admission_plugin.py` as the existing namespace authority, `tests/test_admission_pool.py`, default-base integration and results/orchestration support, `src/_footman_acceptance.py`, the orchestrator/build-helper/runner, and testing/filesystem guidance. No new runtime dependency, dispatcher API, CLI/env path override, permissions repair or Agent-run Docker/host execution is introduced.

Preserve [the accepted dispatcher contract](../../specs/privileged-test-dispatch/spec.md), including exact-run selection, sentinel preservation and strict reconciliation within the selected observation scope. P9 supersedes recursive traversal of unclaimed historical live-base entries only; [the archived change](../archive/2026-11-22-add-privileged-test-dispatcher/) records its delivery. The new mutex, shared-UID and dist behavior requires current verification and fresh operator actual cross-UID acceptance. Existing evidence does not establish these additions; subsequent source/test/configuration changes require fresh applicable checks and source/build identity comparisons.
