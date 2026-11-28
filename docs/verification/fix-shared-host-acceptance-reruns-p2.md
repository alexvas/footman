# P2 — Standalone Admission verification allocation

## Frozen verification contract (2.1)

`docs/testing.md` must have exactly one full `tests/test_admission_pool.py` registration: `.venv/bin/python -m pytest tests/test_admission_pool.py -n 8 --dist worksteal --tb=short -q`. The current `-n 1` remains authoritative until the GREEN replacement. Run the new full command alone after G and B6 commands 1–19 and their owned cleanup have settled, without overlapping live-base or operator work. Preserve all thirteen queue allocations. An extra `-n 2` identity command is allowed only with an explicit node selector, not a second full registration.

Record requested and resolved outer workers, effective CPU affinity/quota, actual `CapacityDecision` capacity and reason, observed waits (or their observability limits), timeout and isolation outcomes, and cleanup settlement. Eight workers establish neither contention nor speedup. Workers above capacity K and nested uv children can queue within the existing 120-second envelopes and unchanged 15/5/20/47-second controls. No capacity, mutex, namespace or deadline behavior changes in this phase.

Queueing alone is acceptable; nonzero status, timeout, isolation failure or incomplete cleanup blocks acceptance. Preserve the original result and evidence, correct the defect or seek explicit approval for any contract change or rollback. Do not renew deadlines, fall back automatically to `-n 1`, or suppress failures.

## Documentation RED (2.2–2.3)

At HEAD `4c6e7490ff6d0c255b52b63b1141360918090412` with local P1/P2 changes, Linux 7.0.0-44-generic, Python 3.14.7. Registration remained at one worker. Each row is a separate invocation of `.venv/bin/python -m pytest <node> -n 1 --dist worksteal --tb=short -q` from the repository root, with complete stdout/stderr and actual status captured. No warnings, skips, xfails or xpasses reported.

| Node | Exit | Result |
| --- | ---: | --- |
| `tests/test_green_gate.py::test_admission_suite_registration` | 1 | 1 failed in 0.71 s: `assert 1 == 8`, required allocation absent |
| `tests/test_green_gate.py::test_admission_suite_registration_rejects_duplicate_full_commands` | 0 | 3 passed in 0.80 s |
| `tests/test_green_gate.py::test_admission_suite_registration_rejects_wrong_worker_count` | 0 | 1 passed in 0.63 s |
| `tests/test_green_gate.py::test_admission_suite_registration_allows_node_scoped_identity_command` | 0 | 1 passed in 0.64 s |
| `tests/test_host_acceptance_contracts.py::test_host_interfaces_are_registered_before_red` | 0 | 1 passed in 0.71 s |
| `tests/test_host_acceptance_contracts.py::test_host_registration_uses_documented_allocations` | 0 | 6 passed in 0.88 s |

The failed assertion parsed the one registered full suite and found one worker, not a collection or setup failure. Controls use fixed counts, and the duplicate fixture separately proves the host guard accepts a consistent row and rejects a mismatched row. This RED is not passing verification.

## GREEN and INTROSPECT (2.4–2.6)

The guide replaces the existing full command rather than supplementing it, and documents post-queue exclusivity and the evidence/failure policy. The oracle uses the existing runnable-command parser plus an independent eight-worker pin. Duplicate controls cover extra 1, 2 and 8 workers; node-scoped `-n 2` does not count as a full registration. The host guard checks queue row numbering and checks the last three rows against their commands; it does not enforce the Admission allocation. An independently fixed row-12 mismatch verifies that distinction. No production acquisition, capacity, namespace, deadline or worksteal resource-isolation behavior changed, and no contention or speedup claim is made. No internal edits were necessary after this review.

After the guide edits, reran the same six commands in the table, each separately with full streams/status capture. All exited 0 with pass counts **1, 3, 1, 1, 1, 6**, respectively; no warnings, skips, xfails or xpasses reported. `.venv/bin/ruff check tests/test_green_gate.py` also exited 0. This is focused GREEN/INTROSPECT evidence, not C(P2).


## Final validation (2.7)

Same HEAD/local P1/P2 candidate, Linux and Python as above; uv 0.12.24 and Git 2.47.3. Ran from the repository root unless noted. Complete stdout/stderr and statuses captured independently. No warnings, skips, xfails or xpasses reported in final checks. Preflight history: the incorrect inventory subcommand `list-sources` exited 2; a first formatting attempt exited 2 after exclusion diagnostics from merged inventory output were incorrectly passed as paths. Neither attempt ran G. Corrected the runner to use `list` and distinguish selected paths from `excluded` diagnostics. No extensionless Python file was selected. Final `uv sync --extra dev --locked`, `.venv/bin/python scripts/python_checks.py list` and `.venv/bin/ruff format src tests host_tests scripts` each exited 0; 157 files unchanged by final formatting.

`scripts/check-green` exited 0. Lint, format, compile and types each exited 0; all seven gate records reported clean lifecycle and no lifecycle failures. The three full groups used the documented `auto`, `8`, `8` registrations, in order: **4215**, **89**, **779** passed in 110.66 s, 27.13 s and 277.32 s.

The focused and B6 checks below ran sequentially after G. Each exited 0. Admission started only after all nineteen specialised invocations had returned, and did not overlap another verification or operator invocation.

| Command | Result |
| --- | --- |
| `uv run --locked footman --help` | Help returned |
| `uv run --locked python -m footman --help` | Help returned |
| `.venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_tracer_cleanup_authority -n 1 --dist worksteal --tb=short -q` | 19 passed in 0.71s |
| `.venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_excludes_peer_until_release -n 1 --dist worksteal --tb=short -q` | 1 passed in 0.75s |
| `.venv/bin/python -m pytest tests/test_green_gate.py::test_admission_suite_registration -n 1 --dist worksteal --tb=short -q` | 1 passed in 0.66s |
| `.venv/bin/python -m pytest tests/test_green_gate.py::test_admission_suite_registration_rejects_duplicate_full_commands -n 1 --dist worksteal --tb=short -q` | 3 passed in 0.81s |
| `.venv/bin/python -m pytest tests/test_green_gate.py::test_admission_suite_registration_rejects_wrong_worker_count -n 1 --dist worksteal --tb=short -q` | 1 passed in 0.64s |
| `.venv/bin/python -m pytest tests/test_green_gate.py::test_admission_suite_registration_allows_node_scoped_identity_command -n 1 --dist worksteal --tb=short -q` | 1 passed in 0.66s |
| `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_host_interfaces_are_registered_before_red -n 1 --dist worksteal --tb=short -q` | 1 passed in 0.74s |
| `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_host_registration_uses_documented_allocations -n 1 --dist worksteal --tb=short -q` | 6 passed in 0.92s |
| `.venv/bin/python -m pytest tests/test_results.py -n 1 --dist worksteal --tb=short -q` | 121 passed in 25.79s |
| `.venv/bin/python -m pytest tests/test_snapshot.py -n 1 --dist worksteal --tb=short -q` | 124 passed in 22.32s |
| `.venv/bin/python -m pytest tests/test_launcher.py tests/test_launcher_execution.py tests/test_launcher_validation.py tests/test_launcher_copy_streams.py tests/test_launcher_faults.py tests/test_launcher_boundaries.py -n 6 --dist worksteal --tb=short -q` | 169 passed in 13.69s |
| `.venv/bin/python -m pytest tests/test_dispatch_lifecycle.py tests/test_dispatch_confirmation.py tests/test_dispatch_deadlines.py tests/test_dispatch_cleanup_faults.py -n 4 --dist worksteal --tb=short -q` | 224 passed in 9.98s |
| `.venv/bin/python -m pytest tests/test_process_stdin.py tests/test_process_lifecycle.py tests/test_process_orthogonal_results.py tests/test_process_single_collection.py -n 8 --dist worksteal --tb=short -q` | 396 passed in 2.08s |
| `.venv/bin/python -m pytest tests/test_foundation.py tests/test_foundation_ownership.py tests/test_scaffold.py -n 3 --dist worksteal --tb=short -q` | 27 passed in 3.22s |
| `.venv/bin/python -m pytest tests/test_output_reservation.py -n 1 --dist worksteal --tb=short -q` | 130 passed in 1.89s |
| `.venv/bin/python -m pytest tests/test_configuration.py tests/test_scaffold.py -n 8 --dist worksteal --tb=short -q` | 159 passed in 2.13s |
| `.venv/bin/python -m pytest tests/test_scaffold.py -n 1 --dist worksteal --tb=short -q` | 7 passed in 3.09s |
| `.venv/bin/python -m pytest tests/test_mcp_transport.py tests/test_mcp_server.py -n 8 --dist worksteal --tb=short -q` | 333 passed in 15.43s |
| `.venv/bin/python -m pytest tests/test_dispatch_acceptance.py -n 8 --dist worksteal --tb=short -q` | 285 passed in 77.17s |
| `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py -n 8 --dist worksteal --tb=short -q` | 1118 passed in 328.73s |
| `.venv/bin/python -m pytest tests/test_proc_observer.py -n 8 --dist worksteal --tb=short -q` | 18 passed in 1.27s |
| `.venv/bin/python -m pytest tests/test_host_orchestration_core.py -n 8 --dist worksteal --tb=short -q` | 195 passed in 44.18s |
| `.venv/bin/python -m pytest tests/test_host_workspace.py -n 8 --dist worksteal --tb=short -q` | 51 passed in 13.12s |
| `.venv/bin/python -m pytest tests/test_host_provenance.py tests/test_host_provenance_faults.py tests/test_host_workspace.py -n 8 --dist worksteal --tb=short -q` | 148 passed in 20.13s |
| `.venv/bin/python -m pytest tests/test_host_build_tooling.py tests/test_host_provenance.py tests/test_host_provenance_faults.py tests/test_host_workspace.py tests/test_host_orchestration_core.py -n 8 --dist worksteal --tb=short -q` | 434 passed in 66.46s |
| `.venv/bin/python -m pytest tests/test_host_execution.py tests/test_host_package.py -n 8 --dist worksteal --tb=short -q` | 45 passed in 7.25s |
| `.venv/bin/python -m pytest tests/test_host_cleanup.py -n 8 --dist worksteal --tb=short -q` | 72 passed in 14.53s |
| `.venv/bin/python -m pytest tests/test_admission_pool.py -n 8 --dist worksteal --tb=short -q` | 389 passed in 28.06s |
| `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_delivered_orchestrator_integrates_real_build_loader_and_complete_suites -n 1 --dist worksteal --tb=short -q` | 1 passed in 90.66s |

An external, controller-only observation plugin loaded via `PYTEST_PLUGINS=p2_admission_observer` and a temporary `PYTHONPATH` entry for the standalone Admission command. At import it restored the environment before worker launches; its `pytest_configure_node(trylast=True)` hook printed the existing controller option, worker ID, affinity and `workerinput["footman_admission"]` without changing config, scheduling or fixtures. Requested/resolved outer workers: 8/8 (`gw0` through `gw7`, no replacement reported); affinity CPUs 0–31; effective visible cgroup v2 quota unlimited. All eight payloads had `CapacityDecision(capacity=8, reason="workers=8, affinity=32, visible v2 quota=unlimited")`. Existing wait, timeout, namespace-isolation and lifecycle assertions passed; per-acquisition wait times outside the controlled tests are not observable from the run output. No unexpected timeout, isolation or cleanup failure was reported. The 28.06-second elapsed time is one observation, not a speedup or contention claim.

Fresh matching-build-input smoke used B6 scripts with `repo=/home/aavasiljev/work/home/footman.git`, `build_evidence=/tmp/footman-p2-b6.TCmBhQ/build`, `smoke=$build_evidence/venv`, `wheel=$build_evidence/build-root/dist/footman-0.1.0-py3-none-any.whl`. These are recorded historical paths, not required links. The root was initially absent. Build inputs `src/`, `pyproject.toml`, `README.md` digest: `8ed74245138dba45a1095ac3c7bc5b57bc8d077df84fa594e152ad34ea9d2a71`. Bound wheel SHA-256 `92f207ede54e8feab76668ec1aed3a8cc56841f9c601b1c26e04e61eb830bff3`; bound sdist `footman-0.1.0.tar.gz` SHA-256 `1424bf52dd108c51d2e93927383a965860dbe337702968f2a3fe3052785af8ff`. Candidate build-input/dist postchecks passed. Bare `uv build` in `build-root` and fixture setup (`uv venv`, constrained `uv pip install` of the exact wheel and `anyio==4.16.0`, and the installed Python `sysconfig.get_path("purelib")` probe) each exited 0.

- `PYTHONPATH="$repo" "$repo/.venv/bin/python" "$build_evidence/build-install-smoke.py"`: exit 0.
- `PYTHONPATH="$repo" "$repo/.venv/bin/python" "$build_evidence/verify-wheel-binding.py"`: exit 0.
- `uv pip install --python "$smoke/bin/python" "$wheel" 'pytest==8.4.2' 'pytest-xdist==3.8.0'`: exit 0.
- `env -u PYTHONPATH "$smoke/bin/python" -P -c 'import importlib,json,pathlib,sys; names=("footman.filesystem.cleanup","footman.filesystem.streams","footman.filesystem.operations","footman.filesystem.descriptors","footman.process"); origins={name:str(pathlib.Path(importlib.import_module(name).__file__).resolve()) for name in names}; prefix=pathlib.Path(sys.argv[1]).resolve(); assert pathlib.Path(sys.prefix).resolve()==prefix, (sys.prefix,str(prefix)); assert all(pathlib.Path(path).is_relative_to(prefix) for path in origins.values()), origins; print(json.dumps({"prefix":str(prefix),"modules":origins},sort_keys=True))' "$smoke"` (external cwd `$build_evidence`): exit 0.
- `env -u PYTHONPATH "$smoke/bin/footman" --help` (external cwd `$build_evidence`): exit 0.
- `env -u PYTHONPATH "$smoke/bin/python" -m footman --help` (external cwd `$build_evidence`): exit 0.
- `env -u PYTHONPATH "$smoke/bin/python" -m pytest "$repo/tests/test_foundation.py" "$repo/tests/test_foundation_ownership.py" "$repo/tests/test_scaffold.py" -n 3 --dist worksteal --tb=short -q` (external cwd `$build_evidence`): exit 0; **27 passed** in 3.11 s.

The import origins were under the fresh venv and `sys.prefix` matched it. The standalone full-source check and host-contract suite cover the P2 `tests/` identity, with Docker simulation only. This is not operator host acceptance.
