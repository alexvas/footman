# P8 — development validation and operator handoff

## Current readback-replacement identity follow-up

On HEAD `904c3f97f8f5a18f55a2bbfe78f706b7a99a2cf6` with local P8 changes, the test driver now compares device/inode across the readback replacement source, destination and request before entry. The three regressions cover every pair and preserve bytes, inode and link counts. In the same development environment below, `.venv/bin/python -m pytest tests/test_acceptance_filesystem_driver_scaffold.py::test_readback_replacement_rejects_hardlinks_before_entry -n 1 --dist worksteal --tb=short -q` exited 1 before the fix (3 failed in 1.27 s; the entry-import marker appeared in all cases). Separate `.venv/bin/ruff format src tests host_tests scripts` exited 0. On the fix, `.venv/bin/python -m pytest tests/test_acceptance_filesystem_driver_scaffold.py tests/test_host_acceptance_contracts.py::test_orchestrator_refuses_replaced_dist_destination -n 1 --dist worksteal --tb=short -q` exited 0 (25 passed in 4.59 s), including the positive non-alias replacement path. The unscoped `scripts/check-green` exited 0 with all four fast checks and all three prescribed groups passing (4427 in 266.77 s, 89 in 29.00 s, 780 in 350.59 s; 5296 total); all seven lifecycle records were clean. Full streams and actual statuses captured. No skips, xfails, xpasses or real Docker/operator execution. `git diff --check` exited 0.

The current handoff source inventory is 179 entries, SHA-256 `21ca02f5c6198e6520c4eedb1d6629015387152ba5e8497e9470736a50793c09`. Build inputs remain unchanged (23 entries, digest below). Older standalone suite and build results are not new runs for this follow-up.

## Prior publication-fault coverage follow-up

On HEAD `904c3f97f8f5a18f55a2bbfe78f706b7a99a2cf6` with local P8 changes and the publication-fault test expansion, the development environment was as recorded below; the full gate and host suite used a short private `PYTEST_DEBUG_TEMPROOT`. Only tests and planning/verification text changed from the prior P8 candidate. The added cases fail `fsync` on pre-action evidence and `replaceat` on the completed-preparation report. They verify exact fault delivery, inspect-only execution, no fabricated child status, retained actions or no action as appropriate, and matching successful descriptor acquisitions/releases. The failed acceptance envelope is not marked complete merely because local cleanup settled.

| Exact command | Exit | Result |
| --- | ---: | --- |
| `.venv/bin/ruff format src tests host_tests scripts` | 0 | Passed |
| `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_orchestrator_dist_preparation_evidence_failure_blocks_build -n 1 --dist worksteal --tb=short -q` | 0 | 5 passed in 6.20 s |
| `scripts/check-green` | 0 | All four fast checks and all three prescribed pytest groups passed: 4424 in 265.13 s, 89 in 27.77 s, 780 in 347.66 s (5293 total). Seven clean lifecycle records. |
| `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py -n 8 --dist worksteal --tb=short -q` | 0 | 1215 passed in 372.28 s |
| `openspec validate fix-shared-host-acceptance-reruns --strict` | 0 | Valid |
| `git diff --check` | 0 | Passed |

Full check streams and raw statuses were captured; no pytest warnings, skips, xfails or xpasses were reported. No real Docker or operator work ran. The source inventory for the handoff now has 179 entries and SHA-256 `1af06817bfb0183e509ad17030069ee1ee5b12396acca2c15a51dd0d4675a973`, collected with the same inventory helper and roots below. The 23-entry build-input inventory remains `ff8d330f529625bda703f38e6d025e9b61c2cc862e5f164d22a5a6aff7136dc3`; build-only binding remains applicable and was not rerun. The original full C(P8) results below are historical where superseded by these fresh checks.

## Original P8 candidate and outcome

Checked `904c3f97f8f5a18f55a2bbfe78f706b7a99a2cf6` with local P8 changes: orchestrator preparation, shared inventory traversal, tests/drivers, and documentation. Repository root `/home/aavasiljev/work/home/footman.git`; Linux 7.0.0-44-generic, UID 1000, Python 3.14.7, uv 0.12.24, Git 2.47.3, affinity CPUs 0–31, visible v2 `cpu.max` `max 100000`. Admission used worker-count capacities on this host; the standalone build used its explicit case-owned capacity of one. The short private `PYTEST_DEBUG_TEMPROOT` preserved AF_UNIX headroom. All runs were sequential except the intentional B7 type-check workload. Fixed-base windows did not overlap. No real Docker or operator-host work was executed.

**C(P8) passed for this candidate:** all seven G checks, the 20 specialized suites, exact P6/P7/P8 controls, retained phase controls, full-source integration, and fresh build/binding/install checks completed successfully. The first build-smoke setup failed because the external evidence directory contained a copied `locked-constraints.txt` that the fixture must create exclusively. That command and its status remain below. Only the dependent smoke sequence was repeated in a newly empty external directory; no source, test, configuration, checked environment or check contract changed. The first wrapper exited 1; the fresh smoke sequence exited 0. All check streams and raw statuses were captured. No pytest warnings summary, skips, xfails or xpasses were reported. Earlier unsuccessful gates and the unresolved historical live observation are recorded in [the P8 implementation record](fix-shared-host-acceptance-reruns-p8.md); the clean new live tests do not settle the old invocation, remove its evidence, or establish cross-UID access.

`git diff --check` and `openspec validate fix-shared-host-acceptance-reruns --strict` exited 0. Independent pre/post inventory collection used `host_acceptance_contract_support.inventory` and `mcp_wheel_support.inventory` on the candidate root; `cmp` of the serialized revision, inventories' digests/counts and lock hash exited 0. Staging and cross-run index-byte equality are not prerequisites.

## Exact checks and results

Initial commands from the repository root: `.venv/bin/python scripts/python_checks.py list`, `.venv/bin/ruff format src tests host_tests scripts`, and `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_fresh_sentinel_preserves_prior_sentinel_without_adopting_it -n 1 --dist worksteal --tb=short -q` each exited 0. `scripts/check-green` exited 0; all seven child records reported clean lifecycle with no failures. The ordered child results were:

| Command | Exit | Result |
| --- | ---: | --- |
| `scripts/check-python-lint` | 0 | Passed |
| `scripts/check-python-format` | 0 | Passed |
| `scripts/check-python-compile` | 0 | Passed |
| `scripts/check-types` | 0 | Passed |
| `.venv/bin/python -m pytest tests -m 'not sleepy and not auto_stress' -n auto --dist worksteal --tb=short -q` | 0 | 4422 passed in 264.56 s |
| `.venv/bin/python -m pytest tests -m auto_stress -n 8 --dist worksteal --tb=short -q` | 0 | 89 passed in 28.35 s |
| `.venv/bin/python -m pytest tests -m 'sleepy and not auto_stress' -n 8 --dist worksteal --tb=short -q` | 0 | 780 passed in 354.37 s |

The following commands then ran in the order shown. The final four commands ran from the external build evidence directory; other commands ran from the repo. `repo` is the repository root above, `evidence` is the case-owned external validation directory, `build_evidence` the external smoke directory (fresh one on retry), `wheel="$build_evidence/build-root/dist/footman-0.1.0-py3-none-any.whl"`, and `smoke="$build_evidence/venv"`. Both Python smoke scripts were the B6 blocks unchanged. `PYTEST_DEBUG_TEMPROOT` was the short private root except for the three explicitly pinned B7 commands below.

| Check | Command | Exit | Result |
| --- | --- | ---: | --- |
| queue-1 | `.venv/bin/python -m pytest tests/test_results.py -n 1 --dist worksteal --tb=short -q` | 0 | 121 passed in 25.86s |
| queue-2 | `.venv/bin/python -m pytest tests/test_snapshot.py -n 1 --dist worksteal --tb=short -q` | 0 | 124 passed in 22.36s |
| queue-3 | `.venv/bin/python -m pytest tests/test_launcher.py tests/test_launcher_execution.py tests/test_launcher_validation.py tests/test_launcher_copy_streams.py tests/test_launcher_faults.py tests/test_launcher_boundaries.py -n 6 --dist worksteal --tb=short -q` | 0 | 169 passed in 14.04s |
| queue-4 | `.venv/bin/python -m pytest tests/test_dispatch_lifecycle.py tests/test_dispatch_confirmation.py tests/test_dispatch_deadlines.py tests/test_dispatch_cleanup_faults.py -n 4 --dist worksteal --tb=short -q` | 0 | 224 passed in 10.03s |
| queue-5 | `.venv/bin/python -m pytest tests/test_process_stdin.py tests/test_process_lifecycle.py tests/test_process_orthogonal_results.py tests/test_process_single_collection.py -n 8 --dist worksteal --tb=short -q` | 0 | 396 passed in 2.06s |
| queue-6 | `.venv/bin/python -m pytest tests/test_foundation.py tests/test_foundation_ownership.py tests/test_scaffold.py -n 3 --dist worksteal --tb=short -q` | 0 | 27 passed in 3.29s |
| queue-7 | `.venv/bin/python -m pytest tests/test_output_reservation.py -n 1 --dist worksteal --tb=short -q` | 0 | 130 passed in 1.90s |
| queue-8 | `.venv/bin/python -m pytest tests/test_configuration.py tests/test_scaffold.py -n 8 --dist worksteal --tb=short -q` | 0 | 159 passed in 2.14s |
| queue-9 | `.venv/bin/python -m pytest tests/test_scaffold.py -n 1 --dist worksteal --tb=short -q` | 0 | 7 passed in 3.10s |
| queue-10 | `.venv/bin/python -m pytest tests/test_mcp_transport.py tests/test_mcp_server.py -n 8 --dist worksteal --tb=short -q` | 0 | 333 passed in 15.83s |
| queue-11 | `.venv/bin/python -m pytest tests/test_dispatch_acceptance.py -n 8 --dist worksteal --tb=short -q` | 0 | 285 passed in 77.48s (0:01:17) |
| queue-12 | `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py -n 8 --dist worksteal --tb=short -q` | 0 | 1213 passed in 360.53s (0:06:00) |
| queue-13 | `.venv/bin/python -m pytest tests/test_proc_observer.py -n 8 --dist worksteal --tb=short -q` | 0 | 18 passed in 1.28s |
| queue-14 | `.venv/bin/python -m pytest tests/test_host_orchestration_core.py -n 8 --dist worksteal --tb=short -q` | 0 | 195 passed in 40.84s |
| queue-15 | `.venv/bin/python -m pytest tests/test_host_workspace.py -n 8 --dist worksteal --tb=short -q` | 0 | 51 passed in 12.31s |
| queue-16 | `.venv/bin/python -m pytest tests/test_host_provenance.py tests/test_host_provenance_faults.py tests/test_host_workspace.py -n 8 --dist worksteal --tb=short -q` | 0 | 148 passed in 18.38s |
| queue-17 | `.venv/bin/python -m pytest tests/test_host_build_tooling.py tests/test_host_provenance.py tests/test_host_provenance_faults.py tests/test_host_workspace.py tests/test_host_orchestration_core.py -n 8 --dist worksteal --tb=short -q` | 0 | 434 passed in 67.67s (0:01:07) |
| queue-18 | `.venv/bin/python -m pytest tests/test_host_execution.py tests/test_host_package.py -n 8 --dist worksteal --tb=short -q` | 0 | 45 passed in 7.46s |
| queue-19 | `.venv/bin/python -m pytest tests/test_host_cleanup.py -n 8 --dist worksteal --tb=short -q` | 0 | 72 passed in 14.48s |
| queue-20 | `.venv/bin/python -m pytest tests/test_admission_pool.py -n 8 --dist worksteal --tb=short -q` | 0 | 432 passed in 28.16s |
| p6-1 | `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_acceptance_inputs_predict_without_command_coordinator -n 1 --dist worksteal --tb=short -q` | 0 | 1 passed in 0.74s |
| p6-2 | `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_acceptance_descriptor_adapter_drives_real_file_operations -n 1 --dist worksteal --tb=short -q` | 0 | 4 passed in 1.92s |
| p6-3 | `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_acceptance_descriptor_driver_preserves_lifecycle_authority -n 1 --dist worksteal --tb=short -q` | 0 | 4 passed in 2.75s |
| p6-4 | `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_acceptance_descriptor_driver_rejects_invalid_requests -n 1 --dist worksteal --tb=short -q` | 0 | 4 passed in 1.11s |
| p7-1 | `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_acceptance_shared_profile_read_allows_foreign_owner -n 1 --dist worksteal --tb=short -q` | 0 | 1 passed in 1.16s |
| p7-2 | `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_acceptance_shared_roles_preserve_path_and_access_checks -n 1 --dist worksteal --tb=short -q` | 0 | 17 passed in 3.09s |
| p7-3 | `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_acceptance_shared_reads_grant_no_cleanup_authority -n 1 --dist worksteal --tb=short -q` | 0 | 1 passed in 0.75s |
| p7-4 | `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_acceptance_shared_role_release_preserves_failure_authority -n 1 --dist worksteal --tb=short -q` | 0 | 3 passed in 0.73s |
| p8-1 | `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_orchestrator_rerun_removes_only_predicted_outputs -n 1 --dist worksteal --tb=short -q` | 0 | 1 passed in 179.53s (0:02:59) |
| p8-2 | `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_orchestrator_validates_both_outputs_before_unlink -n 1 --dist worksteal --tb=short -q` | 0 | 9 passed in 9.57s |
| p8-3 | `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_orchestrator_dist_preparation_refuses_fifo_before_unlink -n 1 --dist worksteal --tb=short -q` | 0 | 1 passed in 1.70s |
| p8-4 | `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_orchestrator_dist_preparation_preserves_partial_failure_evidence -n 1 --dist worksteal --tb=short -q` | 0 | 1 passed in 1.70s |
| p8-5 | `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_orchestrator_refuses_replaced_dist_destination -n 1 --dist worksteal --tb=short -q` | 0 | 1 passed in 1.79s |
| p8-6 | `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_orchestrator_dist_preparation_release_is_once_only -n 1 --dist worksteal --tb=short -q` | 0 | 4 passed in 4.62s |
| p8-7 | `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_orchestrator_leaves_late_helper_collision_untouched -n 1 --dist worksteal --tb=short -q` | 0 | 1 passed in 1.83s |
| p8-8 | `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_orchestrator_rejects_wrong_origin_acceptance_validator_before_tools -n 1 --dist worksteal --tb=short -q` | 0 | 2 passed in 2.18s |
| p8-9 | `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_orchestrator_rejects_missing_or_corrupt_acceptance_validator -n 1 --dist worksteal --tb=short -q` | 0 | 2 passed in 2.23s |
| p8-10 | `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_orchestrator_ignores_ambient_acceptance_validator_poison -n 1 --dist worksteal --tb=short -q` | 0 | 1 passed in 1.72s |
| p8-11 | `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_orchestrator_dist_preparation_evidence_failure_blocks_build -n 1 --dist worksteal --tb=short -q` | 0 | 3 passed in 3.65s |
| p8-12 | `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_orchestrator_dist_preparation_order_and_first_status -n 1 --dist worksteal --tb=short -q` | 0 | 7 passed in 7.59s |
| repeat | `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_orchestrator_core_repeat_reserves_fresh_evidence_without_reusing_prior_report -n 1 --dist worksteal --tb=short -q` | 0 | 1 passed in 2.36s |
| helper-parity | `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_build_refuses_either_unowned_destination_without_invoking_uv tests/test_host_acceptance_contracts.py::test_real_uv_repeat_build_preserves_both_outputs_and_candidate_dist -n 1 --dist worksteal --tb=short -q` | 0 | 7 passed in 5.13s |
| scaffold | `.venv/bin/python -m pytest tests/test_acceptance_filesystem_driver_scaffold.py -n 1 --dist worksteal --tb=short -q` | 0 | 21 passed in 3.33s |
| check-01 | `uv run --locked footman --help` | 0 | Succeeded |
| check-02 | `uv run --locked python -m footman --help` | 0 | Succeeded |
| check-03 | `.venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_tracer_cleanup_authority -n 1 --dist worksteal --tb=short -q` | 0 | 19 passed in 0.70s |
| check-04 | `.venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_excludes_peer_until_release -n 1 --dist worksteal --tb=short -q` | 0 | 1 passed in 0.71s |
| check-05 | `.venv/bin/python -m pytest tests/test_green_gate.py::test_admission_suite_registration -n 1 --dist worksteal --tb=short -q` | 0 | 1 passed in 0.66s |
| check-06 | `.venv/bin/python -m pytest tests/test_green_gate.py::test_admission_suite_registration_rejects_duplicate_full_commands -n 1 --dist worksteal --tb=short -q` | 0 | 3 passed in 0.91s |
| check-07 | `.venv/bin/python -m pytest tests/test_green_gate.py::test_admission_suite_registration_rejects_wrong_worker_count -n 1 --dist worksteal --tb=short -q` | 0 | 1 passed in 0.64s |
| check-08 | `.venv/bin/python -m pytest tests/test_green_gate.py::test_admission_suite_registration_allows_node_scoped_identity_command -n 1 --dist worksteal --tb=short -q` | 0 | 1 passed in 0.64s |
| check-09 | `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_host_interfaces_are_registered_before_red -n 1 --dist worksteal --tb=short -q` | 0 | 1 passed in 0.75s |
| check-10 | `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_host_registration_uses_documented_allocations -n 1 --dist worksteal --tb=short -q` | 0 | 6 passed in 1.05s |
| p3-01 | `.venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_construction_acquires_no_resources -n 1 --dist worksteal --tb=short -q` | 0 | 1 passed in 0.70s |
| p3-02 | `.venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_rejects_invalid_arguments_before_acquisition -n 1 --dist worksteal --tb=short -q` | 0 | 15 passed in 0.66s |
| p3-03 | `.venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_context_is_single_use -n 1 --dist worksteal --tb=short -q` | 0 | 2 passed in 0.64s |
| p3-04 | `.venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_same_process_contexts_contend_until_deadline -n 1 --dist worksteal --tb=short -q` | 0 | 2 passed in 0.66s |
| p3-05 | `.venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_names_and_cpu_pool_are_independent -n 1 --dist worksteal --tb=short -q` | 0 | 1 passed in 0.65s |
| p3-06 | `.venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_workers_select_same_namespace_without_live_open -n 2 --dist worksteal --tb=short -q` | 0 | 1 passed in 1.18s |
| p3-07 | `.venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_release_preserves_failure_authority -n 1 --dist worksteal --tb=short -q` | 0 | 3 passed in 0.66s |
| p3-08 | `.venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_cleanup_is_once_only_and_independent -n 1 --dist worksteal --tb=short -q` | 0 | 6 passed in 0.65s |
| p3-09 | `.venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_and_pool_share_safe_acquisition_policy -n 1 --dist worksteal --tb=short -q` | 0 | 8 passed in 0.69s |
| p4-quiet | `PYTEST_DEBUG_TEMPROOT="$evidence/quiet" .venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_uncontended_acquisition_measurements -n 1 --dist worksteal --tb=short -q` | 0 | 1 passed in 0.67s |
| p4-load | `PYTEST_DEBUG_TEMPROOT="$evidence/load" .venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_uncontended_acquisition_measurements -n 1 --dist worksteal --tb=short -q` | 0 | 1 passed in 0.75s |
| p4-01 | `PYTEST_DEBUG_TEMPROOT="$evidence/live" .venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_orchestrator_unpatched_default_direct_and_loaded_legs_reconcile_exact_runs -n 1 --dist worksteal --tb=short -q` | 0 | 1 passed in 232.13s (0:03:52) |
| p4-02 | `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_fixed_base_span_finalizer_performs_no_access_after_release -n 1 --dist worksteal --tb=short -q` | 0 | 6 passed in 0.91s |
| p4-03 | `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_fixed_base_mutex_precedes_pool_and_releases_after_cleanup -n 1 --dist worksteal --tb=short -q` | 0 | 8 passed in 0.82s |
| p4-04 | `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_fixed_base_acquisition_failure_prevents_base_access -n 1 --dist worksteal --tb=short -q` | 0 | 3 passed in 0.79s |
| p4-05 | `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_fixed_base_creation_receipt_survives_setup_failure -n 1 --dist worksteal --tb=short -q` | 0 | 6 passed in 0.79s |
| p4-06 | `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_fixed_base_nested_same_name_acquisition_is_detected -n 1 --dist worksteal --tb=short -q` | 0 | 1 passed in 0.77s |
| p4-07 | `.venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_original_deadline_prevents_protected_entry -n 1 --dist worksteal --tb=short -q` | 0 | 3 passed in 0.70s |
| p5-01 | `.venv/bin/python -m pytest tests/test_filesystem_descriptor_operations.py::test_descriptor_ops_file_publication_round_trip -n 1 --dist worksteal --tb=short -q` | 0 | 1 passed in 0.70s |
| p5-02 | `.venv/bin/python -m pytest tests/test_filesystem_descriptor_operations.py::test_descriptor_ops_extended_signatures -n 1 --dist worksteal --tb=short -q` | 0 | 5 passed in 0.69s |
| p5-03 | `.venv/bin/python -m pytest tests/test_filesystem_descriptor_operations.py::test_descriptor_ops_extended_delegation -n 1 --dist worksteal --tb=short -q` | 0 | 10 passed in 0.69s |
| p5-04 | `.venv/bin/python -m pytest tests/test_filesystem_descriptor_operations.py::test_descriptor_ops_extended_failures_are_not_retried -n 1 --dist worksteal --tb=short -q` | 0 | 20 passed in 0.70s |
| p5-05 | `.venv/bin/python -m pytest tests/test_filesystem_descriptor_operations.py::test_descriptor_ops_extended_fixture_cleanup_authority -n 1 --dist worksteal --tb=short -q` | 0 | 12 passed in 0.78s |
| integration | `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_delivered_orchestrator_integrates_real_build_loader_and_complete_suites -n 1 --dist worksteal --tb=short -q` | 0 | 1 passed in 90.90s (0:01:30) |
| build | `PYTHONPATH="$repo" "$repo/.venv/bin/python" "$build_evidence/build-install-smoke.py"` | 1 | Fixture setup failed: `FileExistsError` on `locked-constraints.txt` |
| build-retry | `PYTHONPATH="$repo" "$repo/.venv/bin/python" "$build_evidence/build-install-smoke.py"` | 0 | Succeeded |
| binding | `PYTHONPATH="$repo" "$repo/.venv/bin/python" "$build_evidence/verify-wheel-binding.py"` | 0 | Succeeded |
| install | `uv pip install --python "$smoke/bin/python" "$wheel" 'pytest==8.4.2' 'pytest-xdist==3.8.0'` | 0 | Succeeded |
| installed-1 | `env -u PYTHONPATH "$smoke/bin/python" -P -c 'import importlib,json,pathlib,sys; names=("footman.filesystem.cleanup","footman.filesystem.streams","footman.filesystem.operations","footman.filesystem.descriptors","footman.process"); origins={name:str(pathlib.Path(importlib.import_module(name).__file__).resolve()) for name in names}; prefix=pathlib.Path(sys.argv[1]).resolve(); assert pathlib.Path(sys.prefix).resolve()==prefix, (sys.prefix,str(prefix)); assert all(pathlib.Path(path).is_relative_to(prefix) for path in origins.values()), origins; print(json.dumps({"prefix":str(prefix),"modules":origins},sort_keys=True))' "$smoke"` | 0 | Succeeded |
| installed-2 | `env -u PYTHONPATH "$smoke/bin/footman" --help` | 0 | Succeeded |
| installed-3 | `env -u PYTHONPATH "$smoke/bin/python" -m footman --help` | 0 | Succeeded |
| installed-4 | `env -u PYTHONPATH "$smoke/bin/python" -m pytest "$repo/tests/test_foundation.py" "$repo/tests/test_foundation_ownership.py" "$repo/tests/test_scaffold.py" -n 3 --dist worksteal --tb=short -q` | 0 | 27 passed in 3.28s |


B7: the quiet and loaded commands each observed 61/61 settled uncontended flock acquisitions within the original 5.0 s envelopes; maxima 0.265812 and 0.262042 ms. Eight `scripts/check-types` workload invocations exited 0; only invocation 6 overlapped the loaded samples. The fixed-base regression entered in 0.474162 ms with the original 0.2 s allowance, held the mutex for 227.703226 s, released pool capacity 11.638776 s before releasing the mutex, and passed the no-post-release-access oracle. Hold time is not an acquisition-bound input.

## Checked inputs and build binding

| Identity | Roots or artifact | Count or SHA-256 |
| --- | --- | --- |
| Schema-1 source | `src/`, `tests/`, `host_tests/`, `scripts/`, `pyproject.toml`, `uv.lock` | 179 entries; `d9a3ebf83ae715c0ff39c1481d3c91577bf25104c2cc6caba6c7c1833819c1d2` |
| Schema-1 build inputs | `src/`, `pyproject.toml`, `README.md` | 23 entries; `ff8d330f529625bda703f38e6d025e9b61c2cc862e5f164d22a5a6aff7136dc3` |
| Dependency lock | `uv.lock` | `3b6ddecd1b6bf8701a70196ac2147c6a936ed150aeee6a9551253d6739f9c012` |
| Development wheel | `footman-0.1.0-py3-none-any.whl` | `583b79485540a282801d9f6bac93039048aae524a9b8f9231a71a9c9c4eb78ad` |
| Development sdist | `footman-0.1.0.tar.gz` | `a25fa1de21c37af6a2befe6cfa2f1235d920b76a7bd569fe7c5bd1f75036f465` |

The independent B6 build-input smoke ran exactly `uv build` at the new case-owned build root (status 0). Its setup commands `uv venv --python "$repo/.venv/bin/python" "$smoke"`, `uv pip install --constraint "$build_evidence/locked-constraints.txt" --python "$smoke/bin/python" "$wheel" 'anyio==4.16.0'` and `"$smoke/bin/python" -P -c "import sysconfig; print(sysconfig.get_path('purelib'))"` all exited 0. The B6 binding command independently checked the installed wheel path/hash before the explicit install; module origins were within `$smoke/lib/python3.14/site-packages/footman` and `sys.prefix` matched `$smoke`. Candidate build-input and dist postchecks passed. Full-source integration used a separate disposable complete-profile fixture and Docker simulator. None of these claims equates independently built development and host digests.

## Operator handoff — stop before real host work

Transfer the six checked source roots, `README.md`, and matching Git revision metadata, including local scoped changes, executable bits and symlink targets. Do not copy development `dist/` or install its wheel as host evidence. The operator command is `scripts/verify_host_acceptance.py <operator-approved-local-image-tag>` (placeholder not executable as written). Operator supplies the exact image tag and immutable full ID expectation; validate approved Docker, Git, uv, Python 3.14, checkout/build profile, and shared results parent `/tmp/gorshochek/ephemeral/footman.git` before the real run. Reserve exclusive checkout and base windows. Retain separate copies of the two prior predicted outputs first if desired. The orchestrator is authorized to remove just the two validated exact conflicts, not unrelated paths; no permission changes or repair during the measured run.

Before a measured P9 run, agree dedicated foreign-owner fixture paths and numeric IDs, intended actual host/container access, effective IDs/groups, modes, ACL/mapping and path readback. Any superuser fixture setup is separate, operator-only and requires explicit path/identity approval. The operator retains the exact printed fresh run path, literal command and raw status, and all normal/negative streams, cleanup observations and UID/GID facts. Read back that exact result inside the container; do not select newest, repair evidence or change permissions. Expect two recorded removals and a fresh bound host build, a passing normal suite and the four intended negative detections (staged bytes, argv, command status, cleanup), with their actual child statuses. P8 does not establish P9 actual foreign-owner operations; no host invocation or privileged ownership command has been launched.
