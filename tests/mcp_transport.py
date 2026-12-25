"""Project-owned test transport; the SDK receives messages, never child control."""

import math
import signal
import socket
import sys
import threading
import time
from collections.abc import Awaitable, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass, field

import anyio
from mcp.client.streamable_http import streamable_http_client

from footman.filesystem.cleanup import CleanupFailures, attach_secondary
from footman.filesystem.streams import OwnedStream
from footman.process import (
    OwnedProcess,
    ProcessStream,
    StopPolicy,
    StopStage,
    StreamOutcome,
)

SUPPORT_FILES = ("tests/__init__.py", "tests/mcp_transport.py")


@dataclass
class TransportObservation:
    owner: object = None
    request_stop: Callable[[], Awaitable[None]] | None = None
    result: object = None
    eof_delivered: bool = False
    stop_requested_monotonic: float | None = None
    pre_stop_deadline: float | None = None
    parser_error: Exception | None = None
    stdout_tail: bytearray = field(default_factory=bytearray)
    stderr_tail: bytearray = field(default_factory=bytearray)
    terminals: dict = field(default_factory=dict)


def loopback_port():
    with OwnedStream(socket.socket(), label="HTTP test endpoint") as listener:
        listener.stream.bind(("127.0.0.1", 0))
        return listener.stream.getsockname()[1]


HTTP_STOP_GRACE_SECONDS = 15
HTTP_STOP_POLICY = StopPolicy(
    (StopStage(13, wait_child=True, local_stop_before=True),),
    2,
    drain=True,
)
HTTP_CONTROL_STOP_POLICY = StopPolicy(
    (StopStage(13, wait_child=True),),
    2,
    drain=True,
)


@asynccontextmanager
async def http_transport(
    argv,
    *,
    port,
    cwd,
    env,
    timeout_seconds,
    grace_seconds,
    stop_policy,
    pre_stop_deadline=None,
    parser=None,
    observation=None,
    control_eof=False,
    keep_control_open=False,
    after_acquire=None,
    after_disconnect=None,
    listener_fd=None,
    forced_shutdown=False,
):
    if (
        type(timeout_seconds) not in {int, float}
        or not math.isfinite(timeout_seconds)
        or type(grace_seconds) not in {int, float}
        or not math.isfinite(grace_seconds)
        or not 0 < grace_seconds < timeout_seconds
    ):
        raise ValueError("transport timeout must exceed finite positive stop grace")
    observed = observation if observation is not None else TransportObservation()
    if pre_stop_deadline is None:
        pre_stop_deadline = time.monotonic() + (timeout_seconds - grace_seconds)
    ready = threading.Event()
    ready_marker = f"Uvicorn running on http://127.0.0.1:{port} (".encode()
    orderly = threading.Event()
    stop_attempted = False
    stop_error = None
    startup_exited = False

    def parse(callback, value):
        # Keep draining, but never finalize an already-failed parser.
        if observed.parser_error is None:
            try:
                callback(value)
            except Exception as error:  # noqa: BLE001 - deliver the original error after collection
                observed.parser_error = error

    def chunk(stream, data):
        tail = (
            observed.stderr_tail
            if stream is ProcessStream.STDERR
            else observed.stdout_tail
        )
        tail.extend(data)
        del tail[:-65536]
        if stream is ProcessStream.STDERR:
            if parser is not None:
                parse(parser.feed, data)
            if ready_marker in tail:
                ready.set()
            if b"Application shutdown complete." in tail:
                orderly.set()

    def terminal(stream, outcome):
        observed.terminals[stream] = outcome
        if stream is ProcessStream.STDERR and parser is not None:
            parse(parser.end, outcome)

    def collect():
        observed.result = owner.stream(chunk, on_stream_end=terminal)

    async def collector():
        await anyio.to_thread.run_sync(collect)

    def cleanup(primary):
        failures = CleanupFailures(primary)

        def close_control():
            owner.close_stdin(timeout_seconds=stop_policy.stages[0].seconds)
            observed.eof_delivered = True

        def observe_stop():
            observed.stop_requested_monotonic = time.monotonic()

        failures.run(observe_stop, ordinary=(OSError,))
        if control_eof:
            failures.run(close_control, ordinary=(OSError,))
        failures.run(owner.shutdown, ordinary=(OSError,))
        selected = failures.complete()
        if selected is not None:
            raise selected

    async def stop(primary):
        nonlocal stop_attempted, stop_error
        if not stop_attempted:
            with anyio.CancelScope(shield=True):
                stop_attempted = True
                try:
                    await anyio.to_thread.run_sync(cleanup, primary)
                except OSError as error:
                    # A terminal parser callback can still fail during drain.
                    stop_error = error

    owner = OwnedProcess.launch(
        list(argv),
        deadline_monotonic=pre_stop_deadline,
        grace_seconds=grace_seconds,
        stop_policy=stop_policy,
        stdin_mode="pipe" if control_eof or keep_control_open else "closed",
        capture_limit=65536,
        popen_kwargs={"cwd": str(cwd), "env": dict(env)}
        | ({} if listener_fd is None else {"pass_fds": (listener_fd,)}),
    )
    try:
        observed.owner = owner

        async def request_stop():
            await stop(None)

        observed.pre_stop_deadline = pre_stop_deadline
        observed.request_stop = request_stop
        async with anyio.create_task_group() as group:
            try:
                group.start_soon(collector)
                with anyio.fail_after(max(0, pre_stop_deadline - time.monotonic())):
                    if after_acquire is not None:
                        await after_acquire()
                    while not ready.is_set() and observed.parser_error is None:
                        if owner.returncode is not None:
                            startup_exited = True
                            break
                        await anyio.sleep(0.025)
                    if not startup_exited and observed.parser_error is None:
                        async with streamable_http_client(
                            f"http://127.0.0.1:{port}/mcp"
                        ) as (reader, writer, _):
                            if observed.parser_error is None:
                                yield reader, writer
                        if after_disconnect is not None:
                            await after_disconnect()
            finally:
                # Stop before the group waits for the collector; the outer
                # guard covers failures before the group has been entered.
                await stop(sys.exception())
    finally:
        primary = sys.exception()
        await stop(primary)
        if primary is not None:
            attach_secondary(
                primary,
                [
                    error
                    for error in (observed.parser_error, stop_error)
                    if error is not None
                ],
            )
    if observed.parser_error is not None:
        if stop_error is not None:
            attach_secondary(observed.parser_error, [stop_error])
        raise observed.parser_error
    if startup_exited:
        error = RuntimeError(
            f"HTTP service exited during startup: {observed.stderr_tail!r}"
        )
        if stop_error is not None:
            attach_secondary(error, [stop_error])
        raise error
    if stop_error is not None:
        raise stop_error
    status = owner.cleanup_status
    if not status.complete or status.failures:
        raise RuntimeError(f"HTTP transport cleanup incomplete or failed: {status}")
    if any(observed.terminals.get(s) is not StreamOutcome.EOF for s in ProcessStream):
        raise RuntimeError(
            f"HTTP service streams did not reach EOF: {observed.terminals!r}"
        )
    result = observed.result
    if (
        result is None
        or result.timed_out
        or result.returncode not in (0, -signal.SIGTERM)
        or (
            forced_shutdown
            and (orderly.is_set() or result.returncode != -signal.SIGTERM)
        )
        or (
            not forced_shutdown
            and not orderly.is_set()
            and b"Application shutdown complete." not in result.stderr
        )
    ):
        raise RuntimeError(f"HTTP service failed: {result!r}; {observed.stderr_tail!r}")


def _close_memory(streams, *, primary=None, release_error=None):
    failures = CleanupFailures(primary)
    if release_error is not None:

        def failed_release():
            raise release_error

        failures.run(failed_release, ordinary=(OSError,))
    for stream in streams:
        failures.run(stream.close, ordinary=(OSError,))
    selected = failures.complete()
    if selected is not None:
        raise selected
