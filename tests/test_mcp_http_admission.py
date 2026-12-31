"""Observe admission independently of early progress and Docker dispatch."""

import base64
import json
import signal
import sys
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

import anyio
import pytest
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from footman.identity import RequestIdentity, ResourceOwner
from footman.process import StreamOutcome
from tests import mcp_contract_support as service
from tests import mcp_docker_child as docker
from tests import mcp_provenance as provenance
from tests.dispatcher_harness import read_bytes, write_bytes

ROOT = Path(__file__).resolve().parents[1]


def test_simulated_docker_store_can_observe_creation_after_empty_query(
    tmp_path, monkeypatch, capsysbinary
):
    store = tmp_path / "store"
    store.mkdir()
    journal = tmp_path / "journal"
    journal.mkdir()
    config = {"records": str(journal), "store": str(store), "failure": None}
    owner = "previous-run"
    identity = "a" * 64
    args = ("container", "ls", "--all", "--no-trunc", "--quiet")

    def invoke(*argv):
        monkeypatch.setenv("FOOTMAN_MCP_STUB", json.dumps(config))
        monkeypatch.setattr(sys, "argv", ["docker", *argv])
        with pytest.raises(SystemExit) as exited:
            docker.main()
        assert exited.value.code == 0
        return capsysbinary.readouterr().out

    exact = ("--filter", f"label={docker.OWNER_LABEL}={owner}")
    assert invoke(*args, *exact) == b""
    docker.seed_container(store, identity, owner)
    assert invoke(*args, *exact) == f"{identity}\n".encode()
    assert invoke("rm", "-f", identity) == b""
    assert invoke(*args, "--filter", f"id={identity}") == b""


@pytest.mark.parametrize("discovery_fails", [False, True])
def test_startup_and_admitted_dispatch_reconcile_independently(
    tmp_path, discovery_fails
):
    world = service.world(ROOT, tmp_path)
    store = tmp_path / "docker-store"
    store.mkdir()
    journal = service.install_docker(
        world, store=store, failure="discover", status=19 if discovery_fails else 0
    )

    def operations():
        return [row["operation"] for row in service.records(journal)]

    async def scenario():
        async with service.client(world) as (session, observed_service):
            # No request has reserved output or dispatched at startup.
            assert operations() == ["discover"]
            response = await session.call_tool("run_privileged_command", {})
            result = response.structuredContent
            observed = operations()
            assert result is not None, (response, observed)
            if result["outcome"] != "succeeded":
                path = result.get("resultPath")
                manifest = (
                    read_bytes(Path(path)) if path and Path(path).is_file() else None
                )
                pytest.fail(f"Unexpected outcome: {result}\n{observed=}\n{manifest=}")
            assert observed[:3] == ["discover", "discover", "launch"], observed
        if discovery_fails:
            assert b"reconcil" in observed_service.stderr_tail.lower()

    anyio.run(scenario)


@pytest.mark.parametrize("nested", ["json", "results"])
def test_reconciliation_retains_excessively_nested_resources_and_serves(
    tmp_path, nested
):
    world = service.world(ROOT, tmp_path)
    store = tmp_path / "docker-store"
    store.mkdir()
    journal = service.install_docker(world, store=store)
    owner = ResourceOwner(uuid.UUID(int=1), uuid.UUID(int=3), 123, uuid.uuid7())
    identity = "b" * 64
    docker.seed_container(store, identity, owner.encode())
    name = RequestIdentity.create().run_id
    snapshot = tmp_path / "snapshots" / name
    snapshot.mkdir(parents=True)
    source = snapshot / "source"
    source.write_text("retained source")
    history = tmp_path / "results" / "history"
    stat = snapshot.stat()
    if nested == "json":
        payload = b'{"owner":' + b"[" * 2000 + b"0" + b"]" * 2000 + b"}"
        diagnostic = b"snapshot reconciliation retained resources"
    else:
        history = history.joinpath(*(["d"] * 70))
        payload = json.dumps(
            {
                "owner": owner.encode(),
                "snapshot_root": str(snapshot.parent),
                "snapshot_name": name,
                "device": stat.st_dev,
                "inode": stat.st_ino,
                "container": {"state": "created", "id": identity},
            }
        ).encode()
        diagnostic = b"directory depth limit exceeded"
    history.mkdir(parents=True)
    record = history / "snapshot-owner.json"
    record.write_bytes(payload)

    async def scenario():
        async with service.client(world) as (session, transport):
            response = await session.call_tool("run_privileged_command", {})
            assert response.structuredContent["outcome"] == "succeeded"
        assert transport.stderr_tail.count(diagnostic) == 2

    anyio.run(scenario)
    assert source.read_text() == "retained source"
    assert record.read_bytes() == payload
    assert (store / f"{identity}.json").is_file()
    assert not any(identity in row["argv"] for row in service.records(journal))


@pytest.mark.parametrize("stage", ["startup", "admitted"])
@pytest.mark.parametrize("fault", ["before", "overrun", "os-error", "recursion"])
def test_reconciliation_tree_removal_failure_allows_dispatch(tmp_path, stage, fault):
    world = service.world(ROOT, tmp_path)
    service.install_docker(world)
    name = RequestIdentity.create().run_id
    world["env"]["FOOTMAN_BOOTSTRAP_TEST_SNAPSHOT_REMOVAL"] = f"{fault}:{name}"
    owner = ResourceOwner(uuid.UUID(int=1), uuid.UUID(int=3), 123, uuid.uuid7())
    history = tmp_path / "results" / "history"
    prior = b'{"cleanup":{"snapshot_deleted":false}}\n'

    def seed(directory, run_id):
        path = tmp_path / "snapshots" / run_id
        path.mkdir(parents=True)
        (path / "source").write_text("staged bytes")
        binding = path.stat()
        directory.mkdir(parents=True)
        record = directory / "snapshot-owner.json"
        record.write_text(
            json.dumps(
                {
                    "owner": owner.encode(),
                    "snapshot_root": str(path.parent),
                    "snapshot_name": run_id,
                    "device": binding.st_dev,
                    "inode": binding.st_ino,
                    "container": {"state": "not_submitted", "id": None},
                }
            )
        )
        (directory / "result.json").write_bytes(prior)
        return path, record, record.read_bytes()

    def seed_history():
        return seed(history, name), seed(
            history / "next", RequestIdentity.create().run_id
        )

    def check_retention(observations):
        (path, record, original), (next_path, next_record, _) = observations
        assert path.exists() is (fault != "overrun")
        assert record.read_bytes() == original
        assert (history / "result.json").read_bytes() == prior
        if fault in {"before", "overrun"}:
            assert next_path.is_dir()
            assert next_record.is_file()
        else:
            assert not next_path.exists()
            assert not next_record.exists()

    startup_state = seed_history() if stage == "startup" else None

    async def scenario():
        async with service.client(world) as (session, transport):
            if startup_state is not None:
                check_retention(startup_state)
                state = startup_state
            else:
                state = seed_history()
            response = await session.call_tool("run_privileged_command", {})
            assert response.structuredContent["outcome"] == "succeeded"
            if startup_state is None:
                check_retention(state)
        diagnostic = {
            "before": b"snapshot cleanup allowance exhausted",
            "overrun": b"snapshot cleanup allowance exhausted",
            "os-error": b"injected tree removal failure",
            "recursion": b"snapshot tree removal exceeded the recursion limit",
        }[fault]
        assert diagnostic in transport.stderr_tail
        if fault in {"before", "overrun"}:
            assert b"reconciliation failed" in transport.stderr_tail

    anyio.run(scenario)


@pytest.mark.parametrize("fault", ["os-error", "recursion"])
def test_live_snapshot_removal_failure_preserves_published_evidence(tmp_path, fault):
    world = service.world(ROOT, tmp_path)
    service.install_docker(world)
    world["env"]["FOOTMAN_BOOTSTRAP_TEST_SNAPSHOT_REMOVAL"] = f"{fault}:*"

    async def scenario():
        async with service.client(world) as (session, _):
            response = await session.call_tool("run_privileged_command", {})
        result = response.structuredContent
        assert result["outcome"] == "dispatch_failed"
        report = Path(result["resultPath"])
        manifest = provenance.load(report)
        expected = (
            b"injected tree removal failure"
            if fault == "os-error"
            else b"snapshot tree removal exceeded the recursion limit"
        )
        assert expected in base64.b64decode(
            manifest["cleanup"]["failure"]["message_base64"]
        )
        assert manifest["cleanup"]["snapshot_deleted"] is False
        assert Path(manifest["snapshot"]["path"]).is_dir()
        assert report.with_name("snapshot-owner.json").is_file()
        assert Path(result["stdoutPath"]).is_file()
        assert Path(result["stderrPath"]).is_file()

    anyio.run(scenario)


def test_large_labeled_container_inventory_does_not_block_snapshot_recovery(tmp_path):
    world = service.world(ROOT, tmp_path)
    store = tmp_path / "docker-store"
    store.mkdir()
    journal = service.install_docker(world, store=store)
    orphan = ResourceOwner(uuid.UUID(int=1), uuid.UUID(int=3), 123, uuid.uuid7())
    for number in range(64):
        docker.seed_container(store, f"{number:064x}", orphan.encode())
    snapshot = tmp_path / "snapshots" / RequestIdentity.create().run_id
    snapshot.mkdir(parents=True)
    binding = snapshot.stat()
    history = tmp_path / "results" / "history"
    history.mkdir(parents=True)
    record = history / "snapshot-owner.json"
    record.write_text(
        json.dumps(
            {
                "owner": orphan.encode(),
                "snapshot_root": str(snapshot.parent),
                "snapshot_name": snapshot.name,
                "device": binding.st_dev,
                "inode": binding.st_ino,
                "container": {"state": "not_submitted", "id": None},
            }
        )
    )
    prior = history / "result.json"
    prior.write_bytes(b"prior report\n")

    async def scenario():
        async with service.client(world) as (session, _):
            assert [row["operation"] for row in service.records(journal)] == [
                "discover"
            ]
            assert not snapshot.exists()
            assert not record.exists()
            assert prior.read_bytes() == b"prior report\n"
            response = await session.call_tool("run_privileged_command", {})
            assert response.structuredContent["outcome"] == "succeeded"

    anyio.run(scenario)
    assert {path.stem for path in store.glob("*.json")} == {
        f"{number:064x}" for number in range(64)
    }


def test_labeled_container_without_record_is_preserved(tmp_path):
    world = service.world(ROOT, tmp_path)
    store = tmp_path / "docker-store"
    store.mkdir()
    journal = service.install_docker(world, store=store)
    identity = "a" * 64
    previous_boot = ResourceOwner(uuid.UUID(int=1), uuid.UUID(int=3), 123, uuid.uuid7())
    docker.seed_container(store, identity, previous_boot.encode())

    async def scenario():
        async with service.client(world) as (session, transport):
            reply = await session.call_tool("run_privileged_command", {})
            assert reply.structuredContent["outcome"] == "succeeded"
        assert b"without a matched ownership record" in transport.stderr_tail
        assert identity.encode() in transport.stderr_tail

    anyio.run(scenario)
    assert (store / f"{identity}.json").is_file()
    assert all(
        row["argv"][-1] != identity
        for row in service.records(journal)
        if row["operation"] == "remove"
    )


@pytest.mark.parametrize(
    "restart", [False, True], ids=["admitted-pass", "restarted-service"]
)
def test_pending_snapshot_survives_empty_startup_query_and_recovers_later(
    tmp_path, restart
):
    world = service.world(ROOT, tmp_path)
    store = tmp_path / "docker-store"
    store.mkdir()
    journal = service.install_docker(world, store=store)
    owner = ResourceOwner(uuid.UUID(int=1), uuid.UUID(int=3), 123, uuid.uuid7())
    identity = "b" * 64
    name = RequestIdentity.create().run_id
    snapshot = tmp_path / "snapshots" / name
    snapshot.mkdir(parents=True)
    (snapshot / "source").write_text("retained source")
    history = tmp_path / "results" / "history"
    history.mkdir(parents=True)
    record = history / "snapshot-owner.json"
    report = history / "result.json"
    report.write_bytes(b'{"cleanup":{"snapshot_deleted":false}}\n')
    stat = snapshot.stat()
    initial = {
        "owner": owner.encode(),
        "snapshot_root": str(snapshot.parent),
        "snapshot_name": name,
        "device": stat.st_dev,
        "inode": stat.st_ino,
        "container": {"state": "creation_pending", "id": None},
    }
    record.write_text(json.dumps(initial))
    stale = history / ".snapshot-owner-abandoned.tmp"
    stale.write_bytes(b"unpublished and not deletion authority")

    async def scenario():
        async with service.client(world) as (session, transport):
            assert snapshot.is_dir()
            assert provenance.load(record) == initial
            if not restart:
                docker.seed_container(store, identity, owner.encode())
                reply = await session.call_tool("run_privileged_command", {})
                assert reply.structuredContent["outcome"] == "succeeded"
        assert b"pending without a unique matching container" in transport.stderr_tail
        if restart:
            docker.seed_container(store, identity, owner.encode())
            evidence = tmp_path / "restart-evidence"
            evidence.mkdir()
            async with service.client(world | {"tmp": evidence}) as (session, _):
                assert not snapshot.exists() and not record.exists()
                reply = await session.call_tool("run_privileged_command", {})
                assert reply.structuredContent["outcome"] == "succeeded"

    anyio.run(scenario)
    assert not snapshot.exists()
    assert not record.exists()
    assert stale.read_bytes() == b"unpublished and not deletion authority"
    assert report.read_bytes() == b'{"cleanup":{"snapshot_deleted":false}}\n'
    operations = service.records(journal)
    remove = next(
        i
        for i, row in enumerate(operations)
        if row["operation"] == "remove" and row["argv"][-1] == identity
    )
    assert operations[remove + 1]["operation"] == "confirm"
    assert remove < next(
        i for i, row in enumerate(operations) if row["operation"] == "launch"
    )
    assert not (store / f"{identity}.json").exists()


@pytest.mark.parametrize(
    "mode", ["startup-before-submit", "created-before-replace", "created-after-replace"]
)
def test_live_ownership_publication_failure(mode, tmp_path):
    world = service.world(ROOT, tmp_path)
    world["env"]["FOOTMAN_BOOTSTRAP_TEST_FAULT"] = mode
    journal = service.install_docker(world)

    async def scenario():
        async with service.client(world) as (session, _):
            first = await session.call_tool("run_privileged_command", {})
            path = Path(first.structuredContent["resultPath"])
            original = provenance.read(path)
            saved = path.parent / "snapshot-owner.json"
            report = json.loads(original)
            snapshot = Path(report["snapshot"]["path"])
            observed = [row["operation"] for row in service.records(journal)]
            assert first.isError and first.structuredContent["return_code"] is None
            assert "command" not in observed
            if mode == "startup-before-submit":
                assert "launch" not in observed
                assert not snapshot.exists() and not saved.exists()
            else:
                assert snapshot.is_dir() and saved.is_file()
                assert report["cleanup"]["confirmed_absent"]
                assert (
                    observed.count("launch")
                    == observed.count("remove")
                    == observed.count("confirm")
                    == 1
                )
                state = provenance.load(saved)["container"]
                if mode == "created-before-replace":
                    assert state == {"state": "creation_pending", "id": None}
                else:
                    assert state == {"state": "created", "id": report["container_id"]}
            fresh = await session.call_tool(
                "run_privileged_command", {"phase": "fresh"}
            )
            assert fresh.structuredContent["outcome"] == "succeeded"
            assert snapshot.exists() is (mode == "created-before-replace")
            assert saved.exists() is (mode == "created-before-replace")
            assert provenance.read(path) == original

    anyio.run(scenario)


@pytest.mark.parametrize(
    "fault", ["rm-failed", "rm-removed", "rm-timeout", "thread-start", "query-launch"]
)
def test_restart_rechecks_exact_container_after_failed_orphan_recovery(tmp_path, fault):
    removed_despite_failure = fault == "rm-removed"
    world = service.world(ROOT, tmp_path)
    store = tmp_path / "docker-store"
    store.mkdir()
    journal = service.install_docker(
        world,
        store=store,
        failure="remove",
        status=19 if fault in {"rm-failed", "rm-removed"} else 0,
        release_gates={"remove": str(tmp_path / "never-release")}
        if fault == "rm-timeout"
        else None,
    )
    setup = json.loads(world["env"]["FOOTMAN_MCP_STUB"])
    world["env"]["FOOTMAN_MCP_STUB"] = json.dumps(
        setup | {"remove_despite_failure": removed_despite_failure}
    )
    thread_fault = "FOOTMAN_BOOTSTRAP_TEST_RECONCILIATION_THREAD_FAILURE"
    if fault == "thread-start":
        world["env"][thread_fault] = "1"
    old_owner = ResourceOwner(uuid.UUID(int=1), uuid.UUID(int=3), 123, uuid.uuid7())
    identity = "c" * 64
    query_fault = "FOOTMAN_BOOTSTRAP_TEST_QUERY_LAUNCH_FAILURE"
    if fault == "query-launch":
        world["env"][query_fault] = identity
    docker.seed_container(store, identity, old_owner.encode())
    snapshot = tmp_path / "snapshots" / RequestIdentity.create().run_id
    snapshot.mkdir(parents=True)
    info = snapshot.stat()
    history = tmp_path / "results" / "history"
    history.mkdir(parents=True)
    record = history / "snapshot-owner.json"
    old_report = history / "result.json"
    old_report.write_text("historical result\n")
    record.write_text(
        json.dumps(
            {
                "owner": old_owner.encode(),
                "snapshot_root": str(snapshot.parent),
                "snapshot_name": snapshot.name,
                "device": info.st_dev,
                "inode": info.st_ino,
                "container": {"state": "created", "id": identity},
            }
        )
    )
    original = record.read_bytes()

    async def scenario():
        async with service.client(world) as (session, transport):
            assert snapshot.is_dir() and record.read_bytes() == original
            observed_first_pass = service.records(journal)
            if fault in {"thread-start", "query-launch"}:
                result = await session.call_tool("run_privileged_command", {})
                assert result.structuredContent["outcome"] == "succeeded"
                assert snapshot.is_dir() and record.read_bytes() == original
        first_operations = [row["operation"] for row in observed_first_pass]
        if fault == "thread-start":
            assert (
                b"injected reconciliation cleanup thread unavailable"
                in transport.stderr_tail
            )
            assert first_operations == ["discover", "confirm", "verify-ownership"]
        elif fault == "query-launch":
            assert (
                b"could not launch Docker reconciliation query" in transport.stderr_tail
            )
            assert (
                b"injected cleanup continuation did not become ready"
                in transport.stderr_tail
            )
            assert first_operations == ["discover"]
        else:
            assert first_operations[-2:] == ["remove", "confirm"]
            assert f"id={identity}" in observed_first_pass[-1]["argv"]
        observed = service.records(journal)
        assert (store / f"{identity}.json").is_file() is not removed_despite_failure
        evidence = tmp_path / "restart-evidence"
        evidence.mkdir()
        env = dict(world["env"])
        setup = json.loads(env["FOOTMAN_MCP_STUB"])
        env["FOOTMAN_MCP_STUB"] = json.dumps(setup | {"status": 0, "release_gates": {}})
        env.pop(thread_fault, None)
        env.pop(query_fault, None)
        async with service.client(world | {"env": env, "tmp": evidence}):
            assert not snapshot.exists() and not record.exists()
        second = service.records(journal)[len(observed) :]
        operations = [row["operation"] for row in second]
        assert f"id={identity}" in second[1]["argv"]
        if removed_despite_failure:
            assert operations == ["discover", "confirm"]
        else:
            assert operations == [
                "discover",
                "confirm",
                "verify-ownership",
                "remove",
                "confirm",
            ]
            assert second[-2]["argv"] == ["rm", "-f", identity]
            assert f"id={identity}" in second[-1]["argv"]
            assert (
                f"label={docker.OWNER_LABEL}={old_owner.encode()}" in second[-3]["argv"]
            )
        if fault.startswith("rm-"):
            expected_status = -signal.SIGTERM if fault == "rm-timeout" else 19
            diagnostic = f"rm failed: return code {expected_status}".encode()
            (warning,) = [
                line
                for line in transport.stderr_tail.splitlines()
                if b"WARNING:" in line and diagnostic in line
            ]
            if fault == "rm-timeout":
                assert b"timed out" in warning
                assert b"did not reach EOF (ABORTED)" in warning

    anyio.run(scenario)
    assert old_report.read_text() == "historical result\n"


@pytest.mark.parametrize(
    ("status", "listing", "detail"),
    [
        pytest.param(23, None, b"return code 23", id="nonzero"),
        pytest.param(0, "f" * 64 + "\n", b"identity mismatch", id="different-id"),
        pytest.param(0, "", b"one full container ID", id="empty"),
        pytest.param(
            0, "not-a-container-id\n", b"one full container ID", id="malformed"
        ),
        pytest.param(
            0,
            "f" * 64 + "\n" + "e" * 64 + "\n",
            b"one full container ID",
            id="multiple-ids",
        ),
    ],
)
def test_retained_ownership_verification_failure_distinguishes_status_and_identity(
    tmp_path, status, listing, detail
):
    world = service.world(ROOT, tmp_path)
    store = tmp_path / "docker-store"
    store.mkdir()
    journal = service.install_docker(
        world, store=store, failure="verify-ownership", status=status
    )
    if listing is not None:
        setup = json.loads(world["env"]["FOOTMAN_MCP_STUB"])
        world["env"]["FOOTMAN_MCP_STUB"] = json.dumps(
            setup | {"verify_stdout": listing}
        )

    async def scenario():
        async with service.client(world) as (session, _):
            response = await session.call_tool("run_privileged_command", {})
        result = response.structuredContent
        assert result["outcome"] == "dispatch_failed"
        report = Path(result["resultPath"])
        manifest = provenance.load(report)
        assert manifest["container_id"] is None
        assert Path(manifest["snapshot"]["path"]).is_dir()
        owner_record = provenance.load(report.with_name("snapshot-owner.json"))
        assert owner_record["container"] == {"state": "creation_pending", "id": None}
        operations = [entry["operation"] for entry in service.records(journal)]
        assert operations[: operations.index("launch")] == ["discover", "discover"]
        assert operations[operations.index("launch") :] == [
            "launch",
            "verify-ownership",
        ]
        (stored,) = store.glob("*.json")
        assert stored.stem not in (listing or "").splitlines()
        assert provenance.load(stored)["owner"] == owner_record["owner"]
        (op,) = [
            op
            for op in manifest["infrastructure_operations"]
            if op["name"] == "verify-ownership"
        ]
        assert op["return_code"] == status
        assert op["stdout"]["completeness"] == StreamOutcome.EOF.value
        assert base64.b64decode(op["stdout"]["excerpt_base64"]) == (
            (listing or "").encode()
        )
        assert op["failure"] is not None
        message = base64.b64decode(op["failure"]["message_base64"])
        assert b"verify-ownership" in message
        assert detail in message
        assert b"startup" not in message
        assert manifest["startup"]["failure"] is None

    anyio.run(scenario)


@asynccontextmanager
async def _peer(port):
    async with streamable_http_client(f"http://127.0.0.1:{port}/mcp") as (
        incoming,
        outgoing,
        _,
    ):
        async with ClientSession(incoming, outgoing) as session:
            await session.initialize()
            yield session


@pytest.mark.parametrize("held_operation", ["command", "remove"])
def test_queued_progress_precedes_admission_and_docker_launch(tmp_path, held_operation):
    world = service.world(ROOT, tmp_path, extra_fields={"cleanup_grace_seconds": 8})
    release = tmp_path / f"release-{held_operation}"
    journal = service.install_docker(
        world, release_gates={held_operation: str(release)}
    )

    def operations():
        return [row["operation"] for row in service.records(journal)]

    async def scenario():
        announced = anyio.Event()
        responses = {}

        async def progress(value, total, message):
            assert value == 0
            assert total is None
            assert message
            announced.set()

        async with service.client(world) as (session, _), _peer(world["port"]) as peer:

            async def invoke(client, key, arguments, callback=None):
                responses[key] = await client.call_tool(
                    "run_privileged_command", arguments, progress_callback=callback
                )

            with anyio.fail_after(15):
                async with anyio.create_task_group() as group:
                    group.start_soon(invoke, session, "first", {})
                    try:
                        while held_operation not in operations():
                            await anyio.sleep(0.025)
                        group.start_soon(
                            invoke, peer, "second", {"phase": "second"}, progress
                        )
                        await announced.wait()
                        # Do not let the first run finish just because progress arrived.
                        with anyio.move_on_after(1):
                            while operations().count("launch") == 1:
                                await anyio.sleep(0.025)
                        observed = operations()
                        assert f"{held_operation}-released" not in observed
                        assert observed.count("launch") == 1, observed
                    finally:
                        provenance.write_observation(release, b"release\n")

        assert set(responses) == {"first", "second"}
        for response in responses.values():
            assert response.structuredContent["outcome"] == "succeeded"
        events = operations()
        launches = [index for index, event in enumerate(events) if event == "launch"]
        assert len(launches) == 2, events
        assert events.index("confirm") < launches[1], events

    anyio.run(scenario)


@pytest.mark.parametrize("contended", [False, True])
def test_known_container_report_precedes_held_cleanup_settlement(tmp_path, contended):
    world = service.world(
        ROOT,
        tmp_path,
        extra_fields={"admission_timeout_seconds": 2.5} if contended else None,
    )
    world["env"]["FOOTMAN_BOOTSTRAP_TEST_RUN_OBSERVATIONS"] = str(tmp_path)
    confirmation_hold = tmp_path / "hold-confirmation-until-release"
    provenance.write_observation(confirmation_hold, b"hold\n")
    provenance.write_observation(tmp_path / "observe-settlement", b"observe\n")
    journal = service.install_docker(world)
    confirmation_release = tmp_path / "release-confirm"

    def events():
        return [row["operation"] for row in service.records(journal)]

    async def scenario():
        responses = {}
        first_returned = anyio.Event()
        waiter_announced = anyio.Event()

        async def progress(*_):
            waiter_announced.set()

        async with service.client(world) as (session, _), _peer(world["port"]) as peer:

            async def first():
                responses["first"] = await session.call_tool(
                    "run_privileged_command", {}
                )
                first_returned.set()

            async def second():
                responses["second"] = await peer.call_tool(
                    "run_privileged_command",
                    {"phase": "second"},
                    progress_callback=progress,
                )

            with anyio.fail_after(8):
                async with anyio.create_task_group() as calls:
                    try:
                        calls.start_soon(first)
                        if contended:
                            while "confirm" not in events():
                                await anyio.sleep(0.025)
                            snapshots = set((tmp_path / "snapshots").iterdir())
                            calls.start_soon(second)
                            await waiter_announced.wait()
                        await first_returned.wait()
                        result = provenance.load(
                            Path(responses["first"].structuredContent["resultPath"])
                        )
                        observation = provenance.load(tmp_path / "cleanup.json")
                        assert result["cleanup"]["unresolved_resources"]
                        assert not result["cleanup"]["confirmed_absent"]
                        assert observation["action_pending"]
                        assert (
                            observation["same_action"]
                            and observation["same_continuation"]
                        )
                        assert (
                            events().count("remove") == events().count("confirm") == 1
                        )
                        if contended:
                            assert "second" not in responses
                            while "second" not in responses:
                                await anyio.sleep(0.025)
                            second_report = responses["second"].structuredContent
                            assert second_report["outcome"] == "admission_timed_out"
                            assert second_report["return_code"] is None
                            assert events().count("launch") == 1
                            assert set((tmp_path / "snapshots").iterdir()) == snapshots
                        assert not confirmation_release.exists()
                        assert not (tmp_path / "settlement.json").exists()
                    finally:
                        provenance.write_observation(confirmation_release, b"release\n")
                settlement_path = tmp_path / "settlement.json"
                while not settlement_path.exists():
                    await anyio.sleep(0.025)
                settlement = provenance.load(settlement_path)
                remove = next(
                    row
                    for row in service.records(journal)
                    if row["operation"] == "remove"
                )
                assert settlement == {
                    "id": remove["argv"][-1],
                    "confirmed_absent": True,
                    "finished": True,
                    "helpers_settled": True,
                }
            first_path = Path(responses["first"].structuredContent["resultPath"])
            first_bytes = provenance.read(first_path)
            snapshot = Path(result["snapshot"]["path"])
            assert snapshot.is_dir() and result["cleanup"]["snapshot_deleted"] is False
            assert not (tmp_path / "confirmation-hold-expired").exists()
            confirmation_hold.unlink()
            (tmp_path / "observe-settlement").unlink()
            fresh = await session.call_tool(
                "run_privileged_command", {"phase": "fresh"}
            )
            assert fresh.structuredContent["outcome"] == "succeeded"
            assert not snapshot.exists()
            assert provenance.read(first_path) == first_bytes
            assert events().count("launch") == 2

    anyio.run(scenario)


@pytest.mark.sleepy
@pytest.mark.parametrize("boundary", ["read", "verification"])
def test_blocked_snapshot_read_does_not_hold_result_publication(tmp_path, boundary):
    world = service.world(
        ROOT,
        tmp_path,
        extra_fields={"timeout_seconds": 3, "admission_timeout_seconds": 1},
    )
    observations = tmp_path / "ownership-observation"
    observations.mkdir()
    world["env"].update(
        FOOTMAN_BOOTSTRAP_TEST_OWNERSHIP_OBSERVATION=str(observations),
    )
    selector = (
        "FOOTMAN_BOOTSTRAP_TEST_SNAPSHOT_READ"
        if boundary == "read"
        else "FOOTMAN_BOOTSTRAP_TEST_COPY_VERIFICATION"
    )
    world["env"][selector] = str(tmp_path)
    prefix = tmp_path / "copy-prefix"
    entered = tmp_path / "copy-read-entered.json"
    released = tmp_path / "release-copy-read"
    returned = tmp_path / "copy-read-returned"
    closed = tmp_path / "copy-entry-closed"
    journal = service.install_docker(world, copy_prefix=prefix)
    acquired = tmp_path / "copy-source-acquisition"
    continued = tmp_path / "copy-read-continued"

    def copy_invocations():
        return [provenance.load(path) for path in tmp_path.glob("copy-invoked-*.json")]

    def operations():
        return [row["operation"] for row in service.records(journal)]

    async def scenario():
        response = None
        published = anyio.Event()
        async with service.client(world) as (session, _), _peer(world["port"]) as peer:

            async def invoke():
                nonlocal response
                response = await session.call_tool("run_privileged_command", {})
                published.set()

            async with anyio.create_task_group() as calls:
                try:
                    calls.start_soon(invoke)
                    with anyio.move_on_after(6):
                        while not (
                            entered.exists()
                            and (boundary == "verification" or prefix.exists())
                        ):
                            await anyio.sleep(0.01)
                    assert entered.exists(), (
                        f"the designated source {boundary} was not reached"
                    )
                    if boundary == "read":
                        assert prefix.exists(), "Docker did not observe a prefix"
                        block = provenance.read(prefix)
                        assert len(block) >= 512
                        assert block[:100].partition(b"\0")[0].rstrip(b"/") == b"."
                    observation = provenance.load(entered)
                    source = Path(observation["path"])
                    snapshot = source.parent if boundary == "read" else source
                    info = source.stat(follow_symlinks=False)
                    assert (info.st_dev, info.st_ino) == (
                        observation["device"],
                        observation["inode"],
                    )
                    assert not released.exists() and not returned.exists()
                    with anyio.move_on_after(7):
                        await published.wait()
                    assert published.is_set(), (
                        f"result was not published while source {boundary} remained held"
                    )
                    assert response is not None
                    assert not returned.exists() and not closed.exists()
                    invocations = copy_invocations()
                    if boundary == "verification":
                        assert invocations == []
                        assert not prefix.exists() and not acquired.exists()
                    else:
                        assert len(invocations) == 1
                    value = response.structuredContent
                    assert (
                        value["outcome"] == "timed_out" and value["return_code"] is None
                    )
                    manifest_path = Path(value["resultPath"])
                    retained_bytes = provenance.read(manifest_path)
                    report = provenance.load(manifest_path)
                    assert report["snapshot"]["path"] == str(snapshot)
                    assert report["cleanup"]["confirmed_absent"]
                    assert report["cleanup"]["unresolved_resources"]
                    assert not report["cleanup"]["snapshot_deleted"]
                    assert source.exists()
                    assert (
                        operations().count("launch")
                        == operations().count("remove")
                        == 1
                    )
                    assert "command" not in operations()
                    if boundary == "read":
                        assert invocations[0]["argv"][:2] == ["cp", "-"]
                        assert invocations[0]["argv"][-1].startswith(
                            report["container_id"] + ":"
                        )
                    snapshots = set(snapshot.parent.iterdir())
                    with anyio.fail_after(4):
                        competing = await peer.call_tool(
                            "run_privileged_command", {"phase": "contended"}
                        )
                    assert (
                        competing.structuredContent["outcome"] == "admission_timed_out"
                    )
                    assert not provenance.load(
                        competing.structuredContent["resultPath"]
                    )["snapshot"]["reserved"]
                    assert set(snapshot.parent.iterdir()) == snapshots
                    assert operations().count("launch") == 1
                finally:
                    provenance.write_observation(released, b"release\n")
            with anyio.fail_after(4):
                while not (
                    returned.exists()
                    and (boundary == "verification" or closed.exists())
                ):
                    await anyio.sleep(0.01)
                assert source.exists()
                fresh = await peer.call_tool(
                    "run_privileged_command", {"phase": "fresh"}
                )
            assert fresh.structuredContent["outcome"] == "succeeded"
            assert (
                operations().count("launch") == 2 and operations().count("command") == 1
            )
            late_invocations = copy_invocations()
            assert len(late_invocations) == (1 if boundary == "verification" else 2)
            assert sum(
                call["argv"][-1].startswith(report["container_id"] + ":")
                for call in late_invocations
            ) == (0 if boundary == "verification" else 1)
            assert not acquired.exists() and not continued.exists()
            assert provenance.read(manifest_path) == retained_bytes

    anyio.run(scenario)


@pytest.mark.sleepy
@pytest.mark.parametrize("fault", ["producer", "early-exit", "unread"])
def test_transfer_fault_retains_docker_and_delivery_outcome(tmp_path, fault):
    world = service.world(ROOT, tmp_path, extra_fields={"timeout_seconds": 3})
    if fault == "producer":
        ownership = tmp_path / "ownership-observation"
        ownership.mkdir()
        world["env"].update(
            FOOTMAN_BOOTSTRAP_TEST_SNAPSHOT_READ=str(tmp_path),
            FOOTMAN_BOOTSTRAP_TEST_OWNERSHIP_OBSERVATION=str(ownership),
            FOOTMAN_BOOTSTRAP_TEST_COPY_READ_ERROR="1",
        )
    else:
        repo = world["repo"]
        write_bytes(repo.path / "payload", b"x" * (2 * 1024 * 1024))
        repo.git("add", "payload")
    prefix = tmp_path / "copy-prefix"
    release = tmp_path / "release-copy-read"
    journal = service.install_docker(world, copy_prefix=prefix, copy_fault=fault)

    async def scenario():
        response = None
        async with service.client(world) as (session, _):

            async def invoke():
                nonlocal response
                response = await session.call_tool("run_privileged_command", {})

            try:
                with anyio.fail_after(8):
                    async with anyio.create_task_group() as calls:
                        try:
                            calls.start_soon(invoke)
                            while not prefix.exists():
                                await anyio.sleep(0.01)
                            if fault == "producer":
                                while not (
                                    tmp_path / "copy-read-entered.json"
                                ).exists():
                                    await anyio.sleep(0.01)
                                provenance.write_observation(
                                    release, b"inject read failure\n"
                                )
                        finally:
                            if fault == "producer" and not release.exists():
                                provenance.write_observation(release, b"release\n")
            finally:
                if fault == "unread":
                    provenance.write_observation(release, b"release\n")
            assert response is not None
            return response.structuredContent

    value = anyio.run(scenario)
    manifest = provenance.load(value["resultPath"])
    operations = [call["operation"] for call in service.records(journal)]
    assert operations.count("launch") == operations.count("remove") == 1
    assert "command" not in operations and value["return_code"] is None
    assert manifest["cleanup"]["confirmed_absent"]
    [copy] = [op for op in manifest["infrastructure_operations"] if op["name"] == "cp"]
    message = base64.b64decode(copy["failure"]["message_base64"]).lower()
    prefix_bytes = provenance.read(prefix)
    if fault == "unread":
        assert prefix_bytes == b"not reading\n"
        assert value["outcome"] == "timed_out"
        assert copy["timed_out"] and copy["return_code"] != 0
        assert b"delivery" in message
    else:
        assert len(prefix_bytes) >= 512 and copy["return_code"] == 0
        assert value["outcome"] == "dispatch_failed"
        if fault == "producer":
            assert (tmp_path / "copy-read-failed").exists()
            assert (tmp_path / "copy-entry-closed").exists()
            assert b"selected staged file read failed" in message
            assert b"production" in message
        else:
            assert b"delivery" in message


@pytest.mark.sleepy
@pytest.mark.parametrize(
    ("stage", "fault"),
    [
        ("copy", "exit"),
        ("resolve-exec-uid", "malformed"),
        ("resolve-exec-uid", "exit"),
        ("resolve-exec-gid", "malformed"),
        ("resolve-exec-gid", "exit"),
        ("prepare-snapshot-ownership", "exit"),
        ("prepare-snapshot-ownership", "signal"),
        ("prepare-snapshot-ownership", "timeout"),
    ],
)
def test_preparation_refusal_retains_exact_observation(tmp_path, stage, fault):
    world = service.world(
        ROOT, tmp_path, extra_fields={"user": "dev:builders", "timeout_seconds": 6}
    )
    prefix = tmp_path / "copy-prefix"
    hold = tmp_path / "do-not-release-before-cutoff"
    ownership = stage == "prepare-snapshot-ownership"
    authored_status = {"exit": 17, "signal": -15}.get(fault, 0)
    journal = service.install_docker(
        world,
        failure=stage,
        status=authored_status,
        observe_copy_stdin=True,
        copy_prefix=prefix,
        partial_ownership=ownership,
        exec_uid_stdout="271\nextra\n"
        if stage == "resolve-exec-uid" and fault == "malformed"
        else "271\n",
        exec_gid_stdout="2147483648\n"
        if stage == "resolve-exec-gid" and fault == "malformed"
        else "392\n",
        release_gates={stage: str(hold)} if fault == "timeout" else None,
    )

    async def scenario():
        async with service.client(world) as (session, _):
            return await session.call_tool("run_privileged_command", {})

    response = anyio.run(scenario)
    assert response.isError
    value = response.structuredContent
    path = value["resultPath"]
    manifest = provenance.load(path)
    identity = manifest["container_id"]
    assert len(identity) == 64
    assert value["return_code"] is manifest["return_code"] is None
    assert (
        manifest["command_started_at"] is None and manifest["docker_command_argv"] == []
    )
    assert (
        value["outcome"]
        == manifest["outcome"]
        == ("timed_out" if fault == "timeout" else "dispatch_failed")
    )
    sequence = [
        "copy",
        "resolve-exec-uid",
        "resolve-exec-gid",
        "prepare-snapshot-ownership",
    ]
    attempted = sequence[: sequence.index(stage) + 1]
    calls = service.records(journal)
    assert [call["operation"] for call in calls] == [
        "discover",
        "discover",
        "launch",
        "verify-ownership",
        "inspect",
        "mkdir",
        *attempted,
        "remove",
        "confirm",
    ]
    [invocation] = tmp_path.glob("copy-invoked-*.json")
    assert provenance.load(invocation)["argv"] == calls[6]["argv"]
    assert calls[6]["archive"] and all(
        (entry["uid"], entry["gid"]) == (0, 0) for entry in calls[6]["archive"]
    )
    if ownership:
        assert calls[-3]["simulated_partial_ownership"] is True
        assert calls[-3]["argv"] == [
            "exec",
            "-u",
            "root",
            identity,
            "chown",
            "-h",
            "-R",
            "-P",
            "--",
            "+271:+392",
            "/workspace/source",
        ]
    operations = manifest["infrastructure_operations"]
    assert [op["name"] for op in operations] == [
        "verify-ownership",
        "inspect",
        "mkdir",
        "cp",
        *attempted[1:],
        "rm",
        "confirmation",
    ]
    for op, call in zip(operations, calls[3:], strict=True):
        assert op["argv"] == ["docker", *call["argv"]]
    for op in operations[:-3]:
        assert op["return_code"] == 0 and op["failure"] is None
        assert op["stdout"]["completeness_name"] == "EOF"
    failed = operations[-3]
    failure = base64.b64decode(failed["failure"]["message_base64"])
    assert failed["name"].encode() in failure
    assert failed["timed_out"] is (fault == "timeout")
    if fault == "timeout":
        assert failed["return_code"] in {-15, -9} and b"timed out" in failure
    else:
        assert failed["return_code"] == authored_status
        assert failed["stdout"]["completeness_name"] == "EOF"
    if fault == "malformed":
        assert b"ASCII decimal ID" in failure
    if fault == "signal":
        assert failed["signal"] == 15
    assert calls[-2]["argv"] == ["rm", "-f", identity]
    assert calls[-1]["argv"] == [
        "container",
        "ls",
        "--all",
        "--no-trunc",
        "--filter",
        "id=" + identity,
        "--format",
        "{{.ID}}",
    ]
    assert operations[-2]["return_code"] == operations[-1]["return_code"] == 0
    assert operations[-1]["stdout"]["completeness_name"] == "EOF"
    assert operations[-1]["stdout"]["observed_bytes"] == 0
    assert not (tmp_path / "docker-store" / f"{identity}.json").exists()
    assert (
        manifest["cleanup"]["confirmed_absent"]
        and manifest["cleanup"]["snapshot_deleted"]
    )


@pytest.mark.parametrize("disconnect", [False, True])
def test_waiter_expires_without_snapshot_or_docker(tmp_path, disconnect):
    world = service.world(
        ROOT,
        tmp_path,
        require_phase=True,
        extra_fields={"admission_timeout_seconds": 2},
    )
    release = tmp_path / "release-command"
    journal = service.install_docker(world, release_gates={"command": str(release)})

    def operations():
        return [row["operation"] for row in service.records(journal)]

    async def scenario():
        announced = anyio.Event()
        connected_result = {}
        reserved = {}
        owner_result = {}

        async def progress(value, total, message):
            assert value == 0 and total is None and message
            reserved.update(json.loads(message))
            announced.set()

        async with service.client(world) as (session, _):

            async def owner():
                owner_result["response"] = await session.call_tool(
                    "run_privileged_command", {"phase": "owner"}
                )

            async def waiter(waiting):
                connected_result["response"] = await waiting.call_tool(
                    "run_privileged_command",
                    {"phase": "waiter"},
                    progress_callback=progress,
                )

            with anyio.fail_after(8):
                async with anyio.create_task_group() as work:
                    work.start_soon(owner)
                    try:
                        while "command" not in operations():
                            await anyio.sleep(0.025)
                        snapshots = set((tmp_path / "snapshots").iterdir())
                        effects = operations()
                        async with _peer(world["port"]) as waiting:
                            async with anyio.create_task_group() as calls:
                                calls.start_soon(waiter, waiting)
                                await announced.wait()
                                if disconnect:
                                    calls.cancel_scope.cancel()
                        while True:
                            reports = [
                                provenance.load(path)
                                for path in (tmp_path / "results" / "waiter").glob(
                                    "*/result.json"
                                )
                                if path.stat().st_size > 0
                            ]
                            if any(
                                report
                                and report.get("outcome") == "admission_timed_out"
                                for report in reports
                            ):
                                break
                            await anyio.sleep(0.025)
                        assert len(reports) == 1
                        assert reports[0]["run_id"] == reserved["run_id"]
                        assert reports[0]["return_code"] is None
                        assert set((tmp_path / "snapshots").iterdir()) == snapshots
                        assert operations() == effects
                        assert not owner_result
                    finally:
                        provenance.write_observation(release, b"release\n")
        assert owner_result["response"].structuredContent["outcome"] == "succeeded"
        if not disconnect:
            assert (
                connected_result["response"].structuredContent["outcome"]
                == "admission_timed_out"
            )
        assert operations().count("launch") == 1

    anyio.run(scenario)


def test_extra_waiter_announces_and_times_out_with_worker_pool_saturated(tmp_path):
    seconds = 3
    world = service.world(
        ROOT,
        tmp_path,
        require_phase=True,
        extra_fields={"admission_timeout_seconds": seconds},
    )
    world["env"]["FOOTMAN_BOOTSTRAP_TEST_WORKER_LIMIT"] = "2"
    release = tmp_path / "release-command"
    journal = service.install_docker(world, release_gates={"command": str(release)})

    async def scenario():
        reserved = {}
        queued_phases = ("queued-one", "queued-two")
        announced = {phase: anyio.Event() for phase in (*queued_phases, "extra")}
        responses = {}
        finished = anyio.Event()

        async def invoke(session, phase):
            async def progress(value, total, message):
                assert value == 0 and total is None
                reserved[phase] = json.loads(message)
                announced[phase].set()

            responses[phase] = (
                await session.call_tool(
                    "run_privileged_command",
                    {"phase": phase},
                    progress_callback=None if phase == "owner" else progress,
                )
            ).structuredContent
            if phase == "extra":
                finished.set()

        async with (
            service.client(world) as (owner, _),
            _peer(world["port"]) as queued_one,
            _peer(world["port"]) as queued_two,
            _peer(world["port"]) as extra,
            anyio.create_task_group() as group,
        ):
            group.start_soon(invoke, owner, "owner")
            try:
                with anyio.fail_after(8):
                    while "command" not in [
                        r["operation"] for r in service.records(journal)
                    ]:
                        await anyio.sleep(0.025)
                effects = service.records(journal)
                with anyio.fail_after(2):
                    for client, phase in zip(
                        (queued_one, queued_two), queued_phases, strict=True
                    ):
                        group.start_soon(invoke, client, phase)
                        await announced[phase].wait()
                started = anyio.current_time()
                group.start_soon(invoke, extra, "extra")
                # The extra reservation must arrive before either occupied
                # worker could have finished in the old implementation.
                with anyio.fail_after(2):
                    await announced["extra"].wait()
                assert not responses
                with anyio.fail_after(seconds + 1):
                    await finished.wait()
                assert seconds - 0.1 <= anyio.current_time() - started < seconds + 2
                assert "owner" not in responses
                assert service.records(journal) == effects
                report = provenance.load(Path(responses["extra"]["resultPath"]))
                assert Path(responses["extra"]["resultPath"]).parent == Path(
                    reserved["extra"]["output_dir"]
                )
                assert report["run_id"] == reserved["extra"]["run_id"]
                assert (
                    report["outcome"]
                    == responses["extra"]["outcome"]
                    == "admission_timed_out"
                )
            finally:
                provenance.write_observation(release, b"release\n")
        for phase in queued_phases:
            assert responses[phase]["outcome"] == "admission_timed_out"
        assert responses["owner"]["outcome"] == "succeeded"

    anyio.run(scenario)
