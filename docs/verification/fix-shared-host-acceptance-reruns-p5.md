# P5 — DescriptorOps file-I/O extension

## Frozen interface and external double (5.1)

`DescriptorOps` and `PosixDescriptorOps` expose exactly these additions (all parameters positional-or-keyword, no defaults):

```python
def read(self, fd: int, count: int) -> bytes: ...
def write(self, fd: int, data: bytes | bytearray | memoryview) -> int: ...
def fsync(self, fd: int) -> None: ...
def replaceat(self, src_directory_fd: int | None, src_name: str,
              dst_directory_fd: int | None, dst_name: str) -> None: ...
def readlinkat(self, directory_fd: int | None, name: str) -> str: ...
```

Each call delegates once to the dynamic OS function: `os.read(fd, count)`, `os.write(fd, data)`, `os.fsync(fd)`, `os.replace(src_name, dst_name, src_dir_fd=src_directory_fd, dst_dir_fd=dst_directory_fd)` or `os.readlink(name, dir_fd=directory_fd)`. Directory `None` and absolute names retain OS semantics; `readlinkat` takes and returns strings. Exact bytes/counts, EOF, short progress, write-buffer identity, and exception object/class/errno/chaining propagate unchanged. No retries, loops, caching, copies, normalization, authorization, flag changes, acquisition or implicit release. The existing methods and resource-free adapter construction are unchanged; filesystem owners remain sole releasers and callers own complete I/O and synchronization order.

Use test-only `os` call doubles for forwarding, exact return values, exception identity and repeated-call detection. They replace only the external OS functions, never adapter or owner implementations. Dummy descriptors used in doubles must never reach POSIX. The publication tracer uses real descriptors held by existing owners, independently supplied binary bytes and link targets, and a disposable root. No acceptance-consumer wiring, UID policy or dist cleanup changes in this phase. Any deviation reopens the contract only with explicit approval.

## Callable scaffold and causal RED (5.2–5.5)

At HEAD `4c6e7490ff6d0c255b52b63b1141360918090412` with local P1–P5 changes, Linux 7.0.0-44-generic, Python 3.14.7. Protocol declares the exact additions; adapter imports/compiles and new methods explicitly raise `NotImplementedError`. Old operations were unchanged. Initial targeted Ruff lint found B009 in a new assertion (exit 1), corrected before RED; separate Ruff format and targeted Ruff check then exited 0. Each row below was invoked as `.venv/bin/python -m pytest tests/test_filesystem_descriptor_operations.py::<node> -n 1 --dist worksteal --tb=short -q` from the repository root. Complete output/exit statuses captured; no warnings, skips, xfails or xpasses reported.

| Node | Exit | Result |
| --- | ---: | --- |
| `test_descriptor_ops_file_publication_round_trip` | 1 | 1 failed (0.72 s) |
| `test_descriptor_ops_extended_signatures` | 0 | 5 passed (0.65 s) |
| `test_descriptor_ops_extended_delegation` | 1 | 10 failed (0.77 s) |
| `test_descriptor_ops_extended_failures_are_not_retried` | 1 | 20 failed (0.82 s) |
| `test_descriptor_ops_extended_fixture_cleanup_authority` | 1 | 10 failed, 2 passed (0.79 s) |

Behavior failures reached callable scaffolding and received `NotImplementedError`, not setup, import or missing method errors. The two writer-operation/interrupt cleanup controls exercised their injected fault before requiring a new adapter method and already passed. The signatures and those working owner controls were not forced to fail. This is RED, not passing verification.

## Thin implementation, compatibility and review (5.6–5.9)

The five POSIX implementations return their matching dynamic `os.*` call directly. No state, authorization, copies, retries or owner/FD lifecycle changes were added. Separate format exited 0. All five exact commands above passed after implementation (1/5/10/20/12, 0.68/0.66/0.67/0.72/0.75 s); `scripts/check-types` then exited 0. After the compatibility edits, formatted independently and reran all five exact commands: all exited 0 with 1/5/10/20/12 passing in 0.69/0.67/0.69/0.70/0.74 s, respectively. Full logs/statuses captured; no warnings/skips/xfails/xpasses reported. These are focused GREEN/INTROSPECT results, not C(P5).

Compatibility inventory:

| Adapter or external seam | Disposition |
| --- | --- |
| `_FakeOps` (`test_filesystem_directory_descriptors.py`) and `_RecordingOps` (`test_filesystem_owned_descriptors.py`) | Synthetic descriptors: explicit rejection of all five new methods, no POSIX inheritance/fallback. Existing fake ownership and filesystem behavior unchanged. |
| `RecordingDescriptors` and its admission fault subclasses, nested `CaptureOps`, and fixed-base `FaultClose` | Real descriptors; inherited additions delegate unchanged. Existing observation overrides remain on their actual open/fstat/close boundaries. No new I/O using those adapters in P5. |
| Foundation ownership and host orchestration/acceptance `Ops` subclasses | Real descriptors; existing mutation/readback/release fault behavior preserved. Inherited methods remain real POSIX calls; migrated consumer observation is P6, not claimed here. |
| Snapshot/reservation openat doubles and fixed-base parent OS observers | Scope of current monkeypatches unchanged. Dynamic lookup is tested by constructing the adapter before installing each OS double. |
| P5 synthetic OS delegation/exception doubles and `Faults` | Dummy descriptors are visible only to the installed OS doubles, never actual POSIX. The fixture lifecycle matrix uses the real caller path and descriptors, delegates actual close once, and checks retained secondary exceptions and independent release. |

The review confirmed exact signatures/annotations and preservation of old methods, independent binary/link/forwarding expectations, raw short progress and EOF, unchanged `memoryview` identity, no error transformation or retry, and separate real owner scope for each acquired descriptor. The repeat controls check that closing already settled owners issues no more OS closes; write/directory fsync order is explicitly observed around replacement. `docs/filesystem-lifecycle.md` documents borrowed ownership and caller responsibilities. No acceptance policy or consumer was migrated and no later-phase tests were authored.

## First C(P5) attempt — blocked by legacy policy guards

From repository root at the same HEAD with local P1–P5 changes, same Linux/Python as above, `uv sync --extra dev --locked`, `.venv/bin/python scripts/python_checks.py list`, and `.venv/bin/ruff format src tests host_tests scripts` each exited 0. No extensionless Python sources; final formatting left 158 files unchanged. Unscoped `scripts/check-green` exited **1**. All four fast checks exited 0 with clean lifecycle. Group 1 (`.venv/bin/python -m pytest tests -m 'not sleepy and not auto_stress' -n auto --dist worksteal --tb=short -q`) exited **1** in 157.06 s: **4323 passed, 3 failed**, clean lifecycle, no warnings/skips/xfails/xpasses reported. Groups 2 and 3 and subsequent C(P5) commands were not launched. Complete gate output, command/status/cleanup records and overall status were captured.

The failures were `FoundationApiSurfaceTests::test_no_forbidden_public_definition_names`, `FoundationApiSurfaceTests::test_no_recursive_traversal_durability_or_locking_operations` in `tests/test_filesystem_directory_descriptors.py`, and `FoundationAuthorityBoundaryTests::test_no_path_derivation_durability_locking_or_domain_authority` in `tests/test_filesystem_owned_descriptors.py`. These guards still ban the exact `fsync` method name or direct `os.fsync`/`os.replace` operations across the entire foundation, before considering whether a method is a single borrowed POSIX call or higher-level policy. P5 now explicitly requires those borrowed operations. No guard was relaxed or bypassed. Task 5.10 remains unchecked; resolving the policy-guard conflict requires approval to update the legacy pins narrowly while preserving the no-policy/ownership boundary everywhere else.

## Approved guard update and final validation (5.10)

The user approved the narrow guard update. `tests/foundation_borrowed_ops.py` recognizes the exact annotated Protocol `fsync` declaration and exact annotated, single-return POSIX `fsync` and `replaceat` delegates in their designated top-level classes in `operations.py`. The AST guards exempt only matching method/attribute nodes. The legacy text guard masks only the precisely matched `os.fsync` attribute span. No blanket module exemption, suppressions, or changes to locking, recursion, durability-policy, path-derivation or ownership bans. Fixture mutations verify that a different module/class, extra operation, or wrong argument is not exempted. `.venv/bin/python -m pytest tests/test_filesystem_directory_descriptors.py::FoundationApiSurfaceTests tests/test_filesystem_owned_descriptors.py::FoundationAuthorityBoundaryTests -n 1 --dist worksteal --tb=short -q` exited 0 with **8 passed** in 0.75 s.

The first G after changing the guards exited 1 during the fast block (Ruff I001, two import-spacing diagnostics in the new helper and directory descriptor test). The other three fast checks exited 0, all clean; no pytest groups started. Corrected the two blank lines, formatted separately, and ran targeted Ruff lint on `tests/foundation_borrowed_ops.py`, `tests/test_filesystem_directory_descriptors.py` and `tests/test_filesystem_owned_descriptors.py` (exit 0).

Final validation at HEAD `4c6e7490ff6d0c255b52b63b1141360918090412` with local P1–P5 changes, Linux 7.0.0-44-generic, Python 3.14.7, uv 0.12.24, Git 2.47.3. Commands ran from the repository root unless noted; complete streams and statuses were captured independently. `uv sync --extra dev --locked`, `.venv/bin/python scripts/python_checks.py list`, and `.venv/bin/ruff format src tests host_tests scripts` each exited 0. No extensionless selected Python sources; 159 files unchanged by final format. No warnings, skips, xfails or xpasses were reported.

`scripts/check-green` exited **0**. Lint, format, compile and types each passed; all seven check records showed settled cleanup and no lifecycle failures. Sequential pytest groups (`auto`, `8`, `8`): **4327**, **89**, **779** in 154.19 s, 27.98 s and 278.56 s.

The following checks ran after G, each with exit 0. All 19 specialised commands settled before standalone Admission started. No operator run or overlapping live-base invocation.

| Command | Result |
| --- | --- |
| `uv run --locked footman --help` | Help returned |
| `uv run --locked python -m footman --help` | Help returned |
| `.venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_tracer_cleanup_authority -n 1 --dist worksteal --tb=short -q` | 19 passed in 0.70s |
| `.venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_excludes_peer_until_release -n 1 --dist worksteal --tb=short -q` | 1 passed in 0.74s |
| `.venv/bin/python -m pytest tests/test_green_gate.py::test_admission_suite_registration -n 1 --dist worksteal --tb=short -q` | 1 passed in 0.69s |
| `.venv/bin/python -m pytest tests/test_green_gate.py::test_admission_suite_registration_rejects_duplicate_full_commands -n 1 --dist worksteal --tb=short -q` | 3 passed in 0.87s |
| `.venv/bin/python -m pytest tests/test_green_gate.py::test_admission_suite_registration_rejects_wrong_worker_count -n 1 --dist worksteal --tb=short -q` | 1 passed in 0.70s |
| `.venv/bin/python -m pytest tests/test_green_gate.py::test_admission_suite_registration_allows_node_scoped_identity_command -n 1 --dist worksteal --tb=short -q` | 1 passed in 0.68s |
| `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_host_interfaces_are_registered_before_red -n 1 --dist worksteal --tb=short -q` | 1 passed in 0.78s |
| `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_host_registration_uses_documented_allocations -n 1 --dist worksteal --tb=short -q` | 6 passed in 0.99s |
| `.venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_construction_acquires_no_resources -n 1 --dist worksteal --tb=short -q` | 1 passed in 0.70s |
| `.venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_rejects_invalid_arguments_before_acquisition -n 1 --dist worksteal --tb=short -q` | 15 passed in 0.71s |
| `.venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_context_is_single_use -n 1 --dist worksteal --tb=short -q` | 2 passed in 0.66s |
| `.venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_same_process_contexts_contend_until_deadline -n 1 --dist worksteal --tb=short -q` | 2 passed in 0.68s |
| `.venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_names_and_cpu_pool_are_independent -n 1 --dist worksteal --tb=short -q` | 1 passed in 0.71s |
| `.venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_workers_select_same_namespace_without_live_open -n 2 --dist worksteal --tb=short -q` | 1 passed in 1.24s |
| `.venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_release_preserves_failure_authority -n 1 --dist worksteal --tb=short -q` | 3 passed in 0.67s |
| `.venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_cleanup_is_once_only_and_independent -n 1 --dist worksteal --tb=short -q` | 6 passed in 0.69s |
| `.venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_and_pool_share_safe_acquisition_policy -n 1 --dist worksteal --tb=short -q` | 8 passed in 0.73s |
| `PYTEST_DEBUG_TEMPROOT="$evidence/quiet" .venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_uncontended_acquisition_measurements -n 1 --dist worksteal --tb=short -q` | 1 passed in 0.68s |
| `PYTEST_DEBUG_TEMPROOT="$evidence/load" .venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_uncontended_acquisition_measurements -n 1 --dist worksteal --tb=short -q` | 1 passed in 0.76s |
| `PYTEST_DEBUG_TEMPROOT="$evidence/live" .venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_orchestrator_unpatched_default_direct_and_loaded_legs_reconcile_exact_runs -n 1 --dist worksteal --tb=short -q` | 1 passed in 133.91s |
| `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_fixed_base_span_finalizer_performs_no_access_after_release -n 1 --dist worksteal --tb=short -q` | 5 passed in 0.90s |
| `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_fixed_base_mutex_precedes_pool_and_releases_after_cleanup -n 1 --dist worksteal --tb=short -q` | 5 passed in 0.75s |
| `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_fixed_base_acquisition_failure_prevents_base_access -n 1 --dist worksteal --tb=short -q` | 3 passed in 0.75s |
| `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_fixed_base_creation_receipt_survives_setup_failure -n 1 --dist worksteal --tb=short -q` | 6 passed in 0.77s |
| `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_fixed_base_nested_same_name_acquisition_is_detected -n 1 --dist worksteal --tb=short -q` | 1 passed in 0.72s |
| `.venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_original_deadline_prevents_protected_entry -n 1 --dist worksteal --tb=short -q` | 3 passed in 0.67s |
| `.venv/bin/python -m pytest tests/test_filesystem_descriptor_operations.py::test_descriptor_ops_file_publication_round_trip -n 1 --dist worksteal --tb=short -q` | 1 passed in 0.67s |
| `.venv/bin/python -m pytest tests/test_filesystem_descriptor_operations.py::test_descriptor_ops_extended_signatures -n 1 --dist worksteal --tb=short -q` | 5 passed in 0.70s |
| `.venv/bin/python -m pytest tests/test_filesystem_descriptor_operations.py::test_descriptor_ops_extended_delegation -n 1 --dist worksteal --tb=short -q` | 10 passed in 0.65s |
| `.venv/bin/python -m pytest tests/test_filesystem_descriptor_operations.py::test_descriptor_ops_extended_failures_are_not_retried -n 1 --dist worksteal --tb=short -q` | 20 passed in 0.67s |
| `.venv/bin/python -m pytest tests/test_filesystem_descriptor_operations.py::test_descriptor_ops_extended_fixture_cleanup_authority -n 1 --dist worksteal --tb=short -q` | 12 passed in 0.75s |
| `.venv/bin/python -m pytest tests/test_results.py -n 1 --dist worksteal --tb=short -q` | 121 passed in 25.65s |
| `.venv/bin/python -m pytest tests/test_snapshot.py -n 1 --dist worksteal --tb=short -q` | 124 passed in 22.32s |
| `.venv/bin/python -m pytest tests/test_launcher.py tests/test_launcher_execution.py tests/test_launcher_validation.py tests/test_launcher_copy_streams.py tests/test_launcher_faults.py tests/test_launcher_boundaries.py -n 6 --dist worksteal --tb=short -q` | 169 passed in 13.78s |
| `.venv/bin/python -m pytest tests/test_dispatch_lifecycle.py tests/test_dispatch_confirmation.py tests/test_dispatch_deadlines.py tests/test_dispatch_cleanup_faults.py -n 4 --dist worksteal --tb=short -q` | 224 passed in 9.96s |
| `.venv/bin/python -m pytest tests/test_process_stdin.py tests/test_process_lifecycle.py tests/test_process_orthogonal_results.py tests/test_process_single_collection.py -n 8 --dist worksteal --tb=short -q` | 396 passed in 2.05s |
| `.venv/bin/python -m pytest tests/test_foundation.py tests/test_foundation_ownership.py tests/test_scaffold.py -n 3 --dist worksteal --tb=short -q` | 27 passed in 6.80s |
| `.venv/bin/python -m pytest tests/test_output_reservation.py -n 1 --dist worksteal --tb=short -q` | 130 passed in 1.91s |
| `.venv/bin/python -m pytest tests/test_configuration.py tests/test_scaffold.py -n 8 --dist worksteal --tb=short -q` | 159 passed in 2.15s |
| `.venv/bin/python -m pytest tests/test_scaffold.py -n 1 --dist worksteal --tb=short -q` | 7 passed in 3.06s |
| `.venv/bin/python -m pytest tests/test_mcp_transport.py tests/test_mcp_server.py -n 8 --dist worksteal --tb=short -q` | 333 passed in 16.03s |
| `.venv/bin/python -m pytest tests/test_dispatch_acceptance.py -n 8 --dist worksteal --tb=short -q` | 285 passed in 77.06s |
| `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py -n 8 --dist worksteal --tb=short -q` | 1138 passed in 329.85s |
| `.venv/bin/python -m pytest tests/test_proc_observer.py -n 8 --dist worksteal --tb=short -q` | 18 passed in 1.24s |
| `.venv/bin/python -m pytest tests/test_host_orchestration_core.py -n 8 --dist worksteal --tb=short -q` | 195 passed in 44.06s |
| `.venv/bin/python -m pytest tests/test_host_workspace.py -n 8 --dist worksteal --tb=short -q` | 51 passed in 12.51s |
| `.venv/bin/python -m pytest tests/test_host_provenance.py tests/test_host_provenance_faults.py tests/test_host_workspace.py -n 8 --dist worksteal --tb=short -q` | 148 passed in 20.27s |
| `.venv/bin/python -m pytest tests/test_host_build_tooling.py tests/test_host_provenance.py tests/test_host_provenance_faults.py tests/test_host_workspace.py tests/test_host_orchestration_core.py -n 8 --dist worksteal --tb=short -q` | 434 passed in 66.83s |
| `.venv/bin/python -m pytest tests/test_host_execution.py tests/test_host_package.py -n 8 --dist worksteal --tb=short -q` | 45 passed in 7.09s |
| `.venv/bin/python -m pytest tests/test_host_cleanup.py -n 8 --dist worksteal --tb=short -q` | 72 passed in 14.21s |
| `.venv/bin/python -m pytest tests/test_admission_pool.py -n 8 --dist worksteal --tb=short -q` | 432 passed in 30.31s |
| `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_delivered_orchestrator_integrates_real_build_loader_and_complete_suites -n 1 --dist worksteal --tb=short -q` | 1 passed in 91.61s |

The P2 external controller observer recorded eight requested and resolved local workers (`gw0`–`gw7`), affinity CPUs 0–31, visible cgroup v2 quota unlimited, and `CapacityDecision(capacity=8, reason="workers=8, affinity=32, visible v2 quota=unlimited")`. Environment restored before launching workers; no scheduling/fixture changes. No unexpected timeout, isolation or cleanup failure. Uncontrolled per-acquisition waits were not observable; elapsed time is not a speedup claim.

For the prior B7 controls, quiet and loaded each recorded 61 successful first flocks (30 cold, one warm-up, 30 warm) and complete cleanup. Quiet and loaded request-to-entry maxima: 0.246871 ms and 0.263352 ms. All loaded requests overlapped invocation 6 of the eight sequential `scripts/check-types` runs (all exit 0), bracketed by monotonic 268163.649139947–268163.781238093 s. The live recheck observed 0.485382 ms acquisition and 131.456438 s hold with the unchanged 0.2 s acquisition allowance; no post-release base access or nested mutex observed.

Fresh matching-build-input smoke: `repo=/home/aavasiljev/work/home/footman.git`, `build_evidence=/tmp/footman-p5-final.htqZyw/build`, `smoke=$build_evidence/venv`, `wheel=$build_evidence/build-root/dist/footman-0.1.0-py3-none-any.whl` (historical paths, not evidence links). The prepared root was absent before setup. Build-input digest `56b17c7a9fe9bf624230f7216ad3de59c7628d6ea753f4184bf8794567f3704b`; exact wheel SHA-256 `583b79485540a282801d9f6bac93039048aae524a9b8f9231a71a9c9c4eb78ad`; sdist `footman-0.1.0.tar.gz` SHA-256 `f2a737f9d85b5ac0ded0d28f00799c167e84b75c0255f8937f7a43c2cd6a687d`. Bare `uv build` and fixture setup (`uv venv`, constrained exact-wheel install plus `anyio==4.16.0`, and installed `purelib` probe) each exited 0. Candidate inputs and dist passed the smoke postchecks.

- `PYTHONPATH="$repo" "$repo/.venv/bin/python" "$build_evidence/build-install-smoke.py"`: exit 0.
- `PYTHONPATH="$repo" "$repo/.venv/bin/python" "$build_evidence/verify-wheel-binding.py"`: exit 0.
- `uv pip install --python "$smoke/bin/python" "$wheel" 'pytest==8.4.2' 'pytest-xdist==3.8.0'`: exit 0.
- `env -u PYTHONPATH "$smoke/bin/python" -P -c 'import importlib,json,pathlib,sys; names=("footman.filesystem.cleanup","footman.filesystem.streams","footman.filesystem.operations","footman.filesystem.descriptors","footman.process"); origins={name:str(pathlib.Path(importlib.import_module(name).__file__).resolve()) for name in names}; prefix=pathlib.Path(sys.argv[1]).resolve(); assert pathlib.Path(sys.prefix).resolve()==prefix, (sys.prefix,str(prefix)); assert all(pathlib.Path(path).is_relative_to(prefix) for path in origins.values()), origins; print(json.dumps({"prefix":str(prefix),"modules":origins},sort_keys=True))' "$smoke"` from `$build_evidence`: exit 0.
- `env -u PYTHONPATH "$smoke/bin/footman" --help` from `$build_evidence`: exit 0.
- `env -u PYTHONPATH "$smoke/bin/python" -m footman --help` from `$build_evidence`: exit 0.
- `env -u PYTHONPATH "$smoke/bin/python" -m pytest "$repo/tests/test_foundation.py" "$repo/tests/test_foundation_ownership.py" "$repo/tests/test_scaffold.py" -n 3 --dist worksteal --tb=short -q` from `$build_evidence`: exit 0; **27 passed** in 3.30 s.

Installed origins and `sys.prefix` matched the external venv. The full-source commands used the final source identity with Docker simulation, not actual host/cross-UID acceptance. C(P5) passed. P6 was not started.

### 2026-11-28 — affected C(P5) commands refreshed

Checked HEAD `e57f53506a77a0d1c52d86f4f331bed605df969e` with staged P2–P5 and review changes, no unstaged changes during testing, Linux 7.0.0-44-generic, Python 3.14.7, uv 0.12.24 and Git 2.47.3. The same fresh sequential runs are recorded in the [P4 report](fix-shared-host-acceptance-reruns-p4.md). Ran the exact registered commands from the repository root with a fresh external `PYTEST_DEBUG_TEMPROOT` per command. The two commands collecting the live node had nonoverlapping real-base windows. No operator host run or real Docker. Complete output and raw statuses were captured; overall exit **0**, with no warnings, skips, xfails or xpasses reported.

| Exact registered command | Exit | Result |
| --- | ---: | --- |
| `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py -n 8 --dist worksteal --tb=short -q` | 0 | 1143 passed in 337.02 s |
| `.venv/bin/python -m pytest tests/test_host_orchestration_core.py -n 8 --dist worksteal --tb=short -q` | 0 | 195 passed in 37.29 s |
| `.venv/bin/python -m pytest tests/test_host_build_tooling.py tests/test_host_provenance.py tests/test_host_provenance_faults.py tests/test_host_workspace.py tests/test_host_orchestration_core.py -n 8 --dist worksteal --tb=short -q` | 0 | 434 passed in 63.87 s |
| `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_orchestrator_unpatched_default_direct_and_loaded_legs_reconcile_exact_runs -n 1 --dist worksteal --tb=short -q` | 0 | 1 passed in 133.47 s |
| `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_delivered_orchestrator_integrates_real_build_loader_and_complete_suites -n 1 --dist worksteal --tb=short -q` | 0 | 1 passed in 88.86 s |

The live node observed **0.482642 ms** request-to-entry and **131.105852 s** hold, with the unchanged 0.2 s acquisition allowance, pool release before mutex release, and no observed post-release base access. These results supersede the historical **1138 passed**, the P4 **145.89 s** live-node row, the earlier P4/P5 live timings, and the corresponding earlier core, combined and integration rows. The current 5200-test G is recorded in the P4 follow-up; no executable files changed during this refresh. The unrelated installed-wheel smoke was not rerun.

The subsequent single-registry change touched the host-acceptance test module. See the [P4 registry follow-up](fix-shared-host-acceptance-reruns-p4.md#follow-up--single-live-ledger-registry) for exact commands, environment and raw statuses. The fresh G (5201 passed), live node (1 passed in 136.12 s) and host-acceptance suite (1144 passed in 322.59 s), all exit 0, supersede the corresponding results above.
