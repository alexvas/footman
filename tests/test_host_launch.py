"""Launch exactly the selected installed service, without dispatching a tool."""

import os
from pathlib import Path

import anyio
import pytest
from mcp import ClientSession

from tests.acceptance_build_support import command
from tests.dispatcher_harness import read_bytes, write_bytes
from tests.mcp_contract_support import configuration, configured_port
from tests.mcp_transport import HTTP_STOP_POLICY, TransportObservation, http_transport
from tests.test_host_deployment import deployment_source as deployment_source

ROOT = Path(__file__).resolve().parents[1]
TOOL = "run_privileged_command"
DESCRIPTION = "Disposable launcher build selection marker"


@pytest.fixture
def installed(deployment_source):
    source, script, _, _, _, cwd, _, env = deployment_source
    metadata = source / "pyproject.toml"
    write_bytes(metadata, read_bytes(ROOT / "pyproject.toml"))
    server = source / "src" / "footman" / "server.py"
    original = read_bytes(server)
    fragment = (
        b'description="Execute the operator-configured command against a fixed staged snapshot; '
        b'report execution, not test sufficiency."'
    )
    assert original.count(fragment) == 1
    write_bytes(
        server, original.replace(fragment, f'description="{DESCRIPTION}"'.encode())
    )
    # Supply the OS input in the disposable build, not in Footman's runtime API.
    # Keep the real reader and validation; the test container has no machine-id.
    machine_id = cwd / "fixture-machine-id"
    write_bytes(machine_id, b"20cf1fcdbea94d528ecdc0304e33c369\n")
    identity = source / "src" / "footman" / "identity.py"
    identity_source = read_bytes(identity)
    host_path = b'"/etc/machine-id"'
    assert identity_source.count(host_path) == 1
    write_bytes(
        identity, identity_source.replace(host_path, repr(str(machine_id)).encode())
    )
    result = command([script], cwd=cwd, env=env, timeout_seconds=120)
    assert result["status"] == 0, result
    return Path(os.fsdecode(result["stdout"].rstrip(b"\n"))), cwd, env


def test_foreground_launcher_selects_deployment_and_config(installed):
    deployment, cwd, env = installed
    direct_dir = cwd / "direct"
    direct_dir.mkdir()
    _, direct_config = configuration(direct_dir)

    async def discover(config, argv):
        port = configured_port(config)
        observation = TransportObservation()
        async with http_transport(
            argv,
            port=port,
            cwd=cwd,
            env=env,
            timeout_seconds=45,
            grace_seconds=15,
            stop_policy=HTTP_STOP_POLICY,
            observation=observation,
        ) as (reader, writer):
            async with ClientSession(reader, writer) as session:
                await session.initialize()
                (tool,) = (await session.list_tools()).tools
                assert (tool.name, tool.description) == (TOOL, DESCRIPTION)
                assert observation.owner.returncode is None
        endpoint = f"0100007F:{port:04X}".encode()
        assert not any(
            (fields := row.split())[1] == endpoint and fields[3] == b"0A"
            for row in read_bytes(Path("/proc/net/tcp")).splitlines()[1:]
        )

    direct_original = read_bytes(direct_config)
    anyio.run(
        discover,
        direct_config,
        [str(deployment / "venv" / "bin" / "footman"), "--config", str(direct_config)],
    )
    # Shutdown verifies listener closure, not a reservation for another launch.
    _, config = configuration(cwd)
    original = read_bytes(config)
    try:
        anyio.run(
            discover,
            config,
            [
                str(ROOT / "scripts" / "start-footman"),
                os.path.relpath(deployment, cwd),
                config.name,
            ],
        )
    except RuntimeError as error:
        pytest.fail(
            f"selected installation did not reach foreground discovery: {error}"
        )
    assert read_bytes(direct_config) == direct_original
    assert read_bytes(config) == original


@pytest.mark.parametrize("exists", [False, True], ids=["missing-toml", "invalid-toml"])
def test_launcher_preserves_service_rejection(installed, exists):
    deployment, cwd, env = installed
    config = cwd / "rejected config.toml"
    if exists:
        write_bytes(config, b"[malformed\n")
    direct = command(
        [deployment / "venv" / "bin" / "footman", "--config", config],
        cwd=cwd,
        env=env,
        timeout_seconds=10,
    )
    assert (
        direct["status"] != 0
        and b"footman: configuration load failed:" in direct["stderr"]
    ), direct
    actual = command(
        [ROOT / "scripts" / "start-footman", deployment, config],
        cwd=cwd,
        env=env,
        timeout_seconds=10,
    )
    assert actual["status"] == direct["status"], actual
    assert actual["stdout"] == direct["stdout"] == b""
    assert actual["stderr"] == direct["stderr"], actual
    if exists:
        assert read_bytes(config) == b"[malformed\n"
    else:
        assert not config.exists()


def test_launcher_reports_missing_executable_without_path_fallback(tmp_path):
    selection, bin_dir = tmp_path / "missing deployment", tmp_path / "path bin"
    selection.mkdir()
    bin_dir.mkdir()
    canary = tmp_path / "ambient-started"
    executable = bin_dir / "footman"
    write_bytes(executable, b'#!/bin/sh\ntouch -- "$CANARY"\n', mode=0o700)
    _, config = configuration(tmp_path)
    env = dict(os.environ, PATH=f"{bin_dir}:{os.environ['PATH']}", CANARY=str(canary))
    observation = command(
        [ROOT / "scripts" / "start-footman", selection, config],
        cwd=tmp_path,
        env=env,
        timeout_seconds=10,
    )
    assert observation["status"] != 0 and not observation["stdout"], observation
    assert not canary.exists()
    assert (
        os.fsencode(selection / "venv" / "bin" / "footman") in observation["stderr"]
    ), observation
