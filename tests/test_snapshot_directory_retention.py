"""Automatic storage never grants a later service authority over an unresolved run."""

import os
import signal
from dataclasses import dataclass
from pathlib import Path

import anyio
import pytest

from tests import mcp_contract_support as service
from tests import mcp_provenance as provenance
from tests.mcp_transport import TransportObservation
from tests.test_snapshot_directory_safety import (
    assert_original,
    client,
    no_entry,
    observation_result,
    observe_root,
    operations,
    retained,
    service_world,
    tail,
)
from tests.test_snapshot_directory_tracer import (
    ROOT,
    identity,
    remove_observed_empty_root,
)


@dataclass(frozen=True)
class UnresolvedRun:
    manifest: Path
    manifest_bytes: bytes
    record: Path
    record_bytes: bytes
    snapshot: Path
    info: tuple[int, int]
    payload_info: tuple[int, int]
    root_info: tuple[int, int]
    container: str
    container_record: Path
    container_bytes: bytes

    def verify_retained(self):
        assert provenance.read(self.manifest) == self.manifest_bytes
        assert provenance.read(self.record) == self.record_bytes
        assert provenance.read(self.container_record) == self.container_bytes
        assert_original(self.snapshot.parent, self.root_info, (self.snapshot.name,))
        assert_original(self.snapshot, self.info, ("payload",))
        payload = self.snapshot / "payload"
        assert identity(payload.lstat()) == self.payload_info
        assert provenance.read(payload) == b"staged\n"

    def remove_fixture_snapshot(self):
        # The child is settled. Only the positively observed staged fixture
        # payload and its exact directories can be removed by the test.
        if os.path.lexists(self.snapshot):
            assert_original(self.snapshot, self.info, ("payload",))
            payload = self.snapshot / "payload"
            assert identity(payload.lstat()) == self.payload_info
            payload.unlink()
            remove_observed_empty_root(self.snapshot, self.info)
        remove_observed_empty_root(self.snapshot.parent, self.root_info)


async def unresolved_run(session, journal, store):
    result = await session.call_tool("run_privileged_command", {})
    response = service.response_check(result, status=0, succeeded=False)
    manifest_path = Path(response["resultPath"])
    manifest = provenance.load(manifest_path)
    assert manifest["return_code"] == 0 and manifest["outcome"] == "dispatch_failed"
    assert manifest["cleanup"]["unresolved_resources"]
    assert not manifest["cleanup"]["confirmed_absent"]
    assert not manifest["cleanup"]["snapshot_deleted"]
    snapshot = Path(manifest["snapshot"]["path"])
    assert snapshot.name == manifest["run_id"]
    container = manifest["container_id"]
    record = manifest_path.with_name("snapshot-owner.json")
    ownership = provenance.load(record)
    assert ownership["snapshot_root"] == str(snapshot.parent)
    assert ownership["snapshot_name"] == snapshot.name
    assert ownership["container"] == {"id": container, "state": "created"}
    snapshot_key = identity(snapshot.lstat())
    assert (ownership["device"], ownership["inode"]) == snapshot_key
    actions = service.records(journal)
    [removed] = [row for row in actions if row["operation"] == "remove"]
    [confirmed] = [row for row in actions if row["operation"] == "confirm"]
    assert removed["argv"][-1] == container and "id=" + container in confirmed["argv"]
    container_record = store / (container + ".json")
    return UnresolvedRun(
        manifest_path,
        provenance.read(manifest_path),
        record,
        provenance.read(record),
        snapshot,
        snapshot_key,
        identity((snapshot / "payload").lstat()),
        identity(snapshot.parent.lstat()),
        container,
        container_record,
        provenance.read(container_record),
    )


@pytest.mark.parametrize("automatic", [True, False], ids=["automatic", "explicit"])
def test_shutdown_preserves_unconfirmed_run_and_reports_automatic_snapshot(
    tmp_path, automatic
):
    world = service.world(ROOT, tmp_path, omit_snapshot=automatic)
    journal = service.install_docker(world, failure="remove", status=42)
    store = tmp_path / "docker-store"
    observed = TransportObservation()

    async def scenario():
        run = None
        try:
            async with client(world, observed) as session:
                run = await unresolved_run(session, journal, store)
                run.verify_retained()
            assert observation_result(observed) == -signal.SIGTERM
            run.verify_retained()
            assert (
                operations(journal).count("remove")
                == operations(journal).count("confirm")
                == 1
            )
            if automatic:
                assert retained(observed, run.snapshot), tail(observed)
            else:
                assert run.snapshot.parent == tmp_path / "snapshots"
                assert b"automatic snapshot_directory" not in tail(observed)
        finally:
            if run is not None:
                run.remove_fixture_snapshot()

    anyio.run(scenario)


def test_restart_reports_but_does_not_adopt_real_foreign_ownership_record(tmp_path):
    world = service_world(tmp_path)
    store = tmp_path / "docker-store"
    first_journal = service.install_docker(world, failure="remove", status=42)
    first, second = TransportObservation(), TransportObservation()

    async def scenario():
        prior = fresh_root = fresh_key = None
        try:
            async with client(world, first) as session:
                prior = await unresolved_run(session, first_journal, store)
                prior.verify_retained()
            assert observation_result(first) == -signal.SIGTERM
            prior.verify_retained()
            managed = tmp_path / "next-invocation"
            managed.mkdir()
            second_journal = service.install_docker(
                world | {"tmp": managed}, store=store
            )
            async with client(world, second) as session:
                # Startup actually saw the old labeled ID in the persistent
                # Docker peer before the later request exercised the new root.
                assert operations(second_journal) == ["discover"]
                assert (
                    b"without a matched ownership record: " + prior.container.encode()
                    in tail(second)
                )
                prior.verify_retained()
                fresh_root, fresh_key = await observe_root(session)
                assert fresh_root != prior.snapshot.parent
                prior.verify_retained()
            assert observation_result(second) == -signal.SIGTERM
            no_entry(fresh_root)
            prior.verify_retained()
            actions = service.records(second_journal)
            assert sum(row["operation"] == "remove" for row in actions) == 1
            assert not any(
                prior.container in arg for row in actions for arg in row["argv"]
            )
            logs = tail(second)
            assert b"invalid snapshot directory binding" in logs
            assert retained(second, prior.record), logs
        finally:
            if prior is not None:
                prior.remove_fixture_snapshot()
            if fresh_root is not None:
                remove_observed_empty_root(fresh_root, fresh_key)

    anyio.run(scenario)
