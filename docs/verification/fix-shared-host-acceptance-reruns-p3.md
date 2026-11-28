# P3 — Named mutex validation, independence and lifecycle

## Approved B1/B2 contract (3.1)

`SessionAdmission.mutex(name: str, *, deadline: int | float)` returns a resource-free, single-use context; successful entry returns `None`. On first entry, before OS acquisition, require `[a-z][a-z0-9_]{0,63}` without normalization and a finite, non-boolean absolute monotonic deadline. Wrong argument types raise `TypeError`; invalid strings and nonfinite deadlines raise `ValueError`. Reentry after success or failure raises `RuntimeError` before new acquisition. Deadline expiry raises `TimeoutError` before protected entry, including when a successful lock attempt consumed the original allowance. Separate same-name contexts contend without recursive privilege, even in one process. Unsafe paths raise `UnsafeDescriptorError`; ordinary OS failures retain their original identity and secondary cleanup diagnostics.

Use the existing Admission namespace and OS adapter; equal names exclude each other, different names and CPU slots remain independent. The controller's namespace is its basetemp; each worker selects the parent of its own basetemp. Named mutex files are stable while participants can use them; context release does not unlink or recreate them. The existing pool API, capacity and slot basenames remain unchanged. Acquired descriptors have one foundation owner. Attempt independent releases once, retain operation/interruption authority over ordinary close failures, and surface sole-close failures. Repeated exit observes the original cleanup disposition without a new close. Reuse P1's real cross-process exclusion/handoff evidence.

The approved capture-only identity observation contains `worker_id` (string), `basetemp` and `namespace` (each an absolute path and integer device/inode), and `attempted_lock_path` (absolute path). Observe basetemp and namespace independently from external filesystem identity. Invoke the public context boundary; intercept the lock-file OS open with the existing AdmissionSystem/DescriptorOps seams and raise test-only `MutexPathCaptured` before opening, acquiring, or contending on the live file. Catch the marker only in the identity test driver; it is not acquisition proof or a production error. Real delegating observations and injected clock/operation/close controls use case-owned names, not the live lock. Do not inspect the private resolver/state, run fixed-base work, or change the pool/deadline contracts. Any boundary change requires explicit approval before reopening RED.

## Focused independence baseline (3.2)

At HEAD `4c6e7490ff6d0c255b52b63b1141360918090412` with local P1/P2 changes and the P3 focused test/registration, Linux 7.0.0-44-generic and Python 3.14.7, ran `.venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_names_and_cpu_pool_are_independent -n 1 --dist worksteal --tb=short -q` from the repository root. Exit **0**, **1 passed** in 0.85 s; no warnings, skips, xfails or xpasses reported. Complete output and status were captured. The test observed three successful real flocks before any lock-file close and once-only descriptor release. `.venv/bin/ruff format src tests host_tests scripts` and `.venv/bin/ruff check tests/test_admission_pool.py` also exited 0. No implementation changed.

This is an already-working behavior observation, not a causal RED result or C(P3). The shared RED gate asks for a nonzero focused behavior result, whereas 3.4 describes RED only for missing P3 behavior. The designated focused behavior already passes. The user approved recording already-working behavior and requiring causal RED only for missing behavior. No working implementation was disabled to manufacture RED.

## Refusal, identity and lifecycle controls (3.3–3.5)

Same revision/environment as above, with local P3 tests and guide added. After formatting, ran the following node commands separately from the repository root with full stdout/stderr and exit status capture: `.venv/bin/python -m pytest tests/test_admission_pool.py::<node> -n <workers> --dist worksteal --tb=short -q`. Every command exited 0; no warnings, skips, xfails or xpasses reported.

| Node | Workers | Passed | Seconds |
| --- | ---: | ---: | ---: |
| `test_named_mutex_construction_acquires_no_resources` | 1 | 1 | 0.82 |
| `test_named_mutex_rejects_invalid_arguments_before_acquisition` | 1 | 15 | 0.65 |
| `test_named_mutex_context_is_single_use` | 1 | 2 | 0.65 |
| `test_named_mutex_same_process_contexts_contend_until_deadline` | 1 | 2 | 0.62 |
| `test_named_mutex_names_and_cpu_pool_are_independent` | 1 | 1 | 0.64 |
| `test_named_mutex_workers_select_same_namespace_without_live_open` | 2 | 1 | 1.16 |
| `test_named_mutex_release_preserves_failure_authority` | 1 | 3 | 0.63 |
| `test_named_mutex_cleanup_is_once_only_and_independent` | 1 | 6 | 0.65 |
| `test_named_mutex_and_pool_share_safe_acquisition_policy` | 1 | 8 | 0.65 |
| `test_named_mutex_excludes_peer_until_release` | 1 | 1 | 0.72 |
| `test_named_mutex_tracer_cleanup_authority` | 1 | 19 | 0.66 |

Already-working protections were exercised with invalid arguments, a busy real lock and a real lock obtained at the original expiry boundary, unsafe nodes, and operation/interruption plus close faults. The two-worker control exercised the actual worker Admission fixture in an isolated nested invocation, compared distinct worker basetemp identities to the shared namespace and exact attempted lock path, verified that the live lock was never opened, and observed settled child cleanup. It is a path-selection result, not acquisition evidence. The P1 tracer remains the real-process handoff proof. No P3 behavior failure was observed; the existing shared implementation passed without modification. The outcomes above establish the approved focused baseline/negative controls, not C(P3).

## Caller guidance and review (3.6–3.7)

The guide specifies resource-free construction, error types and timing, single-use contexts, stable files, original deadlines and the independent-session/operator limits. The unchanged full pool regression (.venv/bin/python -m pytest tests/test_admission_pool.py -n 8 --dist worksteal --tb=short -q) exited 0 with 428 passed in 30.04 s after the specialised queue settled.

The safety review confirmed that test expectations use actual successful/busy flock observations, explicit unsafe node identities and literal expected basenames; no private resolver or lock state is inspected. The capture adapter delegates directory traversal and stops before any nondirectory open, using the borrowed directory descriptor only to observe its OS path. The separate worker basetemp identities are checked independently. Real elapsed time is not used to assert expiry; the injected clock checks the original deadline even after successful flock. The lock remains the same device/inode after release and reacquisition; existing real-process handoff remains separate. Cleanup controls reuse the P1 fault helper and verify authoritative operation errors, interruption, visible sole-close failures and once-only release. No implementation coupling, API or capacity changes were needed. No later-phase tests were authored.


## Final validation (3.8)

Same HEAD/environment as above with local P1–P3 changes, including the named-mutex controls and testing guide. uv 0.12.24 and Git 2.47.3. Commands ran from the repository root unless noted, with independent complete streams and statuses captured. No warnings, skips, xfails or xpasses reported. `uv sync --extra dev --locked`, `.venv/bin/python scripts/python_checks.py list` and `.venv/bin/ruff format src tests host_tests scripts` each exited 0. No extensionless Python source selected; final format had 157 unchanged files.

`scripts/check-green` exited 0. Lint, format, compile and types each passed; every check record had clean lifecycle and no lifecycle failures. Full `auto`, `8`, `8` groups ran sequentially: **4254**, **89**, **779** passed in 136.34 s, 27.76 s and 272.61 s.

The following invocations ran sequentially after G, each with exit 0. Standalone Admission started only after all nineteen specialised invocations and their cleanup had settled.

| Command | Result |
| --- | --- |
| `uv run --locked footman --help` | Help returned |
| `uv run --locked python -m footman --help` | Help returned |
| `.venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_tracer_cleanup_authority -n 1 --dist worksteal --tb=short -q` | 19 passed in 0.66s |
| `.venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_excludes_peer_until_release -n 1 --dist worksteal --tb=short -q` | 1 passed in 0.70s |
| `.venv/bin/python -m pytest tests/test_green_gate.py::test_admission_suite_registration -n 1 --dist worksteal --tb=short -q` | 1 passed in 0.64s |
| `.venv/bin/python -m pytest tests/test_green_gate.py::test_admission_suite_registration_rejects_duplicate_full_commands -n 1 --dist worksteal --tb=short -q` | 3 passed in 0.83s |
| `.venv/bin/python -m pytest tests/test_green_gate.py::test_admission_suite_registration_rejects_wrong_worker_count -n 1 --dist worksteal --tb=short -q` | 1 passed in 0.64s |
| `.venv/bin/python -m pytest tests/test_green_gate.py::test_admission_suite_registration_allows_node_scoped_identity_command -n 1 --dist worksteal --tb=short -q` | 1 passed in 0.63s |
| `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_host_interfaces_are_registered_before_red -n 1 --dist worksteal --tb=short -q` | 1 passed in 0.72s |
| `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_host_registration_uses_documented_allocations -n 1 --dist worksteal --tb=short -q` | 6 passed in 0.92s |
| `.venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_construction_acquires_no_resources -n 1 --dist worksteal --tb=short -q` | 1 passed in 0.65s |
| `.venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_rejects_invalid_arguments_before_acquisition -n 1 --dist worksteal --tb=short -q` | 15 passed in 0.66s |
| `.venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_context_is_single_use -n 1 --dist worksteal --tb=short -q` | 2 passed in 0.66s |
| `.venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_same_process_contexts_contend_until_deadline -n 1 --dist worksteal --tb=short -q` | 2 passed in 0.67s |
| `.venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_names_and_cpu_pool_are_independent -n 1 --dist worksteal --tb=short -q` | 1 passed in 0.65s |
| `.venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_workers_select_same_namespace_without_live_open -n 2 --dist worksteal --tb=short -q` | 1 passed in 1.19s |
| `.venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_release_preserves_failure_authority -n 1 --dist worksteal --tb=short -q` | 3 passed in 0.65s |
| `.venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_cleanup_is_once_only_and_independent -n 1 --dist worksteal --tb=short -q` | 6 passed in 0.66s |
| `.venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_and_pool_share_safe_acquisition_policy -n 1 --dist worksteal --tb=short -q` | 8 passed in 0.67s |
| `.venv/bin/python -m pytest tests/test_results.py -n 1 --dist worksteal --tb=short -q` | 121 passed in 25.44s |
| `.venv/bin/python -m pytest tests/test_snapshot.py -n 1 --dist worksteal --tb=short -q` | 124 passed in 22.15s |
| `.venv/bin/python -m pytest tests/test_launcher.py tests/test_launcher_execution.py tests/test_launcher_validation.py tests/test_launcher_copy_streams.py tests/test_launcher_faults.py tests/test_launcher_boundaries.py -n 6 --dist worksteal --tb=short -q` | 169 passed in 13.46s |
| `.venv/bin/python -m pytest tests/test_dispatch_lifecycle.py tests/test_dispatch_confirmation.py tests/test_dispatch_deadlines.py tests/test_dispatch_cleanup_faults.py -n 4 --dist worksteal --tb=short -q` | 224 passed in 9.92s |
| `.venv/bin/python -m pytest tests/test_process_stdin.py tests/test_process_lifecycle.py tests/test_process_orthogonal_results.py tests/test_process_single_collection.py -n 8 --dist worksteal --tb=short -q` | 396 passed in 2.03s |
| `.venv/bin/python -m pytest tests/test_foundation.py tests/test_foundation_ownership.py tests/test_scaffold.py -n 3 --dist worksteal --tb=short -q` | 27 passed in 3.14s |
| `.venv/bin/python -m pytest tests/test_output_reservation.py -n 1 --dist worksteal --tb=short -q` | 130 passed in 1.84s |
| `.venv/bin/python -m pytest tests/test_configuration.py tests/test_scaffold.py -n 8 --dist worksteal --tb=short -q` | 159 passed in 2.05s |
| `.venv/bin/python -m pytest tests/test_scaffold.py -n 1 --dist worksteal --tb=short -q` | 7 passed in 2.93s |
| `.venv/bin/python -m pytest tests/test_mcp_transport.py tests/test_mcp_server.py -n 8 --dist worksteal --tb=short -q` | 333 passed in 15.32s |
| `.venv/bin/python -m pytest tests/test_dispatch_acceptance.py -n 8 --dist worksteal --tb=short -q` | 285 passed in 76.94s |
| `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py -n 8 --dist worksteal --tb=short -q` | 1118 passed in 325.79s |
| `.venv/bin/python -m pytest tests/test_proc_observer.py -n 8 --dist worksteal --tb=short -q` | 18 passed in 1.21s |
| `.venv/bin/python -m pytest tests/test_host_orchestration_core.py -n 8 --dist worksteal --tb=short -q` | 195 passed in 44.06s |
| `.venv/bin/python -m pytest tests/test_host_workspace.py -n 8 --dist worksteal --tb=short -q` | 51 passed in 13.32s |
| `.venv/bin/python -m pytest tests/test_host_provenance.py tests/test_host_provenance_faults.py tests/test_host_workspace.py -n 8 --dist worksteal --tb=short -q` | 148 passed in 19.80s |
| `.venv/bin/python -m pytest tests/test_host_build_tooling.py tests/test_host_provenance.py tests/test_host_provenance_faults.py tests/test_host_workspace.py tests/test_host_orchestration_core.py -n 8 --dist worksteal --tb=short -q` | 434 passed in 65.93s |
| `.venv/bin/python -m pytest tests/test_host_execution.py tests/test_host_package.py -n 8 --dist worksteal --tb=short -q` | 45 passed in 7.11s |
| `.venv/bin/python -m pytest tests/test_host_cleanup.py -n 8 --dist worksteal --tb=short -q` | 72 passed in 14.51s |
| `.venv/bin/python -m pytest tests/test_admission_pool.py -n 8 --dist worksteal --tb=short -q` | 428 passed in 30.04s |
| `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_delivered_orchestrator_integrates_real_build_loader_and_complete_suites -n 1 --dist worksteal --tb=short -q` | 1 passed in 91.39s |

The standalone Admission run used the same controller-only observation as P2 (external `PYTEST_PLUGINS=p2_admission_observer`, temporary `PYTHONPATH`, restored at import before worker launches). Requested/resolved workers 8/8 (`gw0`–`gw7`), affinity CPUs 0–31, visible cgroup v2 quota unlimited; all payloads reported capacity 8 with reason `workers=8, affinity=32, visible v2 quota=unlimited`. No unexpected wait timeout, isolation or cleanup failure was reported; per-acquisition wait durations were not available outside the controlled assertions. No speedup or contention claim follows from elapsed time.

The fresh B6 build/install smoke used `repo=/home/aavasiljev/work/home/footman.git`, `build_evidence=/tmp/footman-p3-b6.9c7j36/build`, `smoke=$build_evidence/venv`, `wheel=$build_evidence/build-root/dist/footman-0.1.0-py3-none-any.whl` (historical paths, not required links). The build root was initially absent. Digest of matching build inputs `src/`, `pyproject.toml`, `README.md`: `8ed74245138dba45a1095ac3c7bc5b57bc8d077df84fa594e152ad34ea9d2a71`. The exact wheel SHA-256 was `92f207ede54e8feab76668ec1aed3a8cc56841f9c601b1c26e04e61eb830bff3`, and `footman-0.1.0.tar.gz` SHA-256 was `1424bf52dd108c51d2e93927383a965860dbe337702968f2a3fe3052785af8ff`. Candidate build-input/dist postchecks passed. Bare `uv build` in the prepared root and fixture setup (`uv venv`, constrained exact-wheel install with `anyio==4.16.0`, and the installed `purelib` probe) each exited 0.

- `PYTHONPATH="$repo" "$repo/.venv/bin/python" "$build_evidence/build-install-smoke.py"`: exit 0.
- `PYTHONPATH="$repo" "$repo/.venv/bin/python" "$build_evidence/verify-wheel-binding.py"`: exit 0.
- `uv pip install --python "$smoke/bin/python" "$wheel" 'pytest==8.4.2' 'pytest-xdist==3.8.0'`: exit 0.
- `env -u PYTHONPATH "$smoke/bin/python" -P -c 'import importlib,json,pathlib,sys; names=("footman.filesystem.cleanup","footman.filesystem.streams","footman.filesystem.operations","footman.filesystem.descriptors","footman.process"); origins={name:str(pathlib.Path(importlib.import_module(name).__file__).resolve()) for name in names}; prefix=pathlib.Path(sys.argv[1]).resolve(); assert pathlib.Path(sys.prefix).resolve()==prefix, (sys.prefix,str(prefix)); assert all(pathlib.Path(path).is_relative_to(prefix) for path in origins.values()), origins; print(json.dumps({"prefix":str(prefix),"modules":origins},sort_keys=True))' "$smoke"` (external cwd `$build_evidence`): exit 0.
- `env -u PYTHONPATH "$smoke/bin/footman" --help` (external cwd `$build_evidence`): exit 0.
- `env -u PYTHONPATH "$smoke/bin/python" -m footman --help` (external cwd `$build_evidence`): exit 0.
- `env -u PYTHONPATH "$smoke/bin/python" -m pytest "$repo/tests/test_foundation.py" "$repo/tests/test_foundation_ownership.py" "$repo/tests/test_scaffold.py" -n 3 --dist worksteal --tb=short -q` (external cwd `$build_evidence`): exit 0; **27 passed** in 3.18 s.

Installed origins and `sys.prefix` matched the fresh venv. The host-contract and standalone full-source commands cover the P3 source/test identity using Docker simulation, not actual host acceptance. C(P3) passed.
