[ Русский ](README.md) | **English** | [ 中文 ](README.zh.md)

# Footman

Footman runs tests or other configured commands as a privileged user inside a
Docker container, without giving the MCP client access to Docker. It runs as
`root` inside the container by default; set `user` to run as a different user.

## Run your tests

1. **Prepare the host and image.** _On the host_, install Git, Docker and Python
   3.14 with `venv` and pip. Use an account that can access the Docker daemon.
   Prepare a local image containing your test tools and any required
   dependencies. The container must stay running while Footman executes the
   command. Footman does not build or pull the image for you.
2. **Configure Footman.** Copy [the example](examples/footman.toml) to
   `footman.toml` in the Footman checkout. Set `repository` to the Git checkout
   you want to test, `image_id` to your local image ID, and `command_argv` to the
   command and its arguments. Set `container_snapshot_directory` to an absolute
   path _inside the container_ whose parent exists and whose final directory does
   not. Set `output_dir` to a location _on the host_ outside the repository. Relative
   host paths are resolved from the TOML file's directory. See the
   [configuration reference](docs/configuration.md) for the remaining settings.

   Choose one `command_argv` for your project:

   - **Python / pytest:** Run tests marked with `@pytest.mark.integration`:
     ```toml
     command_argv = ["python", "-m", "pytest", "-m", "integration"]
     ```
   - **Rust / Cargo:** Run only the `integration` test target defined in
     `tests/integration.rs`:
     ```toml
     command_argv = ["cargo", "test", "--test", "integration"]
     ```
   - **JUnit 5 / Maven Surefire:** Run tests marked with `@Tag("integration")`:
     ```toml
     command_argv = ["mvn", "test", "-Dgroups=integration"]
     ```

3. **Start the MCP service.** From the Footman checkout _on the host_, run:

   ```sh
   deployment=$(./scripts/deploy-footman) &&
     ./scripts/start-footman "$deployment" "$PWD/footman.toml"
   ```

   The service runs in the foreground and listens on `127.0.0.1` at the port in
   the TOML. Stop it with Ctrl+C and restart it to apply configuration changes.
4. **Request a run.** In the repository you want to test, stage the changes
   with `git add`. Connect your client to `/mcp` over Streamable HTTP and call
   `run_privileged_command`. With the example port, a client on the host uses
   `http://127.0.0.1:8765/mcp`. For Pi in a guest, follow the
   [MCP client setup](docs/mcp.md) to connect over your trusted guest-to-host
   route. The client cannot override the command or user. The example's
   `output_dir` contains `{phase}`, so call the tool with `{"phase": "test"}`.

## What happens during a run

1. **Capture the snapshot.** Footman exports the Git index of the configured
   `repository`. Staged changes are included; unstaged changes and untracked
   files are not. You do not need to commit before running tests.
2. **Copy the snapshot.** Footman starts a fresh container from the configured
   image and copies the snapshot to `container_snapshot_directory`. The command
   works on a copy, not on the host checkout.
3. **Run the command.** Footman runs `command_argv` as the configured `user`,
   in `working_directory` relative to the copied snapshot. Use `.` to run from
   the snapshot root.
4. **Save the result.** Footman captures the command's standard output and error
   in `stdout.txt` and `stderr.txt`. Container startup output goes to
   `startup-stdout.txt` and `startup-stderr.txt`. Footman attempts to remove the
   container and clean up the temporary snapshot, then records the run outcome,
   command exit code (if observed), and cleanup status in `result.json`.

## Read the result

The MCP response reports the outcome and available paths to the files _on the
host_. Open the report at `resultPath` and use the logs to investigate failures.
The files are stored in the run directory created from `output_dir`; existing
run directories are not overwritten. `succeeded` means the command exited with
code `0` and the run completed successfully, including result retention and
cleanup. Footman does not interpret test output or count tests. See
[retained results](docs/results.md) for failure outcomes and incomplete runs.

Run only code you trust: a privileged container is not a security sandbox.
Keep the unauthenticated MCP endpoint inside your trusted environment and
restrict access to result files, which may contain secrets.
