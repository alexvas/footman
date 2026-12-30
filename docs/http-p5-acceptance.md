# Manual shared-host HTTP acceptance (P5)

This procedure belongs to the shared-host MCP HTTP transport change, not the
staged rootless-copy change. Run it once during HTTP P5 validation, outside
pytest. It is separate from the rootless staged-tree probe, the host regression,
and `scripts/check-green`; none replaces the others.
Use the intended agent container and its actual Pi client, a verified Footman
installation of the candidate, and operator-owned TOML. Do not change the
listener, grant the agent Docker access, or repair or retry during measurement.

1. **Host preflight.** Record the checked revision and local build inputs,
   installed executable provenance, TOML path and port, daemon context and ID,
   and the approved local tag and full image ID. Match the ID to the TOML.
   Confirm the image has the required snapshot parent and no conflicting
   destination. Use the same daemon and store throughout. Configure a command
   that leaves a quiet interval longer than the ordinary client MCP request
   timer while fitting the execution budget; for a 60-second baseline, a
   90-second sleep with a 150-second execution allowance is one example.
   Start from the [annotated TOML example](../examples/footman.toml) and keep
   the measurement's TOML operator-owned. Use a fresh image-specific staging
   destination (for example `/tmp/footman-staging` if `/tmp` is prepared and
   the final directory is absent). When using the default `"root"`, confirm
   the image can run the `id -u` probe before the timed command.
2. **Launch and connect.** On the host run `scripts/start-footman "$deployment"
   "$config"` from the checked checkout, in the foreground, retaining stderr
   separately. In the agent container set `mcpServers.footman` in Pi's user
   `~/.pi/agent/mcp.json` (or `.pi/mcp.json` for a trusted project): `url` is
   the existing trusted guest-to-host `/mcp` URL at the TOML port, `exposure`
   is `direct`, and `timeout` is in seconds. `host.docker.internal` is one
   deployment example; use the approved reachable endpoint, not a new bind
   address. Reload with `/reload`, inspect `/mcp`, and require the direct tool
   to be visible. An SDK initialize/list-tools probe from the same container
   can establish reachability without dispatch but cannot replace the Pi call.
3. **Budget and observe.** Record the actual Pi version and its ordinary MCP
   request timer, the configured timer, and any independent HTTP or outer
   deadline. Set the configured timer above admission + reconciliation and
   preparation + execution + cleanup + publication, with margin. For example,
   600 seconds leaves 140 seconds beyond admission 300 + execution 150 +
   cleanup 10, from which the other allowances and margin still need to fit.
   Matching progress rearms Pi's request timer; it does not extend an outer
   deadline. Begin a read-only host `docker events` container observer before
   making the call. In Pi, use an event observer to timestamp
   `tool_execution_update` and `tool_execution_end` with a monotonic clock.
   Filter updates to Footman and the reservation message containing `run_id`,
   `utc_datetime` and `output_dir`; correlate the final event by `toolCallId`.
   Keep only the evidence for that call. Check the observer without dispatch
   before measuring; it must not initiate, modify, or replay tool calls.
4. **Measure one call.** In the actual agent session call
   `run_privileged_command` once with a valid phase (for example `p5_long_wait`).
   Require early progress and successful completion within the configured
   budgets. The last matching progress-to-result interval must exceed the
   ordinary MCP request timer; this is not an HTTP read-timeout measurement.
   Match the announced identity and directory to the retained `result.json`
   and returned `resultPath`. On the host correlate the report's full container
   ID to creation and destruction of a fresh test container distinct from the
   agent. Independently require a successful exact-ID query with empty output:
   `docker --context "$context" ps -a --no-trunc --filter "id=$container_id"
   --format '{{.ID}}'`. A failed query is not proof of absence.
5. **Stop and reconcile observations.** Use Ctrl+C in the foreground service
   terminal, retain the exit status and diagnostics, and independently verify
   the host listener is gone. HTTP shuts its listeners at shutdown onset and
   caps its graceful task drain at five seconds after the initial pause; this
   is not a cap on overall shutdown or a new run budget. Check the retained
   outcome and independent resource evidence. Report explicit unresolved
   cleanup as unresolved even if the process exited. Preserve evidence before
   any separately authorized recovery; never repair the measured run.
6. **Separate host regression.** On the checked host checkout run
   `scripts/verify_host_acceptance.py <operator-approved-local-image-tag>`.
   Retain complete output and actual status separately from the long-wait
   record. Record the final candidate's unscoped green gate separately as well.
