# Execution plan

- **End-to-end tracer:** deploy a disposable checkout containing an unstaged packaged marker, launch that exact installation with disposable TOML, and discover the tool through real MCP HTTP `tools/list` without dispatching it. P1 supplies the installation, P3 supplies the launch and closes the local tracer; P4–P5 extend discovery to Pi. Do not author a later slice's assertions early.

EPHEMERAL_DIR: `/tmp/gorshochek/ephemeral/footman.git`

## Authority, scope, and storage

The [host-deployment delta](specs/host-deployment/spec.md) defines required behavior; [design.md](design.md#public-interfaces) defines caller interfaces, decisions, and non-goals. Operator approvals are working-tree input and Pi in a guest reaching the host. Observed existing capabilities are Hatchling packaging and the installed entry point, explicit TOML, IPv4 loopback HTTP and SDK discovery, and Pi's documented URL configuration and project skill loader. Neither script nor guest guide is assumed present. The earlier manual smoke is history, not evidence for this change or formal P5 acceptance. No implementation tasks were complete when this plan was written. Do not change dispatch, bind policy, Git state, or operator settings; do not invoke the tool in these checks.

- **Repository:** maintainable contracts, implementation, reusable tests and fixtures, and reproducible check commands.
- **EPHEMERAL_DIR:** nonsecret research notes, environment observations, run evidence, logs, counts, and inventories, organized as `<change>/<phase>/<stage>/<run>/` within the directory. Allocate a fresh run directory per attempt. Promote only enduring conclusions; never require a previous run's files to execute the plan.

## Dependencies and acceptance map

| Phase | Earlier validated deliverable consumed | Outcome / seam / deciding assertion | Final check |
|---|---|---|---|
| P1 | None | Deploy CLI returns an isolated wheel installation containing the on-disk marker | D |
| P2 | P1: working build/install pipeline | Deploy CLI preserves prior installs and reports and cleans controlled failures | D |
| P3 | P2: usable deployment including its failure contract | Start CLI selects the installed service/TOML; real loopback discovery and shutdown | L |
| P4 | P3: installed server discoverable over HTTP | Published Pi example discovers the existing tool against that server | C |
| P5 | P4: published, working guest guide | Pi loads the project skill and the pointer leads to that guide | K; H for live guest acceptance |

## Stage protocol (applies to every phase)

1. **SEAMS:** Write no implementation or tests. Record the caller, public entry point, inputs, outputs, refusal and prohibited effects, ownership/lifetime, the real invocation and independent oracle. Walk each row below from invocation to observation by inspection; establish that prerequisites are accessible and distinguish them from behavior under test. Justify any boundary fixture and give it an explicit teardown. Exit only when every observation is reachable, with decisions within authority. Do not claim an observed failure here.
2. **RED:** Write only current-slice behavior tests and minimal invocation scaffolding if required. Keep internal paths real; no internal mocks. For each independently missing obligation, record an actual nonzero run whose output links the observed violation to the intended cause. Separate masked assertions into distinct runs. A missing symbol/path alone proves only an explicit shape assertion, never an independent behavioral failure. Run baseline controls against real existing capabilities and record behavior already present, not manufactured RED. Exit with a mapping of obligation → command/run → reached observation and cause, or applicable existing-behavior evidence.
3. **GREEN:** Implement the minimum general solution. Run the phase command and prior affected regressions; explain generalization beyond fixture values. A delivered GREEN candidate must meet G. Exit only when required behavior and regressions pass without weakening a check.
4. **INTROSPECT:** Audit compliance, oracle independence, complexity, ownership, errors, cleanup, and regressions. Record findings and dispositions. Refactor only while green; repeat affected checks and meet G for the delivered candidate. Do not invent refactoring when none is needed. Fix current requirements in this cycle; separate new behavior.
5. **VALIDATE:** Apply the phase checks and G plus strict change validation and diff checks on the final candidate. Reuse results only if the checked code/tests/configuration and relevant environment are still applicable; rerun affected checks after a change. Capture exact commands, checked revision and local changes, environment, raw statuses, reported counts, warnings, limitations, and complete stdout/stderr. No nonzero, skip, xfail, xpass, hidden warning, or unrun requirement counts as a pass. Mark only verified tasks complete, refresh OpenSpec apply instructions, and only then author RED for the next phase.

**Freeze and decision authority.** Freeze public promises, requirements, constraints and failure criteria at RED exit, not implementation or test mechanics. Change phase-owned means autonomously only within existing approvals and guarantees. For a changed oracle name the original violation and demonstrate it remains distinguishable; reject a weaker oracle. For a changed obligation identify its source and owner. Reopen only explicitly delegated decisions within that delegation; otherwise obtain approval for new public promises, policy shifts or operator-owned choices. If authority is unclear, stop the affected work and ask specifically. Record the change, reason and authority, and repeat invalidated gates; approval does not prove correctness.

**Recovery.** Route only the affected slice to the earliest unsupported gate. Unreachable or nondiscriminating observation → SEAMS; provide missing behavioral prerequisites in an earlier validated slice, never RED scaffolding. Sound seam but missing causal evidence → RED. Implementation failure with sound evidence → GREEN. Review-only finding → INTROSPECT. Authorized obligation change → SEAMS then affected RED; old evidence does not prove the revised obligation. Missing validation prerequisite with earlier exits still sound → remain blocked at VALIDATE, restore access and rerun. Repeat invalidated downstream checks; never restart unaffected gates or move forward on an unsupported exit.

**RED records.** Keep every attempt separately with exact invocation, full output, actual exit status, obligation, reached observation, and explanation. Keep incidental, blocked, and masked results as history only. On re-entry repeat affected obligations; reuse unaffected evidence only with a rationale covering scenario, invocation, observation and cause. Never replace working code with a stub to produce failure. Coverage is named behavior, not pinned counts or frozen inventories.

## Shared verification commands

Run from repository root. Dedicated test modules below are planned deliverables, not existing files. Each targeted command may be narrowed for a separate RED obligation, with exact selection recorded; never narrow G.

```sh
# D — deployment slice (module grows in P2)
.venv/bin/python -m pytest -q tests/test_host_deployment.py
# L — launcher and existing HTTP regression
.venv/bin/python -m pytest -q tests/test_host_launch.py tests/test_mcp_http.py
# C — documented Pi connection example
.venv/bin/python -m pytest -q tests/test_pi_footman_guide.py
# K — skill pointer and discovery, plus the guide regression
.venv/bin/python -m pytest -q tests/test_pi_footman_skill.py tests/test_pi_footman_guide.py
# Final candidate, per docs/testing.md and docs/python-checks.md
scripts/check-green
openspec validate add-host-deployment-scripts --strict
git diff --check
```

Follow [testing.md](../../../docs/testing.md) and [python-checks.md](../../../docs/python-checks.md) for prerequisites, formatting as a separate write step before G, and any applicable build/help/install checks. Keep G's complete combined log, start/end command/status/cleanup records, and overall status. Do not use fix/scope flags, suppress warnings, or bypass the test plugin. Keep reusable Pi assertions independent of an installed Pi binary in G: verify JSON, links and skill metadata there; use real Pi in C/K acceptance separately. Similarly, do not assume public network access in G: use approved local build/dependency inputs for reusable wheel checks. Any required real check that cannot execute blocks only the gate that needs it.

## 1. P1 — Deploy one working-tree installation

**Boundary/scope:** deployment CLI success, isolation, no service startup; P2 owns controlled failure cleanup. **Prerequisites:** existing packaging metadata, Python/venv/pip and wheel dependencies. Use disposable source copied from the checkout, no index mutations. Prepare build dependency inputs outside the source under test; verify packaging independently with the existing backend before diagnosing a wrapper failure.

| Obligation | Invocation and already-working prerequisite | Oracle / violation at RED |
|---|---|---|
| On-disk wheel selection and output | Run the CLI by absolute path from another cwd; source fixture has a unique unstaged marker in packaged code, and a writable spaced temp root. Existing build backend and isolated installer can package it in a direct control. | After deployment, change the disposable source marker to a different value (or move the source tree). From outside the checkout with `PYTHONPATH` unset, use `DEPLOYMENT_DIR/venv/bin/python` to import the marked module. Require the original independently chosen marker and a resolved module path inside that venv's site-packages. Check one absolute path on stdout and the selected entry point under it. An editable install, Git/ambient source, missing usable wheel, or extra stdout violates the contract. Use a fresh disposable source copy or restore the original marker before the two-deployment isolation scenario. |
| Fresh isolation and no startup | Same real invocation twice; each successful fixture installation is observable through existing filesystem/venv tooling. | Verify distinct roots, prior installed bytes remain identical and a packaged entry-point side-effect canary is never triggered. Evaluate these assertions only after a successful install. An invocation stub cannot prove either; record the absence of the required successful path at RED and exercise these success invariants once reachable, not as independent baseline failures. |

RED may add only an executable shell entry that fails explicitly without installing, to evaluate the missing end-to-end success contract; baseline build control must succeed. It supplies no install capability. Keep fixture packages and roots owned by the test workspace; no ambient install or MCP invocation.

- [x] 1.1 SEAMS: record the real wheel/marker and isolation oracle, including dependency availability; complete when the direct-control invocation and observation path are established by inspection.
- [x] 1.2 RED: add the deployment success contract and run D; complete with causal evidence of no installed wheel from the CLI and no claim for masked checks.
- [x] 1.3 GREEN: deliver the working-tree deploy CLI and host deployment documentation; complete when D proves the original marker imports from venv site-packages after source mutation or relocation, with success output, independent installs and no startup.
- [x] 1.4 INTROSPECT: audit checkout/cwd resolution, wheel identity and isolation; complete when findings are resolved and affected D/G checks pass.
- [x] 1.5 VALIDATE: accept the deploy tracer leg; complete with D and the shared final checks applicable to P1.

## 2. P2 — Contain failed and interrupted deployment

**Boundary/scope:** deployed directory ownership and failure reporting inside the same CLI; no launch or guest work. **Prerequisite:** P1 pipeline reaches real wheel build and installation. Use failures at packaging inputs, not internal doubles. Build failure uses disposable invalid metadata; install failure uses a valid wheel whose declared dependency cannot resolve under a fixture-local no-index resolver. For interruption, use a disposable build hook that signals entry by writing a marker and blocks on a fixture-controlled barrier. It is a boundary workload, not a mock for lifecycle; own its continuation and settle it before deleting fixtures.

| Obligation | Invocation and prerequisite | Oracle / violation at RED |
|---|---|---|
| Build and install failure (separate runs) | P1 real CLI and backend; independently verify malformed metadata cannot build and the valid install-negative wheel can be built. | Verify stage-specific diagnostic, actual nonzero, no success path, no service startup, failed temp root absent and a pre-existing sibling unchanged. Intended missing behavior is any false success or leaked current root; already-correct effects are baseline controls. |
| Controlled interruption | P1 reaches the blocking build fixture; wait on its marker, signal the foreground deployment job as in operator use, then observe its termination with a bounded wait. | Verify interruption is nonzero, no success path, workspace ownership matches above, and fixture child settles. Intended violation is remaining run state or false success. No arbitrary sleeps as reachability proof. |

- [x] 2.1 SEAMS: establish stage-specific failure controls, signal delivery and teardown boundaries by inspection; complete when each observation uses the P1 pipeline and a separate existing sibling oracle.
- [x] 2.2 RED: add and separately exercise the failure/interrupt scenarios in D; complete with causal records for missing behavior and already-correct controls.
- [x] 2.3 GREEN: deliver scoped failure cleanup and operator retention guidance; complete when D demonstrates the exit/output/ownership contract in every scenario.
- [x] 2.4 INTROSPECT: audit ordinary and interrupted cleanup, independent release and preservation of earlier installations; complete when findings and affected D/G checks are settled.
- [x] 2.5 VALIDATE: accept deployment failure handling; complete with D and applicable shared final checks.

## 3. P3 — Launch the installed service in the foreground

**Boundary/scope:** launch CLI through HTTP discovery and stop; no Pi configuration. **Prerequisites:** P2's installed console entry point, existing valid-config fixtures, SDK HTTP discovery, and loopback access. Use service-owned TOML validation, disposable paths and a test-owned process through repository lifecycle helpers. No Docker/tool execution needed.

| Obligation | Invocation and prerequisite | Oracle / violation at RED |
|---|---|---|
| Selected deployment, TOML, foreground stop | Use the P2 deploy CLI to install a disposable checkout whose tool description contains a unique fixture marker chosen by the test before the build. Run the launcher with that deployment and a valid fixture TOML naming an independently selected loopback port. Direct invocation of the marked installation is the control, using the existing SDK `initialize`/`list_tools`. | Require the exact tool name and independently chosen description marker at that port, the process still in the foreground before shutdown, and the listener gone after controlled stop. The port proves TOML selection; the description marker distinguishes the selected installation from an ambient Footman returning the same tool name. Missing service, absent marker, wrong port or abandoned process violate the seam. |
| Invalid inputs and service failure | Run launcher separately with missing installed executable (PATH canary in a fixture), missing TOML, and rejected TOML. Existing installed service supplies the direct rejection status/diagnostic for the last case. | Require nonzero with input-specific diagnostics, no PATH canary, no service readiness or writes to TOML; invalid TOML must reach real validation and preserve its exit status/streams. Generic missing-launch failure does not cover these obligations. |

RED may use a diagnostic-only launcher for the positive boundary. Missing/invalid inputs not reaching the relevant observation are masked, not additional RED; if necessary use minimal boundary forwarding to the real existing executable as scaffolding, not a simulated listener or validator. Direct service controls distinguish the missing wrapper from service failures. Test any independently missing forwarding/selection behavior separately; do not manufacture failure by disabling a behavior that already works.

- [x] 3.1 SEAMS: trace selected executable and direct SDK oracle; complete when valid and invalid TOML, foreground signal and no-fallback observations have independent controls.
- [x] 3.2 RED: add L launcher obligations; complete with causal failure records and separate direct-service controls.
- [x] 3.3 GREEN: deliver launcher and start/stop/rollback docs; complete when L verifies status, streams, no fallback, the selected installation's description marker at the configured port, and foreground shutdown.
- [x] 3.4 INTROSPECT: audit exec, signal and teardown paths, path quoting and diagnostic preservation; complete when affected L/G checks pass and findings are resolved.
- [x] 3.5 VALIDATE: close the local end-to-end tracer; complete with D, L and applicable shared final checks.

## 4. P4 — Publish and exercise the Pi guest guide

**Boundary/scope:** copyable configuration and discovery in `docs/mcp.md`; skill comes in P5. **Prerequisites:** P3 listener and existing real Pi CLI. Use isolated Pi user state and a disposable checkout or neutral cwd; no live user config edits. Use the documented guest example unchanged for static assertions; for local runtime acceptance substitute only the URL to the P3 listener. Write the example into the isolated agent directory's `mcp.json` and run `PI_CODING_AGENT_DIR="$pi_profile" pi mcp list` from a neutral directory with no project MCP settings. Existing Pi CLI semantics supply the reference, not a mock.

| Obligation | Invocation and prerequisite | Oracle / violation at RED |
|---|---|---|
| Discover from the guide | Extract the guest JSON example and follow its discovery steps. A known-good independent config against the P3 service confirms Pi already lists the tool. | Decode URL/type and configuration location; with controlled local URL, `pi mcp list` must exit zero and list the exact existing tool. Missing or unusable documented config is meaningful RED for the documentation boundary; do not synthesize a replacement snippet when exercising it. |
| Preserve route boundary | Read the marked guest section and compare to observed loopback address from P3 and the approved guest example. | Host listener, guest route prerequisite, and no tool call are distinct; no instruction broadens binding or overwrites existing settings. Missing safety/prerequisite instructions violate the guide contract. |

- [ ] 4.1 SEAMS: record guide extraction, isolated Pi configuration and known-good control; complete when the existing Pi and listener can supply the discovery oracle.
- [ ] 4.2 RED: add C guide assertions; complete with missing-content evidence from the actual docs, not a fabricated config failure.
- [ ] 4.3 GREEN: deliver the guest guide; complete when C passes and `pi mcp list` against the local tracer succeeds using the extracted example with only the endpoint substituted.
- [ ] 4.4 INTROSPECT: audit the boundary and role of timeout, logs and existing container guidance; complete when findings and affected C/G checks are settled.
- [ ] 4.5 VALIDATE: accept the guide locally; complete with C, real Pi discovery, and applicable shared final checks. Live route acceptance is H, not an implied result of local substitution.

## 5. P5 — Make the guide discoverable as a Pi skill

**Boundary/scope:** project skill lookup and pointer; no new config, permissions or tool behavior. **Prerequisites:** P4 guide exists and P4 verified its example; existing Pi project skill discovery is the caller. Use isolated trusted fixture workspace for runtime checks; do not grant trust to unrelated repos. Start `PI_CODING_AGENT_DIR="$pi_profile" pi` interactively from the isolated project and inspect `/skill:` completion for `footman-mcp` without submitting a model prompt. A known-good fixture project skill establishes the loader control. Do not use `--skill` to force loading; that would bypass the discovery being checked.

| Obligation | Invocation and prerequisite | Oracle / violation at RED |
|---|---|---|
| Discover and follow skill | Inspect the project skill file and load project skills in real Pi under the isolated workspace; use P4's existing guide/section as link target. | Exact `footman-mcp` entry is visible; its pointer resolves under the checkout to the P4 guest guide. Absence from a functioning catalog proves missing discovery, while a missing file alone establishes only the artifact obligation. No duplicate config or automatic calls. |

- [ ] 5.1 SEAMS: pin the actual Pi catalog observation and link resolution with the known-good control; complete when both prerequisites are available and no model inference is required.
- [ ] 5.2 RED: add K assertions and check catalog independently; complete with causal missing-skill evidence, retaining masked link checks as such until the pointer exists.
- [ ] 5.3 GREEN: deliver the skill; complete when K and the real catalog show the skill and the guide pointer resolves.
- [ ] 5.4 INTROSPECT: audit discoverability and avoid duplicated settings or authorization; complete when affected K/G checks pass and findings are resolved.
- [ ] 5.5 VALIDATE: accept all local deliverables; complete with D, L, C, K, real Pi checks and shared final checks on the final candidate. H is a separate runtime acceptance gate and does not block these checks.
- [ ] 5.6 VALIDATE (H): accept guest-to-host discovery only with evidence from an authorized pair; complete when the procedure below observes the exact tool without invoking it and independently confirms host service shutdown.

## Remaining blocker: live guest route (5.6 only)

Current access to an authorized host/guest pair and its trusted route is not established by repository inspection or historical smoke. Earliest resolution: when P3 provides the launcher and P4 the guide; run H on the final candidate after 5.5. The implementation agent should use an already-authorized pair if available. Otherwise the operator supplies access or runs H: on the host under the ordinary authorized service account (no elevation), from the checked candidate run `deployment=$(scripts/deploy-footman)` and `scripts/start-footman "$deployment" "$config"` with an authorized operator TOML whose port matches the trusted route. In the guest, put only the guide's server entry in an isolated profile's `mcp.json`, pointing at the existing trusted endpoint; from a neutral directory run `PI_CODING_AGENT_DIR="$pi_profile" pi mcp list`. Do not invoke the tool. Stop the host foreground service with Ctrl-C and verify its listener is gone before removing the deployment. Provide nonsecret revision, URL/port, discovery command/output/status, and separate shutdown observation. Do not change bind/listener exposure, credentials, or a live Pi profile. If access is unavailable, keep 5.6 open and report the limitation; never count it as a pass or formal host HTTP acceptance. No other planning blocker identified.
