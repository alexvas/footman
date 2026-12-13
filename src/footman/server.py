"""Loopback HTTP MCP integration and retained dispatch results."""

from __future__ import annotations

import json
import logging
import sys
from collections.abc import Callable, Coroutine
from typing import Any

import anyio
import uvicorn
from mcp import types
from mcp.server.lowlevel import Server
from mcp.server.streamable_http_manager import StreamableHTTPSessionManager
from mcp.server.transport_security import TransportSecuritySettings
from starlette.applications import Starlette
from starlette.routing import Route

from footman.configuration import ConfiguredApplication, validate_request
from footman.filesystem.cleanup import CleanupFailures
from footman.output import OutputError, OutputReservation, reserve_request
from footman.results import PublicationError, RetainedRun, _error

TOOL_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {"phase": {"type": "string", "pattern": "^[A-Za-z0-9_-]{3,20}$"}},
    "additionalProperties": False,
}


def diagnostic(message: str) -> str:
    """Prefix every physical generated diagnostic line, never raw retained data."""
    return "\n".join("footman: " + line for line in message.split("\n"))


class DiagnosticFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        return diagnostic(super().format(record))


def execute(
    application: ConfiguredApplication,
    arguments: dict[str, Any],
    announce: Callable[[OutputReservation], None] | None = None,
) -> dict[str, Any]:
    validate_request(application.config, arguments)
    try:
        output = reserve_request(application.config, arguments)
    except OutputError as error:
        names = {
            "stdout.txt": "stdoutPath",
            "stderr.txt": "stderrPath",
            "startup-stdout.txt": "startupStdoutPath",
            "startup-stderr.txt": "startupStderrPath",
            "result.json": "resultPath",
        }
        return {
            "outcome": "output_failed",
            "return_code": None,
            **{names[name]: str(path) for name, path in error.paths.items()},
            "diagnostics": {
                "failure": _error(error),
                "cause": _error(error.__cause__),
                "manifest_finalized": False,
            },
        }
    try:
        if announce is not None:
            announce(output)
        run = RetainedRun(application.config, output)
    except BaseException as error:  # noqa: BLE001 - release reserved output before reporting or propagating failure
        failures = CleanupFailures(error)
        failures.run(output.close, ordinary=(OSError,))
        selected = failures.complete() or error
        # complete() propagates interruptions before this response boundary.
        names = {
            "stdout.txt": "stdoutPath",
            "stderr.txt": "stderrPath",
            "startup-stdout.txt": "startupStdoutPath",
            "startup-stderr.txt": "startupStderrPath",
            "result.json": "resultPath",
        }
        return {
            "outcome": "output_failed",
            "return_code": None,
            **{names[name]: str(path) for name, path in output.paths.items()},
            "diagnostics": {
                "failure": _error(selected),
                "manifest_finalized": False,
                "cleanup_failure": _error(output.cleanup_failure),
            },
        }
    try:
        return run.execute()
    except PublicationError as error:
        return error.response


def create_server(application: ConfiguredApplication) -> Server:
    server: Server = Server("footman")

    @server.list_tools()
    async def list_tools() -> list[types.Tool]:
        return [
            types.Tool(
                name="run_privileged_command",
                description="Execute the operator-configured command against a fixed staged snapshot; report execution, not test sufficiency.",
                inputSchema=TOOL_SCHEMA,
            )
        ]

    @server.call_tool()
    async def call_tool(name: str, arguments: dict[str, Any]) -> types.CallToolResult:
        if name != "run_privileged_command":
            raise ValueError("unknown tool")
        validate_request(application.config, arguments)
        # Accepted work outlives request cancellation and client EOF. The worker
        # retains all run owners and its configured action/cleanup deadlines.
        context = server.request_context
        token = None if context.meta is None else context.meta.progressToken

        async def send_progress(output: OutputReservation) -> None:
            if token is None:
                return
            message = json.dumps(
                {
                    "run_id": output.identity.run_id,
                    "utc_datetime": output.identity.utc_datetime,
                    "output_dir": str(output.directory),
                }
            )
            # Best effort: transport backpressure must not hold the run.
            with anyio.move_on_after(0.25):
                await context.session.send_progress_notification(
                    token,
                    0,
                    message=message,
                    related_request_id=str(context.request_id),
                )

        def announce(output: OutputReservation) -> None:
            try:
                anyio.from_thread.run(send_progress, output)
            except Exception:
                # Failed delivery does not own accepted work.
                logging.getLogger(__name__).debug(
                    "Run progress delivery failed", exc_info=True
                )

        with anyio.CancelScope(shield=True):
            response = await anyio.to_thread.run_sync(
                execute, application, arguments, announce if token is not None else None
            )
        return types.CallToolResult(
            content=[types.TextContent(type="text", text=json.dumps(response))],
            structuredContent=response,
            isError=response["outcome"] != "succeeded",
        )

    return server


HTTP_DRAIN_TIMEOUT_SECONDS = 5


async def run_http(application: ConfiguredApplication, port: int) -> None:
    manager = StreamableHTTPSessionManager(
        create_server(application),
        security_settings=TransportSecuritySettings(
            enable_dns_rebinding_protection=False
        ),
    )

    class MCPEndpoint:
        async def __call__(self, scope, receive, send) -> None:
            await manager.handle_request(scope, receive, send)

    app = Starlette(
        routes=[Route("/mcp", MCPEndpoint())],
        lifespan=lambda _app: manager.run(),
    )
    server = uvicorn.Server(
        uvicorn.Config(
            app,
            host="127.0.0.1",
            port=port,
            log_config=None,
            log_level="info",
            access_log=False,
            proxy_headers=False,
            ws="none",
            lifespan="on",
            timeout_graceful_shutdown=HTTP_DRAIN_TIMEOUT_SECONDS,
        )
    )
    await server.serve()
    if not server.started:
        raise RuntimeError("HTTP service did not start")


def serve_http(application: ConfiguredApplication, port: int) -> int:
    return _serve(run_http, application, port)


def _serve[**P](
    runner: Callable[P, Coroutine[Any, Any, None]], *args: P.args, **kwargs: P.kwargs
) -> int:
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(DiagnosticFormatter("%(levelname)s: %(message)s"))
    root = logging.getLogger()
    previous = root.handlers[:]
    root.handlers = [handler]
    primary: BaseException | None = None
    try:

        async def invoke() -> None:
            await runner(*args, **kwargs)

        anyio.run(invoke)
    except BaseException as error:  # noqa: BLE001 - retain interruption while restoring logging and closing handler
        primary = error
    finally:
        root.handlers = previous
        failures = CleanupFailures(primary)
        # This releases only logging bookkeeping, never borrowed stderr.
        failures.run(handler.close, ordinary=(OSError,))
        selected = failures.complete() or primary
    if selected is not None:
        raise selected
    return 0
