# Privileged test dispatch delta

## REMOVED Requirements

### Requirement: Owned test-client stdio transport
**Reason**: The service no longer exposes an MCP stdio transport.
**Migration**: Use `Executable HTTP protocol verification`, which carries forward applicable harness, provenance, diagnostics and lifecycle scenarios. Retire only stdio MCP framing and adapter-specific stdin scenarios; the generic owned child stdin foundation is unchanged.

### Requirement: Server inherited-stream ownership
**Reason**: The server no longer uses inherited streams for MCP framing or SDK stdio facades.
**Migration**: Carry MCP traffic only over HTTP. Existing process and stream ownership rules still apply to diagnostics and any inherited streams.

## MODIFIED Requirements

### Requirement: Operator configuration
TOML v1 SHALL be validated once before bind and SHALL define repository, launch argv template, required `image_id`, user, command argv, snapshot destination, cwd, snapshot storage, output template, positive bounded `timeout_seconds`/`cleanup_grace_seconds`, required `port` and optional `admission_timeout_seconds` (see Serial dispatch admission). Static errors SHALL prevent startup. Requests SHALL NOT override command or environment. TOML edits SHALL take effect only after restart.

#### Scenario: Startup port schema
- **WHEN** the dispatcher validates the operator's TOML at startup
- **THEN** it requires schema version 1, rejects static field, value and path errors (including unknown fields), and enforces the Required TOML port scenario before binding

#### Scenario: Invalid configuration
- **WHEN** configuration contains an empty command, unknown field or working directory outside the snapshot
- **THEN** the server exits nonzero before serving any request, reports the validation error on stderr, and creates no run output directory or snapshot and starts no container or configured command

#### Scenario: Missing configuration file
- **WHEN** the server starts with a configuration path that does not exist
- **THEN** it exits nonzero with empty stdout and a nonempty stderr diagnostic identifying the configuration-load failure, without serving requests or creating run resources

#### Scenario: Runtime-only validation failure
- **WHEN** valid startup configuration later encounters an output/snapshot reservation collision, a disappeared path, a failed container identity/running-state check or failed snapshot transfer
- **THEN** the affected request fails with an unsuccessful tool result and applicable cleanup, rather than being treated as a startup configuration error

#### Scenario: Configured command
- **WHEN** the server starts with a valid configured executable and argument array, such as Cargo, a Gradle wrapper or npm
- **THEN** requests execute that argv without tool-specific restrictions or argument rewriting

#### Scenario: Configuration edited after startup
- **WHEN** the TOML file changes after successful server startup
- **THEN** later requests use the original validated configuration and effective identity without reloading the file

#### Scenario: Configuration applied after restart
- **WHEN** the server restarts after the TOML file changes
- **THEN** it loads and validates the new file once, uses it if valid, and refuses startup if invalid

### Requirement: MCP-only dispatch interface
The dispatcher SHALL expose `run_privileged_command` with only an optional string `phase` label over MCP Streamable HTTP only. Configuration SHALL remain operator-controlled. Agents SHALL receive no Docker socket, direct command-execution CLI or general-purpose host command interface.

#### Scenario: Unexpected tool argument
- **WHEN** an MCP client supplies command arguments, paths or any field other than `phase`
- **THEN** the tool rejects the request before snapshot capture or container execution

#### Scenario: Server startup
- **WHEN** an operator runs `footman --config <config.toml>` with valid operator TOML
- **THEN** it serves the tool using that fixed configuration over MCP Streamable HTTP and does not serve stdio MCP

### Requirement: Optional phase label
The MCP tool SHALL accept an optional phase string fully matching `[a-zA-Z0-9_-]{3,20}`, with no predefined phase values. A label SHALL be required when `output_dir` contains `{phase}`. Invalid or missing required labels SHALL fail before output reservation, progress, snapshot capture or launch. The label SHALL affect output organization only and SHALL NOT select or modify commands.

#### Scenario: Phase in output template
- **WHEN** the template contains `{phase}` and the request supplies `review_2`
- **THEN** the output path includes that safe component and the configured command remains unchanged

#### Scenario: Invalid or absent phase
- **WHEN** the label contains characters outside the allowed ASCII set, is shorter than three or longer than twenty characters, or is absent while required by the template
- **THEN** the request fails before output reservation, progress or execution

#### Scenario: Inclusive phase length limits
- **WHEN** a request supplies a label of exactly three or exactly twenty allowed characters
- **THEN** the label is accepted without truncation or normalization

### Requirement: Constrained launch template
Startup SHALL validate `docker run --detach=true --pull=never [OPTION ...] -- {image_id} [COMMAND_ARG ...]`. Options SHALL be `--name=value`, split at the first `=`, with nonempty names and no further `detach` or `pull`. The sole placeholder SHALL be standalone `{image_id}` at the image operand immediately after the delimiter. Command arguments SHALL be literal and placeholder-free. Startup SHALL reject invalid shapes, placeholders and reserved-label sources.

#### Scenario: Constrained image operand
- **WHEN** launch argv is `docker run --detach=true --pull=never --privileged=true -- {image_id} sleep infinity`
- **THEN** startup accepts its shape, launch substitutes the configured ID for the image operand, and Footman inserts exactly one `--label=io.footman.resource-owner=<composite-id>` argument immediately before `--`, preserving the original options and command arguments verbatim and in order

#### Scenario: Missing or conflicting pull policy
- **WHEN** a template omits the fixed `--pull=never` prefix element, replaces it with `--pull=always` or `--pull=missing`, or adds another pull option (including another `--pull=never`)
- **THEN** startup rejects it with a diagnostic and no run-resource side effects

#### Scenario: Invalid launch shape
- **WHEN** launch argv uses a wrapper, alternate executable, Docker global options, short/bare flags, separate option values, an additional detach option, a missing options delimiter or an unrelated image before `{image_id}`
- **THEN** startup fails with a validation diagnostic before serving requests or creating run output, snapshots, containers or configured-command processes

#### Scenario: Invalid launch placeholder
- **WHEN** launch argv omits `{image_id}`, repeats or embeds it, places it anywhere except the image operand, or contains an unknown placeholder, including any `{snapshot_path}` occurrence even alongside `{image_id}`
- **THEN** startup rejects configuration before creating run resources

#### Scenario: Launch arguments
- **WHEN** a validated template is expanded for a request
- **THEN** configured `image_id` is substituted literally, the Footman-owned label carries the same composite ID as the external snapshot metadata, and the launch argv does not receive the host snapshot path

#### Scenario: Reserved ownership label is not operator-controlled
- **WHEN** the operator supplies `--label` with the reserved `io.footman.resource-owner` key (with or without a label value), or supplies `--label-file`
- **THEN** startup rejects configuration before serving requests or creating run resources; ordinary operator-owned `--label` keys remain allowed

## ADDED Requirements

### Requirement: Host-loopback HTTP endpoint
Footman SHALL listen only on host IPv4 loopback at the port configured in the operator-owned TOML. It SHALL NOT require application authentication or validate `Host` or `Origin`. Failure to bind SHALL fail startup without changing transport, address, or port.

```mermaid
flowchart LR
    subgraph Agent[Agent container]
        Client[MCP client]
    end
    subgraph Host[Docker host]
        Footman[Footman on 127.0.0.1:port]
        Config[Operator configuration]
        Docker[Host Docker daemon]
        subgraph Test[Separate test container]
            Command[Configured test command]
        end
    end
    Client -->|Streamable HTTP at /mcp| Footman
    Config -->|Selects image and command| Footman
    Footman -->|Launch, execute, remove| Docker
    Docker -->|Manages| Command
```

#### Scenario: Required TOML port
- **WHEN** the operator starts Footman with `--config <config.toml>`
- **THEN** the top-level `port` must be a TOML integer from 1 to 65535. Missing or invalid values fail before binding. There is no default or override; `--port` is rejected, and changing the file takes effect only after restart.

#### Scenario: Loopback reachability
- **WHEN** an MCP client with access to host loopback connects to the configured endpoint without credentials
- **THEN** it can initialize an MCP session and call the configured tool, and the service has no non-loopback listener

#### Scenario: Endpoint unavailable at startup
- **WHEN** Footman cannot bind the selected loopback endpoint
- **THEN** startup fails with a diagnostic and no alternative listener or transport is started

### Requirement: Executable HTTP protocol verification
Protocol verification SHALL use a real MCP SDK client session over HTTP to the actual launched executable in both development and installed-wheel contexts. The test harness SHALL preserve executable provenance, separate diagnostics, bounded teardown and sole lifecycle authority over the server child.

#### Scenario: Isolated host test support
- **WHEN** host acceptance copies test support into its external workspace
- **THEN** it includes the HTTP test client and its declared transitive support closure alongside tests/__init__.py and tests/green_skip_policy.py, attributes all copied files through source/support identity checks, and uses the installed wheel's OwnedProcess without checkout imports or an alternate subprocess owner

#### Scenario: Attributed server process
- **WHEN** development or isolated-wheel tests launch the server
- **THEN** they use the explicit absolute interpreter and tests/mcp_server_child.py bootstrap argv defined in the design, dispatching the public module in development or the exact installed venv console script for wheel/host verification in the same child, never a PATH-resolved ambient footman or another subprocess
- **WHEN** the bootstrap validates service provenance before serving requests
- **THEN** canonical Footman-package source paths and file digests, including required footman/startup/process/__main__ entries, match the intended checked checkout or installed wheel, installed-script identity is checked where applicable, explicit child environments exclude inherited import redirection, and missing/mismatched provenance fails without production API additions or stdout metadata; checking only parent imports is insufficient

#### Scenario: Canonical lifecycle argv variants
- **WHEN** ordinary direct development, isolated exact-wheel or real-host acceptance dispatching legs launch the service
- **THEN** the canonical argv omits --lifecycle; the wheel form is `[venv_python, "-P", copied_tests_mcp_server_child, "--expected-origin", expected_manifest, "--entrypoint", absolute_venv_footman_script, "--", "--config", absolute_config]`; the selected endpoint comes from that TOML, not argv.
- **WHEN** nested relocated acceptance launches the service
- **THEN** it requires the wheel form with exactly `--lifecycle <absolute_lifecycle_input>` inserted immediately before --; omission, duplication, wrong placement, use in ordinary direct dispatching legs or forwarding to production fails exact-argv controls; Phase-9 bootstrap lifecycle contract tests explicitly require the lifecycle-enabled wheel variant, including non-dispatching validation/publication-fault launches using Phase-9-owned disposable wheel/install fixtures without future Phase-10 dependencies
- **WHEN** the production entrypoint receives --lifecycle or another unknown option
- **THEN** it rejects the option without dispatch or a public lifecycle capability; --lifecycle is the bootstrap's only lifecycle-specific option, not a production startup flag

#### Scenario: Phase-9-owned isolated-wheel contracts
- **WHEN** Phase 9 records RED and delivers its bootstrap/protocol contracts
- **THEN** tests/mcp_wheel_support.py::build_and_install_contract_wheel owns a bare uv build from a recorded matching-input disposable repository root, successful output-path/independent SHA-256/input-stability binding, fresh external venv/noneditable exact-wheel install, archive-derived context="wheel" expectations and declared support copying, independently of future Phase-10 code
- **WHEN** the registered Phase-9 suite runs
- **THEN** real initialization/tool discovery is required in both development and isolated-wheel contexts, alongside both canonical wheel argv variants, lifecycle-validation/journal faults, installer-generated launcher semantics and all build/archive/install/copy lifecycle fault branches; missing prerequisites fail nonzero without skip/xfail
- **WHEN** Phase 9 validates and later build paths are introduced
- **THEN** its summary cites executed build/binding/install/archive/launcher/lifecycle and both-context protocol nodes; inert tests/wheel_attribution_cases.py supplies common attribution cases to Phase-9, Phase-10 and Phase-11 tests, preserving independent implementations and the same bare-build/output ownership contract without claiming the Phase-9 fixture establishes relocated-helper portability

#### Scenario: Deterministic independent attribution cases
- **WHEN** shared attribution cases exercise the three independent build paths
- **THEN** inert case records prepare matching-input disposable repositories, pre-existing/artifact identities and explicit PATH-selected scripted uv status/stdout/stderr/artifact/input-mutation behavior, asserting exactly bare uv build and recording command/cwd/PATH/resolved-stub identity/status/full output or preflight not-attempted
- **WHEN** a public surface is driven
- **THEN** tests call Phase-9 build_and_install_contract_wheel(attribution_only=True), Phase-10 build_and_bind_wheel, or invoke the Phase-11 scripts/build-acceptance-wheel shell wrapper as an OwnedProcess subprocess with recorded bootstrap PYTHONPATH replacement, without production imports from tests/ or calls to private helper internals
- **WHEN** the Phase-9 attribution-only branch succeeds or fails
- **THEN** it shares the default real flow's attribution steps but returns or fails before any venv/dependency/install acquisition; all scripted artifacts/manifests remain attribution-only, never install inputs or substitutes for each leg's real-uv-built independently SHA-256-bound wheel
- **WHEN** case observations are compared
- **THEN** the driver normalizes accepted/rejected attribution, attempt/status/argv/cwd, selected path/digest, input identities and rejection category with public exception/exit/manifest observations, preserving complete outputs, underlying statuses and cleanup failures without requiring identical implementation classes
- **WHEN** Phase-10 cases are introduced
- **THEN** 10.2 authors/records their RED or explicit expected-path/digest/status negative controls before 10.4 closes them, without breaking production behavior, and 10.5 cites those nodes as first-owned Phase-10 coverage

#### Scenario: Attribution-case per-leg input profiles
- **WHEN** a shared scripted attribution case is prepared
- **THEN** its inert record declares case_id, shared build/status/artifact/mutation expectations and explicit per-leg inventories; Phase-9/10 input trees contain exactly src/, pyproject.toml and README.md with dist state separately recorded, assert identity-only roots/.git are absent and emit no production manifest, without narrowing real build/install fixtures
- **WHEN** the Phase-11 profile is prepared
- **THEN** it includes common build bytes plus the complete src/, tests/, host_tests/, scripts/, pyproject.toml and uv.lock identity scope and required wrapper dependencies, a case-owned host_tests marker and a recorded resolvable synthetic Git HEAD assembled without staging; README.md is outside that six-root source identity scope but required in the separate build_input_identity, and relocation preserves revision and both content identities independently of absolute paths
- **WHEN** drivers record and compare observations
- **THEN** each validates its inventory and records scoped pre/post identity plus synthetic/candidate revision distinctions, comparing shared case_id/common bytes/outcomes and within-scope stable/changed relations rather than demanding equal digests across different profiles
- **WHEN** required inputs, revision or wrapper dependencies are missing, extra or invalid
- **THEN** verification reports a fixture/setup error rather than expected attribution rejection, and no driver silently supplies undeclared files to make a case pass

#### Scenario: Single-command host verification by local image tag
- **WHEN** an operator manually invokes `/home/aavasiljev/work/home/footman.git/scripts/verify_host_acceptance.py <local-image-tag>` on the host from any cwd
- **THEN** it is a single executable Python file with exact shebang `#!/usr/bin/env python3.14` and no shell wrapper, derives root from physically resolved __file__ independently of caller cwd, uses PATH python3.14 (missing interpreter: env diagnostic/127 before script execution), checks uv prerequisites, fails closed on invalid checkout-foundation imports and cleans installed-child import environments, resolves the tag once with local Docker image inspection without build/pull, records the tag/full ID and passes only that ID to the unchanged ID-only runner interface
- **WHEN** orchestration executes the host verification
- **THEN** it derives project root from its physically resolved script location, not caller cwd, reserves and prints a fresh exclusive per-run directory under the hardcoded `/tmp/gorshochek/ephemeral/footman.git/host-acceptance` base (no results-dir argument/environment override), invokes the controlled build helper, validates that successful manifest's exact wheel binding without dist scanning, and executes four isolated real-host negative expectation controls (staged bytes, argv, command status and cleanup observations) followed by a separate normal host suite against that wheel
- **WHEN** a negative control is assessed
- **THEN** its actual nonzero status and complete output are retained and only its intended assertion mismatch with reconciled resources counts as detection; prerequisite/setup/unrelated failures do not count, expectations change only in isolated fixtures, and no production code/configuration capability or developer source/index mutation is introduced
- **WHEN** orchestration completes or fails
- **THEN** it preserves actual per-leg statuses and the first unexpected failing status, attempts independent cleanup/evidence finalization and independent legs with valid prerequisites, and returns zero only after every targeted negative detection, normal suite, evidence retention and resource reconciliation succeeds; normal tests have no skips/xfails/xpasses/exclusions, expected-negative nonzero statuses are labeled separately, and failed builds never feed installs
- **WHEN** existing predicted build outputs prevent a rerun
- **THEN** the script preserves them and reports exact conflicts with the existing explicit operator-removal/clean-matching-root remedies, without implicit deletion/replacement/reuse or selecting a build root through caller cwd; each invocation retains separate evidence

#### Scenario: Isolated host assertion closure and negative-control inputs
- **WHEN** normal or negative host workspaces are prepared
- **THEN** they explicitly copy `tests/host_acceptance_assertions.py` and its declared dependencies alongside transport/bootstrap support, import those copied assertions without checkout fallback and include that closure in source/support inventories and post-copy/completion identity rechecks
- **WHEN** a negative expectation leg executes
- **THEN** copied host conftest validates fixed-path `host_tests/expectation_input.json` with exactly schema_version=1, one of staged_bytes/argv/command_status/cleanup as case_id and a case-typed expected_override before acquisition, and an internal-only prepared-leg Python execution function invokes the explicit copied `host_tests/test_negative_expectations.py` path through shared runner owners/provenance/evidence handling; no new production/public-runner CLI/env switch or arbitrary command override exists
- **WHEN** the orchestrator executes the normal leg
- **THEN** it uses the same validated in-process `_execute_prepared_leg` → `_load_host_runner` → `_execute_prepared_host_leg` route as negative legs, with the complete normal profile and typed wheel/manifest/image/evidence inputs, not a wrapper subprocess or CLI-main call; it records structured function outcomes separately from actual child argv/cwd/full separate outputs/raw statuses/cleanup, preserves per-leg state and exception/interruption precedence, restores unavoidable temporary globals and constructs clean child environments with sole-owned processes
- **WHEN** public runner wrapper behavior is verified
- **THEN** separate dedicated Docker-free subprocess contracts genuinely execute the four-option shell-wrapper CLI through OwnedProcess, check resolved-root/bootstrap/environment/provenance/policy and missing python3.14/uv diagnostic/127 behavior with full output/status evidence, and do not replace those checks with in-process success or count prerequisites as negative detections/passing legs
- **WHEN** the normal public runner executes
- **THEN** it runs the complete normal suite from its normal copy profile, without the negative-suite module or JSON input, rejects unexpected override input and never filters normal required items to select a negative leg
- **WHEN** the single-file orchestrator bootstraps checkout foundation imports
- **THEN** before any footman.* import it validates and inserts exactly its physically resolved root/src as the sole added sys.path import root, records bootstrap_import_root, rejects missing/unsafe/wrong-origin or preloaded ambient Footman without fallback, uses function-scoped foundation imports without E402 suppression, adds no scripts/cwd/second root or self-re-exec, and keeps installed-child environments free of checkout injection
- **WHEN** the orchestrator reaches internal prepared-leg execution
- **THEN** its named `_execute_prepared_leg` boundary lazily calls `_load_host_runner`, which uses stdlib importlib by-path loading of exactly its physically resolved sibling run_host_acceptance.py and calls that module's `_execute_prepared_host_leg`; it validates/records module path, spec origin and source SHA-256 against the checked root inventory after foundation preflight and before build/install/service acquisition, retains sole-owner validation reads and completion identity checks, rejects unsafe/wrong-root targets and import side effects, and reuses that same bootstrap_import_root, rejecting runner-root disagreement before exec_module and adding no scripts package import, loader-side sys.path/PYTHONPATH preparation, second root beyond the single validated orchestrator bootstrap, E402 suppression or CLI/env channel
- **WHEN** Phase-11 orchestration is developed
- **THEN** 11.4 verifies only core/report and recorded build/execution boundaries, monkeypatching the named internal `_execute_prepared_leg` boundary without loading future runner code, while disposable fixtures test loader contracts; 11.10.1 uses the real loader/execution route with delivered helpers, real-uv wheel installs and actual copied fixtures with stub Docker before full GREEN, without loader/execution doubles; this remains simulation, not real-host proof

#### Scenario: Introspection of internal tooling capabilities
- **WHEN** 11.13 reviews the Docker-free candidate
- **THEN** its written audit explicitly verifies `_RESULTS_BASE`, `_execute_prepared_leg` and `_load_host_runner` have no CLI/env/config/public control surface for patching, base selection or loader targets while ordinary CLI internal use remains permitted; checks exactly one validated root/src bootstrap and recorded bootstrap_import_root, loader path/spec origin/source SHA-256 and pre-exec root agreement, no scripts package import/second root/path changes beyond that bootstrap, and no out-of-scope public capability; audits the shared normal/negative internal execution route, per-leg state/failure/interruption/global-restoration and child ownership/environment, separately audits dedicated public wrapper subprocess contracts and prerequisite attribution, and verifies no in-process CLI main

#### Scenario: Results-base test seam and run-directory reconciliation
- **WHEN** Docker-free tests exercise base failures
- **THEN** only a private module-level `_RESULTS_BASE` constant in the loaded orchestrator may be patched for fixture-owned bases, without source rewriting or CLI/env/config/public override; separate unpatched contracts assert the exact production literal `/tmp/gorshochek/ephemeral/footman.git/host-acceptance` and no argument/environment redirection, and direct-executable child invocations retain the unmodified default
- **WHEN** any test leg touches the real base, including positive/normal, negative and integration legs
- **THEN** it records before/after no-follow observations in the scope defined below and exact exclusively created owned run paths, preserves needed test evidence outside cleanup targets and reconciles only those recorded paths through sole owners with matrix-A failure/interruption/repeat/independent-cleanup coverage, proves that recursively inspected pre-existing entries are unchanged and that no undeclared residue remains within the applicable observation scope, and never deletes broadly/by mtime or adopts collision paths; unaccounted changes within that scope, inventory failure or unresolved cleanup fail verification without deletion of unknown resources; patched bases use the same ownership discipline
- **WHEN** the unpatched live fixed-base integration observes a pre-existing entry for which it has no exact acquisition receipt
- **THEN** as the sole exception to recursive before/after comparison, require the direct name, no-follow kind and device/inode to remain unchanged and reject unaccounted additions, removals and identity replacements. Do not record mode or link target, acquire or traverse the child, test its ownership or claim cleanup rights. This comparison neither observes nor establishes that the contents of opaque entries are unchanged. The sentinel's own ledger captures its full no-follow inventory after writing the sentinel and compares it before cleanup; an interior mismatch fails preservation and retains the changed sentinel without preventing independent cleanup. Other ledgers still observe the sentinel as opaque. Newly acquired runs are fully reconciled by exact receipt. Dedicated disposable controls exercise the same opt-in observation and comparison path as the live integration. This exception does not change public recursive inventory or default recursive verification in other tests.
- **WHEN** the operator manually executes host acceptance
- **THEN** its evidence directories are explicitly retained resources for exact-path handoff/11.16, not test-cleanup residue, and submitting basic host-run results and the exact run path is sufficient implicit shared-mount handoff without a separate explicit operator confirmation; actual file readability is checked by the Agent on resumption, not claimed from local file-access fixtures

#### Scenario: Prepared-root orchestrator contracts and integration
- **WHEN** 11.4 core/loader contracts or 11.10.1 real-helper integration exercise the orchestrator
- **THEN** only a disposable prepared complete-profile copy selects its own root by script location, with declared src/, tests/, host_tests/, scripts/, pyproject.toml, uv.lock, matching README.md bytes, complete available wrapper/foundation dependencies and recorded resolvable synthetic HEAD; 11.4 supplies a case-owned host_tests marker and future-runner loader fixtures/doubles without prematurely changing production roots, whereas 11.10.1 copies delivered real suites/helpers and loads its real sibling runner
- **WHEN** real uv or by-path integration runs
- **THEN** it builds/loads only in that prepared root and records full per-leg inventory, prepared root, synthetic versus candidate revision, both scoped pre/post identities and dist inventories; independent candidate-checkout dist and source/build-input identities must remain unchanged on success and failure, and missing profile roots/dependencies/HEAD are setup errors rather than expected rejections

#### Scenario: Narrow default-base test repair within final acceptance
- **WHEN** task 11.17 repairs the test's total-base-size assumption
- **THEN** the existing direct/default-loaded integration selects only its exact exclusively acquired run path/receipt checked against the scoped no-follow before/after observations above, preserves a separately fixture-owned deterministic sentinel and all operator evidence, rejects unknown additions and observed mutations without deletion, and cleans only recorded test-owned resources through their sole owners with relevant lifecycle fault controls; never use newest/mtime, unchecked deltas or total base size one
- **WHEN** the narrow repair and final validation proceed
- **THEN** this change owns that fix/regression and original 11.17–11.19, without dependency on the follow-up's Admission mutex, shared-UID or dist enhancements or archive; retain existing suite exclusivity and manual dist remedies, require fresh full G and applicable checks, and determine operator host repetition from affected behavior and source/build identity comparisons, including scoped test/support changes, not merely planning edits
- **WHEN** follow-up features have been delivered in the candidate being accepted
- **THEN** their explicit rerun contract supplies the narrow orchestrator-preparation exception to the baseline manual-conflict policy, while the helper and independent fixture collision guards remain unchanged; current affected checks and identities are required, and neither historical success nor moving tasks establishes final acceptance

#### Scenario: Docker-free preparation and manual host handoff
- **WHEN** the Agent prepares Phase 11 inside the development container
- **THEN** it completes Docker-free RED contracts, implementation, fixture/suite authoring, full development GREEN/build/help/install smoke, INTROSPECT and readiness VALIDATE before stopping for the operator; no Agent-run Docker, host-script invocation or remote/background host execution is allowed
- **WHEN** the operator runs the host script and resumes the Agent inside the container
- **THEN** the operator submits basic results including the exact printed run path and actual shell status, without a separate mount-visibility confirmation; the Agent attempts evidence readback and reports inaccessible files as a handoff/evidence issue; the script retains complete outputs, raw per-leg statuses, provenance/build bindings, counts/warnings and resource reconciliation in the shared results directory, with a versioned read-back summary explicitly distinguishing incomplete and final state
- **WHEN** the Agent analyses the exact supplied directory through the container mount
- **THEN** it independently checks report completeness, candidate revision/content and both identities, exact-wheel binding, targeted negative detections, normal-suite policy/results and cleanup, rejects missing/partial/inconsistent/stale evidence and never selects the newest run by mtime or assumes operator execution implies success
- **WHEN** failures or relevant changes require another iteration
- **THEN** the Agent diagnoses them, adds Docker-free RED regressions where possible, fixes and repeats full GREEN, INTROSPECT and VALIDATE before another stop/manual operator host run/container resumption; each attempt uses fresh results and preserves history, affected checks require fresh evidence and unresolved resources block acceptance
- **WHEN** final acceptance is published
- **THEN** both current environment legs and coverage/ownership/resource reconciliation pass with self-contained evidence, operator-only observations remain distinguished from container-verified facts, and independent build wheel digests need not equal; the host leg is the single manual verify_host_acceptance.py run invoking the controlled build helper and shared normal/negative in-process runner route, while low-level four-option run-host-acceptance CLI/bootstrap/127 evidence is labeled dedicated Docker-free contract-only, with no real-host CLI invocation required or claimed and no fabricated host wrapper-process status

#### Scenario: Wrapper-selected build and identity root
- **WHEN** scripts/build-acceptance-wheel or scripts/run-host-acceptance is invoked
- **THEN** its attributed repository root is its own physically resolved wrapper scripts/ parent, identical to the bootstrap PYTHONPATH root and independently derived/validated from the Python implementation location before managed acquisition; disagreement fails without caller-cwd or ambient-checkout fallback
- **WHEN** the build helper executes or attributes output
- **THEN** exactly bare uv build runs with cwd at that root, which also selects dist collision/output checks, Git revision and scoped pre/post identity; caller cwd is allowed to differ and is recorded but never selects inputs, and no public root option exists
- **WHEN** the host runner compares source identity
- **THEN** it independently derives revision/identity/source support from its own wrapper root, not its external installation/test workspace, and compares against the build manifest
- **WHEN** scripted or disposable relocated cases invoke `<prepared_tree>/scripts/build-acceptance-wheel`
- **THEN** wrapper location alone selects that prepared root, root/PYTHONPATH/build-cwd agreement and relocated identity are tested for both wrapper forms, and recorded candidate-checkout dist inventory/identity remains unchanged; ordinary operator builds may instead produce recorded dist artifacts in their selected wrapper root under collision guards

#### Scenario: Predictable build destinations and safe repeat builds
- **WHEN** any of the three independent build paths prepares bare uv build
- **THEN** it validates design §7's static footman/canonical N.N.N version/pinned hatchling/default pure-Python build profile and derives both exact sdist/wheel destinations before invoking uv (currently dist/footman-0.1.0.tar.gz and dist/footman-0.1.0-py3-none-any.whl), without prior-output selection, metadata subprocesses or dist scanning; unsupported or output-changing profiles/settings fail closed
- **WHEN** either predicted destination already has any entry, including a directory or dangling symlink, or dist ancestry is unsafe
- **THEN** uv is not invoked, no prior artifact is deleted/replaced, and diagnostics identify the resolved build root and exact conflicts and explicitly state no build/deletion/replacement occurred; prior invocation outputs are unowned by the current invocation regardless of matching digest
- **WHEN** tests/wheel_attribution_cases.py's same-root double-invocation case exercises each public surface
- **THEN** the first call succeeds and records both artifact paths/bytes/digests, the second refuses before uv with the required diagnostics, only one tool invocation occurs and both prior artifacts/unrelated entries remain unchanged; Phase-9 calls remain attribution-only and Phase-11 also verifies this pair using real uv in a disposable complete-profile root
- **WHEN** an operator must rerun a host build
- **THEN** instructions require either removal of only explicitly named conflicting paths outside the helper after retaining evidence or invocation of another clean matching-input/revision root's wrapper, never broad helper/host-test cleanup, stale artifact reuse or changing caller cwd to choose the root
- **WHEN** final build/rerun evidence is published
- **THEN** it records resolved root, pre-existing dist inventory, validated predicted destinations, produced sdist/wheel paths and independent digests or conflicts/not-attempted status, plus the operator remedy if needed; the wheel manifest still binds only the exact successfully attributed wheel

#### Scenario: README-bound build-input identity
- **WHEN** any independent build path records its build observation or the production helper emits a controlled build manifest
- **THEN** it requires a separate build_input_identity object with exactly schema_version=1 (integer, not bool), roots=["src/", "pyproject.toml", "README.md"] in that order and sha256 as 64 lowercase hexadecimal characters, using the deterministic relative-path/kind/executable-bit/bytes/link-target identity algorithm with no link traversal and recording its full scoped inventory; the six-root source identity remains unchanged
- **WHEN** build inputs are validated and uv completes
- **THEN** README.md is a required regular non-symlink file referenced by the supported static readme profile, both pre/post build-input identities must match before successful binding/manifest publication, and missing/unsafe input or README-only changes fail closed with retained artifact/status/cleanup evidence
- **WHEN** the host runner consumes a build manifest
- **THEN** it rejects missing/malformed build_input_identity, independently derives and compares both identities from its own resolved wrapper root before installation/acceptance, and rechecks both after support copying and at completion; matching Git revision or six-root identity cannot substitute for README-inclusive identity
- **WHEN** regression and final validation execute
- **THEN** shared cases exercise README-only build mutation across all three public surfaces, Phase-11 Docker-free tests additionally reject README-only changes after build and during runner execution while six-root identity remains unchanged, and relocated/cross-environment evidence compares and records both identities separately from wheel digest

#### Scenario: Lifecycle primitive verification precedes integration
- **WHEN** Phase 9 audits and validates its bootstrap lifecycle delivery
- **THEN** its registered suite executes and its VALIDATE summary cites concrete node IDs/results for both argv variants, input validation before acquisition versus inside the acquired child, journal sole-owner acquisition/write/readback/close/interruption/repeat/independent cleanup, token/PID/incarnation/deadline publication before dispatch, test-bootstrap control EOF versus lifetime orderly exit with original budgets/no competing reader, and production lifecycle/unknown-option rejection
- **WHEN** lifecycle validation or journal publication fails
- **THEN** rejection before journal acquisition leaves no journal, while publication/close/interruption faults may leave partial records; bootstrap setup failure preserves actual exit/failure/resource observations without attestation or service dispatch
- **WHEN** Phase 10 publishes its acceptance coverage map
- **THEN** it cites Phase-9 VALIDATE nodes for bootstrap primitives and separately records its own first-owned relocated orchestration/helper-loss/build integration nodes, never claiming those integration tests were already executed in Phase 9

#### Scenario: Lifecycle schema validation
- **WHEN** a lifecycle input is prepared
- **THEN** it is UTF-8 JSON with exactly schema_version=1 (integer, not bool), absolute nonempty scratch_root/journal_path strings, a fresh 32-lowercase-hex instance_token, and finite positive non-boolean service_deadline_monotonic/settlement_allowance_seconds numbers bound to the original launch and outer envelope
- **WHEN** that input is validated
- **THEN** duplicate keys, missing/unknown fields, invalid types/encoding, nonfinite/expired/extended budgets, mismatched token/root, scratch escapes, symlinks and existing-file aliases fail; the fresh journal destination is capability-contained and distinct from lifecycle/request inputs, expected-origin, evidence and config paths
- **WHEN** helper validation fails
- **THEN** no service child is acquired; the bootstrap independently validates before journal acquisition, attestation or dispatch, and failure there is reported as an already acquired child with no dispatch
- **WHEN** lifecycle input/journal acquisition, read, close, interruption, publication, repeat observation or independent cleanup fails
- **THEN** sole owners preserve operation/interruption precedence, attempt independent releases exactly once and never fabricate dispatch, lifecycle settlement or verified evidence

#### Scenario: Expected-origin manifest authority
- **WHEN** a fixture or acceptance runner generates expected-origin inputs
- **THEN** it writes schema_version=1 JSON with context, wheel_sha256 (null only for checkout development), required unique module name/source_path/expected_path/sha256 entries covering all Footman-package Python source modules, including footman, footman.startup, footman.process and footman.__main__ and nullable entrypoint script_path/target/observed_script_sha256, using checked checkout src/footman bytes for development or the digest-verified bound wheel archive for installed-wheel checks
- **WHEN** installed-wheel module expectations are derived
- **THEN** module digests come directly from validated archive members and paths map to the intended fresh-venv install scheme, never self-matching site-packages/installed RECORD; generated script semantics derive from wheel entry_points while observed script digest is separate installer-output attribution
- **WHEN** stale/copied installation, malformed expectations or wheel/build-binding mismatch is injected
- **THEN** executable negative controls fail independently even if the installation is self-consistent, without accepting child self-report as its own expected authority
- **WHEN** generated expectations are retained or cleaned
- **THEN** recorded external scratch/evidence paths remain outside identity roots, use sole owners and recorded-resource reconciliation, and are identified as generated provenance inputs

#### Scenario: Child-side full package verification
- **WHEN** the bootstrap verifies package provenance
- **THEN** the resolved package spec/root matches the independently expected installation root, every regular *.py beneath it including filesystem/ is enumerated and hashed without submodule import, and paths/module mappings/digests match manifest entries one-to-one before service dispatch
- **WHEN** a source is missing, extra or stale, the expected root is wrong, or a root/directory/Python source entry is a symlink or unsupported special node
- **THEN** verification fails closed without following links; controls include container.py and supervision.py mutations preserving former pinned modules, and missing/extra sources
- **WHEN** provenance is retained
- **THEN** the complete verified source set is recorded externally with bounded stderr count/content-digest attribution, distinguishing source verification from unverified bytecode and third-party dependencies

#### Scenario: Parent-owned complete provenance evidence
- **WHEN** the child attests its verified package set
- **THEN** its single stderr collection supplies one complete schema-1 source_count/set_sha256 attestation using the design's canonical sorted relative-path/lowercase-source-digest array serialization, not a partial or silently truncated set
- **WHEN** the service's immediate parent (direct fixture/runner or relocated-client helper) retains the set
- **THEN** it chooses a recorded absolute external scratch/evidence path, matches the independently expected set/count/digest against that child's attestation after clean-EOF/no-duplicate final confirmation, exclusively writes complete schema-1 set/evidence through sole owners and reads back/recomputes the persisted values before claiming successful retention
- **WHEN** attestation is missing/duplicate/malformed/truncated/mismatched or evidence is missing/truncated/unwritable/inconsistent
- **THEN** verification fails closed with recorded failure and independent once-only cleanup, never presenting unconfirmed expectations or partial evidence as a child-verified full set
- **WHEN** the child exits before complete attestation
- **THEN** only unconfirmed expectations/failure diagnostics may be retained
- **WHEN** it exits after complete matching attestation and clean stderr EOF with no parser failure/duplicate
- **THEN** verified provenance can be retained while process/protocol status is evaluated separately; provenance alone never establishes successful service delivery

#### Scenario: Borrowed-stderr attestation emission
- **WHEN** the test bootstrap has verified the full package
- **THEN** it builds the bounded canonical record and performs one full-record write with byte-count check followed by flush on borrowed inherited stderr before dispatching service/SDK logging tasks, without a new owner or inherited-handle close
- **WHEN** emission short-writes, write/flush fails or is interrupted
- **THEN** bootstrap delivery fails without retry/re-emission or service dispatch, preserving interruption authority and leaving partial output to fail closed under parent parsing

#### Scenario: Durable test namespace and diagnostic collision guard
- **WHEN** generated diagnostics, logging, multiline exceptions or startup/configuration/helper-failure reports are emitted
- **THEN** no physical stderr line begins FOOTMAN_PROVENANCE_ except the legitimate test-bootstrap record; original retained raw helper/command/startup bytes remain unchanged and are not blindly forwarded into that namespace
- **WHEN** the rule is documented and audited
- **THEN** docs/testing.md's Test-bootstrap stderr provenance section records the reservation/emission/diagnostic boundary as test infrastructure, linked from the lifecycle inherited-stdio category with link/anchor checks, and real-server stderr tests prove collision prevention

#### Scenario: Ordinary fixture versus synthetic parser controls
- **WHEN** an ordinary protocol fixture without the verified service bootstrap runs
- **THEN** it emits no reserved-prefix record and produces no verified provenance set/evidence claim
- **WHEN** parser faults require reserved or malformed records
- **THEN** explicitly synthetic byte/stream controls in provenance tests supply them without impersonating a service attestation or authorizing verified evidence

#### Scenario: Attestation framing and bounded parsing
- **WHEN** full package verification succeeds
- **THEN** the bootstrap emits one line with ASCII FOOTMAN_PROVENANCE_V1 followed by one space, canonical schema_version/source_count/set_sha256 JSON and exactly LF, at most 512 source bytes including prefix/LF, without CR/BOM/embedded literal newline/trailing bytes; failed verification emits no attestation and its nonzero exit/diagnostic/absence are observed separately
- **WHEN** stderr is collected
- **THEN** an incremental full-stream parser reserves line-start FOOTMAN_PROVENANCE_ records, handles arbitrary chunk boundaries with at most 512 candidate bytes plus fixed state, drains/discards arbitrarily long ordinary diagnostics and never parses excerpts/capture tails instead
- **WHEN** a second reserved line, unsupported version, bad canonical JSON/fields/encoding, overflow or unterminated candidate appears
- **THEN** parser failure remains explicit; EOF distinguishes absence from an unterminated candidate, while READ_FAILED/ABORTED/pending means incomplete verification even if a valid line was already seen

#### Scenario: Provisional startup and final confirmation
- **WHEN** one complete matching attestation line arrives while the service runs
- **THEN** provisional acceptance permits MCP initialization without waiting for EOF, while stderr continues to drain and detect later duplicates
- **WHEN** final provenance is confirmed and parent evidence written
- **THEN** exactly one matching record, no parser failure and terminal stderr EOF are required; incomplete collection or pending terminal state cannot certify absence of later duplicates

#### Scenario: Registered owned-stdin suite
- **WHEN** owned stdin tests are introduced
- **THEN** tests/test_process_stdin.py and the existing lifecycle, orthogonal-results and single-collection modules are registered before RED with the exact four-module parallel command defined by the design, checked against documented-command rules and included in unscoped collection
- **WHEN** stdin delivery is audited and validated
- **THEN** the registered command and concrete executed new/regression node IDs substantiate completion without weakening existing pins

#### Scenario: Registered transport and server test suites
- **WHEN** test-client transport/server coverage is introduced
- **THEN** the HTTP protocol and server/provenance suites are registered in docs/testing.md before their applicable RED runs with their exact suite commands, checked against repository documented-command rules and included in unscoped collection
- **WHEN** delivery is audited and validated
- **THEN** the registered commands and concrete executed node IDs substantiate transport, bootstrap/provenance and actual server coverage rather than unnamed protocol-suite claims

#### Scenario: Dispatched entry source verification
- **WHEN** the bootstrap verifies the module entry point
- **THEN** it resolves and hashes footman.__main__ without importing/executing its top level before verification; stale/mismatched __main__.py fails before serving requests, and the manifest accepts all required Footman-package modules without claiming SDK/dependency/stdlib byte verification

#### Scenario: Independent relocated-wheel portability
- **WHEN** portability is verified outside the checkout
- **THEN** the fixture attributes the exact wheel path/SHA-256 to its successful documented build, installs it non-editably into a fresh external venv with pinned dependencies, copies only declared support, instantiates relocated config paths and launches the design's explicit wheel-context python/-P/bootstrap/installed-script argv, using the HTTP port from the relocated TOML, with neutral cwd and cleaned environment
- **WHEN** expected origins and results are recorded for this leg
- **THEN** context=wheel expectations derive from that build-bound archive including __main__/Footman package, same-child and generated-launcher checks pass independently of checkout integration or future host-runner tooling, stale/unbound wheel and checkout-path leakage controls fail, and recorded resources are reconciled without claiming real-Docker acceptance

#### Scenario: Relocated client and stub import authority
- **WHEN** relocated wheel acceptance executes SDK traffic
- **THEN** checkout pytest only orchestrates a fresh-venv tests/mcp_relocated_client.py process, whose copied transport imports the installed wheel's process foundation and launches the verified service; client/helper/service origins are recorded separately from the development orchestrator
- **WHEN** copied test support is imported
- **THEN** only client/stub loaders may insert the explicitly validated recorded copy root containing the declared tests package without footman/stdlib shadows, with tests/support and wheel Footman origin checks; service bootstrap never inserts that root and PYTHONPATH remains omitted
- **WHEN** the relocated Docker CLI stub runs
- **THEN** a recorded docker wrapper delegates literally to fresh-venv Python -P and copied tests/relocated_docker_child.py, tests/docker_cli_stub.py and tests/dispatcher_harness.py, not the checkout-injecting wrapper; copied support/interpreter/foundation origins and negative checkout/shadow controls are verified separately from service provenance and real host Docker proof

#### Scenario: Nested relocated evidence and result channels
- **WHEN** the orchestrator launches the fresh-venv client helper
- **THEN** its schema-1 request manifest supplies explicit recorded expected-origin input, helper evidence/scratch/support/config/installed-script/docker-wrapper/neutral-cwd and separate service lifecycle input/journal paths, calls and bounds; the configured TOML supplies the HTTP port, while the service receives neither evidence path nor request manifest
- **WHEN** service provenance is parsed and retained
- **THEN** the helper alone invokes stream() once on the service OwnedProcess, collecting both STDOUT and STDERR with separate data and terminal outcomes, and owns its reserved attestation parser and exclusive evidence write/release/readback after final confirmation; the orchestrator invokes stream() once on the helper OwnedProcess, separately accounts for STDOUT/STDERR outcomes and consumes bounded ordinary JSON results, records evidence status/path and reconciles resources after helper settlement
- **WHEN** helper results or diagnostics are emitted
- **THEN** stdout has at most one 65536-byte JSON result record carrying parsed fields/statuses/path attribution, stderr is diagnostic-only, no physical reserved-prefix line is forwarded, and neither channel is parsed as service attestation; malformed/missing/partial/oversized results and helper/writer failures are explicit unsuccessful observations
- **WHEN** the helper launches the service
- **THEN** its explicitly constructed environment includes the recorded Docker-wrapper directory on PATH, omits import-redirection variables and uses the pinned -P argv/neutral cwd without leaking the helper's support-path insertion

#### Scenario: Helper loss and service reconciliation
- **WHEN** relocated service launch is attempted
- **THEN** the helper records intent and the test bootstrap publishes a separate lifecycle journal before dispatch containing instance token, PID/process-incarnation identity, start status and original deadlines; malformed/partial/missing publication cannot authorize dispatch or prove no child was acquired
- **WHEN** the annotated relocated configuration is instantiated
- **THEN** action timeout/grace are bounded to 10/2 seconds, separately from a test-bootstrap absolute service lifetime of 60 seconds from the launch attempt. The transport deadline is the original service deadline plus 15 seconds, reserving 13 seconds for the first stop stage, which includes five seconds for child-side bootstrap settlement after HTTP drain, and two seconds for parent-local cleanup. The full stop grace remains available at the pre-stop cutoff. The outer envelope covers these deadlines and parent reconciliation without renewing any allowance
- **WHEN** the helper is interrupted while alive
- **THEN** its sole OwnedProcess owner attempts settlement with the same continuation/budget and retains the primary failure and incomplete cleanup
- **WHEN** the helper dies or is forcibly stopped
- **THEN** loss of its sole test-bootstrap control writer drives EOF independently of the HTTP connection, accepted work settles under existing bounds and the independent bootstrap lifetime also requests orderly exit without a competing reader or abandonment of still-budgeted work
- **WHEN** the orchestrator reconciles that loss
- **THEN** it must establish service-incarnation absence through a tested read-only observer and reconcile stub descendants/resources separately, without independently signalling/reaping/adopting the service; unknown identity, surviving work, ambiguous observation or unsettled resources remains unsuccessful/incomplete, preserves diagnostic scratch and blocks acceptance
- **WHEN** lifecycle tests force loss before/after launch and journal/provenance publication or during idle/accepted work
- **THEN** passing cases establish actual bounded exit and reconciliation, unavailable reap/exit status is not fabricated, and injected non-exit/observer failures cannot pass

#### Scenario: Invalid relocated request before launch
- **WHEN** a request has missing/unknown fields, paths outside recorded fixture domains or invalid path/budget values
- **THEN** it fails before the service launch factory is called and no service child is acquired

#### Scenario: Client attribution timing
- **WHEN** helper Footman imports are attributed against wheel-derived expectations
- **THEN** the evidence names already-imported-module origin/digest checks and copied-support/shadow controls as post-import attribution, not pre-import verification, separately from the service bootstrap's pre-dispatch package checks, which also do not assert no previous Python imports executed

#### Scenario: Reusable exact build attribution
- **WHEN** the portability fixture builds and binds a wheel
- **THEN** tests/acceptance_build_support.py::build_and_bind_wheel provides the independently callable argv/cwd/status/path/digest/input-identity observation, executes bare uv build from a matching-input disposable repository root without --out-dir and reconciles only its recorded produced artifacts
- **WHEN** the host helper and test routine are compared
- **THEN** both use that bare repository-root command and shared attribution cases, preserve unowned pre-existing outputs through collision guards and never select/delete unrelated stale dist entries; production code does not import tests support
- **WHEN** no development-state mutation is asserted
- **THEN** dispatcher behavior against disposable Git inputs is distinguished from independently attributed fixture/build outputs, not used to conceal fixture mutation of unowned checkout files

#### Scenario: Registered pytest-integrated portability flow
- **WHEN** integrated acceptance and portability tests are introduced
- **THEN** their exact parallel tests/test_dispatch_acceptance.py command and prerequisites/fixture flow are registered in docs/testing.md before RED, checked against assert_documented_suite and included in unscoped development collection without exclusions
- **WHEN** the portability module runs with worksteal distribution
- **THEN** its module fixture performs one successful attributed build and one external venv/scratch setup per participating worker in each invocation, each worker owns distinct matching-input build roots/artifacts/venv/scratch/evidence paths and reuses only its own successful artifact for its cases and disposable negative-control copies, helpers/resources are bounded and reconciled per worker, missing tools or required index/network access fails nonzero without skips, and the installed venv does not recursively run this acceptance module
- **WHEN** portability cases are distributed across multiple workers
- **THEN** regression tests verify once-per-participating-worker setup/reuse, distinct owned paths and independent cleanup with recorded per-worker setup/resource counts, without assuming file-wide affinity, one global module/session fixture or shared mutable state/owners/continuations; workers executing no portability cases require no setup
- **WHEN** the later host build helper is delivered
- **THEN** the independent development fixture remains covered and shared attribution test cases verify both paths' documented build/status/output binding and rejection of ambiguous/missing/stale output and changed inputs, without production imports of tests or replacing host helper execution with the fixture

#### Scenario: Bootstrap script-directory isolation
- **WHEN** a server bootstrap or development protocol fixture starts
- **THEN** explicit interpreter argv includes -P before the absolute script, cwd is neutral and the explicit environment excludes inherited import redirection without restoring script-directory sys.path insertion
- **WHEN** sentinels shadow footman/stdlib beside the bootstrap or in cwd, or inherited PATH/PYTHONPATH is poisoned
- **THEN** the intended child origins remain verified without executing sentinels, falling back to ambient installations or treating -P as a replacement for environment cleaning

#### Scenario: Development-only protocol peer
- **WHEN** a controlled protocol peer is used for error or cancellation coverage
- **THEN** it remains development-only, any child is launched with explicit interpreter/script argv through OwnedProcess, and the peer never substitutes for actual server discovery, response or disconnect coverage
- **WHEN** isolated host support is copied
- **THEN** tests/mcp_server_child.py and its dependencies are included with the HTTP client, the development-only peer is excluded and not transitively required, and all remain covered by applicable source identity and static inventory contracts

#### Scenario: SDK and adapter responsibility boundary
- **WHEN** the test client integrates with the service
- **THEN** the SDK supplies client-session protocol semantics and the SDK HTTP client supplies Streamable HTTP transport and the harness owns only child lifecycle and test evidence, not a replacement full MCP client or new public client application

#### Scenario: Real client disconnects after acceptance
- **WHEN** a real SDK client disconnects after the fixture confirms that the service launched the run’s container for the HTTP request
- **THEN** transport teardown does not abandon or retry the accepted run, the server supervises it to a retained outcome, and exactly one container launch is attributable to that accepted request

```mermaid
sequenceDiagram
    participant C as SDK client
    participant L as Launcher / OwnedProcess
    participant H as Uvicorn / HTTP
    participant S as Application shutdown handler
    participant R as Accepted-work owner

    C->>H: Call the MCP tool
    H->>R: Accept dispatch
    Note over R: Original execution and cleanup allowances stay in force
    alt Client disconnects after acceptance
        C->>H: Close the connection
        Note over L,H: No stop stage and no signal to the child
        Note over H,R: No cancellation or replay of accepted work
    else Launcher requests managed stop after acceptance
        L->>H: Signal via the launch-selected stop stage
        Note over L: Overall stop deadline includes a local-cleanup reserve
        par HTTP shutdown and signal handoff
            H->>H: Close listeners and request connection shutdown
            H->>H: Pause 0.1 s, then wait up to 5 s for HTTP drain
            H->>S: Restore prior handlers and re-deliver the captured signal
            Note over S: Continue the same shutdown without a new budget
        and Accepted work and cleanup
            Note over R: Existing owner and continuation remain responsible
        end
    end
    Note over R: Observe a retained outcome or explicit unresolved cleanup
    Note over L,R: Process exit or forced escalation does not prove settlement
```

#### Scenario: Disconnect does not prematurely signal accepted work
- **WHEN** the test client disconnects during an accepted run whose controlled hold exceeds the launcher's selected first `StopStage.seconds` but fits the configured execution/cleanup bounds; the selected stage budgets for the fixed five-second HTTP drain cap, Uvicorn's initial shutdown pause, and remaining shutdown work, with local cleanup reserved separately
- **THEN** closing HTTP alone neither signals the child nor cancels accepted work. The harness continues its single output collection, observes the retained outcome and verifies orderly server exit on separate shutdown, without early StopPolicy signals or a renewed budget; forced escalation does not establish run settlement
- **WHEN** the pre-established lifecycle envelope expires
- **THEN** failure/unresolved state is explicit without renewed budgets or treating HTTP close or control EOF alone as proof of successful work or settled cleanup

#### Scenario: Managed SIGTERM stop preserves accepted work and reports the launcher-specific disposition
- **WHEN** the launch-selected stop stage sends SIGTERM after the service accepts work
- **THEN** the listener stops accepting connections, HTTP tasks drain or reach the fixed graceful-wait cap, and a retained outcome or explicit unresolved cleanup is independently observable under the original run deadlines and owner
- **AND** before first-stage expiry and without forced escalation, the direct launch with the default signal disposition is reaped with `OwnedProcess.returncode == -signal.SIGTERM` after Uvicorn re-delivers SIGTERM. The relocated bootstrap instead exits with `0` and publishes a valid terminal `service-returned` record by the same stage boundary. If terminal publication fails, the relocated path reports explicit failure or unresolved state instead of claiming successful terminal publication. Neither process disposition nor terminal journal publication alone establishes run settlement

#### Scenario: HTTP protocol and child diagnostics remain separate
- **WHEN** the test client connects and collects executable evidence
- **THEN** MCP traffic uses only the HTTP listener; the SDK receives neither child process handles nor release authority. The harness collects child stdout and stderr separately, and the bootstrap borrows inherited stderr without re-adopting or closing it.

#### Scenario: Real executable serves MCP over HTTP
- **WHEN** the SDK client initializes, discovers tools and calls the launched server
- **THEN** it verifies the expected tool and result over the actual HTTP listener, with evidence attributable to the exact executable under test

```mermaid
sequenceDiagram
    participant A as Agent MCP client
    participant F as Host Footman
    participant T as Test container
    A->>F: tools/call run_privileged_command
    Note over A,F: Connect timeout ends after connection setup.<br/>Read timeout and call deadline still apply.
    F->>T: Run operator-configured command
    alt Client remains connected
        T-->>F: Command outcome
        F->>F: Publish settled or unresolved outcome at cleanup cutoff or earlier
        F-->>A: MCP tool result
        Note over F: If removal of the launched container is unconfirmed, admission stays closed after the reply.
    else Client deadline expires after container launch
        Note over A,F: Client stops waiting. No automatic retry.
        T-->>F: Command outcome or server-side timeout
        F->>F: Continue cleanup and publication within existing bounds
    end
```

#### Scenario: Disconnect after dispatch acceptance
- **WHEN** the HTTP client disconnects after the run’s container launch is independently confirmed
- **THEN** the accepted run is neither abandoned nor retried, exactly one container launch is attributable to it, and the server supervises it to a retained outcome within the existing lifecycle bounds without treating disconnect as proof of cleanup

### Requirement: Early reserved-run notification
After exclusive reservation and before Docker, Footman SHALL offer one token-matched `notifications/progress` for each accepted `run_privileged_command` with a progress token. It SHALL send `progress: 0`, omit `total`, and encode `run_id`, `utc_datetime`, and `output_dir` as strings in a JSON object carried in `message`. These SHALL match the final run and directory. Identity SHALL be per accepted request, not per connection. Failed delivery SHALL NOT stop accepted work.

#### Scenario: Identify the run before command completion
- **WHEN** a real MCP client requests progress for a run whose fixture command is held until explicitly released
- **THEN** the client receives the reserved-run notification before releasing the command, and the notification matches the independently observed directory and final run identity

#### Scenario: No progress token or no reservation
- **WHEN** a valid request omits a progress token, or a request with a token fails validation or reservation
- **THEN** no reserved-run notification is sent; a valid request without a token still follows the normal dispatch path

### Requirement: Serial dispatch admission
Footman SHALL admit one run at a time per process across sessions and phases. Reservation and requested progress SHALL precede the finite, independent admission wait. Expiry SHALL publish an admission-timeout outcome with null `return_code`, without snapshot capture or Docker. Admission SHALL remain held through cleanup and publication, subject to the failed-startup scenario below. Disconnect SHALL NOT release admission for active work or cause replay.

```mermaid
flowchart TD
    V[Validate request] --> R[Reserve results directory]
    R --> P{Progress requested?}
    P -->|Yes| N[Send initial progress]
    P -->|No| W[Wait for process-wide mutex]
    N --> W
    W -->|Admission deadline expires| T[Publish admission timeout without Docker]
    W -->|Acquired| S[Capture snapshot]
    S --> D[Attempt Docker startup]
    D -->|Startup succeeds| C[Run configured command]
    D -->|Startup fails and creation remains unproven| F[Attempt publication of startup failure and preserve pending ownership]
    F -->|Local execution and cleanup helpers settle| U[Release mutex without awaiting container absence]
    D -->|Verified ID and label but durable created publication fails| E[Skip configured command and preserve snapshot and ownership record]
    E --> A[Original owner attempts removal by exact ID within existing budget]
    A --> K[Observe cleanup within existing bounds]
    D -->|Other startup failure| K
    C --> K
    K -->|Known container removal unconfirmed at cutoff| B[Publish unresolved-resource report without awaiting settlement]
    B --> H[Keep mutex with existing cleanup owner and continuation]
    K -->|Helpers settled and any known container confirmed absent| O[Attempt result publication]
    O --> X[Release mutex]
    H -->|Container absence and helper settlement confirmed| X
```

#### Scenario: A second session receives early progress while another run is active
- **WHEN** a second accepted request asks for progress while the first run holds admission
- **THEN** the second request receives its reserved-run identity without waiting for the first to finish, and cannot invoke Docker until the first run's cleanup and publication have completed

#### Scenario: Unresolved cleanup of a known container does not delay the first result or reopen admission
- **WHEN** the first run reaches its cleanup cutoff without confirmed removal of a known container and a second run waits for admission
- **THEN** Footman publishes the first run's unresolved-resource report within the existing bounds and returns it to the connected caller without waiting for settlement. The same cleanup owner and continuation retain admission until settlement is confirmed and the publication attempt has finished. If the second run's admission deadline expires while cleanup is unresolved, it publishes `admission_timed_out` with null `return_code`, without capturing a snapshot or invoking Docker. After the publication attempt, confirmed container absence and settlement of the existing cleanup and execution helper owners permit admission to reopen even if the first snapshot remains on disk. The retained snapshot is not treated as deleted or removed by the late admission-release path. Later settlement does not rewrite the first report or replay the expired request.

#### Scenario: Configure the admission wait budget
- **WHEN** Footman loads the operator's TOML configuration
- **THEN** `admission_timeout_seconds` is an optional top-level key; a supplied value must be a finite, strictly positive duration in seconds, and omission uses 300 seconds.

#### Scenario: Queued client disconnects before admission
- **WHEN** a request reserves its directory, receives early progress, and disconnects while another run holds admission past the waiting request's original deadline
- **THEN** Footman retains `admission_timed_out` with null `return_code` under the announced run identity, without snapshot capture or Docker activity for that request. Disconnect neither interrupts the owner nor cancels or renews the wait, and reopening admission does not replay the expired request.

#### Scenario: The admission deadline expires
- **WHEN** admission remains unavailable until the waiting request's deadline
- **THEN** the waiting request retains its own timeout outcome without a command exit code, invokes no Docker operation, and does not interrupt the active run

### Requirement: Reconcile orphaned dispatch resources
Footman SHALL support one server per host with clients in separate containers. It SHALL tag containers with Docker labels and bind snapshots to metadata outside the snapshot directory using the OS installation UUID, OS boot UUID, head Footman PID, and a per-run UUIDv7 encoded in lowercase Crockford Base32. PID reuse within the same boot is not distinguished; there is no separate PID namespace identity in this deployment.

```mermaid
flowchart TD
    A[Server startup before accepting requests] --> M[Acquire server admission mutex]
    M --> R[Bounded resource reconciliation]
    B[Incoming request] --> L{Admission acquired?}
    L -->|Deadline expired| T[Publish admission timeout without reconciliation]
    L -->|Yes, hold mutex| R
    R --> I{Valid ownership on this OS and verified resource identity?}
    I -->|No| N[Leave untouched]
    I -->|Yes| C{Different boot, confirmed inactive PID,<br/>or current server's settled previous run?}
    C -->|No or uncertain| N
    C -->|Yes| P{Container creation settled or never submitted?}
    P -->|Unproven| W
    P -->|Yes| D{Associated container absence confirmed?}
    D -->|Not yet| E[Attempt container removal and confirm absence]
    E -->|Confirmed absent| S[Remove verified snapshot if present]
    D -->|Yes, including snapshot-only leftovers| S
    E -->|Failed or unconfirmed| W[Keep associated snapshot and emit diagnostics]
    S -->|Removal failed| W
    S -->|Done| F{More candidates within allowance?}
    N --> F
    W --> F
    F -->|Yes| I
    F -->|No| G{Entry point}
    G -->|Startup| U[Release server admission mutex]
    U --> H[Start accepting requests]
    G -->|Admitted request| J[Dispatch new run under the same mutex]
```

#### Scenario: Preserve local Docker daemon and data-store continuity
- **WHEN** Footman launches, inspects or removes its containers, including after a Footman restart
- **THEN** it uses the same local Docker daemon and data store. Restarting `dockerd` with its data store preserved is supported. Switching to a different daemon or replacing the data store while any Footman resources require cleanup is unsupported
- **AND** the operator stops accepting new runs and completes outstanding cleanup against the original daemon and store before a switch. If the original store is unavailable, the operator keeps Footman stopped for the affected deployment and preserves the old snapshots and ownership records pending manual resolution. A socket path or empty query does not establish continuity; Footman neither detects replacement nor accepts an operator mismatch flag

#### Scenario: Discover and classify previous resources
- **WHEN** Footman holds the server admission mutex at startup before accepting requests, or holds that same mutex for an admitted request before its own snapshot and Docker dispatch
- **THEN** it performs bounded reconciliation of attributable resources on the same OS installation: a different boot is orphaned regardless of PID, a different PID on the same boot is orphaned only if confirmed inactive, and the current PID and boot with a different run UUID identify a previous-run leftover provided no active cleanup owner still uses it
- **AND** inspection and cleanup both occur under that mutex, with startup releasing it before accepting requests. Footman does not delete foreign, ambiguously owned or unverified resources; a snapshot report flag or recorded path alone does not prove directory identity

#### Scenario: Resolve host identity before accepting HTTP requests
- **WHEN** Footman constructs the HTTP server
- **THEN** it resolves the installation UUID, boot UUID and head server PID through an internal provider. The production default uses `/etc/machine-id`, `/proc/sys/kernel/random/boot_id` and the current process PID. Missing or invalid identity fails startup with a diagnostic
- **AND** the test bootstrap may inject stable test UUIDs and its actual PID without changing system files. The provider is not configurable through CLI flags, TOML or environment variables

#### Scenario: Bind snapshot deletion authority before Docker launch
- **WHEN** a run exclusively creates its snapshot directory beneath the verified snapshot root
- **THEN** the direct child name in `<snapshot_directory>/<run_id>` identifies the run. Footman syncs the snapshot directory and snapshot parent in that order, including any additional parents needed to persist newly created path entries
- **AND** only then atomically publishes `snapshot-owner.json` beside `result.json`, binding the verified root, direct child name, device/inode and composite run ID. It syncs the record before rename and syncs the containing directory and any parents needed to persist newly created output path entries before authorizing Docker launch
- **AND** a later pass uses no-follow directory capabilities to verify this binding and remove only the verified directory. A missing directory counts as absent; a replacement or an incomplete or mismatched binding is diagnosed and not adopted or removed

#### Scenario: Scope the replacement-directory guarantee
- **WHEN** Footman reconciles a snapshot after interruption
- **THEN** the guarantee against deleting a replacement directory applies only if Footman alone manages the snapshot root and no external process recreates a directory at a retired run path. Device and inode matching does not establish continuity outside this deployment contract

#### Scenario: Discover and retire snapshot ownership records
- **WHEN** Footman reconciles resources
- **THEN** it looks for `snapshot-owner.json` beneath the current configured results root without following symlinks and within the shared five-second allowance. Discovery is best effort: a changed results root or missing record is not authority to delete an unattributed snapshot; Footman preserves it and emits a diagnostic
- **AND** run finalization or later reconciliation removes the record only after confirming snapshot and associated container absence and settlement of their cleanup owners. If those conditions are unconfirmed or removal fails, Footman leaves the record and emits a diagnostic. This does not rewrite `result.json`

#### Scenario: Diagnose ownership record retirement failure
- **WHEN** the snapshot and associated container are confirmed absent and their cleanup owners have settled, but ownership record retirement fails
- **THEN** Footman diagnoses the failure and continues without changing `result.json`. If unlink fails, the record remains. If unlink succeeds but the containing directory sync fails, report unconfirmed retirement durability without recreating the record

#### Scenario: Preserve a labeled container without a matching ownership record
- **WHEN** a reconciliation pass discovers a Footman-labeled container but cannot match it to an ownership record under the current results root
- **THEN** Footman preserves the container and emits a diagnostic even if the label identifies an orphan, then continues startup or dispatch

#### Scenario: Verify launch ownership before record retirement
- **WHEN** relocated or host acceptance exercises dispatch
- **THEN** a bounded test-only observer captures the actual durably published `snapshot-owner.json` before cleanup can retire it, verifies its binding against the live directory without following symlinks, and retains the checked record and observed identity separately for that run
- **AND** acceptance compares the independently observed Docker launch argv to that evidence for exact label value and placement, not to a value derived from the final report or launch argv. Missing or inconsistent evidence fails acceptance without suppressing retirement or changing the operator command

#### Scenario: Snapshot ownership publication is interrupted
- **WHEN** the service fails or crashes before the snapshot path is durable, or before the external ownership record and its path are durably published
- **THEN** no Docker launch is authorized. Later passes preserve and diagnose any unverified directory; any immediate rollback uses the original live owner and existing cleanup budget. If removal succeeds before record retirement, a subsequent pass verifies absence without deleting a replacement within the supported deployment contract

#### Scenario: One fixed reconciliation deadline
- **WHEN** Footman holds admission and is about to inspect resources at startup or before admitted dispatch
- **THEN** it starts one fixed five-second monotonic allowance, with no TOML setting, shared by enumeration, ownership checks, removal, absence confirmation and local helper settlement; no resource or helper starts a fresh allowance
- **AND** enforcement is cooperative and best effort: an in-flight filesystem call is not forcibly interrupted. A dedicated traversal mutex serializes directory scans, and lock acquisition uses the remaining allowance. On expiry, report failed reconciliation, start no further cleanup work in that pass, and proceed to startup or dispatch without retaining admission because of the failure
- **AND** this allowance neither consumes the admitted run's `timeout_seconds` nor extends any prior run's cleanup budget. Queued requests' `admission_timeout_seconds` continue to elapse while the mutex is held

#### Scenario: Reconciliation cannot remove a prior resource
- **WHEN** removal fails, container absence cannot be confirmed, or the reconciliation allowance expires
- **THEN** Footman emits explicit diagnostics and continues startup or the new dispatch. It does not remove an associated snapshot while container absence is unconfirmed, extend the previous cleanup deadline, take over an active cleanup continuation, or rewrite a prior report

#### Scenario: Snapshot removal crosses the reconciliation deadline or fails
- **WHEN** Footman is ready to delete a snapshot after verifying its root binding and satisfying the applicable container absence and helper settlement conditions
- **THEN** it uses `shutil.rmtree` for the snapshot tree and checks the reconciliation deadline immediately before each call, not between individual deletions within that call
- **AND** a call already started may finish after the deadline; Footman diagnoses expiry and starts no further cleanup in that pass
- **AND** if removal fails, including with `RecursionError`, Footman diagnoses the failure, retains any ownership record, does not report the snapshot as deleted or restore partially deleted contents, and continues startup or admitted dispatch without rewriting the previous result

#### Scenario: Continue reconciliation after an isolated candidate failure
- **WHEN** snapshot removal fails or an individual results entry disappears between listing and inspection
- **THEN** Footman diagnoses and skips the affected candidate, retains the ownership record on removal failure, and continues checking independent candidates in the same pass while the original allowance remains
- **AND** a vanished entry does not authorize deletion of an unmatched snapshot, a record retired by this pass is not inspected again, and no new deletion starts after the deadline

#### Scenario: Remove the current run's snapshot during finalization
- **WHEN** a live run is eligible to remove its snapshot after verifying the root binding and satisfying the applicable container absence, helper settlement, and retention checks
- **THEN** Footman removes the verified snapshot tree with one `shutil.rmtree` call. If a cleanup deadline applies, Footman checks it immediately before the call, does not start after expiry, and does not interrupt a call already in progress
- **AND** if the call returns after cutoff, Footman diagnoses the overrun without renewing the budget
- **AND** if removal fails, including with `RecursionError`, Footman diagnoses the failure, continues independent finalization and publishes the result without claiming snapshot deletion. It preserves any existing ownership record and remaining snapshot contents, with no rollback or retry in that finalization. Snapshot removal does not delete the results directory or its logs and report

#### Scenario: A reconciliation helper is unsettled at cutoff
- **WHEN** the five-second allowance ends while a helper still owns cleanup work
- **THEN** Footman retains the same owner and continuation before leaving reconciliation, indexed by the affected resource identities, and allows unrelated dispatch to proceed. It does not signal, reap or release outside that owner or renew the cutoff
- **AND** later passes observe the retained owner without retrying its releases, diagnose and skip conflicting cleanup until settlement is verified, and revalidate any remaining resource before a new cleanup attempt. Shutdown reports incomplete settlement without treating local process exit as proof of cleanup

#### Scenario: Persist monotonic container creation state
- **WHEN** a run publishes `snapshot-owner.json` and proceeds toward Docker launch
- **THEN** `container.state` starts as `not_submitted` with `container.id: null`. Footman durably advances it to `creation_pending` with `container.id: null` before submitting the run's only `docker run`
- **AND** Footman durably advances to `created` only after verifying exactly one container with the exact ownership label and binding its full 64-character lowercase hexadecimal Docker ID in `container.id`. `created` does not certify presence or absence

#### Scenario: Reopen admission after failed startup with creation unproven
- **WHEN** Docker startup fails and creation remains `creation_pending`
- **THEN** Footman records the startup failure, available startup exit status and diagnostics in `result.json`, independently of creation state. It preserves the snapshot and ownership record; a live owner that proves the Docker client never started may instead roll back within the original cleanup budget without resetting the durable state
- **AND** Footman reopens admission after attempting result publication and confirming all existing execution and cleanup helpers have settled, without waiting for proof of container absence. This exception does not apply to a known container whose absence is unconfirmed. Later reconciliation may discover a late container but MUST NOT replay the failed run

#### Scenario: Durable creation publication fails after live container verification
- **WHEN** Footman verifies the full container ID and exact ownership label but fails to durably publish `created`
- **THEN** it does not start the configured command, reports the publication failure, and preserves the snapshot and ownership record. The original live owner attempts removal by the verified exact ID within the existing cleanup budget without rewriting the record to `creation_pending`
- **AND** Footman reopens admission only after the result publication attempt, independent confirmation of container absence, and local helper settlement. Failure before `os.replace` leaves `creation_pending`; an empty recovery query preserves the snapshot and record with diagnostics

#### Scenario: Revalidate a visible creation record after an interrupted sync
- **WHEN** directory sync fails after `os.replace` and a later pass sees a visible `created` record
- **THEN** reconciliation securely reopens it, verifies the full snapshot binding and saved full ID, and syncs the verified record and containing directory before deleting the snapshot or retiring the record. If the saved container is present, reconciliation verifies its exact ownership label before attempting removal
- **AND** reconciliation independently confirms absence of the saved ID and settlement of known cleanup owners before deleting the snapshot or retiring the record. On mismatch, uncertainty, or sync failure it preserves both artifacts and diagnoses within the existing allowance

#### Scenario: Restart while Docker creation may still be pending
- **WHEN** a server restarts with `creation_pending`, including a crash before submission after persisting that state
- **THEN** an empty or ambiguous ownership-label query, client exit or timeout, launch error, or absence of the old PID does not settle creation or reset the record to `not_submitted`. Footman preserves the snapshot and record, emits diagnostics and continues without replaying the old run
- **AND** if exactly one attributable container appears later, a subsequent pass verifies its full ID and exact ownership label and durably advances the record to `created`. Before deleting the snapshot or retiring the record, Footman independently confirms absence of the saved container ID and settlement of known cleanup owners

#### Scenario: Reconcile after a restart during container removal
- **WHEN** a new server starts after the previous server exited with container removal unconfirmed
- **THEN** no process-local helper ownership is inherited, and the old PID's absence is not evidence of Docker removal. Under the startup admission mutex the new server may remove a still-present orphan only after revalidating its exact container ID and ownership label, within the startup reconciliation allowance
- **AND** it independently confirms container absence before deleting the associated snapshot. On failure or uncertainty, it preserves the snapshot, emits diagnostics and continues startup. It never replays the previous request or configured command

### Requirement: Cross-container HTTP dispatch verification
Host HTTP acceptance SHALL verify that a client inside the agent container can invoke the host Footman service and receive the configured command result from a distinct test container launched and cleaned up by the host.

#### Scenario: Agent calls the host dispatcher
- **WHEN** the client in the agent container calls `http://host.docker.internal:<port>/mcp` through the deployment's actual access to the host-loopback listener
- **THEN** the client receives the command outcome, retained host evidence associates the call with execution in a fresh test container distinct from the agent container, and that test container is confirmed removed
