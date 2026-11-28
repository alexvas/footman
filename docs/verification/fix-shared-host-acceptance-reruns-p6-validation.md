# C(P6) — final wiring candidate, 2026-11-28

Checked HEAD `05860c71add1fb80b93135d1096f3595ec32c29c` with local P6 code/tests/docs, including new untracked test support files. Root `/home/aavasiljev/work/home/footman.git`; Linux 7.0.0-44-generic, UID 1000, Python 3.14.7, uv 0.12.24, Git 2.47.3. Affinity CPUs 0–31, visible v2 `cpu.max` = `max 100000`. A local invocation of the Admission resolver for 1/2/3/4/6/8/32 workers returned respective capacities 1/2/3/4/6/8/32, with reason `workers=N, affinity=32, visible v2 quota=unlimited`. The gate used xdist `auto`/8/8 as registered. Captured complete outputs and raw statuses. No warnings, skips, xfails or xpasses reported on the final runs. These are Docker-free development checks, not real-host, real-container or cross-UID evidence.

## Prerequisites and G

`uv sync --extra dev --locked` exited 0 (41 resolved, 39 checked). `.venv/bin/python scripts/python_checks.py list` exited 0; extensionless Python sources: none. `.venv/bin/ruff format src tests host_tests scripts` exited 0; 164 files unchanged. `scripts/check-green` exited **0**. Its four fast commands (`scripts/check-python-lint`, `scripts/check-python-format`, `scripts/check-python-compile`, `scripts/check-types`) each exited 0. Its three exact pytest groups each exited 0:

| Command | Passed | Time |
| --- | ---: | ---: |
| `.venv/bin/python -m pytest tests -m 'not sleepy and not auto_stress' -n auto --dist worksteal --tb=short -q` | 4359 | 157.59 s |
| `.venv/bin/python -m pytest tests -m auto_stress -n 8 --dist worksteal --tb=short -q` | 89 | 27.74 s |
| `.venv/bin/python -m pytest tests -m 'sleepy and not auto_stress' -n 8 --dist worksteal --tb=short -q` | 779 | 275.02 s |

**5227 total**; all seven checks had clean lifecycle with no cleanup failures. `uv run --locked footman --help`, `uv run --locked python -m footman --help`, `openspec validate --strict fix-shared-host-acceptance-reruns` and `git diff --check` each exited 0. The [P6 wiring record](fix-shared-host-acceptance-reruns-p6.md) gives all four exact focused commands and their final GREEN results, separately from historical RED and unsuccessful initial host regression.

## Specialised and retained phase commands

Command notation for both tables: `P <targets> ; N` means `.venv/bin/python -m pytest <targets> -n N --dist worksteal --tb=short -q`, with `tests/` prepended to each target. Targets are space-separated. Every row exited **0**. Queue numbers ran sequentially after G, Admission last and alone; the retained nodes ran afterwards. No two invocations collecting the live node overlapped.

| Queue | P targets | N | Passed | Time (s) |
| --- | --- | ---: | ---: | ---: |
| 1 | `test_results.py` | 1 | 121 | 25.52 |
| 2 | `test_snapshot.py` | 1 | 124 | 22.18 |
| 3 | `test_launcher.py test_launcher_execution.py test_launcher_validation.py test_launcher_copy_streams.py test_launcher_faults.py test_launcher_boundaries.py` | 6 | 169 | 13.33 |
| 4 | `test_dispatch_lifecycle.py test_dispatch_confirmation.py test_dispatch_deadlines.py test_dispatch_cleanup_faults.py` | 4 | 224 | 9.94 |
| 5 | `test_process_stdin.py test_process_lifecycle.py test_process_orthogonal_results.py test_process_single_collection.py` | 8 | 396 | 2.02 |
| 6 | `test_foundation.py test_foundation_ownership.py test_scaffold.py` | 3 | 27 | 3.12 |
| 7 | `test_output_reservation.py` | 1 | 130 | 1.83 |
| 8 | `test_configuration.py test_scaffold.py` | 8 | 159 | 2.03 |
| 9 | `test_scaffold.py` | 1 | 7 | 2.92 |
| 10 | `test_mcp_transport.py test_mcp_server.py` | 8 | 333 | 16.13 |
| 11 | `test_dispatch_acceptance.py` | 8 | 285 | 76.51 |
| 12 | `test_host_acceptance_contracts.py` | 8 | 1157 | 329.86 |
| 13 | `test_proc_observer.py` | 8 | 18 | 1.25 |
| 14 | `test_host_orchestration_core.py` | 8 | 195 | 43.90 |
| 15 | `test_host_workspace.py` | 8 | 51 | 13.04 |
| 16 | `test_host_provenance.py test_host_provenance_faults.py test_host_workspace.py` | 8 | 148 | 19.65 |
| 17 | `test_host_build_tooling.py test_host_provenance.py test_host_provenance_faults.py test_host_workspace.py test_host_orchestration_core.py` | 8 | 434 | 66.31 |
| 18 | `test_host_execution.py test_host_package.py` | 8 | 45 | 7.23 |
| 19 | `test_host_cleanup.py` | 8 | 72 | 14.45 |
| 20 | `test_admission_pool.py` | 8 | 432 | 29.94 |

| Exact retained P target | N | Passed | Time (s) |
| --- | ---: | ---: | ---: |
| `test_admission_pool.py::test_named_mutex_tracer_cleanup_authority` | 1 | 19 | 0.74 |
| `test_admission_pool.py::test_named_mutex_excludes_peer_until_release` | 1 | 1 | 0.72 |
| `test_green_gate.py::test_admission_suite_registration` | 1 | 1 | 0.67 |
| `test_green_gate.py::test_admission_suite_registration_rejects_duplicate_full_commands` | 1 | 3 | 0.90 |
| `test_green_gate.py::test_admission_suite_registration_rejects_wrong_worker_count` | 1 | 1 | 0.64 |
| `test_green_gate.py::test_admission_suite_registration_allows_node_scoped_identity_command` | 1 | 1 | 0.65 |
| `test_host_acceptance_contracts.py::test_host_interfaces_are_registered_before_red` | 1 | 1 | 0.76 |
| `test_host_acceptance_contracts.py::test_host_registration_uses_documented_allocations` | 1 | 6 | 0.99 |
| `test_admission_pool.py::test_named_mutex_construction_acquires_no_resources` | 1 | 1 | 0.65 |
| `test_admission_pool.py::test_named_mutex_rejects_invalid_arguments_before_acquisition` | 1 | 15 | 0.68 |
| `test_admission_pool.py::test_named_mutex_context_is_single_use` | 1 | 2 | 0.67 |
| `test_admission_pool.py::test_named_mutex_same_process_contexts_contend_until_deadline` | 1 | 2 | 0.66 |
| `test_admission_pool.py::test_named_mutex_names_and_cpu_pool_are_independent` | 1 | 1 | 0.66 |
| `test_admission_pool.py::test_named_mutex_workers_select_same_namespace_without_live_open` | 2 | 1 | 1.19 |
| `test_admission_pool.py::test_named_mutex_release_preserves_failure_authority` | 1 | 3 | 0.66 |
| `test_admission_pool.py::test_named_mutex_cleanup_is_once_only_and_independent` | 1 | 6 | 0.67 |
| `test_admission_pool.py::test_named_mutex_and_pool_share_safe_acquisition_policy` | 1 | 8 | 0.66 |
| `test_admission_pool.py::test_named_mutex_uncontended_acquisition_measurements` (quiet, external `PYTEST_DEBUG_TEMPROOT`) | 1 | 1 | 0.67 |
| `test_admission_pool.py::test_named_mutex_uncontended_acquisition_measurements` (loaded, external `PYTEST_DEBUG_TEMPROOT`) | 1 | 1 | 0.77 |
| `test_host_acceptance_contracts.py::test_orchestrator_unpatched_default_direct_and_loaded_legs_reconcile_exact_runs` (external `PYTEST_DEBUG_TEMPROOT`) | 1 | 1 | 134.34 |
| `test_host_acceptance_contracts.py::test_fixed_base_span_finalizer_performs_no_access_after_release` | 1 | 6 | 0.83 |
| `test_host_acceptance_contracts.py::test_fixed_base_mutex_precedes_pool_and_releases_after_cleanup` | 1 | 8 | 0.76 |
| `test_host_acceptance_contracts.py::test_fixed_base_acquisition_failure_prevents_base_access` | 1 | 3 | 0.72 |
| `test_host_acceptance_contracts.py::test_fixed_base_creation_receipt_survives_setup_failure` | 1 | 6 | 0.73 |
| `test_host_acceptance_contracts.py::test_fixed_base_nested_same_name_acquisition_is_detected` | 1 | 1 | 0.71 |
| `test_admission_pool.py::test_named_mutex_original_deadline_prevents_protected_entry` | 1 | 3 | 0.66 |
| `test_filesystem_descriptor_operations.py::test_descriptor_ops_file_publication_round_trip` | 1 | 1 | 0.65 |
| `test_filesystem_descriptor_operations.py::test_descriptor_ops_extended_signatures` | 1 | 5 | 0.64 |
| `test_filesystem_descriptor_operations.py::test_descriptor_ops_extended_delegation` | 1 | 10 | 0.66 |
| `test_filesystem_descriptor_operations.py::test_descriptor_ops_extended_failures_are_not_retried` | 1 | 20 | 0.66 |
| `test_filesystem_descriptor_operations.py::test_descriptor_ops_extended_fixture_cleanup_authority` | 1 | 12 | 0.73 |
| `test_host_acceptance_contracts.py::test_delivered_orchestrator_integrates_real_build_loader_and_complete_suites` | 1 | 1 | 90.05 |

B7 quiet/loaded each observed 61 actual successful flocks with settled release. Maxima **0.242752 ms / 0.290832 ms** request-to-entry. All loaded requests (298989.573867534–298989.585499377 monotonic seconds) overlapped invocation 6 of eight sequential `scripts/check-types` runs (each exit 0; invocation 6 bracket 298989.540466695–298989.666523317). Live request-to-entry **0.471593 ms** against the unchanged 0.2 s acquisition allowance, entry-to-release **131.921703 s** (not an acquisition budget), pool released **35.743 ms** before mutex. No observed post-release base access. Prior-phase command results remain historical for the P6 candidate.

## Build, binding, installed modules

External evidence directory for this run was `/tmp/footman-p6-gate.wIV19h`; the values below describe the checked environment, not required log links. `repo` was the root above, `build_evidence` its external `build` child (`/tmp/footman-p6-gate.wIV19h/build`), `build_root="$build_evidence/build-root"`, `wheel="$build_root/dist/footman-0.1.0-py3-none-any.whl"`, and `smoke="$build_evidence/venv"`. Used the unchanged B6 `build-install-smoke.py` and `verify-wheel-binding.py` blocks. Each following command exited **0**:

```sh
PYTHONPATH="$repo" "$repo/.venv/bin/python" "$build_evidence/build-install-smoke.py"
PYTHONPATH="$repo" "$repo/.venv/bin/python" "$build_evidence/verify-wheel-binding.py"
uv pip install --python "$smoke/bin/python" "$wheel" 'pytest==8.4.2' 'pytest-xdist==3.8.0'
```

`uv build` ran bare in `build_root`, status 0, fixture-owned capacity 1. `uv venv --python "$repo/.venv/bin/python" "$smoke"`, `uv pip install --constraint "$build_evidence/locked-constraints.txt" --python "$smoke/bin/python" "$wheel" 'anyio==4.16.0'` and `"$smoke/bin/python" -P -c "import sysconfig; print(sysconfig.get_path('purelib'))"` each returned 0 in the recorded setup. Build input digest `17f58386042bddc5a981befb46e07181253b0ee0311f8793ecdff67c65f034d6`; independently rebound wheel SHA-256 `583b79485540a282801d9f6bac93039048aae524a9b8f9231a71a9c4eb78ad`; sdist SHA-256 `7147109b540063821e7db734c7047501dceb75e34213c147ec3b10182b2546cb`. Candidate build inputs and dist passed postchecks.

Installed checks from `cwd="$build_evidence"` all exited **0**:

```sh
env -u PYTHONPATH "$smoke/bin/python" -P -c 'import importlib,json,pathlib,sys; names=("footman.filesystem.cleanup","footman.filesystem.streams","footman.filesystem.operations","footman.filesystem.descriptors","footman.process"); origins={name:str(pathlib.Path(importlib.import_module(name).__file__).resolve()) for name in names}; prefix=pathlib.Path(sys.argv[1]).resolve(); assert pathlib.Path(sys.prefix).resolve()==prefix, (sys.prefix,str(prefix)); assert all(pathlib.Path(path).is_relative_to(prefix) for path in origins.values()), origins; print(json.dumps({"prefix":str(prefix),"modules":origins},sort_keys=True))' "$smoke"
env -u PYTHONPATH "$smoke/bin/footman" --help
env -u PYTHONPATH "$smoke/bin/python" -m footman --help
env -u PYTHONPATH "$smoke/bin/python" -m pytest "$repo/tests/test_foundation.py" "$repo/tests/test_foundation_ownership.py" "$repo/tests/test_scaffold.py" -n 3 --dist worksteal --tb=short -q
```

Module origins were `lib/python3.14/site-packages/footman/{filesystem/cleanup.py,filesystem/streams.py,filesystem/operations.py,filesystem/descriptors.py,process.py}` under `smoke`; `sys.prefix` exactly matched `smoke`. Installed foundation: **27 in 3.18 s**. Build smoke covers matching build inputs, while the retained full-source integration above covers real loader/build and complete suites with executable Docker simulation.

**C(P6) passed** on this executable candidate. A later code/test/configuration edit requires fresh applicable verification; documentary edits and staging alone do not invalidate it.
