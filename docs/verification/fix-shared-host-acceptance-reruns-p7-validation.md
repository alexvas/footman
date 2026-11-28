# C(P7) — shared-role validation and driver follow-up

## Current request-path collision follow-up

Checked HEAD `05860c71add1fb80b93135d1096f3595ec32c29c` with local P6/P7 changes and the request-path fix and regression; same development environment as the manifest follow-up below. Before the fix, `.venv/bin/python -m pytest 'tests/test_acceptance_filesystem_driver_scaffold.py::test_driver_rejects_evidence_at_derived_entry_output[build_helper-m-build-stdout.txt-request]' -n 1 --dist worksteal --tb=short -q` exited 1 (1 failed in 0.91 s): the helper fixture wrote an artifact. The fixed regression asserts no artifact, unchanged request bytes, and no additional evidence in scratch.

`.venv/bin/python scripts/python_checks.py list` and `.venv/bin/ruff format src tests host_tests scripts` exited 0. `.venv/bin/python -m pytest tests/test_acceptance_filesystem_driver_scaffold.py -n 1 --dist worksteal --tb=short -q` exited 0 (20 passed in 3.40 s). The unscoped `scripts/check-green` exited 0: all four fast checks passed and the three exact group commands below passed with 4388 in 159.82 s, 89 in 26.38 s, and 779 in 278.61 s (5256 total). All seven records reported clean lifecycle; no skips, xfails, or xpasses were reported. Complete stdout/stderr and statuses were captured. `git diff --check` exited 0. The standalone specialized results below were not rerun for this follow-up; no Docker or operator-host work was performed.

## Historical observation-path collision follow-up

Checked HEAD `05860c71add1fb80b93135d1096f3595ec32c29c` with local P6/P7 changes and both driver collision fixes and their regressions. Linux 7.0.0-44-generic, UID 1000, Python 3.14.7, uv 0.12.24, Git 2.47.3, affinity CPUs 0–31. Commands ran from the repository root; complete stdout/stderr and raw statuses were captured. No actual Docker or cross-UID host acceptance was attempted.

Before the manifest fix, `.venv/bin/python -m pytest 'tests/test_acceptance_filesystem_driver_scaffold.py::test_driver_rejects_observation_at_derived_entry_output[build_helper-m.json/trace.json]' -n 1 --dist worksteal --tb=short -q` exited **1** (1 failed in 0.90 s): the fixture helper wrote an artifact instead of being rejected before entry. The regression now asserts no artifact and an empty evidence directory. The deterministic inventory (`.venv/bin/python scripts/python_checks.py list`) and separate `.venv/bin/ruff format src tests host_tests scripts` both exited 0 before G.

The first `scripts/check-green` on the fixed candidate exited **1**. All fast checks passed; groups 1 and 2 passed (4387 in 157.05 s and 89 in 25.80 s). Group 3 had 778 passed and 1 failed in 274.34 s, with clean lifecycle: `test_by_path_loader_refuses_declaration_side_effects_before_exec[class Helper(metaclass=acquire()): pass]` reported a before/after candidate snapshot mismatch. The changed field and cause were not established. The exact isolation command `.venv/bin/python -m pytest 'tests/test_host_orchestration_core.py::test_by_path_loader_refuses_declaration_side_effects_before_exec[class Helper(metaclass=acquire()): pass]' -n 1 --dist worksteal --tb=short -q` exited 0 (1 passed in 1.36 s). No code or test changes were made between the two G runs.

The complete `scripts/check-green` retry exited **0**, with seven clean check records, no lifecycle failures, and no skips, xfails or xpasses. The four fast commands listed in the historical section each exited 0. The same exact three pytest commands exited 0 with **4387 in 157.16 s**, **89 in 26.85 s**, and **779 in 271.12 s**, respectively (**5255 total**).

### Affected C(P7) checks on the updated candidate

| Command | Exit | Result |
| --- | ---: | --- |
| `.venv/bin/python -m pytest tests/test_acceptance_filesystem_driver_scaffold.py -n 1 --dist worksteal --tb=short -q` | 0 | 19 passed in 3.18 s |
| `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_acceptance_inputs_predict_without_command_coordinator -n 1 --dist worksteal --tb=short -q` | 0 | 1 passed in 0.70 s |
| `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_acceptance_descriptor_adapter_drives_real_file_operations -n 1 --dist worksteal --tb=short -q` | 0 | 4 passed in 1.87 s |
| `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_acceptance_descriptor_driver_preserves_lifecycle_authority -n 1 --dist worksteal --tb=short -q` | 0 | 4 passed in 2.77 s |
| `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_acceptance_descriptor_driver_rejects_invalid_requests -n 1 --dist worksteal --tb=short -q` | 0 | 4 passed in 1.11 s |
| `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_acceptance_shared_profile_read_allows_foreign_owner -n 1 --dist worksteal --tb=short -q` | 0 | 1 passed in 1.10 s |
| `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_acceptance_shared_roles_preserve_path_and_access_checks -n 1 --dist worksteal --tb=short -q` | 0 | 17 passed in 3.20 s |
| `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_acceptance_shared_reads_grant_no_cleanup_authority -n 1 --dist worksteal --tb=short -q` | 0 | 1 passed in 0.73 s |
| `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_acceptance_shared_role_release_preserves_failure_authority -n 1 --dist worksteal --tb=short -q` | 0 | 3 passed in 0.72 s |
| `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py -n 8 --dist worksteal --tb=short -q` | 1 | 1178 passed, 1 failed in 332.46 s |
| `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_delivered_orchestrator_integrates_real_build_loader_and_complete_suites -n 1 --dist worksteal --tb=short -q` | 0 | 1 passed in 96.30 s |

The first host-contracts run failed in `test_delivered_integration_rejects_faults_without_execution_or_loader_doubles[release]`: only `repository_state.index_sha256` differed between its prepared snapshot and final observation. The writer was not identified. This does not establish that the earlier loader snapshot mismatch had the same cause. `.venv/bin/python -m pytest 'tests/test_host_acceptance_contracts.py::test_delivered_integration_rejects_faults_without_execution_or_loader_doubles[release]' -n 1 --dist worksteal --tb=short -q` exited 0 (1 passed in 89.05 s). The same full host-contracts command then exited 0 (1179 passed in 331.72 s) without code or test changes.

The fresh full G and affected C(P7) checks passed on retry; both first failures remain recorded above. No warnings, skips, xfails or xpasses were reported in the passing checks. `git diff --check` exited 0. The unaffected specialized suites and wheel build/install evidence below were not rerun; this follow-up changed only the test driver and its regression suite.

## Historical full C(P7) pass, 2026-11-28

The original full C(P7) run below predates the driver output-collision changes and their parametrized regressions. It is historical, not verification of the updated driver.

Checked HEAD `05860c71add1fb80b93135d1096f3595ec32c29c` with local P6/P7 code, tests and documentation, including new test support files. Repository root `/home/aavasiljev/work/home/footman.git`; Linux 7.0.0-44-generic, UID 1000, Python 3.14.7, uv 0.12.24 and Git 2.47.3. Affinity CPUs 0–31, visible v2 `cpu.max` `max 100000`; the Admission resolver uses capacity `N` for this run’s 1/2/3/4/6/8/32 local workers (`workers=N, affinity=32, visible v2 quota=unlimited`). All invocations ran in sequence, with the B7 loaded sample intentionally overlapped only by read-only `scripts/check-types` work. Live invocations had nonoverlapping real-base windows. Complete stdout/stderr and raw statuses were captured. No warnings, skips, xfails or xpasses reported. No real Docker/operator-host work executed; foreign UID metadata was simulated only.

The [wiring and role record](fix-shared-host-acceptance-reruns-p7.md) retains the first unsuccessful gate and its fixture-only fixes. On the fixed candidate C(P7) exited **0**. The deterministic inventory listed no Python extensionless sources; 164 files were unchanged by separate Ruff formatting.

### Historical gate and exact invocations

For G all seven checks exited **0**, with clean lifecycle and no cleanup failures. Fast commands: `scripts/check-python-lint`, `scripts/check-python-format`, `scripts/check-python-compile`, `scripts/check-types`. Pytest group results:

| Command | Exit | Result |
| --- | ---: | --- |
| `.venv/bin/python -m pytest tests -m 'not sleepy and not auto_stress' -n auto --dist worksteal --tb=short -q` | 0 | 4381 passed in 158.28 s |
| `.venv/bin/python -m pytest tests -m auto_stress -n 8 --dist worksteal --tb=short -q` | 0 | 89 passed in 26.20 s |
| `.venv/bin/python -m pytest tests -m 'sleepy and not auto_stress' -n 8 --dist worksteal --tb=short -q` | 0 | 779 passed in 278.94 s |

**5249 total**. Initial setup, unscoped G, the 20 sequential specialised commands (Admission alone and last), and the eight exact P6/P7 node commands:

| Command | Exit | Result |
| --- | ---: | --- |
| `uv sync --extra dev --locked` | 0 | Succeeded |
| `.venv/bin/python scripts/python_checks.py list` | 0 | Succeeded |
| `.venv/bin/ruff format src tests host_tests scripts` | 0 | Succeeded |
| `scripts/check-green` | 0 | 779 passed in 278.94s (0:04:38) |
| `.venv/bin/python -m pytest tests/test_results.py -n 1 --dist worksteal --tb=short -q` | 0 | 121 passed in 25.68s |
| `.venv/bin/python -m pytest tests/test_snapshot.py -n 1 --dist worksteal --tb=short -q` | 0 | 124 passed in 22.25s |
| `.venv/bin/python -m pytest tests/test_launcher.py tests/test_launcher_execution.py tests/test_launcher_validation.py tests/test_launcher_copy_streams.py tests/test_launcher_faults.py tests/test_launcher_boundaries.py -n 6 --dist worksteal --tb=short -q` | 0 | 169 passed in 13.57s |
| `.venv/bin/python -m pytest tests/test_dispatch_lifecycle.py tests/test_dispatch_confirmation.py tests/test_dispatch_deadlines.py tests/test_dispatch_cleanup_faults.py -n 4 --dist worksteal --tb=short -q` | 0 | 224 passed in 9.97s |
| `.venv/bin/python -m pytest tests/test_process_stdin.py tests/test_process_lifecycle.py tests/test_process_orthogonal_results.py tests/test_process_single_collection.py -n 8 --dist worksteal --tb=short -q` | 0 | 396 passed in 2.06s |
| `.venv/bin/python -m pytest tests/test_foundation.py tests/test_foundation_ownership.py tests/test_scaffold.py -n 3 --dist worksteal --tb=short -q` | 0 | 27 passed in 3.17s |
| `.venv/bin/python -m pytest tests/test_output_reservation.py -n 1 --dist worksteal --tb=short -q` | 0 | 130 passed in 1.87s |
| `.venv/bin/python -m pytest tests/test_configuration.py tests/test_scaffold.py -n 8 --dist worksteal --tb=short -q` | 0 | 159 passed in 2.09s |
| `.venv/bin/python -m pytest tests/test_scaffold.py -n 1 --dist worksteal --tb=short -q` | 0 | 7 passed in 2.96s |
| `.venv/bin/python -m pytest tests/test_mcp_transport.py tests/test_mcp_server.py -n 8 --dist worksteal --tb=short -q` | 0 | 333 passed in 15.91s |
| `.venv/bin/python -m pytest tests/test_dispatch_acceptance.py -n 8 --dist worksteal --tb=short -q` | 0 | 285 passed in 76.45s (0:01:16) |
| `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py -n 8 --dist worksteal --tb=short -q` | 0 | 1179 passed in 341.79s (0:05:41) |
| `.venv/bin/python -m pytest tests/test_proc_observer.py -n 8 --dist worksteal --tb=short -q` | 0 | 18 passed in 1.22s |
| `.venv/bin/python -m pytest tests/test_host_orchestration_core.py -n 8 --dist worksteal --tb=short -q` | 0 | 195 passed in 44.13s |
| `.venv/bin/python -m pytest tests/test_host_workspace.py -n 8 --dist worksteal --tb=short -q` | 0 | 51 passed in 11.85s |
| `.venv/bin/python -m pytest tests/test_host_provenance.py tests/test_host_provenance_faults.py tests/test_host_workspace.py -n 8 --dist worksteal --tb=short -q` | 0 | 148 passed in 20.04s |
| `.venv/bin/python -m pytest tests/test_host_build_tooling.py tests/test_host_provenance.py tests/test_host_provenance_faults.py tests/test_host_workspace.py tests/test_host_orchestration_core.py -n 8 --dist worksteal --tb=short -q` | 0 | 434 passed in 66.26s (0:01:06) |
| `.venv/bin/python -m pytest tests/test_host_execution.py tests/test_host_package.py -n 8 --dist worksteal --tb=short -q` | 0 | 45 passed in 7.38s |
| `.venv/bin/python -m pytest tests/test_host_cleanup.py -n 8 --dist worksteal --tb=short -q` | 0 | 72 passed in 14.78s |
| `.venv/bin/python -m pytest tests/test_admission_pool.py -n 8 --dist worksteal --tb=short -q` | 0 | 432 passed in 30.26s |
| `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_acceptance_inputs_predict_without_command_coordinator -n 1 --dist worksteal --tb=short -q` | 0 | 1 passed in 0.74s |
| `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_acceptance_descriptor_adapter_drives_real_file_operations -n 1 --dist worksteal --tb=short -q` | 0 | 4 passed in 1.96s |
| `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_acceptance_descriptor_driver_preserves_lifecycle_authority -n 1 --dist worksteal --tb=short -q` | 0 | 4 passed in 2.59s |
| `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_acceptance_descriptor_driver_rejects_invalid_requests -n 1 --dist worksteal --tb=short -q` | 0 | 4 passed in 1.12s |
| `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_acceptance_shared_profile_read_allows_foreign_owner -n 1 --dist worksteal --tb=short -q` | 0 | 1 passed in 1.09s |
| `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_acceptance_shared_roles_preserve_path_and_access_checks -n 1 --dist worksteal --tb=short -q` | 0 | 17 passed in 2.93s |
| `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_acceptance_shared_reads_grant_no_cleanup_authority -n 1 --dist worksteal --tb=short -q` | 0 | 1 passed in 0.80s |
| `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_acceptance_shared_role_release_preserves_failure_authority -n 1 --dist worksteal --tb=short -q` | 0 | 3 passed in 0.75s |

The following exact retained phase commands and B6 smoke commands then ran in order. For the final four installed commands cwd was the external `$build_evidence`; all earlier commands ran from the root.

| Command | Exit | Result |
| --- | ---: | --- |
| `uv run --locked footman --help` | 0 | Succeeded |
| `uv run --locked python -m footman --help` | 0 | Succeeded |
| `.venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_tracer_cleanup_authority -n 1 --dist worksteal --tb=short -q` | 0 | 19 passed in 0.67s |
| `.venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_excludes_peer_until_release -n 1 --dist worksteal --tb=short -q` | 0 | 1 passed in 0.76s |
| `.venv/bin/python -m pytest tests/test_green_gate.py::test_admission_suite_registration -n 1 --dist worksteal --tb=short -q` | 0 | 1 passed in 0.66s |
| `.venv/bin/python -m pytest tests/test_green_gate.py::test_admission_suite_registration_rejects_duplicate_full_commands -n 1 --dist worksteal --tb=short -q` | 0 | 3 passed in 0.89s |
| `.venv/bin/python -m pytest tests/test_green_gate.py::test_admission_suite_registration_rejects_wrong_worker_count -n 1 --dist worksteal --tb=short -q` | 0 | 1 passed in 0.64s |
| `.venv/bin/python -m pytest tests/test_green_gate.py::test_admission_suite_registration_allows_node_scoped_identity_command -n 1 --dist worksteal --tb=short -q` | 0 | 1 passed in 0.63s |
| `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_host_interfaces_are_registered_before_red -n 1 --dist worksteal --tb=short -q` | 0 | 1 passed in 0.74s |
| `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_host_registration_uses_documented_allocations -n 1 --dist worksteal --tb=short -q` | 0 | 6 passed in 1.04s |
| `.venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_construction_acquires_no_resources -n 1 --dist worksteal --tb=short -q` | 0 | 1 passed in 0.66s |
| `.venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_rejects_invalid_arguments_before_acquisition -n 1 --dist worksteal --tb=short -q` | 0 | 15 passed in 0.67s |
| `.venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_context_is_single_use -n 1 --dist worksteal --tb=short -q` | 0 | 2 passed in 0.65s |
| `.venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_same_process_contexts_contend_until_deadline -n 1 --dist worksteal --tb=short -q` | 0 | 2 passed in 0.66s |
| `.venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_names_and_cpu_pool_are_independent -n 1 --dist worksteal --tb=short -q` | 0 | 1 passed in 0.67s |
| `.venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_workers_select_same_namespace_without_live_open -n 2 --dist worksteal --tb=short -q` | 0 | 1 passed in 1.20s |
| `.venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_release_preserves_failure_authority -n 1 --dist worksteal --tb=short -q` | 0 | 3 passed in 0.64s |
| `.venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_cleanup_is_once_only_and_independent -n 1 --dist worksteal --tb=short -q` | 0 | 6 passed in 0.67s |
| `.venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_and_pool_share_safe_acquisition_policy -n 1 --dist worksteal --tb=short -q` | 0 | 8 passed in 0.67s |
| `PYTEST_DEBUG_TEMPROOT="$evidence/quiet" .venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_uncontended_acquisition_measurements -n 1 --dist worksteal --tb=short -q` | 0 | 1 passed in 0.70s |
| `PYTEST_DEBUG_TEMPROOT="$evidence/load" .venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_uncontended_acquisition_measurements -n 1 --dist worksteal --tb=short -q` | 0 | 1 passed in 0.76s |
| `PYTEST_DEBUG_TEMPROOT="$evidence/live" .venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_orchestrator_unpatched_default_direct_and_loaded_legs_reconcile_exact_runs -n 1 --dist worksteal --tb=short -q` | 0 | 1 passed in 133.11s (0:02:13) |
| `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_fixed_base_span_finalizer_performs_no_access_after_release -n 1 --dist worksteal --tb=short -q` | 0 | 6 passed in 0.81s |
| `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_fixed_base_mutex_precedes_pool_and_releases_after_cleanup -n 1 --dist worksteal --tb=short -q` | 0 | 8 passed in 0.74s |
| `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_fixed_base_acquisition_failure_prevents_base_access -n 1 --dist worksteal --tb=short -q` | 0 | 3 passed in 0.72s |
| `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_fixed_base_creation_receipt_survives_setup_failure -n 1 --dist worksteal --tb=short -q` | 0 | 6 passed in 0.73s |
| `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_fixed_base_nested_same_name_acquisition_is_detected -n 1 --dist worksteal --tb=short -q` | 0 | 1 passed in 0.71s |
| `.venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_original_deadline_prevents_protected_entry -n 1 --dist worksteal --tb=short -q` | 0 | 3 passed in 0.64s |
| `.venv/bin/python -m pytest tests/test_filesystem_descriptor_operations.py::test_descriptor_ops_file_publication_round_trip -n 1 --dist worksteal --tb=short -q` | 0 | 1 passed in 0.65s |
| `.venv/bin/python -m pytest tests/test_filesystem_descriptor_operations.py::test_descriptor_ops_extended_signatures -n 1 --dist worksteal --tb=short -q` | 0 | 5 passed in 0.63s |
| `.venv/bin/python -m pytest tests/test_filesystem_descriptor_operations.py::test_descriptor_ops_extended_delegation -n 1 --dist worksteal --tb=short -q` | 0 | 10 passed in 0.62s |
| `.venv/bin/python -m pytest tests/test_filesystem_descriptor_operations.py::test_descriptor_ops_extended_failures_are_not_retried -n 1 --dist worksteal --tb=short -q` | 0 | 20 passed in 0.65s |
| `.venv/bin/python -m pytest tests/test_filesystem_descriptor_operations.py::test_descriptor_ops_extended_fixture_cleanup_authority -n 1 --dist worksteal --tb=short -q` | 0 | 12 passed in 0.71s |
| `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_delivered_orchestrator_integrates_real_build_loader_and_complete_suites -n 1 --dist worksteal --tb=short -q` | 0 | 1 passed in 88.66s (0:01:28) |
| `PYTHONPATH="$repo" "$repo/.venv/bin/python" "$build_evidence/build-install-smoke.py"` | 0 | Succeeded |
| `PYTHONPATH="$repo" "$repo/.venv/bin/python" "$build_evidence/verify-wheel-binding.py"` | 0 | Succeeded |
| `uv pip install --python "$smoke/bin/python" "$wheel" 'pytest==8.4.2' 'pytest-xdist==3.8.0'` | 0 | Succeeded |
| `env -u PYTHONPATH "$smoke/bin/python" -P -c 'import importlib,json,pathlib,sys; names=("footman.filesystem.cleanup","footman.filesystem.streams","footman.filesystem.operations","footman.filesystem.descriptors","footman.process"); origins={name:str(pathlib.Path(importlib.import_module(name).__file__).resolve()) for name in names}; prefix=pathlib.Path(sys.argv[1]).resolve(); assert pathlib.Path(sys.prefix).resolve()==prefix, (sys.prefix,str(prefix)); assert all(pathlib.Path(path).is_relative_to(prefix) for path in origins.values()), origins; print(json.dumps({"prefix":str(prefix),"modules":origins},sort_keys=True))' "$smoke"` | 0 | Succeeded |
| `env -u PYTHONPATH "$smoke/bin/footman" --help` | 0 | Succeeded |
| `env -u PYTHONPATH "$smoke/bin/python" -m footman --help` | 0 | Succeeded |
| `env -u PYTHONPATH "$smoke/bin/python" -m pytest "$repo/tests/test_foundation.py" "$repo/tests/test_foundation_ownership.py" "$repo/tests/test_scaffold.py" -n 3 --dist worksteal --tb=short -q` | 0 | 27 passed in 3.20s |

### Historical ownership and build observations

The quiet and loaded B7 series had 61 successful settled flocks each, with request-to-entry maxima 0.247671 ms and 0.638230 ms. The loaded request span 301896.833820637–301896.844578997 monotonic seconds overlapped type-check invocation 6 (301896.817836061–301896.950273021) of eight; all `scripts/check-types` subprocesses exited 0. Live request-to-entry was 0.471341 ms against the unchanged 0.2 s acquisition allowance; full hold was 130.753477 s, with pool released 23.238 ms before mutex. No observed post-release base access.

`evidence` was `/tmp/footman-p7-gate-retry.jVSy5f` (location during execution, not a durable link); `repo` was the root above, `build_evidence="$evidence/build"`, `build_root="$build_evidence/build-root"`, `wheel="$build_root/dist/footman-0.1.0-py3-none-any.whl"`, and `smoke="$build_evidence/venv"`. External build/binding scripts were the B6 blocks unchanged. Bare `uv build` in `build_root` used case-owned capacity 1 and exited 0. Its `uv venv --python "$repo/.venv/bin/python" "$smoke"`, `uv pip install --constraint "$build_evidence/locked-constraints.txt" --python "$smoke/bin/python" "$wheel" 'anyio==4.16.0'`, and `"$smoke/bin/python" -P -c "import sysconfig; print(sysconfig.get_path('purelib'))"` setup commands all exited 0. Build-input digest `6b191e254120e1bde3bc3d9c86abc31af5840090bba434185004343fff299e1b`, independently rebound wheel SHA-256 `583b79485540a282801d9f6bac93039048aae524a9b8f9231a71a9c4eb78ad`, sdist SHA-256 `a6a8c93eab311c39f5eb199ff13422f7641aa76d42dec2fde98b2796d4c66ad4`. Candidate dist and input postchecks passed.

Installed module origins for cleanup/streams/operations/descriptors/process were inside `$smoke/lib/python3.14/site-packages/footman`, with matching `sys.prefix`. Full-source integration was tested separately from the build-input smoke; hashes are not a claim that independently built wheels must match.

`openspec validate --strict fix-shared-host-acceptance-reruns` and `git diff --check` exited 0. **C(P7) passed** on this executable candidate. Actual foreign-owner host/container access remains unestablished and is reserved for P9. Later changed code, tests or affecting configuration requires fresh applicable verification.
