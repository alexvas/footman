# Execution plan — record-build-provenance

- **Minimal end-to-end tracer:** Run `uv build` on a disposable Git checkout with a known `HEAD` and one unstaged packaged edit; install the exact wheel and invoke its `footman --build-info` after moving the checkout aside. Compare the reported commit and marker to the source fixture, and the version to the wheel's `METADATA`. P1 supplies direct wheel records, P2 establishes archive transfer, and P3 closes the tracer through the installed CLI.

EPHEMERAL_DIR: `/tmp/gorshochek/ephemeral/footman.git`

## Authority, acceptance and storage

- **Required:** The [host-deployment delta](specs/host-deployment/spec.md) controls provenance outcomes; the authorized [privileged-test-dispatch delta](specs/privileged-test-dispatch/spec.md) controls the exact adapter profile transition in all three independent validators; [design](design.md#public-and-archive-interfaces) owns interfaces, technical choices and non-goals. Operator-approved behavior is provenance in every distributable wheel, carrying source provenance through `sdist`, `unknown` when Git evidence is unavailable, and installed `--build-info` including the wheel version. The previous draft's deployment-only record, mandatory Git and disabled ordinary-build hook no longer describe the approved outcome. Do not embed patches or live-run evidence, change service exposure, or invoke the dispatch tool.
- **Observed by inspection:** Deployment invokes `pip wheel`; current `uv build` builds a wheel from its sdist by default; the three acceptance profile validators strictly match the backend configuration, and the CLI requires `--config` today. The packaging backend, fixture archive/install reads and the existing CLI provide invocation seams, not evidence of the new behavior. Do not reinterpret historical work as new verification or apply gates retroactively.
- **Repository:** Maintain contracts, implementation, reusable tests and fixtures, and reproducible check commands. **EPHEMERAL_DIR:** Store nonsecret research transcripts, environment observations, run evidence, logs, observed counts and before/after inventories under `record-build-provenance/<phase>/<stage>/<run>/`; allocate a fresh run directory for each attempt. Record applicable findings in design, not transcripts. Later agents must be able to execute without previous evidence; no permanent retention is required. Do not store secrets.
- **Acceptance:** Every owning phase must pass its criteria and applicable shared checks. Preserve ordinary packaging, foreground launch and current acceptance guard behavior except for the exact reviewed profile. Task 5.6 remains a different change's live guest gate.

## Phase dependencies and acceptance map

| Phase | Earlier validated deliverable consumed | Outcome / public seam | Deciding assertion | Final check |
|---|---|---|---|---|
| P1 | None; existing `pip wheel`, `uv build --wheel` and acceptance profile guard; authorized adapter delta | Direct wheel records and a rebuildable sdist at packaging/deployment boundary | Exact wheel and installed record match independent source/metadata oracles, including `unknown`; sdist contains the backend closure and builds without the checkout; profile allows only the reviewed adapter | B + D + L + A + shared |
| P2 | P1: standard wheel build with authoritative version and valid direct Git/unknown records; reviewed backend and independently buildable sdist | Carry source provenance across `uv build --sdist` → wheel | Archived fields survive a build with no original checkout; normal `uv build` gives the same provenance | B + A + shared |
| P3 | P1: exact direct wheels including unknown; P2: exact wheel from sdist | Installed CLI reads a valid record and explicitly reports absence | Both entry points respect selected installation; success for `unknown`, provenance-specific error for absence | C + B + D + L + shared |
| P4 | P3: callable inspection mode and diagnostic seam; P1/P2: verified record layout | Damaged installed resource is refused | Independent unreadable and invalid cases never emit partial or fallback provenance | C + D + L + shared |

Only write current-phase coverage. An invocation capability or oracle must already exist or come from a named earlier validated phase; the absence of the promised behavior itself can be causal RED.

## Stage protocol, authority and recovery

1. **SEAMS:** Write no code or tests. Trace each row through its real caller, input, entry point, outputs, errors, prohibited effects, lifecycle and compatibility. Separate available prerequisites from the behavior under test. Identify an independent oracle and justify any external double, bounds and teardown; do not expose internals only for tests. For any new boundary, name the minimum RED invocation scaffolding that cannot masquerade as a prerequisite. Exit when the observations are reachable and in scope. Do not claim a failure from inspection.
2. **RED:** Add only current-slice tests and minimal invocation wiring, through real internal paths without internal mocks. Missing imports or signatures prove only explicit shape obligations. For each independently missing behavior, establish actual causal nonzero evidence; passing controls and masked/incidental failures are not RED. Exit with the obligation-to-evidence map. Freeze the observable contract and acceptance criteria, not the test mechanics.
3. **GREEN:** Deliver the minimum implementation meeting frozen obligations and explain why it generalizes. Run the phase and required regressions, including G for a delivered candidate. Exit only without weakening requirements or checks.
4. **INTROSPECT:** Review contract compliance, independent expectations, failure paths, cleanup, resource ownership, compatibility and complexity. Record findings and dispositions; refactor only while green and rerun affected checks. Resolve current obligations here; extra behavior belongs to another cycle. No finding means no manufactured refactor. A delivered candidate requires G.
5. **VALIDATE:** Run applicable mandated checks on the candidate. Capture full stdout/stderr and statuses, checked revision, relevant local changes, environment, commands, reported counts, warnings and limitations under EPHEMERAL_DIR. Reuse only applicable checks, repeating those affected by changes. Expected RED is not a pass. Exit only with criteria met; mark only verified implementation tasks and refresh apply status before advancing.

**Decision authority.** Preserve prior approvals, public promises and guarantees consumed by other phases. The agent may revise phase-owned technical means or observation mechanics within delegation: name the violation and show the revised check still distinguishes it. Reject a weaker oracle. For changed obligations identify their source and owner; get operator approval for new public commitments, policies, or changes to decisions not delegated. If ownership is unclear, stop only affected work and ask specifically. Record what changed, why and under whose authority; repeat gates invalidated by the revision. Approval is not evidence of correctness.

| Finding | Earliest unsupported exit and action |
|---|---|
| Observation unreachable or nondiscriminating | SEAMS: repair the invocation/oracle; supply missing prerequisite in an earlier validated slice, not RED scaffolding. Repeat affected RED. |
| Seam sound but missing causal evidence | RED for that obligation before its implementation. |
| Implementation error with sound contract, seam and RED | GREEN; fix then repeat affected downstream work. |
| Defective obligation/criterion | Apply the authority rule, then SEAMS and affected RED. Old evidence does not cover the amended obligation. |
| Review-only finding | INTROSPECT; resolve, then rerun affected checks. |
| Missing validation-only prerequisite | Remain blocked in VALIDATE unless an earlier exit is invalidated. Provision then run; neither pass nor product failure. |

```mermaid
flowchart LR
    S[SEAMS] --> R[RED] --> G[GREEN] --> I[INTROSPECT] --> V[VALIDATE]
    V -->|criteria met| D[Phase complete]
    R -.-> F{Earliest unsupported gate?}
    G -.-> F
    I -.-> F
    V -.-> F
    F -.->|boundary| S
    F -.->|evidence| R
    F -.->|implementation| G
    F -.->|review| I
    F -.->|validation only| V
```

Solid arrows follow a passed gate. Dotted arrows route affected work only to its current or an earlier gate; they do not select decision authority or skip forward work. Preserve each RED attempt separately with command, complete output, actual status and reached observation/cause for each obligation. Split runs where failures mask later checks. Historical unaffected evidence requires a rationale that invocation, scenario, observation and cause still apply. If behavior already passes, record the control; never regress correct behavior to manufacture RED. Coverage is named behavior, not pinned counts or a frozen node inventory.

## Shared checks

Use [testing.md](../../../docs/testing.md), including the approved external offline wheelhouse (`FOOTMAN_DEPLOY_TEST_WHEELHOUSE`), [python-checks.md](../../../docs/python-checks.md) and the documented fresh noneditable exact-wheel smoke. Run commands from the repository root; B is delivered by P1 and expanded by P2, and C starts in P3. The phase RED run may select a named exercise; retain exact selection and never narrow G.

```sh
# B — standard and archive packaging contracts
.venv/bin/python -m pytest -q tests/test_build_provenance.py -n 4 --dist worksteal --tb=short
# D — deployment contract
.venv/bin/python -m pytest -q tests/test_host_deployment.py -n 4 --dist worksteal --tb=short
# L — real foreground service and startup regression
.venv/bin/python -m pytest -q tests/test_host_launch.py tests/test_scaffold.py -n 4 --dist worksteal --tb=short
# A — accepted backend profile and artifact consumers
.venv/bin/python -m pytest -q tests/test_host_acceptance_contracts.py tests/test_host_orchestration_core.py tests/test_mcp_transport.py tests/test_dispatch_acceptance.py -n 8 --dist worksteal --tb=short
# C — installed inspection contract
.venv/bin/python -m pytest -q tests/test_build_info.py -n 4 --dist worksteal --tb=short
# Shared final checks
scripts/check-green
uv build
uv run --locked footman --help
uv run --locked python -m footman --help
openspec validate record-build-provenance --strict
git diff --check
```

Apply the documented post-G worker budget to these phase suites without changing their worker counts, even when scheduling the commands sequentially. A collects the Phase-11 shared-results-base contract and must not overlap another invocation or operator run using that base. These commands do not replace required registered regression suites.

Format Python separately before G. G is unscoped: attempt all four fast checks, preserving the first failing status; do not launch pytest unless all four pass. Run the three full pytest groups sequentially and stop after the first group failure. Retain complete gate logs with command/status/cleanup records and overall status, and follow documented post-G scheduling. No skips, xfails, xpasses, disabled plugins or hidden warnings. The documented RED run is exempt from G; nonzero or unavailable validation is not a pass. Candidate smoke installs the selected wheel in a fresh venv, offline, and runs documented imports and both help forms outside the checkout with `PYTHONPATH` unset. Retain its identity and actual command/status records. No commands depend on prior run evidence.

## 1. P1 — Produce valid provenance in direct wheels

**Boundary/outcome:** Real `uv build --wheel` and `deploy-footman` produce a standard noneditable wheel carrying the correct direct-build record. Preserve ordinary package/install semantics and strict acceptance guards. No archive carry or CLI implementation in this phase; a wheel built with no checkout or carried evidence may already report `unknown`. **Prerequisites:** existing Git, `uv`, pip/Hatchling, a fixture-owned disposable tree and the offline wheelhouse. Archive/install reads and fixtures do not need the new record or flag to operate. The current deployment fixture copies only `src/footman`; the launch fixture consumes that same source copy. P1 must extend the shared fixture to copy `src/_footman_build_backend.py` and its complete project-local import/build dependency closure at their original relative paths before either fixture builds. If any launch setup uses an independent copy, apply the same input rule there. In P1 SEAMS inventory the copy from the planned backend paths; in P1 RED keep the old profile runnable and do not count a proposed backend import failure as a build result. In GREEN prove backend and dependency origins resolve from the disposable tree with no checkout fallback, and prove separate build-failure, install-failure and real interruption-barrier observations are still reached before claiming cleanup coverage. Preserve the independent foreground launch test.

| Assertion | Already-working path and independent oracle | Distinguishing observation |
|---|---|---|
| Direct clean/dirty wheel | B: invoke `uv build --wheel` on a disposable checkout. Derive expected full ID from fixture setup and version from the selected wheel's `METADATA`. Isolate staged-only, unstaged-only, non-ignored untracked and ignored-only cases. D: deploy an unstaged packaged marker and inspect the sole wheel of the reported installation. | Compare each complete expected record and installed resource; no marker for clean/ignored-only, marker for observed changes, and the wheel retains the actual on-disk edit. Check no generated record or index mutation in the checkout. Missing record proves delivery absent, not independently wrong unreadable fields. |
| Direct unknown record | B: packageable source without own Git, including a copy nested in a different Git repository; checkout with Git executable unavailable via a process-local PATH without Git; unreachable `HEAD` or failed status as independent observations. A fixture-owned Git adapter, if needed for status failure or Git trust refusal, delegates other Git calls, records the intended invocation, and is removed with its workspace. | Successful build with version, `unknown`, no marker; no borrowed parent revision. A trust-refusal scenario observes no trust override or configuration/permission repair. Check exact SHA where build Git is available; do not use a separate acceptance-process SHA to require one where build Git refuses. A missing record or wrong value violates the result; a broken build environment does not establish Git-failure behavior. No fallback on an interrupted/unsettled build. |
| Exact profile and packaging compatibility | A: exercise the production `src/_footman_acceptance.py` validator, Phase-10 `tests/acceptance_build_support.py`, and Phase-9 `tests/mcp_wheel_support.py` independently. A valid candidate declaration can be supplied to each existing static preflight without importing the future backend; capture any tool invocation. In particular, update the positive `test_acceptance_inputs_predict_without_command_coordinator` fixture in `tests/test_host_acceptance_contracts.py` to the candidate declaration while preserving its alternate version and observation of command-free prediction. Exercise the former declaration separately as a rejected input in each validator; do not turn the positive fixture into a negative test. D/L retain prior deployment, canary and owned shutdown controls; B checks the exact archive and installed resource. | Each path accepts the same exact reviewed adapter declaration and predicts both canonical outputs without a metadata subprocess. Independently reject the former declaration, changed or extra backend keys, dependency pins, backend paths, and ambient or other unreviewed settings before `uv`; keep the current path/collision guards and artifact binding. A missing future adapter import cannot establish a preflight result. Check the bound wheel with the package-data member through the existing acceptance consumer: an embedded revision, including `unknown`, neither supplies nor overrides the independent binding. |
| Bounded, complete Git observation | B: start from a packageable known checkout. Use real Git for normal cases; use a fixture-owned Git executable adapter, delegating unaffected commands, to emit a large successful status, a status row followed by a nonzero exit, or an oversized `HEAD` reply ending in an otherwise valid full ID. Confirm each stimulus with the adapter's journal and terminal result; never overload the fixture itself. | Large complete nonempty status still yields `working-tree`, not an overflow error or a clean result. Nonzero status and overlong `HEAD` cannot turn retained bytes into provenance. Empty successful status yields clean only with complete output and settled lifecycle. Include an interrupted or incomplete collection control under the shared lifecycle rules, not as an ordinary unknown fallback. |
| Rebuildable sdist before origin transfer | B: build a real sdist with `uv build --sdist`, inspect its member list and run `uv build "$SDIST" --wheel` outside the checkout with local source/import fallback unavailable and all workspaces fixture-owned. TAR inspection and the existing frontends supply the invocation; do not depend on a P2 carrier. | Require the configured backend and its complete project-local closure in the sdist, a successful wheel build using those bytes and one valid versioned record. `unknown` is acceptable at this stage. An absent backend/dependency or failed archive rebuild violates P1 packaging compatibility, not P2 provenance transfer. |
| One wheel member and external scratch for both archive types | B: inspect the exact ZIP's member list. Independently exercise the real sdist and wheel backend entries with `TMPDIR` directly inside the source and through an external symlink to the same in-tree directory, for each format. Seed `tempfile.tempdir` with the unsafe location in a case before invoking the backend, without probing or allocating there in setup. Keep artifacts, frontend/cache work and observation logs outside the source; run the backend in bounded children with bytecode writes disabled. Arm the live oracle below before either builder. | Exactly one `footman/build-info.json` in the wheel. Neither build writes, creates, renames or removes anything under the watched source, including Hatchling's own transient `.tar.gz` and `.whl` files, whether or not a provenance record is produced. Both archive builds must actually reach their archive boundary; a clean final inventory proves only residue absence. Observe restoration of prior environment/cache and scratch cleanup after success, controlled failure and interruption; missing record or missing adapter at RED is not evidence of a scratch-location violation. |

**P1 live scratch oracle.** Use Linux inotify against the physical fixture source root and every existing real subdirectory, with the symlink target covered by these watches. Arm all watches and acknowledge readiness before launching the child. Monitor create, move, modify, close-write and delete events through child settlement and final queue drain. A newly created or moved-in directory is already a violation, even if any files inside disappear before inspection. Treat queue overflow, unexpected loss of a watch, observer error or unsettled child as failed observation, not a clean result. As an independent control, use separate fixture runs to exercise the existing pinned Hatchling wheel and sdist builders with their unguarded default temp selection, through the same bounded observer with outside output and the in-tree symlink `TMPDIR` (including a cached unsafe default). Require each control to reach archive creation and the watcher to detect the transient archive of the corresponding type with no in-tree archive left after settlement. This demonstrates the oracle can distinguish an adapter which guards only the provenance record. If necessary, first calibrate the watcher with a short-lived file through the same alias; that calibration alone does not prove either builder's archive path was reached. No privilege escalation or ambient `inotifywait` dependency: use the Linux interface with `OwnedDescriptor` and the existing `OwnedProcess` child boundary, with bounded teardown. Keep ordinary frontend packaging coverage separate so the scratch oracle does not confuse frontend temp work with writes by the adapter. The unchanged stock backend is the baseline at RED for the transient-archive violation, not a fake adapter. Observe actual builder events and successful artifact creation separately from any missing-record failure. If a candidate does not reach archive creation, report a blocked or failed build, not a passing scratch observation.

No RED production scaffolding: the existing frontends and real wheel archive are the public seam. Treat the provenance delivery in each source scenario as one complete-object observation. Record any extra integration suites required by the documented profile tooling, preserving their full contents.

- [x] 1.1 **SEAMS:** Deliver P1 reachability map. Exit only when the authorized profile is mapped to all three independent preflights, exact backend/dependency inputs for both deployment and launch copies are identified, and the live scratch oracle's prelaunch readiness and transient-write control have reachable invocation paths by inspection. Identify the independent Git/version oracles and the three validator boundaries.
- [x] 1.2 **RED:** Deliver P1 B/D and profile coverage with causal nonzero evidence for missing direct records and reviewed-profile compatibility, separating passing guard/cleanup controls.
- [x] 1.3 **GREEN:** Deliver the authorized backend profile and direct wheel data, with deployment documentation. Complete when B + D + L + A and delivery checks pass, including both fixture copy closures, individually reached build/install/interruption cases, and the direct/symlink live scratch cases for both archive types, the unsafe cached-temp variant, the observer controls and scoped restoration checks. Preserve delegated metadata/editable paths.
- [x] 1.4 **INTROSPECT:** Deliver P1 review of Git attribution, archive/installed binding, scratch ownership and acceptance guards; resolve findings with affected checks passing. Cover operation plus close failure, sole close failure, interruption, repeat and independent cleanup/handoff where applicable to new acquisitions.
- [x] 1.5 **VALIDATE:** Deliver current P1 evidence for direct clean, dirty and unknown wheels, the bounded Git cases, deployment, strict profile and shared checks. Independently rebuild a P1 sdist with no checkout access and verify its backend closure and versioned wheel record. Do not claim the default build retains a Git revision across sdist before P2.

## 2. P2 — Carry source fields through the sdist

**Boundary/outcome:** Build sdist with `uv build --sdist`, build its wheel without original checkout access, and verify the bare `uv build` pipeline as an integration control. Scope is the archive-origin transfer and backend inclusion in source artifacts, not CLI inspection. **Prerequisites:** P1's validated rebuildable sdist and working wheel record when Git cannot be observed. TAR member inspection, exact-wheel metadata and archive-only build invocation do not require the new carrier to exist. P2 changes origin transfer, not basic adapter availability in an extracted archive.

| Assertion | Already-working path and independent oracle | Distinguishing observation |
|---|---|---|
| Produce the archive carrier | B: run `uv build --sdist` on known clean and dirty Git fixtures; the existing sdist builder and TAR reads are enough. Derive commit/state from fixture setup. | The real archive contains the expected source fields, including the marker on dirty input. An absent carrier is observable without needing a new consumer. |
| Consume carried fields independently | B: supply a fixture-owned sdist with a known, canonical carrier member; construct it from an otherwise packageable P1 sdist by adding that input member in test setup if production does not yet produce one. Invoke `uv build "$SDIST" --wheel` without the original checkout. Get expected source fields from the fixture and version from wheel metadata. | The wheel preserves the fixture's commit and marker; a final `unknown` with a known input record isolates missing consumption. This input fixture is not evidence that the production sdist creates a carrier. |
| End-to-end known chain | B: use the real `uv build --sdist` output from known clean and dirty fixtures and build that archive from a neutral directory with the original checkout moved aside. | Read both real artifacts and retain the known fields, with the version originating in the wheel. An absent producer can mask this combined observation at RED; do not count it twice. Use the actual generated archive, not the authored consumer fixture, for final chain acceptance. |
| Unknown and default chain | B: build from non-Git source through an sdist; also run bare `uv build` on the known fixture. P1 already provides a Git-unavailable valid wheel, and ordinary sdist→wheel is a pre-existing frontend path. | Unknown originates as an explicit archive record, stays unknown without a marker; known provenance survives the default command. The sdist builds even away from the source because the adapter and dependencies are present. No unrelated enclosing checkout attribution. |
| One carrier when repackaging | B: use the independently authored carrier fixture in a disposable unpacked sdist root and invoke `uv build --sdist` there; repeat with the real producer's unpacked output before acceptance. Read a full TAR directory listing and the resulting wheel's ZIP directory separately. | Exactly one `_footman_build_source.json` per sdist and exactly one `footman/build-info.json` per wheel, with the expected source fields and the input carrier unchanged. A stock build that already preserves one valid member is a control; don't manufacture duplicate-name RED. |

No RED production scaffolding. Exercise current chain and archive inspection separately; don't claim two causal defects from the same failed prerequisite. Never require a future CLI command for wheel readback. Keep all archives and extracted working trees fixture-owned.

- [x] 2.1 **SEAMS:** Deliver the archive-hop reachability map, including independent member and wheel readback from the existing commands.
- [x] 2.2 **RED:** Deliver P2 coverage with exact causal failures for absent transfer and end-to-end provenance loss; separate path/tooling errors and existing unknown controls.
- [x] 2.3 **GREEN:** Deliver source-field transfer and packaging documentation. Complete when B + A, normal `uv build` and delivery checks pass without requiring Git at the archive consumer.
- [x] 2.4 **INTROSPECT:** Deliver review of archive inputs, Git/carry precedence, version origin, malformed-carrier treatment and scratch cleanup. Resolve findings with affected checks passing and required lifecycle branch coverage.
- [x] 2.5 **VALIDATE:** Deliver exact sdist/wheel readback with original checkout inaccessible and the same behavior through default build. Complete when B + A and shared checks pass.

## 3. P3 — Read provenance from the installed CLI

**Boundary/outcome:** Installed console and module entry points report known and unknown records, and distinguish absence in an old-style installation. Preserve explicit TOML startup; no repair or damaged-record tests until P4. **Prerequisites:** P1 supplies known and unknown wheels, P2 supplies the archive-built wheel, and both existing installed entry points reach real startup parsing. For the absent-record scenario remove the resource from a disposable noneditable installation, not from product code or the wheel used by other tests.

| Assertion | Already-working path and independent oracle | Distinguishing observation |
|---|---|---|
| Report selected record | C: invoke each real installed entry point with `--build-info`, no TOML, `PYTHONPATH` unset, outside/moving away its source, including different cwd Git state. Obtain expected JSON from the exact wheel rather than the CLI. Use known and `unknown` record cases. | Success and matching JSON even for `unknown`, without checkout, config or listener. Argument rejection is missing public inspection; it cannot prove an internal reader defect. |
| Report missing record and preserve launch | C: run installed CLI on the case-owned package whose resource was removed; require provenance-specific error rather than usage rejection; check conflicting arguments. L keeps its valid explicit launcher and separate shutdown observations. | Nonzero, stderr diagnostic, no stdout or fallback. Usage rejection is not correct absent-record behavior. Normal launch and conflicting-argument refusal that already holds are controls. |

No RED production scaffolding. For no-side-effect checks use bounded fixture-owned external boundaries, not replacements of CLI internals. Do not infer damaged-record behavior from failure to parse the flag.

- [x] 3.1 **SEAMS:** Deliver P3 reachability map separating valid known, valid unknown and missing-resource transcripts.
- [x] 3.2 **RED:** Deliver C coverage and causal evidence for inspection and absence diagnostics, separate from parser and launcher controls.
- [x] 3.3 **GREEN:** Deliver CLI mode and guide example. Complete when C + B + D + L and delivery checks pass with no Git/config/server dependency.
- [x] 3.4 **INTROSPECT:** Deliver CLI origin, ownership and argument-routing review; resolve findings and meet affected checks and lifecycle branch coverage.
- [x] 3.5 **VALIDATE:** Deliver the full installed tracer through P2's archive-built wheel, separate unknown and absent cases, and current C + B + D + L and shared results.

## 4. P4 — Refuse damaged installed records

**Boundary/outcome:** Real inspection of a damaged installation refuses provenance without partial output or substitution. **Prerequisites:** P3 supplies the callable CLI and independent valid/missing controls; P1/P2 supply the record layout. Use fixture-owned installations, mutate only the installed resource for the case and do not require another user's privileges.

| Assertion | Already-working path and independent oracle | Distinguishing observation |
|---|---|---|
| Bad content | C: from a usable install, separately replace the record with malformed JSON, wrong object/field shapes, invalid commit/marker combinations or missing required values. Use valid `unknown` as a passing control. | Require nonzero, provenance-specific stderr and no stdout/fallback. An invalid value printed or an uncontrolled exception violates the contract. Previously correct cases are controls. |
| Cannot read present resource | C: replace fixture resource with a directory at the same path; establish it is present and unusable without relying on chmod behavior under elevated privileges. | Same refusal without Git/config/listener access. Distinguish from absent record and invalid JSON. |

No RED scaffolding or manufactured regression. If P3 already refuses any case correctly, keep that evidence and do not change code merely to show a failure.

- [x] 4.1 **SEAMS:** Deliver P4 reachability map with separate content and read-failure observations at the working CLI.
- [x] 4.2 **RED:** Deliver C damage coverage, causal evidence where behavior is missing and separate passing controls.
- [x] 4.3 **GREEN:** Deliver any remaining failure handling; complete when C + D + L and delivery checks pass, without unnecessary changes if all controls already passed.
- [x] 4.4 **INTROSPECT:** Deliver failure-precedence, ownership and valid/unknown behavior review; resolve findings and pass affected checks including lifecycle cases for new ownership branches.
- [x] 4.5 **VALIDATE:** Deliver final evidence with C + D + L and shared checks passing; retain current applicable evidence for P1/P2 profile and package checks or rerun if affected.

## Remaining blockers and workflow follow-up

- **Implementation:** No planning decision blocks P1 now that the operator has authorized the exact adapter profile through the `privileged-test-dispatch` delta. P2–P4 remain gated by the validated prerequisites in the phase map. Update all three validators with the backend in P1; do not weaken the profile or use a temporary bypass.
- **Environment:** If required tooling or the approved wheelhouse cannot be provisioned, block only the first gate that needs it and report the exact missing capability and command. No authorized guest connection is required here.
- **Baseline spec sync only:** The baseline `host-deployment` capability is still in `add-host-deployment-scripts`. When authorized to sync it, the operator or designated OpenSpec agent must ensure its main spec is present at `openspec/specs/host-deployment/spec.md` before syncing this delta. Do not create a partial main capability first. Task 5.6 remains separately pending there.

## Workflow follow-up — reconcile the transport and provenance syncs

This is a mandatory pre-sync/archival check for `privileged-test-dispatch`, not an implementation task. The [surviving-capability contract](design.md#overlapping-capability-deltas) governs both orders. Before syncing either change, the authorized sync agent resolves the live main spec and the other change's current delta/status and checks the exact backend clauses against this change's approved scenario. Do not apply either stale delta verbatim. Reconciliation edits only the relevant scenario, preserves the full requirement being added or modified, and requires authorization for any edit outside the current change. If that authority or a unique current target is missing, stop the affected sync/archive; do not edit the main spec by workaround.

| Order | Required pre-sync reconciliation | Check after sync |
|---|---|---|
| Provenance → HTTP | Sync the authorized profile on the existing requirement while it still exists. Before the HTTP sync, update its pending `ADDED` HTTP requirement to carry the exact adapter clauses instead of the old profile. Keep its existing removals and all other HTTP content. | After provenance, the existing requirement has the exact adapter profile. After HTTP, that profile is on the HTTP requirement and both retired stdio requirements are absent. |
| HTTP → provenance | Before HTTP sync, reconcile the replacement HTTP scenario with the approved adapter clauses even if provenance is not yet synced, and keep its removals. Before later provenance sync, rebase its full `MODIFIED` block onto the live `Executable HTTP protocol verification` requirement; use the live HTTP block as the base and carry over only the authorized scenario changes. Remove the stale `MODIFIED` block targeting `Owned test-client stdio transport`. If the live HTTP scenario already contains the complete authorized profile, treat this slice as already synced; leave the main content unchanged. | After HTTP and after provenance, the adapter profile remains on the HTTP requirement. The `Owned test-client stdio transport` and `Server inherited-stream ownership` requirements are absent; the generic owned child stdin foundation is unchanged. |

Validate each reconciled change (`openspec validate <change> --strict`) before writing main specs. After sync, run `openspec validate --specs --strict`, then compare the full surviving HTTP block against the reconciled delta: one current predictive-build scenario with the exact adapter profile; all unrelated HTTP scenarios unchanged; neither retired requirement restored; generic owned child stdin contract intact. Compare the exact profile clauses against all three validators' shared acceptance contract, not only the name of the backend. Recheck immediately before archival if the other change's sync state changed. Preserve historical archived artifacts; never rewrite an archive to repair live requirements.
