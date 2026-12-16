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

Combined evaluation and readability are separate gates. Explicitly account for both root inputs and the applicable include reads in the combined lookup, under the service UID. A genuinely absent input contributes nothing under Git's normal rules; `EACCES`, other open/read errors, or unaccounted input disable forwarding. Git may silently omit an unreadable file and return success, so aggregate status and `--show-origin` output alone cannot prove completeness. Do not infer readability from `exists()` or mode bits. The readability check must cover the inputs actually evaluated, including during Git's conditional lookahead; bind it to those reads or fail closed if inputs change between checking and evaluation. Do not treat genuinely unevaluated include targets as inputs, or evaluate their conditions using separate file reads. A condition that ultimately does not match can still cause Git to open its target during lookahead; any failure in that read blocks forwarding. Only after both gates succeed, apply the last empty reset across the complete value stream; a valid later exact entry restores approval. A lookup failure is not an approval, even if it emitted a matching prefix before failing. The operator-facing recommendation is `git config --global --add safe.directory "$canonical_repository"`, as the service account. No `safe.directory=*`, privilege escalation, or permission repair is required or recommended as a workaround.

## Decisions

- Separate global trust lookup from repository operations. Use real Git to read only `safe.directory` values from the service account's normal global configuration, including normal global includes, with NUL framing and no repository context. Strip caller `GIT_*` variables and suppress system configuration. Do not run Git from the selected checkout for this lookup or evaluate repository-local configuration. Do not simply re-enable global configuration for the snapshot commands.
- Compare literal absolute entries with the canonical selected path, in order, honoring an empty value as a reset. Do not expand tilde, resolve aliases, interpret glob patterns, or inherit `*` or `/*`. Pass only a freshly constructed `safe.directory=<canonical path>` argument on a positive match. Refuse forwarding if the canonical path itself ends in `/*`, even on string equality: Git would interpret a literal final `*` component as directory-wide trust. Never echo or forward arbitrary lookup data. Missing, unreadable, malformed, or over-limit lookup input grants no exception. Preserve deadline exhaustion and unsettled cleanup as failures, not as permission to continue.
- Read trust once for the capture, then use the same decision for every repository helper in it. Keep all helper execution and observation inside existing ownership and deadline contracts. Do not save the decision across captures or change any Git configuration file.

## Risks / Trade-offs

Global trust changes during capture take effect on the next capture, not halfway through. Exact matching excludes broader Git approvals by design. A real positive ownership control needs a disposable checkout owned by a different UID; lack of a suitable environment blocks that acceptance, not the ownership check itself.

## Migration Plan

No config schema migration. Operators who need an exception add the exact canonical path in the service account's global Git configuration. Remove that entry to revoke approval for later captures; existing filesystem permissions still apply.
