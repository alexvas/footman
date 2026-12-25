"""Snapshot root authority at the executable, filesystem and HTTP boundaries."""

import base64
import json
import os
import re
import signal
import socket
import stat
import sys
import tempfile
import time
from contextlib import asynccontextmanager
from datetime import timedelta
from pathlib import Path

import anyio
import httpx
import pytest
from mcp import ClientSession
from mcp.shared.exceptions import McpError

from footman.filesystem.descriptors import DirectoryDescriptor
from footman.filesystem.streams import OwnedStream
from tests import mcp_contract_support as service
from tests import mcp_provenance as provenance
from tests.mcp_transport import TransportObservation
from tests.mcp_wheel_support import command
from tests.test_mcp_http import _identity_cli
from tests.test_snapshot_directory_tracer import (
    ROOT,
    TMP,
    direct_client,
    identity,
    remove_observed_empty_root,
    successful_run,
)

AUTHORIZED_SENTINEL = "0" + "a" * 25
REPLACEMENT_SENTINEL = "0" + "b" * 25
UNBOUND = b"reconciliation preserved snapshot without a matched ownership record: "


def operations(journal):
    return [row["operation"] for row in service.records(journal)]


def tail(observed):
    return bytes(observed.stderr_tail)


def retained(observed, root, reason=b""):
    return any(
        str(root).encode() in line
        and b"retain" in line.lower()
        and reason in line.lower()
        for line in tail(observed).splitlines()
    )


async def until(observe, deadline):
    with anyio.fail_after(max(0, deadline - time.monotonic())):
        while not (value := observe()):
            await anyio.sleep(0.02)
    return value


def no_entry(path):
    with pytest.raises(FileNotFoundError):
        path.lstat()


def contents(path):
    with DirectoryDescriptor.open_secure_path(provenance.OPS, path) as directory:
        return tuple(sorted(directory.list_names()))


def assert_original(path, expected, names=()):
    info = path.lstat()
    assert stat.S_ISDIR(info.st_mode) and identity(info) == expected
    assert contents(path) == names


def service_world(path, **fields):
    return service.world(ROOT, path, omit_snapshot=True, extra_fields=fields)


@asynccontextmanager
async def client(world, observation, **options):
    async with direct_client(world, observation, **options) as streams:
        async with ClientSession(
            *streams, read_timeout_seconds=timedelta(seconds=20)
        ) as s:
            await s.initialize()
            yield s


async def observe_root(session):
    root = Path((await successful_run(session))["snapshot"]["path"]).parent
    key = identity(root.lstat())
    assert root.parent == TMP
    assert_original(root, key)
    return root, key


def test_orderly_stop_removes_the_exact_automatic_root(tmp_path):
    world = service_world(tmp_path)
    service.install_docker(world)
    observation = TransportObservation()

    async def run():
        async with client(world, observation) as s:
            root, key = await observe_root(s)
        try:
            assert observation.owner.returncode == -signal.SIGTERM
            no_entry(root)
        finally:
            remove_observed_empty_root(root, key)

    anyio.run(run)


@pytest.mark.parametrize("replace", [False, True], ids=["missing", "replacement"])
def test_live_binding_refuses_missing_or_replacement_root(tmp_path, replace):
    world = service_world(tmp_path)
    journal = service.install_docker(world)
    observation = TransportObservation()

    async def run():
        root = moved = original = substitute = sentinel = sentinel_key = unexpected = (
            None
        )
        owned_file = None
        failings = []

        def check_preservation():
            assert_original(moved, original)
            if replace:
                assert_original(root, substitute, (REPLACEMENT_SENTINEL, "foreign"))
                assert_original(sentinel, sentinel_key)
                assert provenance.read(owned_file) == b"replacement only\n"
            elif os.path.lexists(root):
                failings.append("missing automatic root was recreated")

        try:
            async with client(world, observation) as s:
                root, original = await observe_root(s)
                moved = root.with_name(root.name + "-test-moved")
                root.rename(moved)
                if replace:
                    root.mkdir(mode=0o700)
                    substitute = identity(root.lstat())
                    sentinel = root / REPLACEMENT_SENTINEL
                    sentinel.mkdir()
                    sentinel_key = identity(sentinel.lstat())
                    owned_file = root / "foreign"
                    provenance.write(owned_file, b"replacement only\n")
                result = await s.call_tool("run_privileged_command", {})
                response = result.structuredContent or {}
                failure = response.get("diagnostics", {}).get("failure") or {}
                detail = base64.b64decode(failure.get("message_base64", "")).decode()
                if (
                    not result.isError
                    or "snapshot_directory binding" not in detail
                    or str(root) not in detail
                ):
                    failings.append(
                        f"missing visible invalid-binding failure: {detail or json.dumps(response)}"
                    )
                if operations(journal).count("launch") != 1:
                    failings.append(
                        "invalid binding did not refuse dispatch before Docker launch"
                    )
                if not replace and os.path.lexists(root) and result.structuredContent:
                    manifest = provenance.load(
                        Path(result.structuredContent["resultPath"])
                    )
                    if (
                        Path(manifest["snapshot"]["path"]).parent == root
                        and manifest["cleanup"]["snapshot_deleted"]
                    ):
                        unexpected = identity(root.lstat())
                check_preservation()
            check_preservation()
            if replace and UNBOUND + REPLACEMENT_SENTINEL.encode() in tail(observation):
                failings.append("reconciliation enumerated the replacement sentinel")
            assert not failings, failings
        finally:
            if substitute is not None:
                assert_original(root, substitute, (REPLACEMENT_SENTINEL, "foreign"))
                remove_observed_empty_root(sentinel, sentinel_key)
                owned_file.unlink()
                remove_observed_empty_root(root, substitute)
            if unexpected is not None:
                remove_observed_empty_root(root, unexpected)
            if moved is not None:
                remove_observed_empty_root(moved, original)

    anyio.run(run)


def test_authorized_root_reports_unmatched_run_id(tmp_path):
    world = service_world(tmp_path)
    service.install_docker(world)
    observation = TransportObservation()

    async def run():
        async with client(world, observation) as s:
            root, key = await observe_root(s)
            sentinel = root / AUTHORIZED_SENTINEL
            sentinel.mkdir()
            sentinel_key = identity(sentinel.lstat())
            await successful_run(s)
        try:
            assert UNBOUND + AUTHORIZED_SENTINEL.encode() in tail(observation)
            assert_original(root, key, (AUTHORIZED_SENTINEL,))
            assert_original(sentinel, sentinel_key)
        finally:
            remove_observed_empty_root(sentinel, sentinel_key)
            remove_observed_empty_root(root, key)

    anyio.run(run)


@pytest.mark.parametrize(
    "replace", [False, True], ids=["unknown-content", "replacement"]
)
def test_shutdown_refuses_to_remove_foreign_storage(tmp_path, replace):
    world = service_world(tmp_path)
    service.install_docker(world)
    observation = TransportObservation()

    async def run():
        moved = None
        async with client(world, observation) as s:
            root, original = await observe_root(s)
            if replace:
                moved = root.with_name(root.name + "-test-moved")
                root.rename(moved)
                root.mkdir(mode=0o700)
            expected = identity(root.lstat())
            foreign = root / "foreign"
            provenance.write(foreign, b"preserve\n")
            file_key = identity(foreign.lstat())
        try:
            assert observation.owner.returncode == -signal.SIGTERM
            assert_original(root, expected, ("foreign",))
            assert (
                identity(foreign.lstat()) == file_key
                and provenance.read(foreign) == b"preserve\n"
            )
            if moved is not None:
                assert_original(moved, original)
            assert retained(observation, root), tail(observation)
        finally:
            if (
                identity(root.lstat()) == expected
                and identity(foreign.lstat()) == file_key
            ):
                foreign.unlink()
                remove_observed_empty_root(root, expected)
            if moved is not None:
                remove_observed_empty_root(moved, original)

    anyio.run(run)


def directory_targets(pid):
    entries = Path(f"/proc/{pid}/fd")
    with DirectoryDescriptor.open_secure_path(provenance.OPS, entries) as observer:
        names = observer.list_names()
        result = set()
        for name in names:
            if pid == os.getpid() and name == str(observer.fd):
                continue
            link = entries / name
            try:
                path = Path(os.readlink(link))
                info = link.stat()
            except FileNotFoundError:
                continue  # Transient observation or independently closed fd.
            if stat.S_ISDIR(info.st_mode):
                result.add((path, identity(info)))
    return result


@pytest.mark.parametrize("field", ["repository", "output_dir"])
def test_overlap_of_generated_root_refuses_startup(tmp_path, field):
    with tempfile.TemporaryDirectory(dir="/dev/shm", prefix="footman-overlap-") as name:
        fixture = Path(name).resolve(strict=True)
        assert not fixture.is_relative_to(TMP) and not TMP.is_relative_to(fixture)
        fields = (
            {"repository": str(TMP)}
            if field == "repository"
            else {"output_dir": str(TMP / "{phase}")}
        )
        repo, output = (
            (TMP, fixture / "results")
            if field == "repository"
            else (fixture / "repository", TMP)
        )
        assert not repo.is_relative_to(output) and not output.is_relative_to(repo)
        world = service_world(fixture, **fields)
        # /dev/shm may be noexec. Keep the journal and actual stub on the
        # executable fixture mount, and refuse any attempt at discovery.
        journal = service.install_docker(
            world | {"tmp": tmp_path}, failure="discover", status=42
        )
        observed = TransportObservation()

        async def run():
            owned = None
            try:
                async with direct_client(world, observed):
                    match = re.search(
                        rb"Started server process \[(\d+)\]", tail(observed)
                    )
                    assert match is not None
                    candidates = [
                        (path, key)
                        for path, key in directory_targets(int(match[1]))
                        if path.parent == TMP
                    ]
                    [owned] = candidates
            except RuntimeError as error:
                assert "exited during startup" in str(error), error
            finally:
                if owned is not None:
                    remove_observed_empty_root(*owned)

        anyio.run(run)
        stderr = tail(observed)
        assert b"Uvicorn running" not in stderr and not operations(journal), stderr
        assert observed.owner.returncode != 0
        assert b"roots overlap" in stderr and f"{field}={str(TMP)!r}".encode() in stderr
        candidates = {
            value.decode()
            for value in re.findall(rb"snapshot_directory='([^']+)'", stderr)
        }
        [candidate] = candidates
        assert Path(candidate).parent == TMP
        no_entry(Path(candidate))


def test_occupied_loopback_refuses_without_affecting_fixture_listener(tmp_path):
    with OwnedStream(
        socket.socket(), label="snapshot rollback occupied listener"
    ) as occupied:
        occupied.stream.bind(("127.0.0.1", 0))
        occupied.stream.listen()
        address = occupied.stream.getsockname()
        world = service_world(tmp_path, port=address[1])
        argv = _identity_cli(
            [sys.executable, "-P", "-m", "footman", "--config", str(world["config"])]
        )
        result = command(argv, cwd=world["cwd"], env=world["env"], timeout_seconds=10)
        assert result["status"] != 0 and not result["stdout"]
        assert b"address already in use" in result["stderr"].lower()
        assert repr(address).encode() in result["stderr"]
        assert occupied.stream.getsockname() == address
        assert occupied.stream.getsockopt(socket.SOL_SOCKET, socket.SO_ACCEPTCONN)


def test_occupied_listener_rolls_back_exact_acquired_directory(tmp_path):
    _repo, config = service.configuration(tmp_path, omit_snapshot=True)
    code = """
import os, socket, sys
from pathlib import Path
import anyio
from footman.configuration import ConfiguredApplication
from footman.filesystem.streams import OwnedStream
from footman.server import loopback_listener, run_http
from tests.test_snapshot_directory_safety import TMP, directory_targets, remove_observed_empty_root

app = ConfiguredApplication.from_path(sys.argv[1])
with OwnedStream(socket.socket(), label='independent rollback listener') as occupied:
    occupied.stream.bind(('127.0.0.1', 0))
    occupied.stream.listen()
    port = occupied.stream.getsockname()[1]
    before = directory_targets(os.getpid())
    candidate = None
    def supply(port):
        global candidate
        targets = directory_targets(os.getpid()) - before
        [candidate] = [pair for pair in targets if pair[0].parent == TMP]
        return loopback_listener(port)
    try:
        anyio.run(lambda: run_http(app, port, socket_supplier=supply))
    except OSError as error:
        assert 'address already in use' in str(error).lower(), error
    else:
        raise AssertionError('failed to reach occupied listener')
    assert occupied.stream.getsockname()[1] == port
    assert candidate is not None
    path, key = candidate
    try:
        assert not os.path.lexists(path), path
        assert all(item[1] != key for item in directory_targets(os.getpid())), candidate
    finally:
        remove_observed_empty_root(path, key)
"""
    # The neutral directory does not add checkout paths to Python's defaults.
    # Load only the test observer via PYTHONPATH; application remains installed.
    result = command(
        [sys.executable, "-P", "-c", code, str(config)],
        cwd=tmp_path,
        env=service.clean_environment() | {"PYTHONPATH": str(ROOT)},
        timeout_seconds=10,
    )
    assert result["status"] == 0, result["stderr"].decode()


@asynccontextmanager
async def partial_http_body(port, group):
    sent = anyio.Event()
    release = anyio.Event()

    async def body():
        yield b"{"
        sent.set()
        await release.wait()
        yield b"}"

    async def post():
        async with httpx.AsyncClient(timeout=10, trust_env=False) as probe:
            try:
                await probe.post(
                    f"http://127.0.0.1:{port}/mcp",
                    content=body(),
                    headers={
                        "content-type": "application/json",
                        "accept": "application/json, text/event-stream",
                    },
                )
            except httpx.TransportError:
                # Managed shutdown may close this incomplete request.
                pass

    group.start_soon(post)
    try:
        await until(sent.is_set, time.monotonic() + 2)
        yield release
    finally:
        release.set()


def test_http_drain_timeout_does_not_prevent_eventual_root_removal(tmp_path):
    world = service_world(tmp_path, timeout_seconds=25, cleanup_grace_seconds=5)
    gate = tmp_path / "release-command"
    provenance.write_observation(gate, b"initially open\n")
    journal = service.install_docker(world, release_gates={"command": str(gate)})
    observed = TransportObservation()

    def release():
        if not gate.exists():
            provenance.write_observation(gate, b"release\n")

    async def run():
        root = key = None
        try:
            async with client(world, observed) as s, anyio.create_task_group() as group:
                root, key = await observe_root(s)
                gate.unlink()
                reply = []

                async def call():
                    # Stop closes the HTTP response before settled publication.
                    try:
                        reply.append(await s.call_tool("run_privileged_command", {}))
                    except McpError as error:
                        reply.append(error)

                group.start_soon(call)
                await until(
                    lambda: operations(journal).count("command") == 2,
                    time.monotonic() + 5,
                )
                async with partial_http_body(world["port"], group) as body_release:
                    group.start_soon(observed.request_stop)
                    await until(
                        lambda: b"timeout graceful shutdown exceeded" in tail(observed),
                        time.monotonic() + 8,
                    )
                    assert identity(root.lstat()) == key
                    assert operations(journal).count("command-released") == 1
                    body_release.set()
                    release()
            assert observation_result(observed) == -signal.SIGTERM
            manifests = [
                provenance.load(path)
                for path in (tmp_path / "results").rglob("result.json")
            ]
            assert len(manifests) == 2 and all(
                result["outcome"] == "succeeded" for result in manifests
            ), reply
            no_entry(root)
        finally:
            release()
            if root is not None:
                remove_observed_empty_root(root, key)

    anyio.run(run)


def observation_result(observation):
    assert observation.owner.cleanup_status.complete
    return observation.result.returncode


def forced_trigger(trigger, acknowledgement):
    return f"""
import signal
from pathlib import Path
import anyio, uvicorn
sys.path.insert(0, {str(ROOT)!r})
from tests import mcp_provenance as observation_io
trigger = Path({str(trigger)!r})
acknowledgement = Path({str(acknowledgement)!r})
serve_http = server.run_http

async def observe_trigger():
    with anyio.fail_after(30):
        while not trigger.exists():
            await anyio.sleep(0.01)
    handler = signal.getsignal(signal.SIGINT)
    uvicorn_server = getattr(handler, '__self__', None)
    assert isinstance(uvicorn_server, uvicorn.Server)
    assert uvicorn_server.should_exit and not uvicorn_server.force_exit
    signal.raise_signal(signal.SIGINT)
    assert uvicorn_server.force_exit
    observation_io.write_observation(acknowledgement, b'real signal acknowledged\\n')

async def run_with_trigger(*args, **kwargs):
    async with anyio.create_task_group() as group:
        group.start_soon(observe_trigger)
        try:
            await serve_http(*args, **kwargs)
        finally:
            group.cancel_scope.cancel()

server.run_http = run_with_trigger
"""


def test_forced_stop_reports_and_preserves_empty_unsettled_root(tmp_path):
    world = service_world(tmp_path)
    gate = tmp_path / "release-discover"
    trigger = tmp_path / "trigger-sigint"
    acknowledgement = tmp_path / "sigint-acknowledged"
    provenance.write_observation(gate, b"initially open\n")
    journal = service.install_docker(world, release_gates={"discover": str(gate)})
    observed = TransportObservation()

    def release():
        if not gate.exists():
            provenance.write_observation(gate, b"release\n")

    async def run():
        root = key = None
        issued = 0.0
        decision = None
        previous = 0
        discover_pid = None

        def discovery_is_blocked():
            record = provenance.read_proc_stat(discover_pid)
            assert record is not None and record.rpartition(b")")[2].split()[0] not in (
                b"Z",
                b"X",
            )
            assert operations(journal).count("discover-released") == previous

        async def after_disconnect():
            nonlocal decision
            assert (
                observed.owner.returncode is None
                and observed.stop_requested_monotonic is None
            )
            discovery_is_blocked()
            assert_original(root, key)
            async with anyio.create_task_group() as group:
                async with partial_http_body(world["port"], group) as body_release:
                    group.start_soon(observed.request_stop)
                    await until(
                        lambda: (
                            b"Shutting down" in tail(observed)
                            and b"Waiting for connections to close" in tail(observed)
                        ),
                        issued + 3,
                    )
                    provenance.write_observation(trigger, b"trigger\n")
                    await until(acknowledgement.exists, issued + 3)
                    assert b"Waiting for application shutdown." not in tail(observed)
                    body_release.set()
                    with anyio.move_on_after(max(0, issued + 3.2 - time.monotonic())):
                        await until(
                            lambda: retained(observed, root, b"settle"), issued + 5
                        )
                        decision = time.monotonic()
                    discovery_is_blocked()
                    assert_original(root, key)
                    release()

        try:
            async with client(
                world,
                observed,
                after_disconnect=after_disconnect,
                setup=forced_trigger(trigger, acknowledgement),
                forced_shutdown=True,
            ) as s:
                root, key = await observe_root(s)
                previous = operations(journal).count("discover")
                assert operations(journal).count("discover-released") == previous
                gate.unlink()
                async with anyio.create_task_group() as calls:

                    async def request():
                        await s.call_tool("run_privileged_command", {})
                        raise AssertionError(
                            "request returned while discovery was blocked"
                        )

                    issued = time.monotonic()
                    calls.start_soon(request)
                    await until(
                        lambda: operations(journal).count("discover") == previous + 1,
                        issued + 2,
                    )
                    discovery_records = [
                        path
                        for path in sorted(journal.glob("[!.]*.json"))
                        if provenance.load(path)["operation"] == "discover"
                    ]
                    discover_pid = int(discovery_records[-1].stem.rsplit("-", 1)[1])
                    discovery_is_blocked()
                    assert_original(root, key)
                    calls.cancel_scope.cancel()
            assert observation_result(observed) == -signal.SIGTERM
            assert acknowledgement.is_file()
            assert_original(root, key)
            assert decision is not None and decision < issued + 5, tail(observed)
        finally:
            release()
            if root is not None:
                remove_observed_empty_root(root, key)

    anyio.run(run)
