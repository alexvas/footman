# Design

## Context

`deploy-footman` uses `pip wheel` on its on-disk source checkout. The ordinary and acceptance command `uv build` builds an sdist from that source and a wheel from the sdist. The wheel step need not have access to the original Git state. Both installed entry points use the startup CLI, which currently requires `--config` for service startup. See [proposal.md](proposal.md) and [the delta](specs/host-deployment/spec.md).

## Goals / Non-Goals

Keep the existing deployment and ordinary packaging frontends, transfer provenance through the archive boundary, and read it from the installed distribution. Do not freeze source, include `.git` or patches in distributions, assert reproducibility or authenticity, lock dependencies, or collect live MCP evidence. PEP 660 editable installs are development links, not distributable wheel artifacts in this contract; absent provenance does not prevent service startup.

## Public and archive interfaces

```text
scripts/deploy-footman
  builds the on-disk source; stdout on success: one absolute deployment path
  installs the wheel built by this invocation; Git observation is best-effort
  build/install failure: nonzero, diagnostic on stderr, no usable path on stdout

uv build [SOURCE]
  default for a directory: source -> sdist -> wheel
  sdist member: <sdist-root>/_footman_build_source.json
  clean source:   {"commit":"<full HEAD commit object ID>"}
  changed source: {"commit":"<full HEAD commit object ID>","source":"working-tree"}
  unknown source: {"commit":"unknown"}
  wheel member and installed resource: footman/build-info.json
  record: source fields plus "version" from the same wheel's package metadata

footman --build-info
python -m footman --build-info
  valid record, including commit="unknown": JSON on stdout, exit 0
  missing, unreadable or invalid installed record: diagnostic on stderr,
                                                    nonzero, no provenance on stdout
  incompatible with --config; no config access, checkout lookup or listener

footman --config CONFIG.TOML
  unchanged foreground service startup path
```

## Decisions

1. **Attribute a Git observation to the actual source root.** Use the full object ID of `HEAD` resolved as a commit and porcelain status with explicit staged, unstaged and non-ignored untracked coverage. Use the source root, not the caller's current directory, and prove that Git's top level is that root before reading its revision. Support a `.git` file as used by a linked worktree; a non-Git directory nested inside an unrelated checkout is not that checkout. Prevent inherited repository/index selectors from redirecting the observation, and disable optional locks so status does not refresh the index. An unavailable executable, checkout, `HEAD` or status is unavailable evidence, not a clean assertion: if the build cannot establish source provenance it emits `unknown` with no marker. Respect the builder's existing Git trust configuration: do not add a `safe.directory` override, change Git configuration, or adjust filesystem permissions. A Git trust refusal can therefore yield `unknown` even when the outer acceptance helper can independently observe a revision using its own authorized Git policy. Interruption and lifecycle/packaging failures are not Git-unavailable inputs and must not be converted to successful packaging.

   Use one `OwnedProcess.stream` collection for each Git helper. Collect `git status --porcelain=v1 -z --untracked-files=all` with `capture_limit=0` and remember only whether any stdout bytes arrived; keep draining both streams. A complete, settled zero exit with stdout EOF and no bytes means clean. A nonzero exit, even with emitted rows, cannot establish cleanliness or dirtiness. For `HEAD` use a bounded collector that records overflow explicitly and validates exactly one full commit object ID for the repository's object format, on successful EOF; do not accept a suffix of `OwnedProcess`'s bounded diagnostic tail as an object ID. The checkout path observation also requires complete output. Preserve the distinction between an unavailable Git result and an interruption, incomplete stream or unsettled cleanup. Do not treat missing stream evidence as zero bytes.
2. **Carry source fields, not a pre-rendered installed record.** In the actual checkout, observe Git and do not accept a stale archive carrier as a substitute for an unavailable checkout observation. Outside a checkout, consume a valid carrier from the sdist root; if absent or unusable, use `unknown`. In either case take `version` from Hatchling's resolved metadata for the wheel. A carried revision describes the archive's source at creation, not the directory it was extracted into or the authenticity of a third-party archive. Do not write either record into the checkout.
3. **Delegate archive creation to pinned Hatchling through the authorized adapter.** The operator-approved [privileged-test-dispatch delta](specs/privileged-test-dispatch/spec.md#scenario-predictable-build-destinations-and-safe-repeat-builds) supersedes only the direct backend declaration in the design §7 profile, and applies to all three independent validators. Pinning the library alone would not satisfy the earlier contract. The candidate uses an in-tree PEP 517 adapter at `src/_footman_build_backend.py`, configured with `backend-path = ["src"]` and `build-backend = "_footman_build_backend"`, retaining `hatchling==1.27.0` as the backend dependency. For standard sdist and wheel builds, configure the pinned Hatchling `SdistBuilder` or `WheelBuilder` with a per-invocation `force-include` mapping from the owned scratch record to the target member. Hatchling then writes `PKG-INFO`, wheel metadata and `RECORD` normally. Its builders accept an in-memory configuration and resolve the normalized wheel version from it; the stock `hatchling.build` entry point does not pass `config_settings` through as build configuration. Include the adapter and its local dependencies in the sdist under `src/`, outside the installed Footman package where possible, and keep metadata preparation and editable entry points delegated. The adapter owns scratch across the entire builder invocation with explicit cleanup on success, error and interruption; do not rely on a Hatchling `finalize` hook, which does not run if a build fails. Resolve and check the scratch parent before creating anything: the scratch record and the builder's own temporaries must be outside the real source tree, even if `TMPDIR` points inside it or through a symlink. Prefer the configured temporary root when suitable; otherwise use an existing usable platform temporary root outside the source tree. Select it without calling `tempfile.gettempdir()` against an unvalidated environment or cache (the default lookup can probe candidates by writing). If none is usable, fail the packaging operation before invoking Hatchling instead of falling back into the source. In Hatchling 1.27.0 an external forced file reserves its archive destination against normal file selection. Use that rule to ensure exactly one member for the record, including when repackaging a source tree extracted from an sdist that already contains the carrier. When the carried record is an input, read it before publishing the new scratch record; never edit the carried input in place. This avoids rewriting finished archives, changing deployment's input tree, or switching either `pip wheel` or `uv build` to a different frontend. Preserve the existing interruption fixture's real build-hook boundary; the per-call inclusion mapping need not replace its `custom` hook.

   **Scope the temporary root to the entire build.** In pinned Hatchling, both `SdistArchive` and `WheelArchive` call `tempfile.mkstemp()` without `dir=`. Create the adapter workspace with an explicit validated external parent. Before constructing or invoking either builder, scope both Python's `tempfile.tempdir` cache and the build process's `TMPDIR`/`TEMP`/`TMP` defaults to that workspace; setting environment variables alone cannot displace a previously cached directory. Keep the scope active through archive creation, hooks and builder termination; consume or close the builder iterator within it. Run in the isolated PEP 517 build process, with no overlapping mutation of process-wide temp settings in that interpreter. Restore the prior cache and environment (including absent keys) and release the workspace on success, failure or interruption with ordinary cleanup errors subordinate to an active failure. Do not change the requested artifact output location; it is distinct from scratch.
4. **Keep the acceptance profile narrow.** Update the exact `[build-system]` match in `src/_footman_acceptance.py`, `tests/acceptance_build_support.py`, and `tests/mcp_wheel_support.py` for the one reviewed Footman backend declaration. Keep the exact `[tool.hatch]` profile, pinned dependency, destination predictions and ambient override refusals. The adapter and local dependencies are already within recognized `src/` build inputs; require the sdist to actually contain the files needed for rebuilding. The acceptance artifact binding still hashes the exact whole wheel; the installed module-origin inventory still concerns Python modules, not package data. `scripts/run_host_acceptance.py` already accepts a regular `footman/build-info.json` member under its package-path rules. Do not add report fields or change its archive-path rules, manifest schema, or standalone collision or deletion authority. Do not require equality between the embedded `commit` and the independently observed acceptance revision: they have different observation boundaries, and the former never substitutes for the latter or for the whole-wheel digest. An existing independent legacy/baseline fixture may remain historical; update current fixtures that purport to represent the candidate profile rather than making the guard accept arbitrary backends.
5. **Inspect only the selected installation.** Route `--build-info` before config loading and server startup. Validate the installed record before printing, accepting `unknown` as a valid value rather than falling back to Git or synthesizing a partial record. Preserve stderr/error precedence and existing `--config` behavior. Apply the repository's descriptor/process ownership rules to new acquisitions in the backend and runtime as well as test helpers.

## Risks / Trade-offs

- The checkout can change between Git observation and archive creation. The existing stable-checkout prerequisite still applies, and the record makes no immutable-input claim.
- A successful `--build-info` reports metadata recorded by the build, not independent proof that a distribution came from the reported checkout. The archive carrier is not a signature or a live-run report.
- The PEP 517 adapter is part of the reviewed build input. Keep its boundary narrow; do not introduce a general backend override or change host acceptance semantics. Continue verifying ordinary locked help and editable support separately from the noneditable wheel.

## Overlapping capability deltas

`add-host-mcp-http-transport` retires `Owned test-client stdio transport` and carries its applicable scenarios into `Executable HTTP protocol verification`. The authorized adapter clauses attach to the surviving *Predictable build destinations and safe repeat builds* scenario, not to the continued existence of the stdio requirement. Whichever change syncs first, the resulting HTTP requirement must use the same exact adapter profile across all three validators. The HTTP transition still removes the retired stdio requirements, keeps all other HTTP scenarios, and preserves the separate generic owned child stdin foundation. Never resurrect a removed requirement or retain the old backend profile as a fallback. The pending delta targeting the older requirement is not safe to replay after HTTP migration; the pending HTTP addition with the older backend profile is not safe to apply unchanged.

## Migration Plan

Rebuild and reinstall to gain the new record. Older installs without it can still run with `--config`, but inspection must report absence. Keep task 5.6's guest and shutdown evidence outside packaging. Sync the baseline `host-deployment` capability before syncing this delta.
