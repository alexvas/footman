## Context

`src/footman/snapshot.py` resolves the selected repository and launches Git through the deadline-bounded `OwnedProcess` adapter. It strips `GIT_*` variables and suppresses global and system configuration for snapshot helpers. `docs/snapshots.md` documents that isolation. The acceptance builder's separate command-local trust mechanism is not the snapshot adapter and is out of scope.

## Goals / Non-Goals

Preserve explicit service-account approval for one canonical checkout. Do not automatically trust the configured path or broaden the snapshot helpers' configuration surface. Keep the existing absolute deadline, diagnostics, cleanup, and staged-byte semantics.

## Interfaces

```text
Operator TOML: repository = "<checkout path>" (unchanged)
Approval input: service account's normal global Git safe.directory values
Lookup inputs, in order: $XDG_CONFIG_HOME/git/config, $HOME/.gitconfig
Combined evaluation: git config --includes --null --get-all safe.directory
Lookup context: no repository discovery, GIT_CONFIG_NOSYSTEM=1, caller GIT_* removed
Capture/export helper: git [existing isolation options] [-c safe.directory=<canonical repository>] -C <canonical repository> ...
No effective exact approval: omit the option; Git decides ownership as before
Output: the existing staged snapshot or the existing snapshot failure boundary
```

The lookup is a separate read from a neutral directory outside repository discovery; repository-conditioned includes must not make lookup depend on the selected checkout's metadata. Let one combined Git lookup evaluate `$XDG_CONFIG_HOME/git/config` (default `$HOME/.config/git/config`) before `$HOME/.gitconfig` and process includes at their point of occurrence. Do not use `--global` or concatenate independent `--file` reads: `includeIf "hasconfig:remote.*.url:…"` in the XDG file can depend on a remote URL in the later HOME file. Git remains the authority for include conditions and value ordering.

Check both root inputs under the service UID before running the combined lookup. A genuinely absent root is allowed; an existing root that cannot be opened for reading or any other probe error disables forwarding. Use an actual open, not `exists()` or mode bits: Git can silently omit an unreadable root and return success. Git alone evaluates nested includes and conditional lookahead; do not independently probe include targets. A Git-reported include/read failure disables forwarding even if Git emitted a matching prefix. Only after the root checks and combined lookup succeed, apply the last empty reset in Git’s ordered stream; a later exact entry restores approval. The operator-facing recommendation is `git config --global --add safe.directory "$canonical_repository"`, as the service account. No `safe.directory=*`, privilege escalation, or permission repair is required or recommended as a workaround.

## Decisions

- Separate global trust lookup from repository operations. Use real Git to read only `safe.directory` values from the service account's normal global configuration, including normal global includes, with NUL framing and no repository context. Strip caller `GIT_*` variables and suppress system configuration. Do not run Git from the selected checkout for this lookup or evaluate repository-local configuration. Do not simply re-enable global configuration for the snapshot commands.
- Compare literal absolute entries with the canonical selected path, in order, honoring an empty value as a reset. Do not expand tilde, resolve aliases, interpret glob patterns, or inherit `*` or `/*`. Pass only a freshly constructed `safe.directory=<canonical path>` argument on a positive match. Refuse forwarding if the canonical path itself ends in `/*`, even on string equality: Git would interpret a literal final `*` component as directory-wide trust. Never echo or forward arbitrary lookup data. A missing exact approval, failed root check, failed Git lookup, malformed result, or over-limit lookup grants no exception. Preserve deadline exhaustion and unsettled cleanup as failures, not as permission to continue.
- Probe each root under the service UID. Only `ENOENT` for a genuinely absent root is benign; a dangling symlink is not an absent root. Permit symlinks to readable regular files. Reject non-regular targets; open read-only with `O_NONBLOCK` and verify the opened type with `fstat` so a FIFO cannot wait for a writer. Adopt the fd immediately into `OwnedDescriptor` and release it once through that owner. An open/type/close failure grants no approval, subject to the existing lifecycle failure precedence. These are local filesystem probes, not a promise to interrupt a stalled filesystem syscall; check the existing snapshot deadline before and after the probes.
- Run the neutral Git lookup through `OwnedProcess` with the reservation's remaining time and existing cleanup policy. Reuse the bounded Git metadata collection pattern: cap approval stdout at 64 KiB, never authorize from a prefix after overflow, and preserve stream/cleanup failure precedence while draining. Require a complete NUL-framed result; Git status 1 with empty output and no other failure means no match, not approval. Deadline exhaustion and unsettled cleanup fail capture rather than falling back. Do not start a new time budget for later helpers.
- Read trust once for the capture, then use the same decision for every repository helper in it. Keep all helper execution and observation inside existing ownership and deadline contracts. Do not save the decision across captures or change any Git configuration file.

## Risks / Trade-offs

Compute one decision per capture and reuse it for all repository helpers. Assume the operator keeps global files and includes stable during lookup: concurrent replacement, removal, or permission changes between the root probes and Git evaluation are out of scope. Git's successful result defines the effective value stream for nested includes: a nested source omitted without a Git-reported failure contributes neither approval nor reset. The root checks deliberately do not establish the readability or completeness of nested inputs. No patched Git or runtime tracing is required. Exact matching excludes broader Git approvals by design. A real positive ownership control needs a disposable checkout owned by a different UID; lack of a suitable environment blocks that acceptance, not the ownership check itself.

## Migration Plan

No config schema migration. Operators who need an exception add the exact canonical path in the service account's global Git configuration. Remove that entry to revoke approval for later captures; existing filesystem permissions still apply.
