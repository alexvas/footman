"""Executable MCP transport and request-validation contracts."""

import socket
import sys
import time
from contextlib import asynccontextmanager
from pathlib import Path
from types import SimpleNamespace

import anyio
import pytest
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from footman.filesystem.streams import OwnedStream
from footman.process import (
    OwnedProcess,
    ProcessStream,
    StopPolicy,
    StopStage,
    StreamOutcome,
)
from tests import mcp_contract_support as service
from tests import mcp_provenance as provenance
from tests import mcp_transport as transport
from tests import mcp_wheel_support as wheel

ROOT = Path(__file__).resolve().parents[1]


def _ordinary_child(argv, **kwargs):
    grace = transport.HTTP_STOP_GRACE_SECONDS
    timeout = 35
    assert timeout >= 8 + 10 + 2 + grace
    return OwnedProcess.launch(
        argv,
        deadline_monotonic=time.monotonic() + (timeout - grace),
        grace_seconds=grace,
        stop_policy=transport.HTTP_STOP_POLICY,
        **kwargs,
    )


@pytest.mark.parametrize("cutoff", [None, 112.0])
def test_http_launcher_preserves_cutoff_across_acquisition(monkeypatch, cutoff):
    now = 100.0
    monkeypatch.setattr(transport, "time", SimpleNamespace(monotonic=lambda: now))
    interrupted = KeyboardInterrupt("acquisition interrupted")

    def launch(argv, **options):
        nonlocal now
        now += 15
        assert argv == ["child"]
        assert options["deadline_monotonic"] == (120.0 if cutoff is None else cutoff)
        assert "deadline_seconds" not in options
        assert options["grace_seconds"] == 15
        raise interrupted

    monkeypatch.setattr(transport, "OwnedProcess", SimpleNamespace(launch=launch))
    observation = transport.TransportObservation()

    async def scenario():
        async with transport.http_transport(
            ["child"],
            port=1,
            cwd=ROOT,
            env={},
            timeout_seconds=35,
            grace_seconds=15,
            stop_policy=transport.HTTP_STOP_POLICY,
            pre_stop_deadline=cutoff,
            observation=observation,
        ):
            pytest.fail("an interrupted launch exposed a transport")

    with pytest.raises(KeyboardInterrupt) as error:
        anyio.run(scenario)
    assert error.value is interrupted
    assert observation.owner is None


@pytest.mark.parametrize(
    ("boundary", "error_type"),
    [
        ("entry", OSError),
        ("entry", KeyboardInterrupt),
        ("start", OSError),
        ("protocol", ValueError),
        ("protocol", KeyboardInterrupt),
        ("protocol", None),
    ],
)
def test_http_owner_stops_once_and_preserves_primary(monkeypatch, boundary, error_type):
    calls = []
    primary = None if error_type is None else error_type(boundary)
    shutdown_error = OSError("shutdown failed")
    eof_error = OSError("control EOF failed")

    class Owner:
        returncode = None

        def stream(self, chunk, *, on_stream_end):
            chunk(ProcessStream.STDERR, b"Uvicorn running on http://127.0.0.1:1 (")

        def close_stdin(self, *, timeout_seconds):
            calls.append("eof")
            assert timeout_seconds == 13
            if primary is not None:
                raise eof_error

        def shutdown(self):
            calls.append("shutdown")
            raise shutdown_error

    owner = Owner()
    monkeypatch.setattr(
        transport, "OwnedProcess", SimpleNamespace(launch=lambda *a, **k: owner)
    )

    @asynccontextmanager
    async def group():
        if boundary == "entry":
            raise primary

        def start_soon(collector):
            raise primary

        yield SimpleNamespace(start_soon=start_soon)

    @asynccontextmanager
    async def client(url):
        yield None, None, None

    if boundary in {"entry", "start"}:
        monkeypatch.setattr(transport.anyio, "create_task_group", group)
    monkeypatch.setattr(transport, "streamable_http_client", client)
    observed = transport.TransportObservation()

    async def scenario():
        async with transport.http_transport(
            ["child"],
            port=1,
            cwd=ROOT,
            env={},
            timeout_seconds=35,
            grace_seconds=15,
            stop_policy=transport.HTTP_CONTROL_STOP_POLICY,
            control_eof=True,
            observation=observed,
        ):
            assert boundary == "protocol"
            if primary is not None:
                raise primary

    expected = primary or shutdown_error
    with pytest.raises((type(expected), BaseExceptionGroup)) as caught:
        anyio.run(scenario)
    error = caught.value
    while isinstance(error, BaseExceptionGroup):
        (error,) = error.exceptions
    assert error is expected
    assert observed.owner is owner
    assert calls == ["eof", "shutdown"]
    if primary is not None:
        assert primary._transaction_secondary == [eof_error, shutdown_error]


@pytest.mark.parametrize("failed_stream", list(ProcessStream))
@pytest.mark.parametrize("outcome", [StreamOutcome.READ_FAILED, StreamOutcome.ABORTED])
def test_http_shutdown_marker_does_not_hide_incomplete_collection(
    monkeypatch, failed_stream, outcome
):
    marker = b"Application shutdown complete."
    stopped = transport.threading.Event()

    class Owner:
        returncode = None
        cleanup_status = SimpleNamespace(complete=True, failures=())

        def stream(self, chunk, *, on_stream_end):
            chunk(ProcessStream.STDERR, b"Uvicorn running on http://127.0.0.1:1 (")
            assert stopped.wait(2), "transport did not stop child"
            chunk(ProcessStream.STDERR, marker)
            for stream in ProcessStream:
                on_stream_end(
                    stream,
                    outcome if stream is failed_stream else StreamOutcome.EOF,
                )
            return SimpleNamespace(returncode=0, timed_out=False, stderr=marker)

        def shutdown(self):
            assert not stopped.is_set()
            stopped.set()

    @asynccontextmanager
    async def client(url):
        yield None, None, None

    monkeypatch.setattr(
        transport, "OwnedProcess", SimpleNamespace(launch=lambda *a, **k: Owner())
    )
    monkeypatch.setattr(transport, "streamable_http_client", client)
    observed = transport.TransportObservation()

    async def scenario():
        async with transport.http_transport(
            ["child"],
            port=1,
            cwd=ROOT,
            env={},
            timeout_seconds=35,
            grace_seconds=15,
            stop_policy=transport.HTTP_STOP_POLICY,
            observation=observed,
        ):
            pass

    with pytest.raises(RuntimeError, match="streams did not reach EOF"):
        anyio.run(scenario)
    assert observed.terminals[failed_stream] is outcome
    assert marker in observed.stderr_tail
    assert observed.result.returncode == 0


def test_http_expired_envelope_settles_child_without_yielding(tmp_path):
    world = service.world(ROOT, tmp_path)
    observed = transport.TransportObservation()

    async def scenario():
        async with transport.http_transport(
            world["argv"],
            port=world["port"],
            cwd=world["cwd"],
            env=world["env"],
            timeout_seconds=35,
            pre_stop_deadline=time.monotonic() + 0.2,
            grace_seconds=15,
            stop_policy=transport.HTTP_STOP_POLICY,
            after_acquire=anyio.sleep_forever,
            observation=observed,
        ):
            pytest.fail("expired acquisition yielded a session")

    with pytest.raises(ExceptionGroup) as caught:
        anyio.run(scenario)
    (error,) = caught.value.exceptions
    assert isinstance(error, TimeoutError)
    assert observed.owner.cleanup_status.complete
    assert observed.owner.returncode is not None


def test_wheel_wrapper_expiry_is_not_a_reported_leg_failure():
    def command(code, end):
        return wheel.command(
            [sys.executable, "-c", code],
            cwd=ROOT,
            env={},
            timeout_seconds=10,
            end_monotonic=end,
        )

    reported = command("raise SystemExit(3)", time.monotonic() + 10)
    assert reported["status"] == 3

    # Simulate acquisition consuming the whole wrapper budget. The real
    # process supervisor sees the unchanged, now-expired monotonic cutoff.
    with pytest.raises(wheel.BuildFailure, match="managed helper deadline expired"):
        command("import time; time.sleep(12)", time.monotonic() - 1)


@pytest.mark.parametrize("operation", [None, OSError, KeyboardInterrupt])
def test_loopback_port_owner_preserves_primary_and_never_retries(
    monkeypatch, operation
):
    calls = []
    primary = operation("bind failure") if operation is not None else None
    release = OSError("close failure")

    class Socket:
        def bind(self, address):
            assert address == ("127.0.0.1", 0)
            if primary is not None:
                raise primary

        def getsockname(self):
            return "127.0.0.1", 8765

        def close(self):
            calls.append("close")
            raise release

    monkeypatch.setattr(transport.socket, "socket", Socket)
    expected = primary or release
    with pytest.raises(type(expected)) as caught:
        transport.loopback_port()
    assert caught.value is expected
    assert calls == ["close"]


REFUSAL_STOP_POLICY = StopPolicy(
    (StopStage(1, wait_child=True, local_stop_before=True),), 1
)


def _refusal_child(argv, *, stdin_mode="closed"):
    return OwnedProcess.launch(
        argv,
        deadline_monotonic=time.monotonic() + 5,
        grace_seconds=2,
        stop_policy=REFUSAL_STOP_POLICY,
        stdin_mode=stdin_mode,
    )


def _argv(tmp_path, *, port=None, extra_fields=None):
    _, config = service.configuration(tmp_path, port=port, extra_fields=extra_fields)
    return [sys.executable, "-P", "-m", "footman", "--config", str(config)]


@pytest.mark.parametrize("failure", [None, OSError("bind failed"), KeyboardInterrupt()])
def test_loopback_listener_has_one_release_authority(monkeypatch, failure):
    from footman import server

    calls = []

    class Candidate:
        def setsockopt(self, *_args):
            calls.append("options")

        def bind(self, address):
            calls.append(address)
            if failure is not None:
                raise failure

        def listen(self):
            calls.append("listen")

        def close(self):
            calls.append("close")
            raise OSError("release failed")

    with monkeypatch.context() as patch:
        patch.setattr(server.socket, "socket", lambda *_args: Candidate())
        if failure is None:
            owner = server.loopback_listener(0)
            with pytest.raises(OSError, match="release failed"):
                owner.close()
            owner.close()
        else:
            with pytest.raises(type(failure)) as raised:
                server.loopback_listener(0)
            if isinstance(failure, OSError):
                assert raised.value.__cause__ is failure
            else:
                assert raised.value is failure
    assert calls == [
        "options",
        ("127.0.0.1", 0),
        *(["listen"] if failure is None else []),
        "close",
    ]


def _identity_cli(argv, *, setup=""):
    """Run the real module with fixture identity and optional observation setup."""
    code = """
import os, runpy, sys, uuid
from footman import server
from footman.identity import HostIdentity
create = server.create_server
server.create_server = lambda app: create(
    app, identity_provider=lambda: HostIdentity(uuid.UUID(int=1), uuid.UUID(int=2), os.getpid())
)
"""
    launch = "\nrunpy.run_module('footman', run_name='__main__', alter_sys=True)\n"
    assert argv[2:4] == ["-m", "footman"]
    return [*argv[:2], "-c", code + setup + launch, *argv[4:]]


def test_startup_rejects_cli_port_before_loading_legacy_configuration(tmp_path):
    with _refusal_child(
        [*_argv(tmp_path), "--port", str(transport.loopback_port())]
    ) as child:
        result = child.capture()
    assert result.returncode == 2, result.stderr
    assert b"unrecognized arguments: --port" in result.stderr


@pytest.mark.parametrize("port", [None, 0, 65536, True, 1.5, "8765"])
def test_startup_refuses_missing_or_invalid_port(tmp_path, port):
    with _refusal_child(_argv(tmp_path, port=port)) as child:
        result = child.capture()
    assert result.returncode == 1
    assert b"port" in result.stderr
    assert b"running on" not in result.stderr.lower()
    assert not result.stdout


def test_startup_refuses_unknown_toml_field(tmp_path):
    port = transport.loopback_port()
    argv = _argv(tmp_path, port=port, extra_fields={"not_a_footman_field": True})
    with _refusal_child(argv) as child:
        result = child.capture()
    assert result.returncode == 1, result.stderr
    assert b"not_a_footman_field" in result.stderr

    async def probe():
        with pytest.raises(TimeoutError):
            with anyio.fail_after(0.5):
                async with _session(port):
                    pytest.fail("invalid configuration left an SDK-visible listener")

    anyio.run(probe)
    assert not (tmp_path / "results").exists()
    assert not (tmp_path / "snapshots").exists()


@asynccontextmanager
async def _session(port):
    with anyio.fail_after(5):
        while True:
            try:
                connection = await anyio.connect_tcp("127.0.0.1", port)
            except OSError:
                await anyio.sleep(0.025)
            else:
                async with connection:
                    break
        async with streamable_http_client(f"http://127.0.0.1:{port}/mcp") as (
            reader,
            writer,
            _,
        ):
            async with ClientSession(reader, writer) as session:
                await session.initialize()
                yield session


def test_direct_http_discovery_does_not_authorize_verified_evidence(tmp_path):
    argv = _argv(tmp_path, port=transport.loopback_port())
    port = service.configured_port(Path(argv[-1]))
    manifest = provenance.development_manifest(ROOT / "src/footman")
    _, entries = provenance.manifest_set(manifest)
    parser = provenance.AttestationParser(entries)
    observed = transport.TransportObservation()

    async def discover():
        async with transport.http_transport(
            _identity_cli(argv),
            port=port,
            cwd=tmp_path,
            env=service.clean_environment(),
            timeout_seconds=35,
            grace_seconds=transport.HTTP_STOP_GRACE_SECONDS,
            stop_policy=transport.HTTP_STOP_POLICY,
            parser=parser,
            observation=observed,
        ) as streams:
            async with ClientSession(*streams) as session:
                await session.initialize()
                assert [tool.name for tool in (await session.list_tools()).tools] == [
                    "run_privileged_command"
                ]

    anyio.run(discover)
    assert b"Application shutdown complete." in observed.stderr_tail
    assert not any(
        line.startswith(provenance.PREFIX) for line in observed.stderr_tail.splitlines()
    )
    assert parser.failure == "missing attestation"
    assert not parser.confirmed
    evidence = tmp_path / "verified-set.json"
    with pytest.raises(
        ValueError, match="provenance has not reached clean EOF confirmation"
    ):
        provenance.retain_evidence(evidence, manifest, parser, argv)
    assert not evidence.exists()


@pytest.mark.parametrize("docker_available", [True, False])
def test_startup_discovers_tool_after_docker_query_failure(tmp_path, docker_available):
    argv = _argv(tmp_path, port=transport.loopback_port())
    port = service.configured_port(Path(argv[-1]))
    docker = tmp_path / "docker"
    if docker_available:
        docker.write_text(
            "#!/bin/sh\n"
            "printf '%s\\n' \"$@\" >> docker.argv\n"
            "printf 'startup query diagnostic\\nnext line\\n' >&2\n"
            "exit 29\n"
        )
        docker.chmod(0o700)
    env = service.clean_environment()
    env["PATH"] = str(tmp_path)
    observed = transport.TransportObservation()

    async def discover():
        async with transport.http_transport(
            _identity_cli(argv),
            port=port,
            cwd=tmp_path,
            env=env,
            timeout_seconds=35,
            grace_seconds=transport.HTTP_STOP_GRACE_SECONDS,
            stop_policy=transport.HTTP_STOP_POLICY,
            observation=observed,
        ) as streams:
            async with ClientSession(*streams) as session:
                await session.initialize()
                assert [tool.name for tool in (await session.list_tools()).tools] == [
                    "run_privileged_command"
                ]
        with anyio.fail_after(2):
            with pytest.raises(OSError):
                async with await anyio.connect_tcp("127.0.0.1", port):
                    pytest.fail("listener still accepts connections after shutdown")

    anyio.run(discover)
    assert b"Application shutdown complete." in observed.stderr_tail
    expected_filter = "label=io.footman.resource-owner"
    if docker_available:
        assert (tmp_path / "docker.argv").read_text().splitlines() == [
            "container",
            "ls",
            "--all",
            "--no-trunc",
            "--format",
            "{{.ID}}",
            "--filter",
            expected_filter,
        ]
    (warning,) = (
        line
        for line in observed.stderr_tail.splitlines()
        if b"reconciliation failed:" in line
    )
    if docker_available:
        assert b"exit status 29" in warning
        assert b"startup query diagnostic\\nnext line" in warning
    else:
        assert b"No such file or directory" in warning and b"docker" in warning
        assert b"exit status" not in warning and b"stderr" not in warning
    assert expected_filter.encode() in warning


def test_startup_serves_http_without_using_stdin_for_protocol_or_lifetime(tmp_path):
    port = transport.loopback_port()

    async def initialize():
        async with _session(port) as session:
            tools = await session.list_tools()
            assert [tool.name for tool in tools.tools] == ["run_privileged_command"]

    argv = _argv(tmp_path, port=port)
    port = service.configured_port(Path(argv[-1]))
    with _ordinary_child(_identity_cli(argv), stdin_mode="pipe") as child:
        anyio.run(initialize)
        child.write_stdin(
            b'{"jsonrpc":"2.0","id":1,"method":"initialize","params":'
            b'{"protocolVersion":"2025-03-26","capabilities":{},'
            b'"clientInfo":{"name":"stdin-probe","version":"1"}}}\n',
            timeout_seconds=1,
        )
        child.close_stdin(timeout_seconds=1)
        anyio.run(initialize)
    assert child.capture().stdout == b""


def test_startup_occupied_loopback_port_refuses_without_fallback(tmp_path):
    with OwnedStream(socket.socket(), label="occupied HTTP test endpoint") as blocker:
        blocker.stream.bind(("127.0.0.1", 0))
        blocker.stream.listen()
        port = blocker.stream.getsockname()[1]
        with _refusal_child(
            _identity_cli(_argv(tmp_path, port=port)), stdin_mode="pipe"
        ) as child:
            result = child.capture()
    assert result.returncode != 0
    assert not result.stdout
    assert f"127.0.0.1', {port}".encode() in result.stderr
    assert b"address already in use" in result.stderr.lower()
    assert b"running on" not in result.stderr.lower()


@pytest.mark.parametrize(
    ("phase", "require_phase", "accepted"),
    [
        ("ab", True, False),
        ("A_-", True, True),
        ("a" * 20, True, True),
        ("a" * 21, True, False),
        ("aéz", True, False),
        (None, True, False),
        (None, False, True),
    ],
    ids=["too-short", "min", "max", "too-long", "non-ascii", "required", "optional"],
)
def test_phase_validation_at_http_boundary(tmp_path, phase, require_phase, accepted):
    port = transport.loopback_port()
    world = service.world(ROOT, tmp_path, require_phase=require_phase, port=port)
    journal = service.install_docker(world)
    port = service.configured_port(world["config"])

    async def request():
        async with _session(port) as session:
            arguments = {} if phase is None else {"phase": phase}
            return await session.call_tool("run_privileged_command", arguments)

    with _ordinary_child(
        _identity_cli(
            [
                sys.executable,
                "-P",
                "-m",
                "footman",
                "--config",
                str(world["config"]),
            ]
        ),
        popen_kwargs={"cwd": world["cwd"], "env": world["env"]},
    ):
        result = anyio.run(request)
    if accepted:
        response = service.response_check(result, status=0, succeeded=True)
        retained = Path(response["resultPath"])
        assert retained.is_file()
        if phase is not None:
            assert retained.relative_to(tmp_path / "results").parts[0] == phase
        assert (
            sum(call["operation"] == "launch" for call in service.records(journal)) == 1
        )
        return
    assert result.isError and result.structuredContent is None, result
    assert not (tmp_path / "results").exists()
    assert not (tmp_path / "snapshots").exists()
    assert [row["operation"] for row in service.records(journal)] == ["discover"]
