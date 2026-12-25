"""Optional storage through the actual parser and direct HTTP executable."""

import hashlib
import json
import os
import signal
import stat
import sys
import tempfile
from dataclasses import asdict
from datetime import timedelta
from pathlib import Path

import anyio
import pytest
from mcp import ClientSession

from footman.configuration import ConfigurationError, load_configuration
from tests import mcp_contract_support as service
from tests import mcp_provenance as provenance
from tests.mcp_transport import TransportObservation, http_transport
from tests.mcp_wheel_support import command
from tests.test_mcp_http import _identity_cli

ROOT = Path(__file__).resolve().parents[1]
TMP = Path("/tmp").resolve(strict=True)


def test_parser_accepts_omitted_snapshot_directory(tmp_path):
    _, config = service.configuration(tmp_path, omit_snapshot=True)
    assert load_configuration(config).port == service.configured_port(config)


def test_parser_does_not_allocate_snapshot_directory(tmp_path):
    _, config = service.configuration(tmp_path, omit_snapshot=True)
    # Observe the underlying filesystem operation, even if the parser removes
    # the directory before it returns. Imports and calibration are not parsing.
    code = """
import json, os, sys
from pathlib import Path
from footman.configuration import ConfigurationError, load_configuration
config, probe = map(Path, sys.argv[1:])
events = []
sys.addaudithook(lambda event, args: events.append(os.fsdecode(args[0]))
                 if event == 'os.mkdir' else None)
probe.mkdir()
probe.rmdir()
assert events == [str(probe)], events
events.clear()
try:
    load_configuration(config)
except ConfigurationError as error:
    print(str(error), file=sys.stderr)
    status = 2
else:
    status = 0
print(json.dumps(events))
raise SystemExit(status)
"""
    result = command(
        [sys.executable, "-P", "-c", code, str(config), str(tmp_path / "mkdir-probe")],
        cwd=tmp_path,
        env=service.clean_environment(),
        timeout_seconds=10,
    )
    assert result["status"] in (0, 2), result
    assert json.loads(result["stdout"]) == [], result
    assert result["status"] == 0, result["stderr"].decode()


@pytest.mark.parametrize("value", ["", False], ids=["empty", "wrong-type"])
def test_parser_still_rejects_invalid_explicit_storage(tmp_path, value):
    _, config = service.configuration(
        tmp_path, extra_fields={"snapshot_directory": value}
    )
    with pytest.raises(ConfigurationError, match="snapshot_directory"):
        load_configuration(config)


def test_explicit_storage_canonicalization_and_identity(tmp_path):
    base = tmp_path / "storage"
    base.mkdir()
    (tmp_path / "alias").symlink_to(base, target_is_directory=True)
    _, path = service.configuration(
        tmp_path, extra_fields={"snapshot_directory": "alias/explicit"}
    )
    config = load_configuration(path)
    expected = base.resolve() / "explicit"
    assert config.snapshot_directory == expected
    assert not expected.exists()
    # Version 1 encoded the host paths as strings, including the canonical
    # snapshot path, and hashed the sorted compact JSON of the effective fields.
    fields = asdict(config)
    del fields["automatic_snapshot_root"]
    fields["snapshot_directory"] = str(expected)
    for name in ("repository", "output_root"):
        fields[name] = str(fields[name])
    encoded = json.dumps(fields, sort_keys=True, separators=(",", ":")).encode()
    assert config.identity == "sha256:" + hashlib.sha256(encoded).hexdigest()


def identity(info):
    return info.st_dev, info.st_ino


def remove_observed_empty_root(path, expected):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return
    assert stat.S_ISDIR(info.st_mode) and identity(info) == expected, path
    path.rmdir()


_RELEASE_PROBE = """
from footman.snapshot_storage import AutomaticSnapshotRoot
finish = AutomaticSnapshotRoot.finish

def observe_release(root, **options):
    pending = not root._finalized
    try:
        return finish(root, **options)
    finally:
        if pending and all(owner is not None and owner.released for owner in (root._parent, root._child)):
            print(f'fixture: released snapshot capabilities {root.path}', file=sys.stderr, flush=True)

AutomaticSnapshotRoot.finish = observe_release
"""


def direct_client(world, observation, *, setup="", **options):
    return http_transport(
        _identity_cli(
            [sys.executable, "-P", "-m", "footman", "--config", str(world["config"])],
            setup=setup,
        ),
        port=world["port"],
        cwd=world["cwd"],
        env=world["env"],
        timeout_seconds=50,
        grace_seconds=service.HTTP_STOP_GRACE_SECONDS,
        stop_policy=service.HTTP_STOP_POLICY,
        observation=observation,
        **options,
    )


async def successful_run(session):
    result = await session.call_tool("run_privileged_command", {})
    response = service.response_check(result, status=0, succeeded=True)
    manifest = provenance.load(Path(response["resultPath"]))
    assert manifest["outcome"] == "succeeded"
    assert manifest["cleanup"]["confirmed_absent"]
    assert manifest["cleanup"]["snapshot_deleted"]
    assert not manifest["cleanup"]["unresolved_resources"]
    return manifest


@pytest.mark.parametrize("automatic", [True, False], ids=["automatic", "explicit"])
def test_http_dispatch_uses_service_snapshot_root(tmp_path, automatic):
    roots = {}
    observations = []
    explicit = (
        None
        if automatic
        else Path(tempfile.mkdtemp(dir=TMP, prefix="footman-explicit-"))
    )
    if explicit is not None:
        roots[explicit] = identity(explicit.lstat())

    async def launch(world, count):
        observation = TransportObservation()
        observations.append(observation)
        manifests = []
        async with direct_client(world, observation, setup=_RELEASE_PROBE) as streams:
            async with ClientSession(
                *streams, read_timeout_seconds=timedelta(seconds=15)
            ) as session:
                await session.initialize()
                assert [item.name for item in (await session.list_tools()).tools] == [
                    "run_privileged_command"
                ]
                for _ in range(count):
                    manifest = await successful_run(session)
                    leaf = Path(manifest["snapshot"]["path"])
                    root = leaf.parent
                    assert leaf == root / manifest["run_id"]
                    assert root.parent == TMP and root.resolve(strict=True) == root
                    info = root.lstat()
                    assert stat.S_ISDIR(info.st_mode)
                    assert (
                        info.st_uid == os.geteuid()
                        and stat.S_IMODE(info.st_mode) == 0o700
                    )
                    if explicit is not None:
                        assert root == explicit
                    expected = roots.setdefault(root, identity(info))
                    assert identity(info) == expected
                    with pytest.raises(FileNotFoundError):
                        leaf.lstat()
                    manifests.append((root, manifest))
        assert observation.owner.cleanup_status.complete
        assert observation.result.returncode == -signal.SIGTERM
        release = f"fixture: released snapshot capabilities {manifests[0][0]}".encode()
        assert observation.stderr_tail.count(release) == int(automatic)
        return manifests

    async def scenario(world):
        (root, first), (again, second) = await launch(world, 2)
        assert again == root
        assert second["run_id"] != first["run_id"]
        assert second["configuration_identity"] == first["configuration_identity"]
        if explicit is not None:
            assert identity(explicit.lstat()) == roots[explicit]
        else:
            [(restarted, third)] = await launch(world, 1)
            assert restarted != root
            assert third["run_id"] not in {first["run_id"], second["run_id"]}
            assert third["configuration_identity"] == first["configuration_identity"]

    try:
        world = service.world(
            ROOT,
            tmp_path,
            omit_snapshot=automatic,
            extra_fields={}
            if explicit is None
            else {"snapshot_directory": str(explicit)},
        )
        service.install_docker(world)
        anyio.run(scenario, world)
    finally:
        if all(
            obs.owner is None or obs.owner.cleanup_status.complete
            for obs in observations
        ):
            for root, expected in roots.items():
                remove_observed_empty_root(root, expected)
