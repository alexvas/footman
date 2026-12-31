# Tasks

- **Minimal end-to-end tracer (P1):** dispatch a real staged fixture through MCP with one mapped-in-the-fixture non-root `user:group`, observe a complete `0:0` stdin archive at the Docker executable boundary, then observe identity resolution, the exact ownership operation, unchanged configured exec and the correlated retained result. This is protocol evidence, not real-host permission evidence.

EPHEMERAL_DIR: `/tmp/gorshochek/ephemeral/footman.git`

## Authority, evidence and storage

Use [design.md](design.md) for the contract, interfaces, non-goals, prerequisites and acceptance limits. The approved scope is the non-root ownership follow-up; it does not change rootless-copy P3, Pi HTTP P5, the image or the daemon. The streamed implementation supplies the production prerequisite; before P1 verify it is present at the candidate's actual boundaries. Preserve earlier completed work as history: do not reopen or regrade it with these gates. If the prerequisite is absent in the candidate, integrate the prerequisite rather than simulating it. Do not edit planning artifacts while applying this plan except completed checkboxes; seek a planning revision for changed obligations. Follow `AGENTS.md`, `docs/testing.md`, `docs/python-checks.md` and the descriptor/process lifecycle guides.

- **Repository:** enduring contracts, implementation, reusable tests/fixtures and reproducible check commands. Document only enduring conclusions. Do not make later execution depend on a previous run's files.
- **EPHEMERAL_DIR:** situational research transcripts, reachability maps, review findings, environment observations, complete temporary logs, run records, observed counts and before/after inventories. Organize under `EPHEMERAL_DIR/support-writable-non-root-snapshots/<phase>/<stage>/<run>/`. Use a fresh run directory per attempt. Do not store secrets. Capture complete non-secret stdout/stderr and the original command statuses; keep records only as needed for diagnosis and gate applicability.

| Phase | Independently observable outcome | Earlier deliverable consumed |
|---|---|---|
| P1 | Successful non-root ownership dispatch and unchanged root execution at the MCP/Docker executable boundary | Existing validated streamed copy, owned Docker execution and retained MCP publication from `fix-rootless-snapshot-copy` P1/P2; no dependency on its pending host evidence for local work |
| P2 | Preparation refusal is bounded, attributable and reconciled without exec | P1 VALIDATE: actual post-copy identity and ownership launch path, stable observations and successful root/non-root controls |
| P3 | Installed candidate is usable for the configured non-root user on the intended rootless daemon | P2 VALIDATE: final local product behavior and refusal contract; P1 validated dispatch path; operator preflight for the actual candidate, daemon and image |

## Shared stage and recovery protocol

1. **SEAMS:** inspect only; write no code or tests. Name caller/entry point, inputs, outputs, errors, required and prohibited effects, lifetime/ownership/cleanup, compatibility and independent oracles. For each RED obligation, confirm invocation and existing prerequisites by inspection, explain how the observation distinguishes a violation and why each double or invocation adapter is necessary and how it settles. Exit only when the boundary is within authority, the prerequisites are available, and the observations are reachable. Do not report observed failures from inspection.
2. **RED:** test final behavior through real internal paths without internal mocks; add only invocation/observation scaffolding outside the product. A missing API symbol is evidence only for an explicitly agreed API-shape assertion. It cannot count as behavioral RED or supply a prerequisite. Map each independently missing obligation to one or more meaningful nonzero runs reaching the intended observation; isolate masked assertions. Record obligations already met without manufacturing a failure. Freeze obligations, public interfaces, constraints and what constitutes a violation at exit, not the test mechanics.
3. **GREEN:** implement the minimum general behavior that satisfies the frozen slice. Use the phase slice and mandated regressions and explain why the implementation generalizes. Exit only when those checks pass without weakening the contract, ownership rules or the oracle.
4. **INTROSPECT:** review contract, independence, failure precedence, deadlines, resource ownership/settlement, regressions and unnecessary complexity. Refactor only while green and rerun affected checks after each change. Record dispositions; do not invent a refactor. Fix unmet current obligations here via recovery; separately scope added behavior. Exit when findings are resolved and affected checks pass.
5. **VALIDATE:** verify the final candidate with the documented prerequisites and commands. Record the revision, relevant local changes, environment, exact commands, statuses, counts, significant warnings and limitations. Distinguish historical checks from applicable evidence; repeat affected checks when checked code, tests or configuration change. Exit only with passing applicable checks and all phase criteria. Expected RED is not validation. Do not create later-phase tests until this phase passes VALIDATE.

**Decision authority.** The agent may revise means owned by the current phase when the same obligation, prior approvals and downstream guarantees still hold. For a changed observation, name the original violation and show that the new check still exposes it; reject weaker checks. For a changed obligation, identify its authority and owner. Revise autonomously only within explicit delegation and never over higher-authority requirements. A new public commitment, policy change, operator-owned decision, or unclear ownership affecting what callers may rely on requires approval; ask only the specific blocking question. Record the change, rationale and authority and repeat affected gates. Approval does not establish correctness.

**Recovery.** Return only the affected slice to the earliest unsupported gate. Unreachable or nondiscriminating observation returns to SEAMS; supply a missing prerequisite in an earlier validated slice, not a RED stand-in. Missing causal evidence with sound seams returns to RED. An implementation defect with sound seams and RED returns to GREEN. A defective obligation requires authority first, then SEAMS and affected RED. Unresolved review stays at INTROSPECT unless it invalidates an earlier gate. An unavailable validation environment stays blocked in VALIDATE unless it invalidates an earlier prerequisite. Repeat affected downstream gates only.

**RED attempts.** Preserve each attempt's exact command, complete output and actual exit status. For every exercised obligation, record the observation reached and its causal explanation. Incidental errors, blocked/sequenced-out assertions and missing prerequisites are diagnostic history, not RED. On re-entry repeat affected obligations; reuse unaffected evidence only with a rationale covering scenario, invocation, observation and cause. If a revised check establishes existing behavior, record it; do not break working code to force RED. Use named behaviors, not predicted counts, collection equality or frozen inventories; observed counts belong in run evidence only.

```mermaid
flowchart LR
    S[SEAMS] --> R[RED] --> G[GREEN] --> I[INTROSPECT] --> V[VALIDATE]
    V -->|all criteria met| D[Phase complete]
    R -.-> F{Earliest unsupported gate?}
    G -.-> F
    I -.-> F
    V -.-> F
    F -.->|contract or observation| S
    F -.->|failure evidence| R
    F -.->|implementation| G
    F -.->|review| I
    F -.->|validation only| V
```

Solid edges require the source stage's exit. Dotted edges reroute only the affected slice to its current or an earlier stage. Routing does not delegate decision authority. P3 is verification-only: its RED disposition identifies that there are no new product obligations, not a fabricated failure or a substitute for P1/P2 RED.

## Reproducible check commands

Run from the repository root using `docs/testing.md` prerequisites. The named slices are behavioral coverage, not fixed node inventories. During RED, invoke the affected test module/case with the same interpreter and pytest options, recording each actual command. For GREEN/INTROSPECT, run relevant suites below and lifecycle regressions affected by the implementation. For every VALIDATE, run phase slices and project-mandated prior regressions, format Python separately when changed, and run the complete unscoped gate. For packaged candidate validation, run the documented build/help and exact-wheel installation/import/help checks from `docs/testing.md`; do not identify a candidate by base revision alone.

```sh
# Configuration and scaffold
.venv/bin/python -m pytest tests/test_configuration.py tests/test_scaffold.py -n 8 --dist worksteal --tb=short -q
# Launcher
.venv/bin/python -m pytest tests/test_launcher.py tests/test_launcher_execution.py tests/test_launcher_validation.py tests/test_launcher_copy_streams.py tests/test_launcher_faults.py tests/test_launcher_boundaries.py -n 6 --dist worksteal --tb=short -q
# Dispatch acceptance
.venv/bin/python -m pytest tests/test_dispatch_acceptance.py -n 8 --dist worksteal --tb=short -q
# Host acceptance and cleanup contracts (Docker-free)
.venv/bin/python -m pytest tests/test_host_acceptance_contracts.py -n 8 --dist worksteal --tb=short -q
.venv/bin/python -m pytest tests/test_host_cleanup.py -n 8 --dist worksteal --tb=short -q
# HTTP admission and retained transfer faults
.venv/bin/python -m pytest tests/test_mcp_http_admission.py -n 8 --dist worksteal --tb=short -q
# Dispatch lifecycle
.venv/bin/python -m pytest tests/test_dispatch_lifecycle.py tests/test_dispatch_confirmation.py tests/test_dispatch_deadlines.py tests/test_dispatch_cleanup_faults.py -n 4 --dist worksteal --tb=short -q
# Owned processes and stdin
.venv/bin/python -m pytest tests/test_process_stdin.py tests/test_process_lifecycle.py tests/test_process_orthogonal_results.py tests/test_process_single_collection.py -n 8 --dist worksteal --tb=short -q
# Separate write step, then final gate
.venv/bin/ruff format src tests host_tests scripts
scripts/check-green
```

Preserve one complete gate log with commands, cleanup records and actual overall status. The gate runs all four fast checks and stops before pytest if any fail; pytest groups run in order and stop at the first failure. No scope/fix arguments, skips, xfails, xpasses or warning suppression. Rerun checks invalidated by candidate changes; a nonzero invocation is never a pass.

## 1. P1 — Successful configured ownership dispatch

**Outcome and public boundary:** existing installed MCP `run_privileged_command` with operator TOML, observed at the real service, Docker executable and retained `result.json`. The launcher slice also checks literal argv and root controls without SDK overhead. Scope: successful normalized transfer followed by correct identity and ownership preparation, or root bypass, then the original configured exec. Excludes fault matrix, real Docker permission proof and unrelated protocol changes.

| Obligation | Invocation and existing prerequisite | Independent observation and intended RED violation |
|---|---|---|
| TOML identity compatibility and validation | Load real TOMLs through the public configuration loader; exercise the loaded identities through the existing launcher boundary to observe Docker argv and root bypass. | Require integer and string `0` to bypass probes, integer and string `123` to give the same `-u` value, and leading-zero strings and existing named/group forms to retain their spelling. Check the default `"root"` and its UID-only path, ASCII-only numeric recognition (Unicode digits never trigger numeric-root bypass), both bounds of the standalone UID range, negative integers, oversized integer and decimal-string values, booleans, floats and other unsupported types. Reject invalid numeric values/types before Docker. The old parser's rejection of valid integers exposes the gap; preserve existing correct rejections and string behavior. |
| Non-root tracer and order | Use the staged-fixture MCP flow in `tests/test_dispatch_acceptance.py` with a distinct configured user and group. The real dispatcher, reservation/export, Docker executable double, archive reader, ownership journal, exec and publication all exist from streaming P1/P2. | Derive expected staged bytes/modes/link/`0:0` from fixture, and expected UID/GID from external responses chosen to differ from host IDs and each other. Require transfer EOF before identity and ownership, then unchanged configured exec and same full-ID result. The old flow reaches exec/result without the required preparation; a stub rejection is not RED. |
| Numeric, named, group-override and root paths | Invoke `ContainerExecution.execute` through the sequenced launcher harness with the existing staged source, configured command and exact-ID inspection. Program the executable to respond independently to literal identity operations if invoked; allow existing exec to complete. | Observe identity argv using the same configured user token, numeric ownership operand based on the observed effective IDs, and one literal destination (including a path with special characters). Named UID zero and numeric zero do not invoke ownership; distinguish required named UID resolution from a root bypass that was already correct. Confirm no host metadata change independently of archive ownership. Missing or misordered helpers, token substitution, path splitting and unwanted chown are violations. |
| Retained preparation order and host oracle compatibility | Invoke the real MCP/launcher success paths above, and exercise `verify_run` and `verify_cleanup_protocol` in `tests/host_acceptance_assertions.py` through the existing Docker-free host acceptance and cleanup contracts. For the consumer assertion in RED, pass an authored manifest fixture with the required sequence to the existing verifier; this is verifier input, not evidence that Footman emits it. | Compare the manifest to the external executable journal and the independently authored branch from the design. Require exact order, real argv and status, correct root bypass, and the existing optional ownership-check prefix and exact-ID cleanup suffix. The old verifier rejects a conforming named-root UID record; it must also reject missing, reordered, unexpected or invented preparation records for the chosen branch. Keep the configured command separate from infrastructure. |

**P1 boundary checks to carry into implementation.**

- `load_configuration` currently routes `user` through the nonempty NUL-free string validator. Keep that protection for strings. Move the existing `user = 0` rejection in `tests/test_configuration.py` to positive coverage; test boolean rejection independently. Check zero spellings such as `"000"`, `"0:0"` and `"0:staff"`, and use negative bypass controls for signed-zero spellings, non-ASCII digits, an empty group, extra colons, and an out-of-range numeric group. Footman's bypass grammar is intentionally narrower than the engine parser; these controls do not require rejecting every such string at configuration load. Docker remains responsible for resolving or rejecting a supplied group. Upstream Docker 29.10.2 uses decimal parsing and the signed 32-bit nonnegative ID range on both Linux exec resolution paths ([Moby user parser](https://github.com/moby/moby/blob/docker-v29.10.2/vendor/github.com/moby/sys/user/user.go), [containerd user resolution](https://github.com/moby/moby/blob/docker-v29.10.2/vendor/github.com/containerd/containerd/v2/pkg/oci/spec_opts.go)); this does not establish which path or mapped IDs are in use on the host.
- Place the gate after the successful copy return and transfer settlement in `ContainerExecution.execute`, before configured command argv is assembled. Use the existing staged MCP fixture, but classify the exact UID/GID/ownership argv separately in the external Docker peer: it currently treats these execs as the configured command. Observe copy invocation independently of EOF, and distinguish EOF from a successful exit by holding or failing copy after EOF. Expected operation order must come from the authored scenario, not the journal or manifest under test.
- Both host consumers of `_expected_infrastructure` need the authored preparation branch: `verify_run` via `host_tests/execution.py`, and `verify_cleanup_protocol` via both `mcp_timeout` and the installed-wheel retained cleanup path in `host_tests/cleanup.py`. Preserve each caller's existing checks for successful removal and exact-ID absence. In particular, the named-root timeout occurs after successful preparation; do not treat it as an unattempted probe.

Scaffolding in RED may teach the existing executable doubles to record and answer identity/ownership calls and permit either complete sequence; it never runs or substitutes the producer, resolves identity in Footman, or grants a real permission capability. Record copy start independently of EOF if needed to distinguish order. Use existing fixture ownership/child settlement; do not add alternate cleanup authority or mock dispatch internals.

- [x] 1.1 **SEAMS** — Deliver the P1 reachability map. Exit when each row can reach its boundary before the new behavior exists: TOML inputs reach configuration loading, existing valid strings reach actual exec/result, the double distinguishes preparation from configured exec, and the existing host verifier receives independent authored expectations.
- [x] 1.2 **RED** — Deliver P1's causal assertion record from the Configuration, Launcher, Dispatch acceptance and Docker-free Host acceptance/cleanup slices (focus individual cases for masked obligations). Exit when the distinct producer and verifier gaps are exposed and existing protections are mapped separately.
- [x] 1.3 **GREEN** — Deliver integer UID support in the existing TOML field, the post-copy gate, exact result ordering and corresponding strict host oracle. Update both success and cleanup consumers of the old five-operation sequence, including named-root success and post-copy timeout; do not infer expected preparation from the manifest being checked. Document the probe and ownership-helper prerequisites. Keep `examples/footman.toml` as the sole annotated TOML example and remove `docs/footman.toml.example`; audit live references, keep the existing example loadability test on the canonical path, and preserve any P5-specific guidance needed by `docs/http-p5-acceptance.md` as procedure text rather than a second example file. Next to `user`, add a comment showing equivalent `user = 1000` and `user = "1000"` forms and a `user:group` example; explain that `0` or `"0"` skips identity probes, while the default `"root"` is resolved with `id -u`. Keep the active example value unchanged. Replace the obsolete no-chown comment with the post-copy ownership rule for the disposable tree and distinguish it from unchanged modes and operator-owned ancestor traversal. Include fail-closed behavior from the start. Exit with passing P1 slices, including host acceptance/cleanup contracts, and unchanged staged export, configured inputs and exact-ID cleanup expectations.
- [x] 1.4 **INTROSPECT** — Deliver the P1 review disposition. Check helper ordering, identity token fidelity, result compatibility, literal operands, host immutability and fixture independence; exit with resolved findings and passing affected checks.
- [x] 1.5 **VALIDATE** — Deliver final P1 evidence. Run Configuration, Launcher, Dispatch acceptance, Docker-free Host acceptance/cleanup and required regression/build/gate commands above. Exit when the traced transfer, ownership and exec are independently correlated with one retained result, root behavior is preserved and all applicable checks pass. This supplies the real preparation path for P2.

## 2. P2 — Bounded and attributable preparation refusal

**Outcome and public boundary:** actual launcher/supervisor and installed MCP result with the external Docker process and exact-container cleanup observation. Consumes P1's validated product launch path and independent success control. Scope: bad probe output and unsuccessful/unfinished identity or ownership operations, refusal sequencing, failure precedence and settlement. Excludes changes to transfer/cleanup contracts and real-host acceptance.

| Obligation | Invocation and available prerequisite | Independent observation and intended violation |
|---|---|---|
| Probe validation and copy refusal | Use the real launcher with P1's UID/GID helpers and the existing staged-copy fault harness. The executable emits bad/multiple numeric records, a nonzero status with plausible bytes, holds output/EOF, or fails copy independently. Exercise UID and GID causally, using a valid nonzero UID when testing GID. | Require the appropriate infrastructure failure and actual or unknown status, no ownership helper after bad identity, no identity after failed transfer, and no configured exec. Require exactly the attempted preparation prefix in the manifest, compared with the invocation journal (and an explicit launch-failure observation if no executable starts). An incorrectly accepted ID, helper invoked beyond its gate, or an unattempted preparation record is a violation. |
| Ownership failure after a prefix of work | Use P1's ownership command through the real MCP service; let the executable record partial simulated work before nonzero exit, delay past the existing cutoff or receive external interruption. P1 and existing lifecycle harnesses supply reachable exact-ID cleanup and publication. Use the existing acquired-helper fault boundaries for launch/collection and release cases. | Compare actual subprocess status/operations with retained output and exact-ID removal plus independent absence confirmation. Require no configured exec, second ownership attempt, root fallback or fresh budget; if original owned resources remain unsettled, apply existing retention/admission rules. The journal independently distinguishes partial work and a started helper from a completed one. A simulated partial action does not prove actual chown semantics. |
| Release precedence and repeat observation | Use the existing launcher/owned-process fault seams with P1's new helpers only where acquisition or release paths are involved. Do not stub product failure routing to produce the expected manifest. | Assert operation-plus-ordinary-close, sole-close, interruption and repeated observation, and independent settlement where applicable, with exact once-only release and preserved primary failure. An authority being retried or a failure masked by release is a violation. |

Use the actual executable and support already present in launcher, dispatch deadline/cleanup and MCP admission tests. Reuse existing child ownership and settlement, but pass the original absolute cutoff to each preparation helper; the ordinary non-copy launch path currently passes a relative duration. Distinguish a helper that was never attempted because the deadline expired before launch from an attempted launch with unknown status. Verify that helper failure or settlement does not inherit the configured command's cleanup policy or change the late-settlement rules. Add only external failure stimuli and independent journals in RED. A deadline case must demonstrate the designated helper was reached; a copy/init timeout does not establish a preparation timeout. A signal case must identify the process and retain its status; do not infer interruption from a long elapsed time. Existing protection added as part of safe P1 implementation is not independently missing and must not be disabled to create RED.

- [x] 2.1 **SEAMS** — Deliver the P2 fault reachability map. Exit when the intended helper, stimulus, status/EOF observations and exact-ID cleanup/retained result are reachable and distinguishable, without a missing later behavior supplying the observation.
- [x] 2.2 **RED** — Deliver the mapped refusal evidence from the Launcher, HTTP admission and Dispatch lifecycle slices. Exit with causal nonzero results for independently absent behavior and separate passing observations for existing protections; exercise masked missing causes separately.
- [x] 2.3 **GREEN** — Deliver any missing failure containment and coverage at the same production seams. Run Launcher, Dispatch lifecycle, HTTP admission and Owned processes; document actionable failure attribution and cleanup expectations. Exit when all refusal/settlement cases pass and successful P1 dispatch still works.
- [x] 2.4 **INTROSPECT** — Deliver the failure-path review disposition. Check timeout/interrupt, status and attribution separation, failure precedence, exact-ID reconciliation, late settlement and oracle independence. Exit after resolving findings and rerunning affected checks.
- [x] 2.5 **VALIDATE** — Deliver P2's final local evidence and candidate identity. Run the affected suites, Dispatch acceptance and the required build/exact-wheel and full gate checks above. Exit with all local acceptance criteria and prior behavior passing. Hand off the exact smoke-tested wheel file, its SHA-256, the vetted install/build-info observations and the candidate's revision and build inputs; keep this handoff available for P3 without treating it as host proof.

## 3. P3 — Isolated operator-only rootless acceptance

**Outcome and public boundary:** exact installed candidate, real rootless Docker, actual configured command and retained MCP result, with independent staged/host and exact-ID observations. Consumes the P2 validated candidate and P1 traced path. No new product behavior, new transport mode, daemon/image changes, or Pi P5 run. Host prerequisites must be met before executing the candidate against this daemon. Any newly discovered product gap returns to the owning slice by recovery.

| Obligation | Invocation and prerequisite | Independent discriminating observation |
|---|---|---|
| In-container non-root access and source fidelity | Existing MCP tool and P2 exact wheel; operator-owned isolated TOML with an approved mapped non-root identity and traversable parent. Prepare a clean Git index with staged nested content, executable and internal link; separate source/output paths and derive expectations before dispatch. | The configured command itself reports actual UID/GID, ownership/modes, staged bytes and link target before mutation, then reads, modifies and creates files inside the nested `0700` directory. Check bytes after mutation. Compare host staged inputs and available export metadata independently during the run. Root execution, a writable external cache or `stat` without mutation cannot satisfy this check. |
| Ownership confinement and root control | Use the same host prerequisites and fixture contract, and the independently inspected utility behavior using a separate disposable sentinel fixture as defined in the design. Root control uses root in TOML and the same copy path; the separately documented host regression remains distinct from proof of non-root behavior. | Require evidence of no following an external sentinel via the ownership utility, unchanged unrelated path/ownership, root `0:0` and no ownership helper on root control. Correlate full ID across copy, preparation, command and durable result; require a successful exact-ID absence query for each measured run. A successful in-tree `stat` on a symlink target alone cannot distinguish dereference. |

**Host handoff.** The agent prepares the reusable fixture and acceptance-only runner `scripts/verify_non_root_snapshot.py` in P3 GREEN, based on the existing installed MCP SDK harness and fixture conventions, without invoking Docker. It must accept the deployment and two operator TOMLs, launch only isolated services using those inputs, record actual result paths, IDs and statuses, and fail nonzero if a required observation is missing. This is not a production entry point. Run the commands below only on the intended host, from the exact candidate checkout, as `docker-dev` on `fua` without sudo. Install the P2 wheel directly, not with `scripts/deploy-footman`. In a dedicated shell with `EPHEMERAL_DIR` set to the value above, use the approved external absolute wheel path and P2 SHA-256, plus an external P3 run directory under `EPHEMERAL_DIR` for the install report and deployment. Use the approved dependency sources from the build/install prerequisites. Stop at the first failed or mismatched check. Match installed `--build-info` to the P2 handoff before starting the isolated configurations per `docs/mcp.md`. Do not stop or reconfigure the live service, change daemon context/store or networking, pull an image, or expand privileges. Gate measured dispatches on verified install, tools, paths, approved mapped account/group and matching provenance. The separately recorded host regression builds its own artifact from the same source candidate; retain its own provenance and result, not as proof of the dedicated wheel's identity.

```sh
# p2_wheel and p2_sha256 come from the P2 handoff; run_dir is the external P3 run directory.
set -eu
printf '%s  %s\n' "$p2_sha256" "$p2_wheel" | sha256sum --check --strict
deployment=$(mktemp -d "$run_dir/deployment.XXXXXX")
python3.14 -m venv "$deployment/venv"
install_report=$run_dir/p2-wheel-install.json
"$deployment/venv/bin/python" -m pip --disable-pip-version-check install --report "$install_report" "$p2_wheel"
jq -e --arg digest "$p2_sha256" \
  '[.install[] | select(.metadata.name | ascii_downcase == "footman")] | length == 1 and .[0].download_info.archive_info.hashes.sha256 == $digest' \
  "$install_report"
"$deployment/venv/bin/footman" --build-info
# Stop unless build-info matches the P2 installed build record.
docker --context rootless info --format 'id={{.ID}} root={{.DockerRootDir}}'
docker --context rootless image inspect --format '{{.Id}}' jigbox:latest
# P3 acceptance-only runner, delivered in GREEN; use two approved absolute TOML paths.
DOCKER_CONTEXT=rootless python3.14 scripts/verify_non_root_snapshot.py \
  --deployment "$deployment" --non-root-config "$non_root_toml" --root-config "$root_toml"
# After each dedicated measured run, using its retained full container ID:
docker --context rootless ps -a --no-trunc --filter "id=$container_id" --format '{{.ID}}'
# Separate host regression, not the dedicated non-root observation:
DOCKER_CONTEXT=rootless ./scripts/verify_host_acceptance.py jigbox:latest
```

Record the actual engine build and storage backend; treat source inspection as a compatibility reference, not host evidence. Before the measured dispatches, verify the approved image can launch `id` under the selected non-root `-u` from the helper's working directory before re-ownership, that the root ownership helper has authority over the disposable tree, and that its physical traversal changes a disposable symlink's ownership without affecting its separate target. Use an out-of-tree sentinel for that utility control, not an external link in the staged export. Match the daemon/store and approved image to the existing streaming prerequisite's intended-host handoff; a mismatch blocks before candidate dispatch, and must not be repaired by changing the host. Record command/status/stdout/stderr for both preflight and each measurement, installed provenance, image and identity observations, dedicated fixture expectations, results, and successful empty absence listings. Return evidence outside the repository; do not accept historical standalone probes as a candidate run.

### Disposable image helper preflight

Run only as `docker-dev` on `fua`, in Bash, after the daemon/store and image ID match the approved handoff. Record the server build and storage backend, then set `image` to the approved full image ID, `user` to the approved `user:group`, and `expected_uid` and `expected_gid` to the independently approved decimal IDs. Do not derive the expected IDs from `id` output. Run only the disposable probe below, not against an existing container or the live service. No sudo, pulls, mounts or privilege escalation. Use the approved image startup arguments; the example uses `sleep infinity`.

```bash
docker --context rootless version --format 'server={{.Server.Version}} commit={{.Server.GitCommit}}'
docker --context rootless info --format 'id={{.ID}} root={{.DockerRootDir}} driver={{.Driver}} status={{json .DriverStatus}}'
```

```bash
(
  set -euo pipefail
  : "${image:?approved full image ID required}" "${user:?approved user:group required}"
  : "${expected_uid:?approved UID required}" "${expected_gid:?approved GID required}"
  [[ $image =~ ^sha256:[0-9a-f]{64}$ && $expected_uid =~ ^[1-9][0-9]*$ &&
     $expected_gid =~ ^(0|[1-9][0-9]*)$ ]]
  d=(docker --context rootless)
  cid=$("${d[@]}" run --detach=true --pull=never -- "$image" sleep infinity)
  [[ $cid =~ ^[0-9a-f]{64}$ ]]
  printf 'probe container: %s\n' "$cid"

  cleanup() {
    local rc=$? remaining
    if "${d[@]}" rm -f "$cid" >/dev/null &&
       remaining=$("${d[@]}" ps -a --no-trunc --filter "id=$cid" --format '{{.ID}}') &&
       [[ -z $remaining ]]; then
      printf 'confirmed absent: %s\n' "$cid"
    else
      printf 'cleanup not confirmed: %s\n' "$cid" >&2
      (( rc != 0 )) || rc=1
    fi
    exit "$rc"
  }
  trap cleanup EXIT

  # Use the configured identity and inherited helper cwd before any chown.
  uid=$("${d[@]}" exec -u "$user" "$cid" id -u)
  gid=$("${d[@]}" exec -u "$user" "$cid" id -g)
  printf 'effective uid=%s gid=%s\n' "$uid" "$gid"
  [[ $uid == "$expected_uid" && $gid == "$expected_gid" ]]

  "${d[@]}" exec -u root "$cid" sh -eu -c '
    base=$(mktemp -d)
    mkdir -m 0700 "$base/tree" "$base/outside"
    touch "$base/outside/sentinel"
    ln -s ../outside "$base/tree/link"
    before=$(stat -c "%u:%g" "$base/outside" "$base/outside/sentinel")
    test "$(stat -c "%u:%g" "$base/tree")" != "$1:$2"
    test "$(stat -c "%u:%g" "$base/tree/link")" != "$1:$2"

    chown -h -R -P -- "+$1:+$2" "$base/tree"

    test "$(stat -c "%u:%g" "$base/tree")" = "$1:$2"
    test "$(stat -c "%u:%g" "$base/tree/link")" = "$1:$2"
    test "$(readlink "$base/tree/link")" = ../outside
    test "$(stat -c "%u:%g" "$base/outside" "$base/outside/sentinel")" = "$before"
    printf "OK: tree and link ownership changed; external target unchanged\n"
  ' sh "$uid" "$gid"
)
```

Capture the exact invocation, complete output and actual outer status in the external run record. Require status zero, the expected IDs, the ownership marker, and successful empty absence confirmation for the same full ID. A failure blocks measured dispatch; do not retry or repair during the probe. This validates image prerequisites for the selected identity only. It does not exercise Footman, establish the candidate wheel identity, or replace either measured control.

- [x] 3.1 **SEAMS** — Deliver the host-ready invocation and oracle map. Exit with the matching P2 wheel checksum, install report and installed build-info, matching host preflight provenance, approved isolated paths and mapped UID/GID, declared image helpers and operator agreement on both measured controls, before any candidate test dispatch. Tool behavior that requires live execution is a runtime gate on disposable inputs before the measured dispatches, not an observation claimed at SEAMS.
- [x] 3.2 **RED** — Deliver a verification-only disposition: no independently missing product obligation belongs to P3. Exit after mapping every host assertion to P1/P2's intended behavior and marking historical observations as historical. Do not deploy a broken baseline just to manufacture RED.
- [x] 3.3 **GREEN** — Deliver the packaged acceptance fixture and operator command with independently derived expectations and explicit exact-ID checks, reusing existing harnesses. Exit after local fixture/command validation and a confirmed isolated installation of the P2 candidate; no new production behavior.
- [x] 3.4 **INTROSPECT** — Deliver the readiness review. Exit after confirming non-root mutation is attributable to the configured command, the no-follow check discriminates the violation, the root control and cleanup queries are independent, and the live service is outside the measured scope.
- [ ] 3.5 **VALIDATE** — Deliver actual operator evidence for both dedicated runs plus the separate host regression and final applicable full gate on the exact candidate. Exit only with the mapped observations in both rows, successful exact-ID absence for both runs, separate passing host regression and applicable local checks. Do not reuse rootless-copy P3 or HTTP P5 evidence as a substitute.

## Remaining blockers

- **P3.1 and dependent P3 host actions:** the final installed candidate does not exist until P2 VALIDATE and the agent lacks Docker access on `fua`. At P3 SEAMS the operator must run the preflight above on `fua` as `docker-dev`, return exact outputs/statuses, the confirmed install digest and installed build identity, and confirm the isolated fixture paths and the approved mapped non-root `user:group` for the intended local `jigbox:latest`. A missing/mismatched P2 wheel, install report or installed build record blocks all dedicated dispatches; do not rebuild as a substitute unless P2 first revalidates and hands off the replacement wheel. If the image lacks the required helper behavior or usable identity, stop before the dependent dispatch and report the actual observation. Do not substitute an image, account or daemon without operator approval. This blocks host actions only; P1/P2 do not depend on these observations.
- No other planning blockers are known. If project validation prerequisites are unavailable when needed, apply the shared recovery rule without declaring a pass.
