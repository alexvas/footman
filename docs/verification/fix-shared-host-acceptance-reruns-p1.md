# P1: named-mutex tracer contract

This records the approved B1 contract before test authoring. It is not test or implementation evidence. At recording, HEAD was `4c6e7490ff6d0c255b52b63b1141360918090412` and the working tree was clean. No verification was run for this contract record.

- `SessionAdmission.mutex(name: str, *, deadline: int | float) -> ContextManager[None]` constructs a resource-free, single-use context. Successful entry yields `None`. Entry validates before acquisition; re-entry after failed entry or completed exit raises `RuntimeError` without a new acquisition.
- Names match `[a-z][a-z0-9_]{0,63}` with no normalization. Non-string names and nonnumeric or boolean deadlines raise `TypeError`; invalid name strings and nonfinite deadlines raise `ValueError`. The deadline is absolute monotonic time. Expiry raises `TimeoutError`; unsafe nodes retain `UnsafeDescriptorError`; other OS errors propagate unchanged.
- Use the existing Admission namespace and `AdmissionSystem`, with one stable `admission-mutex-{name}.lock` per validated name. The mutex uses nonblocking flock and consumes no CPU slot. It neither unlinks the lock nor changes the pool API, capacity, or slot filenames. Reuse the pool's safe lock-file and release primitives rather than introducing a second lock implementation.
- Each acquired descriptor has one foundation owner. Release it once, preserve an active operation failure or interruption over an ordinary close failure, surface sole-close failure, and attempt independent releases. Repeated cleanup must not repeat filesystem release.
- P1 proves real-process exclusion and handoff for a case-owned name and covers lifecycle failures through the existing AdmissionSystem/DescriptorOps seams. It does not touch the live fixed-results base or exercise UID or dist policy. Later phases own the additional named-mutex controls and integrations.

## Callable scaffold check (task 1.2)

Checked HEAD `4c6e7490ff6d0c255b52b63b1141360918090412` with local scaffold and phase-record changes, using the repository virtual environment (Python 3.14.7). Ran from the repository root:

```sh
.venv/bin/ruff format tests/admission_support.py
.venv/bin/python -m py_compile tests/admission_support.py
.venv/bin/python -c 'from pathlib import Path; from tests.admission_support import AdmissionPool, SessionAdmission; admission = SessionAdmission(shared_pool=AdmissionPool(directory=Path("/nonexistent/unused-scaffold"), capacity=1)); with_mutex = admission.mutex("scaffold", deadline=1); assert with_mutex.__enter__() is None; with_mutex.__exit__(None, None, None)'
```

All three commands exited 0. Ruff reported one file unchanged; compile and the single import/call smoke check produced no output or warnings. The scaffold does not acquire resources or exclude peers. This is not RED, GREEN, or full-gate verification.

## P1 RED (task 1.5)

HEAD `4c6e7490ff6d0c255b52b63b1141360918090412`, with local scaffold, tracer/lifecycle tests, registration and planning-record changes. Linux, Python 3.14.7, repository virtual environment, one local xdist worker per command. Ran from the repository root with complete stdout/stderr captured and exit statuses recorded independently:

```sh
.venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_excludes_peer_until_release -n 1 --dist worksteal --tb=short -q
.venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_tracer_cleanup_authority -n 1 --dist worksteal --tb=short -q
```

- Tracer: exit **1**, **1 failed**. The subprocess exited normally and settled cleanup, but emitted `ready`, `entered`, `released` while the parent was still inside its mutex context. The required sequence is `ready`, `busy`, parent release, `entered`, `released`.
- Lifecycle: exit **1**, **18 failed**. No lock acquisition or descriptor release occurs in the scaffold: acquisition faults did not block entry, cleanup faults did not fire, and body errors had no required secondary cleanup failures. The acceptance criteria are primary exception authority, visible sole-close failure, all independent releases attempted exactly once, no release on repeated exit, and successful fresh acquisition after injected cleanup failures.

Both runs reached the behavioral assertions; no setup failures or warnings were reported. These are historical RED observations, not passing verification, and establish neither live-base coordination nor later-phase behavior.

## Focused GREEN checks (task 1.6)

Same HEAD and Python as RED, with the local mutex implementation and a corrected test expectation for unchanged mutex OS errors (the pool still expects its existing directory error wrapper). Commands run from the repository root with full streams captured:

```sh
.venv/bin/ruff format src tests host_tests scripts
.venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_excludes_peer_until_release -n 1 --dist worksteal --tb=short -q
.venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_tracer_cleanup_authority -n 1 --dist worksteal --tb=short -q
.venv/bin/python -m pytest tests/test_admission_pool.py::test_pool_admits_and_releases -n 1 --dist worksteal --tb=short -q
```

All commands exited 0: one file reformatted; **1**, **18**, and **19** tests passed respectively, without reported warnings. The tracer observed child cleanup settled; the lifecycle controls observed once-only descriptor release and successful fresh acquisition. This is focused evidence only, not C(P1) or the full gate.

The shared acquisition loop selects exactly one basename derived from each validated mutex name. No test name is special-cased; mutex attempts never enumerate CPU slots. Both modes use the same descriptor owners, lock system and deadline logic. The mutex context enforces one entry and delegates release once, regardless of whether release reports failure.

The unchanged Admission registration was also run from the same checkout and environment for task 1.7: `.venv/bin/python -m pytest tests/test_admission_pool.py -n 1 --dist worksteal --tb=short -q` exited 0 with **388 passed** in 142.76 seconds and no reported warnings. No live host acceptance was attempted.

## INTROSPECT (task 1.8)

- **Boundary and compatibility:** `SessionAdmission` constructs the context without OS operations; the public tracer calls `mutex` in both processes. `AdmissionPool.acquire` still enumerates the same slots in the same order with the same deadline and error mapping. Mutex-only error unwrapping preserves the OS error identity and carries secondary diagnostics.
- **Oracle:** The child reports `busy` only after the real nonblocking flock refuses acquisition. The parent releases only in response to that event, and only then acknowledges release. The child reports entry and exit from outside the adapter. The expected order is not derived from implementation output or sleeps. The recorded RED confirms the oracle rejects a no-op context.
- **Lifecycle:** The process owner closes its own pipes; the test does not separately close captured streams or reap the child. The shared lock loop owns one namespace capability and each attempted lock descriptor separately. The one-use context clears its delegate before exit, so a failed cleanup cannot be retried by repeated exit. Fault controls delegate real close and distinguish the authoritative failure from secondary failures.
- **Complexity and scope:** The wrapper only provides the required one-use context semantics. It neither owns descriptors directly nor duplicates flock, locking retries, namespace walking, or deadline management. No live fixed-base integration, special name, or host workaround is introduced. No internal edits were needed during this review. A subsequent lint-only blank-line correction in the test file occurred during VALIDATE; the focused and complete Admission results above predate that edit.

## VALIDATE attempt (task 1.9, incomplete)

HEAD `4c6e7490ff6d0c255b52b63b1141360918090412` with local P1 implementation, test, guide, task and evidence changes. Linux 7.0.0-44-generic; Python 3.14.7; effective affinity CPUs 0–31. No inventoried extensionless Python files. Commands ran from the repository root with complete gate output captured separately for each attempt.

- `uv sync --extra dev --locked` exited 0; uv warned that it fell back to copies because hardlinking failed.
- First `scripts/check-green` exited 1: lint 1 (I001, extra blank line in the tracer test), format 0, compile 0, types 0. Each check reported clean lifecycle; no pytest group ran. Corrected the blank line before the next attempt.
- `.venv/bin/ruff format src tests host_tests scripts` exited 0 with 157 files unchanged after the correction.
- Second `scripts/check-green` exited **1**: `scripts/check-python-lint`, `scripts/check-python-format`, `scripts/check-python-compile` and `scripts/check-types` each exited 0; group 1 (`.venv/bin/python -m pytest tests -m 'not sleepy and not auto_stress' -n auto --dist worksteal --tb=short -q`) exited 1 with **4207 passed, 1 failed** in 114.91 seconds. All launched checks reported clean lifecycle and no lifecycle failures. The failing node was `tests/test_host_orchestration_core.py::test_multiple_preparation_failures_do_not_prevent_other_legs`, with `AssertionError: orchestration changed candidate inputs, index, refs or dist`. The output does not establish which input changed or the cause. No skips, xfails, xpasses or warnings were reported by that group.

Groups 2 and 3 did not run after group 1 failed. Remaining C(P1) checks are not complete, task 1.9 remains unchecked, and P2 tests were not authored.

### Group 1 failure localization

Compared the failed fixture's `prepared-profile.json` (`candidate_before`), invocation `profile.json` (`candidate`), and `completion-profile.json` (`candidate`) with `jq -s`. Only `repository_state.index_sha256` differed: `95659b718dabe24e42f684248e81ca0e54a5fd583e6e0f1f13ec0630bdc7cd62` at fixture preparation versus `11d33c5a40b8278fefea560caa50367401cf1552b41f3c1b8ab828fc9fcb2556` both immediately before the orchestrator launch and at completion. HEAD, refs, source, build inputs and dist matched. The index discrepancy therefore predates the orchestrator launch. The digest alone cannot distinguish a Git stat-cache refresh from a staged-content change or identify the writer. A `git status --short` diagnostic was invoked during the parallel gate, so a Git index refresh is plausible but not established by the retained records.

On the same HEAD with the local P1 candidate and Python 3.14.7, `.venv/bin/python -m pytest tests/test_host_orchestration_core.py::test_multiple_preparation_failures_do_not_prevent_other_legs -n 1 --dist worksteal --tb=short -q` exited 0: **1 passed** in 1.83 seconds, no reported warnings. This isolated result does not supersede the failed full gate. No code, tests or configuration changed during localization.

### Successful full-gate retry

Re-ran unscoped `scripts/check-green` from the repository root at HEAD `4c6e7490ff6d0c255b52b63b1141360918090412`, with the same local P1 Python, test and configuration state as the preceding full-gate attempt, under Linux 7.0.0-44-generic with Python 3.14.7. No concurrent diagnostic Git commands were run. Complete output and the runner status were captured; overall exit **0**.

| Command | Exit | Result |
| --- | ---: | --- |
| `scripts/check-python-lint` | 0 | Passed |
| `scripts/check-python-format` | 0 | Passed |
| `scripts/check-python-compile` | 0 | Passed |
| `scripts/check-types` | 0 | Passed |
| `.venv/bin/python -m pytest tests -m 'not sleepy and not auto_stress' -n auto --dist worksteal --tb=short -q` | 0 | 4208 passed in 114.24 s |
| `.venv/bin/python -m pytest tests -m auto_stress -n 8 --dist worksteal --tb=short -q` | 0 | 89 passed in 27.47 s |
| `.venv/bin/python -m pytest tests -m 'sleepy and not auto_stress' -n 8 --dist worksteal --tb=short -q` | 0 | 779 passed in 282.42 s |

All seven checks reported clean lifecycle and no lifecycle failures. No warnings, skips, xfails or xpasses were reported. This establishes G for the checked candidate; the remaining B6 validation is recorded below.

### Remaining C(P1) validation

Same revision and local code/test/configuration as the successful full gate; the testing guide additionally registers the existing focused full-source node. Linux 7.0.0-44-generic, Python 3.14.7, uv 0.12.24, Git 2.47.3. Ran commands sequentially with independent complete output and status capture. All commands below exited **0**, with no skips, xfails, xpasses or pytest warnings reported. Each invocation ended before the next; Admission ran alone after the specialised queue and host-tooling commands.

`uv run --locked footman --help` and `uv run --locked python -m footman --help` both succeeded. For each row below the exact invocation is `.venv/bin/python -m pytest <targets> -n <workers> --dist worksteal --tb=short -q`, with paths relative to the repository root.

| Targets | Workers | Passed |
| --- | ---: | ---: |
| `tests/test_admission_pool.py::test_named_mutex_tracer_cleanup_authority` | 1 | 18 |
| `tests/test_admission_pool.py::test_named_mutex_excludes_peer_until_release` | 1 | 1 |
| `tests/test_results.py` | 1 | 121 |
| `tests/test_snapshot.py` | 1 | 124 |
| `tests/test_launcher.py tests/test_launcher_execution.py tests/test_launcher_validation.py tests/test_launcher_copy_streams.py tests/test_launcher_faults.py tests/test_launcher_boundaries.py` | 6 | 169 |
| `tests/test_dispatch_lifecycle.py tests/test_dispatch_confirmation.py tests/test_dispatch_deadlines.py tests/test_dispatch_cleanup_faults.py` | 4 | 224 |
| `tests/test_process_stdin.py tests/test_process_lifecycle.py tests/test_process_orthogonal_results.py tests/test_process_single_collection.py` | 8 | 396 |
| `tests/test_foundation.py tests/test_foundation_ownership.py tests/test_scaffold.py` | 3 | 27 |
| `tests/test_output_reservation.py` | 1 | 130 |
| `tests/test_configuration.py tests/test_scaffold.py` | 8 | 159 |
| `tests/test_scaffold.py` | 1 | 7 |
| `tests/test_mcp_transport.py tests/test_mcp_server.py` | 8 | 333 |
| `tests/test_dispatch_acceptance.py` | 8 | 285 |
| `tests/test_host_acceptance_contracts.py` | 8 | 1118 |
| `tests/test_proc_observer.py` | 8 | 18 |
| `tests/test_host_orchestration_core.py` | 8 | 195 |
| `tests/test_host_workspace.py` | 8 | 51 |
| `tests/test_host_provenance.py tests/test_host_provenance_faults.py tests/test_host_workspace.py` | 8 | 148 |
| `tests/test_host_build_tooling.py tests/test_host_provenance.py tests/test_host_provenance_faults.py tests/test_host_workspace.py tests/test_host_orchestration_core.py` | 8 | 434 |
| `tests/test_host_execution.py tests/test_host_package.py` | 8 | 45 |
| `tests/test_host_cleanup.py` | 8 | 72 |
| `tests/test_admission_pool.py` | 1 | 388 |
| `tests/test_host_acceptance_contracts.py::test_delivered_orchestrator_integrates_real_build_loader_and_complete_suites` | 1 | 1 |

Build/install smoke used the B6 scripts and a fresh external directory, with `repo=/home/aavasiljev/work/home/footman.git`, `build_evidence=/tmp/footman-p1-b6.vuJqWF/build`, `smoke=$build_evidence/venv`, and `wheel=$build_evidence/build-root/dist/footman-0.1.0-py3-none-any.whl`. Paths identify the historical run, not required evidence links. The matching build-input digest was `8ed74245138dba45a1095ac3c7bc5b57bc8d077df84fa594e152ad34ea9d2a71`. Candidate build-input/dist postchecks passed.

- `PYTHONPATH="$repo" "$repo/.venv/bin/python" "$build_evidence/build-install-smoke.py"`: 0. Bare `uv build` in `$build_evidence/build-root`: 0. Fixture setup (`uv venv --python "$repo/.venv/bin/python" "$smoke"`, `uv pip install --constraint "$build_evidence/locked-constraints.txt" --python "$smoke/bin/python" "$wheel" anyio==4.16.0`, `"$smoke/bin/python" -P -c 'import sysconfig; print(sysconfig.get_path("purelib"))'` (equivalent shell quoting of the recorded Python argv)): each 0.
- Wheel digest: `92f207ede54e8feab76668ec1aed3a8cc56841f9c601b1c26e04e61eb830bff3`. Sdist `footman-0.1.0.tar.gz` in the same dist: `1424bf52dd108c51d2e93927383a965860dbe337702968f2a3fe3052785af8ff`.
- `PYTHONPATH="$repo" "$repo/.venv/bin/python" "$build_evidence/verify-wheel-binding.py"`: 0. `uv pip install --python "$smoke/bin/python" "$wheel" 'pytest==8.4.2' 'pytest-xdist==3.8.0'`: 0.
- From `$build_evidence`, the B6 `env -u PYTHONPATH "$smoke/bin/python" -P -c ... "$smoke"` origin check exited 0: `footman.filesystem.{cleanup,streams,operations,descriptors}` and `footman.process` all resolved under the external venv, with matching `sys.prefix`. `env -u PYTHONPATH "$smoke/bin/footman" --help` and `env -u PYTHONPATH "$smoke/bin/python" -m footman --help`: both 0.
- From the same external cwd, `env -u PYTHONPATH "$smoke/bin/python" -m pytest "$repo/tests/test_foundation.py" "$repo/tests/test_foundation_ownership.py" "$repo/tests/test_scaffold.py" -n 3 --dist worksteal --tb=short -q`: 0, **27 passed**.

This completes C(P1). Full-source integration used Docker simulation; neither the build-input smoke nor that integration proves real-host acceptance. No P2 tests were authored.

### Exclusion-oracle correction and verification refresh

The earlier tracer evidence above is historical: the child waited for a release acknowledgment before returning `False`, so the old sequence could not distinguish retrying flock from entering after an ignored failure. The corrected oracle requires `ready → busy → parent released → acquired → entered → released`. The child emits `acquired` only when real nonblocking flock succeeds.

Checked HEAD `4c6e7490ff6d0c255b52b63b1141360918090412` with the local P1 changes and corrected tracer, on Linux 7.0.0-44-generic and Python 3.14.7. From the repository root, temporarily changed the shared lock branch to `if system.try_lock_exclusive(slot.fd) or mutex_name is not None:` so named-mutex entry ignored a failed flock. `.venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_excludes_peer_until_release -n 1 --dist worksteal --tb=short -q` exited **1** with **1 failed** in 0.92 s: event 3 was `entered` instead of `acquired`. The child reached the event-order assertion; this was not a setup or timeout failure. Removed the mutation before verification.

| Command (repository root) | Exit | Result |
| --- | ---: | --- |
| `.venv/bin/ruff format src tests host_tests scripts` | 0 | 157 files unchanged |
| `scripts/check-green` | 0 | All four fast checks passed; sequential pytest groups passed **4208**, **89**, and **779** tests in 112.34 s, 27.23 s, and 276.73 s |
| `.venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_excludes_peer_until_release -n 1 --dist worksteal --tb=short -q` | 0 | **1 passed** in 0.73 s |
| `.venv/bin/python -m pytest tests/test_admission_pool.py -n 1 --dist worksteal --tb=short -q` | 0 | **388 passed** in 127.55 s |

Complete streams and statuses were captured. All gate checks reported clean lifecycle and no lifecycle failures; no warnings, skips, xfails or xpasses were reported. The tracer and full Admission suite ran sequentially after G. The tracer edit changes the full-source integration input because `tests/host_integration_support.py::prepare` copies and inventories the entire `tests/` tree. The earlier standalone result covers the old source identity. The build-input-only smoke excludes `tests/` and remains applicable.

Refreshed the registered standalone full-source check from the repository root at the same HEAD and environment with the corrected tracer and unchanged implementation: `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_delivered_orchestrator_integrates_real_build_loader_and_complete_suites -n 1 --dist worksteal --tb=short -q`. Exit **0**, **1 passed** in 92.42 s. Complete stdout/stderr and exit status were captured; no warnings, skips, xfails or xpasses were reported. The invocation completed before recording this result. It uses Docker simulation, not real-host acceptance.

### Namespace-open error and parent-close coverage refresh

At HEAD `4c6e7490ff6d0c255b52b63b1141360918090412` with local P1 changes, added a case in `tests/test_admission_pool.py` that observes the acquired parent by device/inode, fails the child namespace component open, and raises a second error after actually closing the parent. The case requires the original open error by identity, the parent close error in its retained diagnostics, no mutex body or lock-file open, and no additional close on two repeated exits. The mutex implementation is unchanged.

Mutation check: temporarily omitted `carry_secondary_diagnostics(error.cause, error)` and ran `.venv/bin/python -m pytest 'tests/test_admission_pool.py::test_named_mutex_tracer_cleanup_authority[namespace-child-open:operation-close]' -n 1 --dist worksteal --tb=short -q`. Exit **1**, **1 failed** in 0.75 s at the assertion for the retained close error, after the original open error identity check passed. Restored the implementation before final verification.

Final commands ran sequentially from the repository root on Linux 7.0.0-44-generic with Python 3.14.7. Complete stdout/stderr and statuses were captured. No warnings, skips, xfails or xpasses were reported. Full-gate check records showed clean lifecycle and no lifecycle failures.

| Command | Exit | Result |
| --- | ---: | --- |
| `.venv/bin/ruff format src tests host_tests scripts` | 0 | 157 files unchanged |
| `scripts/check-green` | 0 | Four fast checks passed; groups passed **4209**, **89**, **779** tests in 110.79 s, 27.68 s, 272.98 s |
| `.venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_tracer_cleanup_authority -n 1 --dist worksteal --tb=short -q` | 0 | **19 passed** in 0.68 s |
| `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py -n 8 --dist worksteal --tb=short -q` | 0 | **1118 passed** in 329.30 s |
| `.venv/bin/python -m pytest tests/test_admission_pool.py -n 1 --dist worksteal --tb=short -q` | 0 | **389 passed** in 132.06 s |
| `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_delivered_orchestrator_integrates_real_build_loader_and_complete_suites -n 1 --dist worksteal --tb=short -q` | 0 | **1 passed** in 90.26 s |

The full-source runs cover the updated `tests/` identity and use Docker simulation. The build-input-only smoke does not inventory `tests/`; its inputs are unchanged and it was not rerun.
