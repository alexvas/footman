"""Loopback HTTP MCP integration and retained dispatch results."""

from __future__ import annotations

import json
import logging
import socket
import sys
import threading
import time
from collections.abc import Callable, Coroutine
from contextlib import asynccontextmanager
from dataclasses import dataclass, replace
from datetime import UTC, datetime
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
from footman.filesystem.streams import OwnedStream
from footman.identity import HostIdentity
from footman.output import OutputError, OutputReservation, reserve_request
from footman.reconciliation import Reconciler
from footman.results import PublicationError, RetainedRun, _error
from footman.snapshot_storage import AutomaticSnapshotRoot, SnapshotRootBinding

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
        stamp = datetime.fromtimestamp(record.created, UTC).isoformat()
        return f"{stamp.removesuffix('+00:00')}Z {diagnostic(super().format(record))}"


class _ServiceLogHandler(logging.StreamHandler):
    def handleError(self, record: logging.LogRecord) -> None:
        # The default error path writes the failing message to stderr again.
        # Do not retry or expose a second copy of sensitive lifecycle records.
        if record.name != _CALL_LOG.name:
            super().handleError(record)


class _Admission:
    """Serialize accepted work independently of MCP session lifetimes."""

    def __init__(self) -> None:
        self._changed = threading.Condition()
        self._owner: RetainedRun | None = None
        self._publishing = False
        self._reconciler: Reconciler | None = None

    def report_shutdown(self) -> None:
        with self._changed:
            reconciler = self._reconciler
            unresolved = (
                self._owner is not None and not self._owner.admission_releasable
            )
        if reconciler is not None:
            reconciler.report_unsettled()
        if unresolved:
            logging.getLogger(__name__).warning(
                "run owner remains unsettled at HTTP shutdown"
            )

    def shutdown_settled(self, binding: SnapshotRootBinding) -> bool:
        with self._changed:
            reconciler = self._reconciler
            if (
                reconciler is None
                or reconciler.config.automatic_snapshot_root is not binding
            ):
                return True  # This binding never reached startup reconciliation.
            # No admission owner or publication worker may still be able to use
            # the root. Container confirmation is enforced separately per run.
            if self._publishing or self._owner is not None:
                return False
        return reconciler.cleanup_settled

    def pending_snapshot_path(self, binding: SnapshotRootBinding) -> str | None:
        with self._changed:
            owner = self._owner
            if (
                not self._publishing
                or owner is None
                or owner.config.automatic_snapshot_root is not binding
            ):
                return None
            snapshot = owner.snapshot
        return None if snapshot is None else str(snapshot.path)

    def reconcile_startup(self, reconciler: Reconciler) -> None:
        with self._changed:
            if self._owner is not None:
                raise RuntimeError(
                    "cannot reconcile startup while a run owns admission"
                )
            self._reconciler = reconciler
            reconciler.run()

    def _claim(self, run: RetainedRun, deadline: float) -> bool:
        if self._owner is not None and not self._publishing:
            if self._owner.admission_releasable:
                self._owner = None
        if self._owner is not None or time.monotonic() >= deadline:
            return False
        self._owner = run
        self._publishing = True
        return True

    def acquire(self, run: RetainedRun, seconds: float) -> bool:
        deadline = time.monotonic() + seconds
        with self._changed:
            while (remaining := deadline - time.monotonic()) > 0:
                if self._claim(run, deadline):
                    return True
                self._changed.wait(min(remaining, 0.05))
            return False

    async def acquire_async(self, run: RetainedRun, seconds: float) -> bool:
        deadline = time.monotonic() + seconds
        while (remaining := deadline - time.monotonic()) > 0:
            with self._changed:
                if self._claim(run, deadline):
                    return True
            # Settlement can change independently of publication. Poll it
            # without occupying a worker or extending the admission deadline.
            await anyio.sleep(min(remaining, 0.05))
        return False

    def publication_attempted(self) -> None:
        with self._changed:
            self._publishing = False
            if self._owner is not None and self._owner.admission_releasable:
                self._owner = None
            self._changed.notify_all()


_ADMISSION = _Admission()
_CALL_LOG = logging.getLogger(f"{__name__}.lifecycle")
_CALL_LOG.setLevel(logging.INFO)


class _CallLog:
    """Observe reservation and HTTP completion without owning the run."""

    def __init__(self, command_argv: tuple[str, ...]) -> None:
        self.command_argv = command_argv
        self.accepted: tuple[str, float] | None = None

    @staticmethod
    def _emit(**fields: Any) -> None:
        try:
            _CALL_LOG.info("%s", json.dumps(fields))
        except Exception:  # noqa: BLE001 - diagnostics cannot replace call disposition
            pass

    def start(self, output: OutputReservation) -> None:
        run_id = output.identity.run_id
        self.accepted = (run_id, time.monotonic())
        self._emit(
            event="call_started",
            run_id=run_id,
            phase=output.phase,
            command_argv=self.command_argv,
        )

    def finish(self, response: dict[str, Any] | None) -> None:
        if self.accepted is None:
            return
        run_id, started = self.accepted
        self.accepted = None
        observed = response or {}
        self._emit(
            event="call_finished",
            run_id=run_id,
            elapsed_seconds=max(0.0, time.monotonic() - started),
            outcome=observed.get("outcome"),
            return_code=observed.get("return_code"),
            cleanup=observed.get("diagnostics", {}).get("cleanup"),
        )


def _prepare_run(
    application: ConfiguredApplication,
    arguments: dict[str, Any],
    reconciler: Reconciler | None,
    call_log: _CallLog | None = None,
) -> RetainedRun | dict[str, Any]:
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
        if call_log is not None:
            call_log.start(output)
        run = RetainedRun(application.config, output)
        if reconciler is not None:
            run.resource_owner = reconciler.host.owner().encode()
        return run
    except BaseException as error:  # noqa: BLE001 - release reserved output before reporting or propagating failure
        return _fail_prepared_run(output, error)


def _fail_prepared_run(
    output: OutputReservation, error: BaseException
) -> dict[str, Any]:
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


def _finish_run(
    run: RetainedRun, admitted: bool, reconciler: Reconciler | None
) -> dict[str, Any]:
    try:
        if admitted and reconciler is not None:
            reconciler.run()
        return run.execute() if admitted else run.execute(admission_timed_out=True)
    except PublicationError as error:
        return error.response
    finally:
        if admitted:
            _ADMISSION.publication_attempted()


def execute(
    application: ConfiguredApplication,
    arguments: dict[str, Any],
    announce: Callable[[OutputReservation], None] | None = None,
    reconciler: Reconciler | None = None,
) -> dict[str, Any]:
    run = _prepare_run(application, arguments, reconciler)
    if isinstance(run, dict):
        return run
    try:
        if announce is not None:
            announce(run.output)
        admitted = _ADMISSION.acquire(run, application.config.admission_timeout_seconds)
    except BaseException as error:  # noqa: BLE001 - release reserved output
        return _fail_prepared_run(run.output, error)
    return _finish_run(run, admitted, reconciler)


def create_server(
    application: ConfiguredApplication,
    *,
    identity_provider: Callable[[], HostIdentity] = HostIdentity.current,
) -> Server:
    try:
        host_identity = identity_provider()
    except (OSError, ValueError) as error:
        raise RuntimeError(
            f"cannot establish host ownership identity: {error}"
        ) from error
    reconciler = Reconciler(application.config, host_identity)
    _ADMISSION.reconcile_startup(reconciler)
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
        # Accepted work outlives request cancellation and client EOF.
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

        call_log = _CallLog(application.config.command_argv)
        response: dict[str, Any] | None = None

        async def process_call() -> dict[str, Any]:
            run = await anyio.to_thread.run_sync(
                _prepare_run, application, arguments, reconciler, call_log
            )
            if isinstance(run, dict):
                return run
            try:
                try:
                    await send_progress(run.output)
                except Exception:
                    # Failed delivery does not own accepted work.
                    logging.getLogger(__name__).debug(
                        "Run progress delivery failed", exc_info=True
                    )
                admitted = await _ADMISSION.acquire_async(
                    run, application.config.admission_timeout_seconds
                )
            except BaseException as error:  # noqa: BLE001 - release reserved output
                return await anyio.to_thread.run_sync(
                    _fail_prepared_run, run.output, error
                )
            # Admission already limits dispatch to one owner. Keep its
            # long-running worker separate from reservation/publication.
            return await anyio.to_thread.run_sync(
                _finish_run,
                run,
                admitted,
                reconciler,
                limiter=anyio.CapacityLimiter(1) if admitted else None,
            )

        try:
            with anyio.CancelScope(shield=True):
                response = await process_call()
            assert response is not None  # This shield has no cancellation of its own.
            return types.CallToolResult(
                content=[types.TextContent(type="text", text=json.dumps(response))],
                structuredContent=response,
                isError=response["outcome"] != "succeeded",
            )
        finally:
            call_log.finish(response)

    return server


HTTP_DRAIN_TIMEOUT_SECONDS = 5


def loopback_listener(port: int) -> OwnedStream[socket.socket]:
    owner = OwnedStream(
        socket.socket(socket.AF_INET, socket.SOCK_STREAM),
        label="HTTP loopback listener",
    )
    try:
        owner.stream.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        owner.stream.bind(("127.0.0.1", port))
        owner.stream.listen()
    except BaseException as error:
        failures = CleanupFailures(error)
        failures.run(owner.close, ordinary=(OSError,))
        selected = failures.complete() or error
        if selected is error and isinstance(error, OSError):
            raise OSError(
                f"cannot bind HTTP listener at {('127.0.0.1', port)!r}: {error}"
            ) from error
        if selected is error:
            raise
        raise selected from error
    return owner


@dataclass(slots=True)
class _HTTPLifetime:
    lifespan_entered: bool = False
    lifespan_exited: bool = False


def _finish_http_root(
    root: AutomaticSnapshotRoot,
    *,
    retain_reason: str | None,
    primary: BaseException | None,
    before_signal_handoff: bool = False,
) -> None:
    if root.finalized:
        return
    if retain_reason is not None:
        logger = logging.getLogger(__name__)
        logger.warning(
            "automatic snapshot_directory retained at %s: %s", root.path, retain_reason
        )
        pending = _ADMISSION.pending_snapshot_path(root.binding)
        if pending is not None:
            logger.warning(
                "automatic snapshot may be retained at recorded path %s: %s",
                pending,
                retain_reason,
            )
    try:
        root.finish(remove=retain_reason is None, primary=primary)
    except OSError:
        # finish reported the sole ordinary cleanup failure. Returning to
        # Uvicorn here preserves its normal restoration/re-raise of signals.
        if not before_signal_handoff:
            raise


async def run_http(
    application: ConfiguredApplication,
    port: int,
    *,
    socket_supplier: Callable[[int], OwnedStream[socket.socket]] = loopback_listener,
) -> None:
    root = None
    lifetime = _HTTPLifetime()
    handed_off = False
    try:
        if application.config.snapshot_directory is None:
            root = AutomaticSnapshotRoot.allocate()
            application = replace(
                application,
                config=replace(
                    application.config, automatic_snapshot_root=root.binding
                ),
            )
            application.config.validate_automatic_snapshot_root()
        with socket_supplier(port) as listener:
            if listener.stream.getsockname() != ("127.0.0.1", port):
                raise ValueError(
                    "HTTP listener does not match the configured loopback endpoint"
                )
            handed_off = True
            await _run_http(application, port, listener, root, lifetime)
    finally:
        if root is not None and not root.finalized:
            rollback = not handed_off or (
                not lifetime.lifespan_entered
                and _ADMISSION.shutdown_settled(root.binding)
            )
            _finish_http_root(
                root,
                retain_reason=None
                if rollback
                else "HTTP service exited without proven settlement",
                primary=sys.exception(),
            )


async def _run_http(
    application: ConfiguredApplication,
    port: int,
    listener: OwnedStream[socket.socket],
    root: AutomaticSnapshotRoot | None,
    lifetime: _HTTPLifetime,
) -> None:
    manager = StreamableHTTPSessionManager(
        create_server(application),
        security_settings=TransportSecuritySettings(
            enable_dns_rebinding_protection=False
        ),
    )

    class MCPEndpoint:
        async def __call__(self, scope, receive, send) -> None:
            await manager.handle_request(scope, receive, send)

    @asynccontextmanager
    async def lifespan(_app):
        async with manager.run():
            lifetime.lifespan_entered = True
            yield
        lifetime.lifespan_exited = True

    app = Starlette(routes=[Route("/mcp", MCPEndpoint())], lifespan=lifespan)

    class LoopbackServer(uvicorn.Server):
        async def startup(self, sockets=None) -> None:
            await super().startup(sockets=sockets)
            # Uvicorn has duplicated the supplied fd. Do not keep a second
            # listening reference alive when it later shuts down its listener.
            try:
                listener.close()
            except BaseException as error:
                if not self.started:
                    raise
                try:
                    await self.shutdown(sockets=sockets, startup_error=error)
                except OSError as shutdown_error:
                    error.add_note(
                        f"HTTP shutdown after listener release failed: {shutdown_error}"
                    )
                raise

        async def shutdown(
            self, sockets=None, *, startup_error: BaseException | None = None
        ) -> None:
            completed = False
            try:
                await super().shutdown(sockets=sockets)
                completed = True
            finally:
                if root is not None:
                    # The HTTP wait (including its timeout) is not an ownership
                    # verdict. Check the actual lifespan exit and retained work
                    # in this scope, before Uvicorn re-raises captured signals.
                    settled = (
                        completed
                        and lifetime.lifespan_exited
                        and _ADMISSION.shutdown_settled(root.binding)
                    )
                    _finish_http_root(
                        root,
                        retain_reason=None
                        if settled
                        else "HTTP lifespan or owned work settlement unproven",
                        primary=startup_error or sys.exception(),
                        before_signal_handoff=True,
                    )

        def _log_started_message(self, listeners) -> None:
            logging.getLogger("uvicorn.error").info(
                "Uvicorn running on http://127.0.0.1:%d (Press CTRL+C to quit)", port
            )

    server = LoopbackServer(
        uvicorn.Config(
            app,
            host="127.0.0.1",
            port=port,
            fd=listener.stream.fileno(),
            log_config=None,
            log_level="info",
            access_log=False,
            proxy_headers=False,
            ws="none",
            lifespan="on",
            timeout_graceful_shutdown=HTTP_DRAIN_TIMEOUT_SECONDS,
        )
    )
    try:
        await server.serve()
    finally:
        _ADMISSION.report_shutdown()
    if not server.started:
        raise RuntimeError("HTTP service did not start")


def serve_http(application: ConfiguredApplication, port: int) -> int:
    return _serve(run_http, application, port)


def _serve[**P](
    runner: Callable[P, Coroutine[Any, Any, None]], *args: P.args, **kwargs: P.kwargs
) -> int:
    handler = _ServiceLogHandler(sys.stderr)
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
