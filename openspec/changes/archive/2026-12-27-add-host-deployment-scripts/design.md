## Context

The package uses Hatchling, requires Python 3.14+, and installs `footman` as the entry point. The service requires `--config`, binds IPv4 loopback only, and does not supply application authentication. The existing acceptance-wheel workflow has separate provenance rules and is not a working-tree deployment command.

## Goals / Non-Goals

**Goals:** Keep installation, launch, and guest discovery independently repeatable. Make path selection and host/guest responsibilities explicit.

**Non-Goals:** Git revision export, service supervision, dependency locking, network forwarding, changing TOML or Pi settings, and formal host HTTP acceptance.

## Public interfaces

Run the scripts from the checkout on the host. Arguments are literal paths, not shell expressions. Examples use absolute paths; relative inputs resolve from the caller's working directory.

```text
scripts/deploy-footman
  inputs: the script's checkout on disk; Python 3.14+ with venv and pip;
          TMPDIR (optional, defaults to /tmp)
  success: exit 0; stdout is one absolute deployment directory plus newline
  failure: nonzero; diagnostic on stderr; no success line
  output layout: DEPLOYMENT_DIR/venv/bin/footman

scripts/start-footman DEPLOYMENT_DIR CONFIG_TOML
  selected process: DEPLOYMENT_DIR/venv/bin/footman --config CONFIG_TOML
  streams: inherited; foreground service exit status and signals preserved
  invalid input: nonzero with stderr diagnostic; no fallback
```

Build and runtime dependency resolution may require access to the configured package index. The deployed package is not editable. Stopping the service and removing a successful deployment are distinct operator actions. Cleanup on controlled deployment failure applies only to the directory created by that run; it is not a guarantee after uncatchable termination.

```text
Host listener: 127.0.0.1:<operator TOML port>
Guest Pi URL example: http://10.0.2.2:<operator TOML port>/mcp
Guest settings location: ~/.pi/agent/mcp.json, mcpServers.footman
Discovery: pi mcp list; existing tool run_privileged_command; no tool call
Project skill: .agents/skills/footman-mcp/SKILL.md -> docs/mcp.md guest guide
```

The guest URL works only when the deployment already provides that trusted route. The value is an example, not a bind address, fallback, or setting applied by either script. Discovery does not authorize dispatch, verify command execution, or establish formal host HTTP acceptance.

## Decisions

- Use two operator-facing shell entry points. `deploy-footman` resolves its checkout relative to the script, checks the selected Python 3.14+ interpreter, creates a private unique directory beneath `${TMPDIR:-/tmp}`, builds exactly one Footman wheel there and installs that wheel into its `venv/`. Use the project build metadata and normal dependency resolution, not the acceptance builder or an editable install. Keep build output on stderr and stdout to one absolute path on success. Clean up only the directory created by this invocation on controlled failure or interruption; never delete an earlier deployment. Document prerequisites and any dependency-index access.
- `start-footman DEPLOYMENT_DIR CONFIG_TOML` resolves explicit inputs and uses `exec` on `venv/bin/footman --config ...` so the installed process owns foreground signals and exit status. Do not activate a shell environment, change the caller's working directory, or fall back to PATH. TOML validation stays with the application. Compared with a background wrapper, this avoids a second lifecycle owner.
- Keep a single example in `docs/mcp.md`: merge a URL-based `mcpServers.footman` entry into guest Pi's user `~/.pi/agent/mcp.json`, then run `pi mcp list` and check tool discovery in Pi. Use the guest routing example above, substituting the actual port from the operator TOML before use; the host still listens only on IPv4 loopback. Keep the existing container-hostname example distinct. Explain Pi request timeout and progress resets without prescribing a universal timeout. Use `.agents/skills/footman-mcp/SKILL.md` as the Pi-discoverable pointer, not a second source of configuration or authorization to invoke the tool.

## Risks / Trade-offs

- Building local edits is intentional but not reproducible by commit hash → identify the source as the on-disk working tree, recommend keeping it stable during the build, and keep deployment distinct from staged-snapshot execution.
- Temporary storage can disappear and network access may be unavailable → document runtime lifetime, dependency prerequisites and explicit redeployment; never silently use another installation.
- Guest loopback and host loopback are not interchangeable; HTTP has no application auth → require an existing trusted guest route and document routing diagnosis without opening the listener or recommending public proxies.

## Migration Plan

No migration is required. Deploy a fresh runtime, stop any previous service using the same port, launch with the same operator TOML, and verify guest discovery. Roll back by stopping the new process and launching the prior installation. Remove obsolete deployment directories only once their services are stopped.
