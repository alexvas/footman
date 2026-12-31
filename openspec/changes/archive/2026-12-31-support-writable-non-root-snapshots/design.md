# Design

## Authority and contract

The [proposal](proposal.md) scopes this follow-up; the [permissions delta](specs/privileged-test-dispatch/spec.md) defines the observable requirements. The streamed-copy contract from `fix-rootless-snapshot-copy` remains a prerequisite: copy the staged tree as container `0:0`, preserving staged bytes, modes and literal symlinks. For non-root execution, prepare **only** the disposable container copy after the transfer succeeds. The approved root deployment on `fua` remains a supported path and does not recursively change ownership. Prior streaming evidence does not prove these new behaviors.

The exporter materializes directories as `0700` and regular files as `0644`/`0755`; owned modes already grant the intended access to the owner. Do not widen modes, set ACLs, capture ignored or unstaged files, change host metadata or mappings, provision accounts, manage the image or daemon, or change the configured command identity, cwd, or MCP interface. The only TOML schema change is accepting an integer UID in the existing `user` field. Parent traversal, stable symlink-free destination ancestors, a writable destination filesystem, and external caches/dependencies remain operator responsibilities. The created destination must not acquire mounts or be concurrently mutated by image processes during preparation.

## Dispatch interface

```text
Caller: existing run_privileged_command dispatch using operator TOML
Inputs: verified full container ID, fresh absolute destination, configured
        Docker user, original execution cutoff, successful streamed-copy result

streamed copy succeeds (archive finished, stdin EOF, Docker exit and settlement)
  -> resolve effective execution UID
     -> UID 0: retain 0:0; no GID probe or ownership helper
     -> nonzero UID: resolve effective GID; prepare destination ownership
  -> existing configured exec with the original -u value, cwd and literal argv

refused/failed/timed-out/interrupted preparation
  -> no configured exec; retain operation observations and full container ID
  -> existing supervisor cleanup and publication, without an ownership retry
```

### Configuration and effective identity

Accept plain TOML integers and existing Docker user strings. For a standalone numeric UID, accept values from 0 through 2147483647 inclusive. Render a TOML integer as an ASCII decimal Docker `-u` argument and preserve a valid string verbatim, including leading zeros and `user:group`. A standalone string denotes a numeric UID only if it fully matches `[0-9]+`; Unicode digits are not numeric UID evidence. Validate the magnitude of standalone numeric strings without requiring unbounded integer conversion. Reject negative TOML integers, out-of-range standalone numeric UIDs, booleans, floats and other unsupported TOML types when loading configuration, before invoking Docker. Leave the default `"root"` and existing validation and Docker resolution of named users and group overrides intact.

Use literal Docker execs on the same container under the configured `-u` value. `id -u` and `id -g` without `-r` report effective IDs. Observe successful, complete stdout containing a single bounded ASCII decimal ID record; reject extra output, incomplete observation and unrepresentable IDs. Record stderr independently and do not infer success from output alone. Decode a valid ID to a numeric value before formatting any ownership operand. Do not substitute the host user, infer a primary GID from a UID, or use a host account lookup. Use the same `-u` argument for each identity probe and configured exec, including any verbatim group override. The image must keep account resolution stable between probing and exec.

```text
username, numeric nonzero UID, or user:group:
  docker exec -u <configured-user> <full-id> id -u
  docker exec -u <configured-user> <full-id> id -g   # only after nonzero UID

explicit numeric UID 0 (with or without a group operand):
  no probe necessary; Docker still validates the unchanged -u value at exec
```

The numeric-zero shortcut must recognize only an unambiguous UID-zero form: a normalized integer zero, an ASCII decimal UID component consisting only of zeros, or the same component with a syntactically valid group operand. Neither an account name nor a malformed token is eligible for the bypass. The ordinary default spelling `root` is a name, not numeric evidence: verify it with `id -u` and skip ownership preparation on zero. This adds a documented `id` prerequisite for named root; numeric root does not need that helper. Do not silently assume a name is root or use a missing helper as permission to run tests as root.

### Ownership preparation

Use a verified in-image helper, with GNU-compatible `chown` semantics as the initial supported interface. Preserve literal arguments and supply the numeric IDs without allowing name interpretation. The switch combination below changes link ownership without dereferencing links and excludes link traversal during recursion. An incompatible utility is an image prerequisite failure, not a reason to fall back to unsafe flags.

```text
docker exec -u root <full-id> chown -h -R -P -- +<uid>:+<gid> <absolute-destination>
```

The target is the exact directory Footman just created, including that directory, nested directories, files and symlink objects. Never target its parent, reconstruct a host path or interpolate into a shell. Root authority must be available in the container and the resolved UID/GID must be usable in its namespace. The supported exported modes are preserved; preserve the contents and target of each link and the original host export. Transferring with the final UID/GID in tar would tie the stable transfer contract to user resolution and would still leave the destination directory created by `mkdir`; broad chmod would violate mode preservation.

### Failure and result interface

```text
Manifest infrastructure order on successful dispatch:
  [verify-ownership] -> inspect -> mkdir -> cp -> preparation -> rm -> confirmation
  preparation (non-root): resolve-exec-uid -> resolve-exec-gid -> prepare-snapshot-ownership
  preparation (named root): resolve-exec-uid
  preparation (explicit numeric root): empty
Each attempted helper: literal argv, timestamps, observed status (unknown if
unobserved), bounded stdout/stderr, completeness and failure using the existing
operation/result shape. Configured exec remains a separate result observation.
```

On refusal, append only the attempted prefix of the relevant preparation sequence; an attempted launch can have unknown status. Do not preallocate records for bypassed or unreached preparation helpers, or change the existing copy and cleanup reporting conventions. The host regression must select the exact expected sequence from the authored scenario, not from the observed manifest list or probe output. In particular, its `user = "root"` success and post-copy command-timeout cases expect the UID probe, not the GID or ownership helper. Preserve its existing independent cleanup checks.

Run the helpers using the existing owned process and cleanup rules and one original absolute execution deadline. No new waiting budget, retry, rollback chown, permission widening, or fallback identity. A timeout, interruption, nonzero result, or incomplete required observation prevents configured exec, including after a partial ownership change. Keep the known ID and let the existing supervisor reconcile only that container. Preserve primary failures and release each owner once; observe pending settlement by the existing continuation. Do not rewrite a published result on late settlement.

## Acceptance and limits of evidence

- A Docker executable double can observe completed stdin transfer, command boundaries, strict UID/GID handling, literal and ordered argv, failure attribution, and cleanup requests; a fake success cannot prove kernel permission checks, mapped IDs or `chown` semantics in the target image.
- On the intended rootless daemon, use an isolated staged tree with a distinguishable file in a nested `0700` directory, an executable, an internal symlink to a directory, and a separate out-of-destination sentinel. Verify the approved helper's no-follow behavior on a disposable fixture; ownership of an internal link's target cannot by itself distinguish dereference because the target may also be visited as a regular tree entry. Do not make the staged export violate its own internal-link rule to manufacture that oracle.
- From the configured non-root command, observe UID/GID and pre-mutation ownership/modes/bytes/link targets, then traverse the nested directory, modify an existing file and create a new one. Check actual post-mutation contents. Independently check the host staged input/export metadata while the export is available, and correlate full identity from launch to retained result and exact-ID absence. Run a root control under its configured identity and verify no ownership helper. Host command success alone, an empty failed listing, or a simulated permission model is not acceptance.

## Host artifact identity

The dedicated P3 probe uses the same wheel bytes built and smoke-tested in P2, installed directly into a fresh isolated venv. The handoff binds candidate inputs, wheel SHA-256 and installed `--build-info`; on the host check the wheel digest, match the install report's selected artifact digest and match the installed build record before any measured dispatch. `--build-info` alone is not wheel-byte identity. `scripts/deploy-footman` rebuilds and does not implement this handoff. A missing or mismatched wheel is a blocker: produce and revalidate a replacement in P2 before using it. The separate `verify_host_acceptance.py` run is evidence for the same source candidate via its own controlled build/install/verification; preserve that run's separate wheel identity and do not require its digest to match or substitute its result for the dedicated exact-wheel probe.

## Migration

Reconcile the shared `Copied source permissions` requirement onto the streamed-copy delta when integrating specifications; do not restore the superseded local-path transfer. Document image tool prerequisites and the changed ownership contract for operators with custom non-root preparation. Validate the installed candidate in isolation, not by changing the running service. Rollback selects the previous build for a subsequent run; it does not repair a partly re-owned disposable tree. Prior rootless-copy P3 and Pi HTTP P5 remain separate evidence.
