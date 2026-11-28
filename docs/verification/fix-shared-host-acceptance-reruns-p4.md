# P4 — Complete fixed-base mutex span

## Approved observation and coordination contract (4.1)

The user approved the existing executable/default-loaded integration and a test-only parent filesystem/lock recorder, with existing child receipts and settlement evidence. Keep existing executable Docker/build doubles and sandboxed checkout behavior. The recorder observes and delegates external filesystem and lock operations; it neither substitutes domain outcomes nor reads private ledger state. Its scope includes the real post-body fixture finalizer. After release it observes only attempted calls, without probing the live base itself. A separate disposable-base negative control deliberately attempts late access and must be rejected by the same oracle.

The only live holder is `tests/test_host_acceptance_contracts.py::test_orchestrator_unpatched_default_direct_and_loaded_legs_reconcile_exact_runs` (G group 1). It must call `admission.mutex("fixed_results_base", deadline=guard_deadline)` directly, once, before `prepare_default_results_base` or any pool acquisition. Within that span the three outer ledgers for loaded, direct, and unknown-option execution register through `_account_for_orchestrator_results`. The nested `_delivered_orchestrator_integration(..., real_base=True)` creates its own ledger, registered through the fixture's `core.invoke` wrapper. The nested helper borrows the span; its pool acquisition must not reacquire the mutex. The standalone delivered integration passes `real_base=False` and is not a live holder. `test_direct_execution_failure_and_parsing_are_inside_receipt_reconciliation_scope` and `test_direct_observation_does_not_supply_orchestrator_bootstrap` register ledgers for disposable `tmp_path / "fixture-results"` and are not live holders.

`_account_for_orchestrator_results` currently walks managed registrations after `yield register` and calls `core.reconcile_reservations` → `ResultsLedger.finish`. For every live ledger, including the nested registration, its substantive reconciliation/finish attempt must settle in-body while the mutex still covers it, on success, operation failure, interruption or cleanup failure. Retain the first authoritative failure, settle children and independent cleanup, finish before sentinel cleanup and owned-base teardown, then close the mutex. The post-body finalizer may observe settled outcomes or re-raise the retained failure, but may not read, stat, inventory, mutate or retry work against the live base. Repeated finalization cannot certify a failed cleanup. Preserve exact receipts, strict unknown-change rejection and the manual direct-leg dist remedy.

Observe real mutex acquisition/release and the ordering of parent filesystem accesses, the actual accounting fixture teardown, and pool acquisition/release; bind child operations using existing receipts and completed lifecycle observations. Case-owned keys and disposable bases carry all contention and injected faults. Live coverage uses a sole holder, never a nested conflict probe. Direct mutex calls obey B1 non-reentrant contention, original deadlines and sole release authority. Retain the current pool and child deadlines. No live acquisition allowance is declared here; B7 measurements and rationale precede final P4 validation.

## Protected-span RED (4.2–4.4)

Checked HEAD `4c6e7490ff6d0c255b52b63b1141360918090412` with local P1–P4 changes, Linux 7.0.0-44-generic and Python 3.14.7. From the repository root, ran each row separately as `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::<node> -n 1 --dist worksteal --tb=short -q`, with independent complete output and raw exit status capture. Format (`.venv/bin/ruff format src tests host_tests scripts`) and focused lint (`.venv/bin/ruff check tests/fixed_base_span_support.py tests/test_host_acceptance_contracts.py`) exited 0. No pytest warnings, skips, xfails or xpasses were reported.

| Node | Exit | Result |
| --- | ---: | --- |
| `test_orchestrator_unpatched_default_direct_and_loaded_legs_reconcile_exact_runs` | 1 | 1 failed in 1.99 s: `stat outside mutex span` on the first fixed-base check |
| `test_fixed_base_span_finalizer_performs_no_access_after_release` | 0 | 5 passed in 0.76 s |
| `test_fixed_base_mutex_precedes_pool_and_releases_after_cleanup` | 0 | 5 passed in 0.73 s |
| `test_fixed_base_acquisition_failure_prevents_base_access` | 0 | 3 passed in 0.70 s |
| `test_fixed_base_nested_same_name_acquisition_is_detected` | 0 | 1 passed in 0.72 s |

The live RED was causal: the recorder reached `prepare_default_results_base` and intercepted its first descriptor-relative stat before delegation; no live-base stat, mutation or child launch occurred. A preliminary run of the same registered command before extracting the fixture's existing finalizer callable also exited 1, one failure in 1.98 s with the same assertion. The shared finalizer callable is used by the pytest fixture and by the disposable repeated-finalization control; its accounting behavior was not replaced. The late-access control uses the same recorder and stops before delegated stat. The ordering probe uses a case-owned key and a controlled first busy pool result; the nested-attempt negative control stops before a second flock. These are not GREEN or real-host results.

## Setup receipt gap discovered before GREEN

`prepare_default_results_base` returns the new base identity from inside the created-directory context. Python closes the created descriptor and parent before delivering that return value. If either close raises after creation, the live caller does not receive the identity; its existing `made_base = ...` assignment also precedes the cleanup `try`. Adding only the mutex would release it without removing that owned base on this failure path.

Reproduced separately with `.venv/bin/python -` from the repository root: under a `TemporaryDirectory`, invoke the real helper on `fixture-results` while a scoped `pytest.MonkeyPatch` wraps `os.close`; resolve the borrowed fd with `/proc/self/fd/<fd>`, delegate actual close once, then raise the preconstructed `OSError` only for the newly created directory. Diagnostic exit **0**: helper propagated the original close error by identity, returned no receipt, and the disposable base still existed before the diagnostic temp-directory cleanup. No live base touched. This is a reproduction, not passing phase evidence. The user approved the narrow creation-receipt handoff and fail-closed unverified case. The helper now calls `on_created` with the held directory's device/inode before either local close; existing callers can omit the callback. Live setup is inside the mutex and the cleanup `try`; after sentinel cleanup an empty base is removed only if its identity still matches the receipt. No replacement or unverified base is removed, and teardown never retries.

## GREEN and B7 measurement declaration

### Ordering-control review refresh

At HEAD `e57f53506a77a0d1c52d86f4f331bed605df969e` with staged P2–P5 changes and unstaged review tests, Linux 7.0.0-44-generic, Python 3.14.7, uv 0.12.24 and Git 2.47.3, separately formatted with `.venv/bin/ruff format src tests host_tests scripts` (exit 0). The exact registered command `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_fixed_base_mutex_precedes_pool_and_releases_after_cleanup -n 1 --dist worksteal --tb=short -q` exited **0**, **8 passed in 1.26 s**, no warnings, skips, xfails or xpasses reported. This supersedes the five-case ordering result below for the current candidate; earlier measurements remain historical.

On disposable case-owned paths, the first inverted-order control proves the observer rejects before `openat` delegates: no mutex lock file is created and only the pool flock is delegated. A separate control deliberately bypasses the open detector to prove the flock detector rejects before delegating the mutex flock (the normal preceding open may create the file in this control). Both prove independent, exactly-once pool close and settled observer state, including after repeated mutex exit. The reversed-release control exercises the mirror assertion on the real mutex close path and verifies that pool release still occurs exactly once and both owners settle. No live lock order or Admission implementation changed.

The review reported a prior group-1 image-identity wrapper failure in an unchanged node, followed by passing isolated, group-1 and host-contract reruns. Those reported results do not establish the cause and are not used as current verification. The first fresh root `scripts/check-green` on the review candidate exited **1**: all four fast checks passed; group 1 exited **1** with **4329 passed, 1 failed** in 156.44 s, with clean lifecycle. `test_loaded_invocation_failure_accounts_durable_reservations_without_observation[interrupt]` reported `orchestration changed candidate inputs, index, refs or dist`. The changed component was not established. No warnings, skips, xfails or xpasses were reported. Groups 2 and 3 were not launched. Complete output and raw statuses were captured; the candidate was not narrowed for the retry.

Fresh full retry from the repository root, same candidate code and environment: `scripts/check-green` exited **0**. Ruff lint, Ruff format, syntax compilation and `ty` each exited 0. The three unmodified pytest commands ran sequentially:

| Command | Exit | Result |
| --- | ---: | --- |
| `.venv/bin/python -m pytest tests -m 'not sleepy and not auto_stress' -n auto --dist worksteal --tb=short -q` | 0 | 4330 passed in 172.32 s |
| `.venv/bin/python -m pytest tests -m auto_stress -n 8 --dist worksteal --tb=short -q` | 0 | 89 passed in 27.28 s |
| `.venv/bin/python -m pytest tests -m 'sleepy and not auto_stress' -n 8 --dist worksteal --tb=short -q` | 0 | 779 passed in 277.63 s |

All seven checks recorded clean lifecycle and no cleanup failures. No warnings, skips, xfails or xpasses were reported. Complete gate output and overall status were captured. This fresh G covers the ordering-control changes; it does not diagnose the earlier failure or represent an operator-host acceptance run.

### Follow-up: candidate drift diagnostics and failure precedence

The original failing run did not retain an accessible snapshot diff. An isolated run of `test_loaded_invocation_failure_accounts_durable_reservations_without_observation[interrupt]` with `-n 1 --dist worksteal --tb=long -q` and an external `--basetemp` exited 0 (1 passed, 1.46 s), with preparation, pre-launch and completion snapshots equal. An external autouse pytest plugin then substituted only the returned `repository_state.index_sha256` from the pre-launch observation onward, without modifying the index. The same node with `--tb=short` exited 1 (1 failed, 1.58 s): the old candidate check replaced the intentional `KeyboardInterrupt`. This reproduced the masking mechanism, not the original change or its writer.

`tests/host_orchestration_support.py` now reports field names separately for preparation → pre-launch and pre-launch → completion. Either difference is still rejected, including a transient observed change that returns to the prepared value. With an active command exception, `CandidateDriftError` is attached as secondary and included in an exception note; the original exception retains identity. The receipt test covers sustained synthetic drift with interruption and transient synthetic drift without interruption, and continues to reject unexpected secondary failures in the ordinary interruption case. No Git index changes were used.

At HEAD `e57f53506a77a0d1c52d86f4f331bed605df969e` with the staged changes and unstaged review/follow-up code, on Linux 7.0.0-44-generic with Python 3.14.7, uv 0.12.24 and Git 2.47.3, `.venv/bin/ruff format src tests host_tests scripts` exited 0. From the repository root, `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_loaded_invocation_failure_accounts_durable_reservations_without_observation -n 1 --dist worksteal --tb=short -q` exited 0 (5 passed, 4.91 s).

Fresh unscoped root `scripts/check-green` exited 0. All four fast checks and all three exact pytest commands listed above exited 0, with clean lifecycle and no cleanup failures. Group counts were **4332 / 89 / 779** (157.47 / 28.66 / 282.55 s), **5200 total**. No warnings, skips, xfails or xpasses were reported. Complete output and raw statuses were captured. `git diff --check` passed. This supersedes the preceding G for the changed test code; it is not an operator-host run.

Same HEAD and environment as RED, with the receipt handoff and live span in place. The exact registered `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_fixed_base_creation_receipt_survives_setup_failure -n 1 --dist worksteal --tb=short -q` exited 0, **6 passed** in 1.30 s (child close, parent close, both closes, interruption, unverified identity, replacement). The focused live command from the RED table, with `PYTEST_DEBUG_TEMPROOT` pointing to a fresh external result root, exited 0, **1 passed** in 133.12 s. Observed the single acquired mutex and settled release, no pool-before-mutex, no nested acquisition and no observed post-release access. This provisional run used a finite **5.0 s** live measurement envelope, not the final budget. Request-to-entry was 0.444502 ms; full hold from entry through release was 130.271627 s. Pool first OS attempt to acquisition was 0.006750 ms, pool hold 128.369700 s. Directory preparation and scheduling time before the first pool attempt is not separable here. No source code changes were made during the invocation. Full streams/raw status were captured; no warnings/skips/xfails/xpasses reported.

The sole eligible live holder remains the one inventoried above; fixture sessions are separate, and all live invocations have exclusive local verification/real-base scheduling. No operator session is launched. Use the registered `.venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_uncontended_acquisition_measurements -n 1 --dist worksteal --tb=short -q` twice. The test-owned fixture plan is fixed across the two invocations: 30 distinct cold names, one separately recorded warm-up, 30 warm samples, original `requested + 5.0` second allowance per sample, no competing mutex holder, no CPU slot. First invoke after checks and cleanup have settled; then overlap with repeated `scripts/check-types` invocations (read-only normal verification over the deterministic inventory, no live-base access). Record actual monotonic overlap, command outcomes and effective workers/capacity rather than assuming load from a mode label. `PYTEST_DEBUG_TEMPROOT` only directs evidence to a fresh external directory. Acquisition budget will use the largest successful request-to-entry duration plus a stated positive scheduling margin, rounded upward to 0.1 s. Full hold is separate from this formula.

## Budget selection before final G

Both original registered measurements exited 0, one pass each: quiet 0.93 s, overlapped 0.79 s. All 61 samples per invocation (30 cold, one warm-up, 30 warm) recorded exactly one successful first flock, actual release and complete cleanup; no errors or reinvocation. Affinity CPUs 0–31 and visible cgroup v2 quota unlimited; one requested/resolved local xdist worker with `CapacityDecision(capacity=1, reason="workers=1, affinity=32, visible v2 quota=unlimited")` (resolver corroboration under the same effective environment). uv 0.12.24, Git 2.47.3. Full streams and statuses were captured. No known warning, skip, xfail or xpass.

The load runner invoked `scripts/check-types` sequentially until the overlapped pytest status was recorded. All eight invocations exited 0. Below are actual monotonic launch/return brackets, enclosing those commands:

| Check | Start (s) | End (s) | Status |
| ---: | ---: | ---: | ---: |
| 1 | 224146.906099827 | 224147.036610468 | 0 |
| 2 | 224147.051097334 | 224147.179846584 | 0 |
| 3 | 224147.194228530 | 224147.321883274 | 0 |
| 4 | 224147.336452881 | 224147.471509478 | 0 |
| 5 | 224147.486618728 | 224147.612203549 | 0 |
| 6 | 224147.626349294 | 224147.754653821 | 0 |
| 7 | 224147.768724745 | 224147.903637692 | 0 |
| 8 | 224147.918672702 | 224148.050063428 | 0 |

All measured loaded requests fell in check 6: 224147.645425768 through final release 224147.654603853 s, inside the bracket 224147.626349294–224147.754653821 s. No other verification ran during quiet sampling. This is a normal small local development verification workload, not a saturated-host test.

Per-sample offsets below are microseconds from the individual request (attempt / successful flock / protected entry / release). All offsets apply to successful acquisitions with confirmed cleanup.

| Sample | Quiet offsets (µs) | Loaded offsets (µs) |
| --- | --- | --- |
| cold 1 | 246.821 / 262.691 / 265.271 / 277.831 | 251.542 / 267.482 / 270.272 / 282.922 |
| cold 2 | 120.140 / 125.440 / 126.730 / 136.711 | 124.831 / 130.261 / 131.731 / 142.591 |
| cold 3 | 108.710 / 111.700 / 112.690 / 121.361 | 119.981 / 123.571 / 124.631 / 134.711 |
| cold 4 | 100.760 / 103.330 / 104.260 / 112.620 | 103.061 / 105.991 / 106.971 / 115.141 |
| cold 5 | 100.560 / 103.660 / 104.550 / 114.470 | 136.981 / 140.121 / 141.311 / 151.701 |
| cold 6 | 100.851 / 103.711 / 104.471 / 112.731 | 103.581 / 106.471 / 107.421 / 116.341 |
| cold 7 | 111.031 / 113.951 / 114.781 / 123.271 | 99.321 / 101.901 / 102.791 / 111.071 |
| cold 8 | 97.801 / 100.341 / 101.211 / 109.571 | 101.170 / 103.980 / 104.840 / 112.980 |
| cold 9 | 97.721 / 100.391 / 101.211 / 109.621 | 97.740 / 100.360 / 101.160 / 109.550 |
| cold 10 | 98.090 / 100.891 / 101.961 / 110.131 | 102.821 / 105.721 / 106.681 / 114.721 |
| cold 11 | 96.650 / 99.150 / 99.990 / 108.920 | 103.421 / 106.071 / 106.971 / 115.981 |
| cold 12 | 97.480 / 100.170 / 101.000 / 109.550 | 100.391 / 103.171 / 104.061 / 112.281 |
| cold 13 | 95.301 / 97.941 / 98.831 / 109.491 | 97.051 / 99.681 / 100.561 / 109.531 |
| cold 14 | 159.371 / 162.561 / 163.561 / 173.611 | 98.171 / 101.021 / 101.851 / 109.841 |
| cold 15 | 100.260 / 102.920 / 103.780 / 112.130 | 96.431 / 99.061 / 100.021 / 108.181 |
| cold 16 | 327.852 / 330.692 / 331.572 / 340.282 | 98.111 / 100.671 / 101.621 / 117.361 |
| cold 17 | 98.540 / 101.070 / 101.860 / 110.071 | 96.500 / 99.210 / 100.090 / 107.950 |
| cold 18 | 96.920 / 99.610 / 100.440 / 108.300 | 105.550 / 108.020 / 108.980 / 117.130 |
| cold 19 | 116.810 / 119.570 / 120.470 / 128.590 | 109.940 / 113.000 / 114.100 / 124.520 |
| cold 20 | 98.430 / 100.980 / 101.810 / 110.460 | 98.200 / 100.670 / 101.540 / 109.320 |
| cold 21 | 96.041 / 98.681 / 99.491 / 107.711 | 97.561 / 100.201 / 101.081 / 109.101 |
| cold 22 | 98.761 / 101.331 / 102.111 / 109.841 | 96.501 / 98.991 / 99.861 / 107.551 |
| cold 23 | 95.841 / 98.381 / 99.231 / 107.031 | 111.501 / 114.181 / 115.101 / 123.211 |
| cold 24 | 96.981 / 99.681 / 100.481 / 108.381 | 97.371 / 100.091 / 100.991 / 108.511 |
| cold 25 | 96.530 / 98.990 / 99.780 / 108.280 | 98.851 / 101.441 / 102.231 / 109.791 |
| cold 26 | 97.510 / 100.280 / 101.060 / 109.620 | 97.210 / 99.761 / 100.591 / 108.421 |
| cold 27 | 97.440 / 99.960 / 100.810 / 108.930 | 100.250 / 102.710 / 103.500 / 111.691 |
| cold 28 | 95.130 / 97.890 / 98.730 / 106.050 | 96.790 / 99.350 / 100.120 / 108.700 |
| cold 29 | 95.171 / 97.771 / 98.621 / 107.591 | 96.020 / 98.500 / 99.350 / 107.310 |
| cold 30 | 96.361 / 98.871 / 99.631 / 107.141 | 109.080 / 112.190 / 113.210 / 123.110 |
| warm-up | 102.431 / 104.911 / 105.681 / 113.741 | 131.250 / 134.820 / 136.040 / 147.511 |
| warm 1 | 74.101 / 76.171 / 76.921 / 83.571 | 103.421 / 106.261 / 107.291 / 116.591 |
| warm 2 | 74.821 / 76.961 / 77.761 / 84.871 | 107.511 / 110.371 / 111.441 / 121.271 |
| warm 3 | 73.550 / 75.630 / 76.350 / 82.770 | 91.760 / 94.921 / 95.911 / 106.211 |
| warm 4 | 71.740 / 73.730 / 74.460 / 80.830 | 82.340 / 84.630 / 85.540 / 92.910 |
| warm 5 | 70.141 / 72.221 / 72.931 / 79.291 | 74.470 / 76.610 / 77.390 / 84.300 |
| warm 6 | 70.680 / 72.740 / 73.460 / 79.810 | 77.511 / 79.561 / 80.331 / 87.141 |
| warm 7 | 71.700 / 73.800 / 74.540 / 81.140 | 73.201 / 75.151 / 75.871 / 83.211 |
| warm 8 | 70.711 / 72.701 / 73.421 / 79.751 | 72.960 / 74.940 / 75.700 / 82.300 |
| warm 9 | 69.860 / 71.880 / 72.580 / 78.840 | 75.530 / 77.650 / 78.400 / 85.500 |
| warm 10 | 73.100 / 75.230 / 75.950 / 82.350 | 71.891 / 73.981 / 74.741 / 81.181 |
| warm 11 | 72.391 / 74.481 / 75.151 / 81.601 | 71.311 / 73.341 / 74.091 / 80.641 |
| warm 12 | 72.801 / 74.841 / 75.581 / 82.041 | 84.011 / 86.301 / 87.081 / 94.281 |
| warm 13 | 72.090 / 74.120 / 74.860 / 81.250 | 77.330 / 79.460 / 80.250 / 87.000 |
| warm 14 | 72.770 / 74.780 / 75.480 / 81.970 | 72.710 / 74.730 / 75.440 / 82.600 |
| warm 15 | 71.320 / 73.440 / 74.180 / 80.630 | 72.151 / 74.111 / 74.861 / 81.321 |
| warm 16 | 70.331 / 72.371 / 73.081 / 79.391 | 71.061 / 73.021 / 73.731 / 80.241 |
| warm 17 | 76.131 / 79.351 / 80.381 / 89.991 | 71.250 / 73.530 / 74.290 / 80.881 |
| warm 18 | 79.861 / 82.221 / 83.021 / 89.981 | 72.320 / 74.430 / 75.160 / 81.600 |
| warm 19 | 71.770 / 73.830 / 74.520 / 81.010 | 71.820 / 73.870 / 74.620 / 81.100 |
| warm 20 | 70.750 / 72.770 / 73.490 / 79.710 | 84.311 / 86.421 / 87.221 / 93.911 |
| warm 21 | 70.961 / 72.941 / 73.661 / 80.041 | 71.911 / 73.921 / 74.651 / 81.681 |
| warm 22 | 71.261 / 73.251 / 74.251 / 80.861 | 72.200 / 74.260 / 75.050 / 81.890 |
| warm 23 | 71.990 / 74.020 / 74.740 / 81.180 | 73.860 / 75.910 / 76.680 / 83.570 |
| warm 24 | 72.310 / 74.340 / 75.040 / 81.480 | 73.410 / 75.480 / 76.200 / 82.660 |
| warm 25 | 125.650 / 129.840 / 131.260 / 140.200 | 78.981 / 81.041 / 81.791 / 88.871 |
| warm 26 | 85.640 / 88.040 / 88.970 / 96.640 | 259.972 / 262.372 / 263.222 / 270.322 |
| warm 27 | 79.000 / 81.480 / 82.290 / 89.480 | 76.820 / 78.930 / 79.690 / 86.421 |
| warm 28 | 74.930 / 77.430 / 78.450 / 85.090 | 73.610 / 75.580 / 76.310 / 83.390 |
| warm 29 | 73.100 / 75.220 / 75.990 / 83.030 | 78.620 / 80.760 / 81.530 / 88.090 |
| warm 30 | 71.651 / 73.701 / 74.481 / 81.451 | 73.660 / 75.710 / 76.450 / 83.080 |

Largest quiet and loaded request-to-entry samples (including warm-up): 0.331572 ms and 0.270272 ms, respectively. The provisional live observation was larger: **A = 0.000444502 s**. Choose **M = 0.100000000 s** as explicit scheduling headroom on a local, uncontended, 32-affinity-CPU development execution: the ordinary type-check overlap added no millisecond-scale acquisition delays, but a short scheduler deschedule, transient executor load or filesystem stall can be far larger than the observed sub-millisecond local work. A conservative 100 ms margin is a policy choice, not a bound proven by these samples. `A + M = 0.100444502 s`; rounding upward to the next tenth gives **D = 0.2 s**. Pin `guard_deadline = request_started + 0.2` once before mutex entry. No renewal, fairness or arbitrary-load tolerance is claimed. A later holder or materially changed workload requires review, not automatic inflation.

The 130.271627-second provisional hold is separate: the existing 120-second pool wait allowance, two 90-second direct-process legs, the substituted loaded 90-second and delivered loaded 180-second envelopes are independent, plus the existing process shutdown allowances (orchestrator-owned children use 5-second grace) and parent-side preparation, reconciliation and filesystem cleanup. The observed hold and 128.369700-second pool hold fit inside the aggregate sequential execution budget, leaving hundreds of seconds of aggregate headroom; the pool hold is not a pool wait. Filesystem teardown has no separate measured deadline; uninstrumented subintervals, including exact per-leg scheduling and teardown duration, are not inferred. None of those durations enters D.

## Final focused GREEN and coordination review (4.5–4.8)

With `D=0.2 s` pinned, reran the six host P4 commands recorded above (including the creation-receipt control) and the B7 expiry node `.venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_original_deadline_prevents_protected_entry -n 1 --dist worksteal --tb=short -q`. All seven exited 0. In guide order: live 1 passed (130.68 s), finalizer 5 (0.84 s), ordering 5 (0.79 s), failed acquisition 3 (0.76 s), creation receipt 6 (0.78 s), nested-attempt oracle 1 (0.79 s), original deadline 3 (0.71 s). Complete output/status was captured; no warnings, skips, xfails or xpasses reported. The expiry cases test past, exact, and original deadline reached after actual flock; all acquired descriptors release once and no protected work runs. The provisional timing above is historical and not replaced by fabricated final timings; the final live recheck saves its own external observation.

Reviewed all four live ledger registrations and the two explicitly disposable consumers. The outer test has one direct named mutex; the nested delivered helper has only its original pool acquisition. The outer per-ledger finally and nested helper's finally settle in-body; nested reconciliation and candidate postcheck are independent and preserve an active operation failure. Outer teardown settles all registered entries, then the sentinel, then only the receipt-matching owned base. The real pytest finalizer runs before recorder teardown and may only reobserve settled live ledgers; disposable success, operation error, interruption, and retained cleanup failure checks call the same finalization implementation again and assert no filesystem activity. The late-access and nested-attempt negative controls stop before the delegated operation. Child receipt/report identities and explicit quiescence/settlement gates remain unchanged. Unknown results continue to fail reconciliation without removal authority, and unverified or replaced setup targets are retained. The separately documented Phase-11 real-base serialization rule and manual two-artifact remedy remain unchanged; no standalone observation opens or contends on the live key. The only new receipt path hands off the identity, not descriptor ownership. No renewed mutex, pool, child or cleanup budget was introduced.

## Final validation (4.9)

Checked HEAD `4c6e7490ff6d0c255b52b63b1141360918090412` with local P1–P4 changes, same Linux/Python/uv/Git as above. Full independent logs and statuses were captured from repository root, with exclusive real-base scheduling; no operator invocation. `uv sync --extra dev --locked`, `.venv/bin/python scripts/python_checks.py list` and `.venv/bin/ruff format src tests host_tests scripts` each exited 0. No extensionless sources; 158 files unchanged by final format. No warnings, skips, xfails or xpasses reported.

`scripts/check-green` exited 0: all four fast checks passed; three sequential full pytest groups (`auto`, `8`, `8`) passed **4278**, **89**, and **779** in 170.33 s, 30.86 s and 292.53 s. All seven checks reported settled cleanup without lifecycle failures. The following commands ran after G. All exited 0, and standalone Admission ran alone after all 19 specialised commands and cleanup settled.

| Command | Result |
| --- | --- |
| `uv run --locked footman --help` | Help returned |
| `uv run --locked python -m footman --help` | Help returned |
| `.venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_tracer_cleanup_authority -n 1 --dist worksteal --tb=short -q` | 19 passed in 1.15s |
| `.venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_excludes_peer_until_release -n 1 --dist worksteal --tb=short -q` | 1 passed in 1.40s |
| `.venv/bin/python -m pytest tests/test_green_gate.py::test_admission_suite_registration -n 1 --dist worksteal --tb=short -q` | 1 passed in 1.18s |
| `.venv/bin/python -m pytest tests/test_green_gate.py::test_admission_suite_registration_rejects_duplicate_full_commands -n 1 --dist worksteal --tb=short -q` | 3 passed in 1.10s |
| `.venv/bin/python -m pytest tests/test_green_gate.py::test_admission_suite_registration_rejects_wrong_worker_count -n 1 --dist worksteal --tb=short -q` | 1 passed in 0.86s |
| `.venv/bin/python -m pytest tests/test_green_gate.py::test_admission_suite_registration_allows_node_scoped_identity_command -n 1 --dist worksteal --tb=short -q` | 1 passed in 1.12s |
| `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_host_interfaces_are_registered_before_red -n 1 --dist worksteal --tb=short -q` | 1 passed in 1.44s |
| `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_host_registration_uses_documented_allocations -n 1 --dist worksteal --tb=short -q` | 6 passed in 1.19s |
| `.venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_construction_acquires_no_resources -n 1 --dist worksteal --tb=short -q` | 1 passed in 0.65s |
| `.venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_rejects_invalid_arguments_before_acquisition -n 1 --dist worksteal --tb=short -q` | 15 passed in 0.72s |
| `.venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_context_is_single_use -n 1 --dist worksteal --tb=short -q` | 2 passed in 0.92s |
| `.venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_same_process_contexts_contend_until_deadline -n 1 --dist worksteal --tb=short -q` | 2 passed in 1.03s |
| `.venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_names_and_cpu_pool_are_independent -n 1 --dist worksteal --tb=short -q` | 1 passed in 1.47s |
| `.venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_workers_select_same_namespace_without_live_open -n 2 --dist worksteal --tb=short -q` | 1 passed in 1.76s |
| `.venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_release_preserves_failure_authority -n 1 --dist worksteal --tb=short -q` | 3 passed in 1.13s |
| `.venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_cleanup_is_once_only_and_independent -n 1 --dist worksteal --tb=short -q` | 6 passed in 1.43s |
| `.venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_and_pool_share_safe_acquisition_policy -n 1 --dist worksteal --tb=short -q` | 8 passed in 0.99s |
| `PYTEST_DEBUG_TEMPROOT="$evidence/quiet" .venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_uncontended_acquisition_measurements -n 1 --dist worksteal --tb=short -q` | 1 passed in 0.70s |
| `PYTEST_DEBUG_TEMPROOT="$evidence/load" .venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_uncontended_acquisition_measurements -n 1 --dist worksteal --tb=short -q` | 1 passed in 0.82s |
| `PYTEST_DEBUG_TEMPROOT="$evidence/live" .venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_orchestrator_unpatched_default_direct_and_loaded_legs_reconcile_exact_runs -n 1 --dist worksteal --tb=short -q` | 1 passed in 145.89s |
| `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_fixed_base_span_finalizer_performs_no_access_after_release -n 1 --dist worksteal --tb=short -q` | 5 passed in 0.80s |
| `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_fixed_base_mutex_precedes_pool_and_releases_after_cleanup -n 1 --dist worksteal --tb=short -q` | 5 passed in 0.76s |
| `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_fixed_base_acquisition_failure_prevents_base_access -n 1 --dist worksteal --tb=short -q` | 3 passed in 0.73s |
| `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_fixed_base_creation_receipt_survives_setup_failure -n 1 --dist worksteal --tb=short -q` | 6 passed in 0.74s |
| `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_fixed_base_nested_same_name_acquisition_is_detected -n 1 --dist worksteal --tb=short -q` | 1 passed in 0.73s |
| `.venv/bin/python -m pytest tests/test_admission_pool.py::test_named_mutex_original_deadline_prevents_protected_entry -n 1 --dist worksteal --tb=short -q` | 3 passed in 0.68s |
| `.venv/bin/python -m pytest tests/test_results.py -n 1 --dist worksteal --tb=short -q` | 121 passed in 25.77s |
| `.venv/bin/python -m pytest tests/test_snapshot.py -n 1 --dist worksteal --tb=short -q` | 124 passed in 22.36s |
| `.venv/bin/python -m pytest tests/test_launcher.py tests/test_launcher_execution.py tests/test_launcher_validation.py tests/test_launcher_copy_streams.py tests/test_launcher_faults.py tests/test_launcher_boundaries.py -n 6 --dist worksteal --tb=short -q` | 169 passed in 14.08s |
| `.venv/bin/python -m pytest tests/test_dispatch_lifecycle.py tests/test_dispatch_confirmation.py tests/test_dispatch_deadlines.py tests/test_dispatch_cleanup_faults.py -n 4 --dist worksteal --tb=short -q` | 224 passed in 10.05s |
| `.venv/bin/python -m pytest tests/test_process_stdin.py tests/test_process_lifecycle.py tests/test_process_orthogonal_results.py tests/test_process_single_collection.py -n 8 --dist worksteal --tb=short -q` | 396 passed in 2.05s |
| `.venv/bin/python -m pytest tests/test_foundation.py tests/test_foundation_ownership.py tests/test_scaffold.py -n 3 --dist worksteal --tb=short -q` | 27 passed in 3.31s |
| `.venv/bin/python -m pytest tests/test_output_reservation.py -n 1 --dist worksteal --tb=short -q` | 130 passed in 1.91s |
| `.venv/bin/python -m pytest tests/test_configuration.py tests/test_scaffold.py -n 8 --dist worksteal --tb=short -q` | 159 passed in 2.18s |
| `.venv/bin/python -m pytest tests/test_scaffold.py -n 1 --dist worksteal --tb=short -q` | 7 passed in 3.17s |
| `.venv/bin/python -m pytest tests/test_mcp_transport.py tests/test_mcp_server.py -n 8 --dist worksteal --tb=short -q` | 333 passed in 16.88s |
| `.venv/bin/python -m pytest tests/test_dispatch_acceptance.py -n 8 --dist worksteal --tb=short -q` | 285 passed in 77.36s |
| `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py -n 8 --dist worksteal --tb=short -q` | 1138 passed in 331.39s |
| `.venv/bin/python -m pytest tests/test_proc_observer.py -n 8 --dist worksteal --tb=short -q` | 18 passed in 1.30s |
| `.venv/bin/python -m pytest tests/test_host_orchestration_core.py -n 8 --dist worksteal --tb=short -q` | 195 passed in 45.24s |
| `.venv/bin/python -m pytest tests/test_host_workspace.py -n 8 --dist worksteal --tb=short -q` | 51 passed in 13.48s |
| `.venv/bin/python -m pytest tests/test_host_provenance.py tests/test_host_provenance_faults.py tests/test_host_workspace.py -n 8 --dist worksteal --tb=short -q` | 148 passed in 20.19s |
| `.venv/bin/python -m pytest tests/test_host_build_tooling.py tests/test_host_provenance.py tests/test_host_provenance_faults.py tests/test_host_workspace.py tests/test_host_orchestration_core.py -n 8 --dist worksteal --tb=short -q` | 434 passed in 67.00s |
| `.venv/bin/python -m pytest tests/test_host_execution.py tests/test_host_package.py -n 8 --dist worksteal --tb=short -q` | 45 passed in 7.23s |
| `.venv/bin/python -m pytest tests/test_host_cleanup.py -n 8 --dist worksteal --tb=short -q` | 72 passed in 14.50s |
| `.venv/bin/python -m pytest tests/test_admission_pool.py -n 8 --dist worksteal --tb=short -q` | 432 passed in 30.57s |
| `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_delivered_orchestrator_integrates_real_build_loader_and_complete_suites -n 1 --dist worksteal --tb=short -q` | 1 passed in 93.64s |

The admission observer used the P2 controller-only `PYTEST_PLUGINS=p2_admission_observer` and temporary `PYTHONPATH` (restored before workers launched); eight requested and resolved `gw0`–`gw7`, affinity 0–31, visible quota unlimited, capacity 8 with reason `workers=8, affinity=32, visible v2 quota=unlimited`. All isolation/deadline/lifecycle controls passed; uncontrolled wait durations were unobservable. No speedup claim.

Pinned-budget observations: both registered quiet/loaded nodes retained 61 successful first flocks, including the separately recorded warm-up; all cleanup settled. The same eight `scripts/check-types` workload invocations again exited 0. Monotonic launch/return brackets:
- work-1: 224972.192387768–224972.330366156 s, exit 0.
- work-2: 224972.345657767–224972.481637016 s, exit 0.
- work-3: 224972.495982312–224972.623667533 s, exit 0.
- work-4: 224972.639029894–224972.770181710 s, exit 0.
- work-5: 224972.785500491–224972.912823880 s, exit 0.
- work-6: 224972.927764159–224973.060480783 s, exit 0.
- work-7: 224973.076362836–224973.203612834 s, exit 0.
- work-8: 224973.218335453–224973.348113263 s, exit 0.

All 61 loaded requests overlapped check 6. Final quiet maximum: 0.248281 ms; loaded maximum: 1.179796 ms; neither showed busy flock or timeout. The loaded maximum exceeded the provisional maximum, but under the same declared workload and with no contending holder. Applying the unchanged 100 ms margin gives 0.101179796 s, which still rounds up to the pinned 0.2 s; no change or retest of a new budget is needed. Final live entry: 0.545043 ms; hold through release: 143.517548 s. Pool first-flock-attempt to success: 0.009080 ms; pool held 141.008063 s. Pool release preceded mutex release. Parent expectation, child settlement, ledger reconciliation and finalizer assertions passed. The longer full hold remains independent of the acquisition deadline and inside the existing sequential execution envelopes.

Fresh matching-build-input smoke: `repo=/home/aavasiljev/work/home/footman.git`, `build_evidence=/tmp/footman-p4-b6.rNR2sy/build`, `smoke=$build_evidence/venv`, `wheel=$build_evidence/build-root/dist/footman-0.1.0-py3-none-any.whl` (historical paths only). `build-root` was absent before setup. Build-input digest `8ed74245138dba45a1095ac3c7bc5b57bc8d077df84fa594e152ad34ea9d2a71`; exact wheel digest `92f207ede54e8feab76668ec1aed3a8cc56841f9c601b1c26e04e61eb830bff3`, sdist `footman-0.1.0.tar.gz` digest `1424bf52dd108c51d2e93927383a965860dbe337702968f2a3fe3052785af8ff`. Bare `uv build` and fixture setup (`uv venv`, constrained exact-wheel install with `anyio==4.16.0`, installed `purelib` probe) returned 0 with unchanged candidate dist/build inputs.

- `PYTHONPATH="$repo" "$repo/.venv/bin/python" "$build_evidence/build-install-smoke.py"`: exit 0.
- `PYTHONPATH="$repo" "$repo/.venv/bin/python" "$build_evidence/verify-wheel-binding.py"`: exit 0.
- `uv pip install --python "$smoke/bin/python" "$wheel" 'pytest==8.4.2' 'pytest-xdist==3.8.0'`: exit 0.
- `env -u PYTHONPATH "$smoke/bin/python" -P -c 'import importlib,json,pathlib,sys; names=("footman.filesystem.cleanup","footman.filesystem.streams","footman.filesystem.operations","footman.filesystem.descriptors","footman.process"); origins={name:str(pathlib.Path(importlib.import_module(name).__file__).resolve()) for name in names}; prefix=pathlib.Path(sys.argv[1]).resolve(); assert pathlib.Path(sys.prefix).resolve()==prefix, (sys.prefix,str(prefix)); assert all(pathlib.Path(path).is_relative_to(prefix) for path in origins.values()), origins; print(json.dumps({"prefix":str(prefix),"modules":origins},sort_keys=True))' "$smoke"` from `$build_evidence`: exit 0.
- `env -u PYTHONPATH "$smoke/bin/footman" --help` from `$build_evidence`: exit 0.
- `env -u PYTHONPATH "$smoke/bin/python" -m footman --help` from `$build_evidence`: exit 0.
- `env -u PYTHONPATH "$smoke/bin/python" -m pytest "$repo/tests/test_foundation.py" "$repo/tests/test_foundation_ownership.py" "$repo/tests/test_scaffold.py" -n 3 --dist worksteal --tb=short -q` from `$build_evidence`: exit 0; **27 passed** in 3.28 s.

Installed origins and `sys.prefix` matched the external venv. Full-source checks covered the P4 test/support identity with Docker simulation; no real-host or cross-UID acceptance is claimed. C(P4) passed.

### 2026-11-28 — affected C(P4) commands refreshed

Checked HEAD `e57f53506a77a0d1c52d86f4f331bed605df969e` with staged P2–P5 and review changes, no unstaged changes during testing, Linux 7.0.0-44-generic, Python 3.14.7, uv 0.12.24 and Git 2.47.3. Ran the registered commands from the repository root in the order below, one at a time, with `PYTEST_DEBUG_TEMPROOT` set to a fresh external directory per command to retain diagnostics. The host suite and standalone live node ran in separate, nonoverlapping real-base windows; no operator host run or real Docker. Complete output and raw statuses were captured. Overall exit **0**; no warnings, skips, xfails or xpasses reported.

| Exact registered command | Exit | Result |
| --- | ---: | --- |
| `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py -n 8 --dist worksteal --tb=short -q` | 0 | 1143 passed in 337.02 s |
| `.venv/bin/python -m pytest tests/test_host_orchestration_core.py -n 8 --dist worksteal --tb=short -q` | 0 | 195 passed in 37.29 s |
| `.venv/bin/python -m pytest tests/test_host_build_tooling.py tests/test_host_provenance.py tests/test_host_provenance_faults.py tests/test_host_workspace.py tests/test_host_orchestration_core.py -n 8 --dist worksteal --tb=short -q` | 0 | 434 passed in 63.87 s |
| `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_orchestrator_unpatched_default_direct_and_loaded_legs_reconcile_exact_runs -n 1 --dist worksteal --tb=short -q` | 0 | 1 passed in 133.47 s |
| `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_delivered_orchestrator_integrates_real_build_loader_and_complete_suites -n 1 --dist worksteal --tb=short -q` | 0 | 1 passed in 88.86 s |

The live observer measured **0.482642 ms** request-to-entry and **131.105852 s** entry-to-release, with pool release preceding mutex release by **23.497 ms**. The acquisition allowance remains 0.2 s; elapsed hold is separate. Passing the live node confirms settled cleanup and no observed post-release base access. These rows supersede the historical **1138 passed**, **145.89 s** live-node result and its **0.545 ms / 143.517 s** timing, and the earlier core, combined and integration results. The preceding 5200-test G covers the unchanged executable candidate; this refresh does not replace G or repeat the unrelated installed-wheel smoke.

### Follow-up — single live-ledger registry

At HEAD `e57f53506a77a0d1c52d86f4f331bed605df969e`, with the staged changes and unstaged registry regression/fix, the live body's mutex-protected `finally` now settles the fixture's registry directly. The case-owned `registration-interrupt` scenario raises immediately after registration, confirms settlement before fixture teardown, and verifies that repeated finalization produces no post-release filesystem observations. The environment matched the preceding refresh. Ruff formatting (`.venv/bin/ruff format src host_tests tests scripts`) and `git diff --check` exited 0.

| Exact command from the repository root | Exit | Result |
| --- | ---: | --- |
| `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_fixed_base_span_finalizer_performs_no_access_after_release -n 1 --dist worksteal --tb=short -q` | 0 | 6 passed in 1.51 s |
| `scripts/check-green` | 0 | Four fast checks passed; pytest groups: 4333 / 89 / 779 passed (158.45 / 26.16 / 274.80 s), 5201 total |
| `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py::test_orchestrator_unpatched_default_direct_and_loaded_legs_reconcile_exact_runs -n 1 --dist worksteal --tb=short -q` | 0 | 1 passed in 136.12 s |
| `.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py -n 8 --dist worksteal --tb=short -q` | 0 | 1144 passed in 322.59 s |

Ran in order without overlap, with a fresh external `PYTEST_DEBUG_TEMPROOT` for standalone live evidence. All seven G checks had raw status 0 and clean lifecycle. Complete logs and statuses were captured; no warnings, skips, xfails or xpasses were reported. Live request-to-entry was 0.455104 ms; entry-to-release was 133.767288 s; pool release preceded mutex release by 23.082 ms. These results supersede the preceding finalizer, G, live and host-acceptance rows for the changed registry code. No real Docker or operator host run.
