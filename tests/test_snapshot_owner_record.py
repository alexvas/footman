import json
import os

import pytest

from footman.filesystem.operations import PosixDescriptorOps
from footman.identity import HostIdentity, RequestIdentity
from footman.output import reserve_request
from footman.reconciliation import Reconciler, SavedOwnership
from footman.results import SnapshotOwnerRecord
from footman.snapshot import SnapshotError, reopen_snapshot, reserve_snapshot
from tests.test_output_reservation import config

__all__ = ["config"]


@pytest.mark.parametrize("failure", [None, "replace", "directory-sync"])
def test_publication_preserves_last_visible_state(config, monkeypatch, failure):
    with (
        reserve_request(config, {"phase": "ownership"}) as output,
        reserve_snapshot(config.snapshot_directory, output.identity.run_id) as snapshot,
    ):
        path = output.directory / "snapshot-owner.json"
        import uuid

        resource_owner = HostIdentity(uuid.UUID(int=1), uuid.UUID(int=2), 3).owner()
        record = SnapshotOwnerRecord(output, snapshot, resource_owner.encode())
        saved = SavedOwnership.decode(path.read_bytes(), config.snapshot_directory)
        assert saved.owner == resource_owner
        assert saved.name == output.identity.run_id
        assert saved.state == "not_submitted"

        def state():
            return json.loads(path.read_bytes())["container"]

        assert state() == {"state": "not_submitted", "id": None}
        record.pending()
        assert state() == {"state": "creation_pending", "id": None}
        container_id = "a" * 64
        if failure == "replace":

            def replace(*_args, **_kwargs):
                raise OSError("injected replace failure")

            monkeypatch.setattr(os, "replace", replace)
        if failure == "directory-sync":
            sync = os.fsync
            output_fd = output._directories[-1].fd

            def fsync(fd):
                if fd == output_fd:
                    raise OSError("injected directory sync failure")
                sync(fd)

            monkeypatch.setattr(os, "fsync", fsync)
        if failure is None:
            record.created(container_id)
        else:
            with pytest.raises(OSError, match="injected"):
                record.created(container_id)
        if failure == "replace":
            assert state() == {"state": "creation_pending", "id": None}
        else:
            assert state() == {"state": "created", "id": container_id}
        with pytest.raises(RuntimeError, match="monotonic"):
            record.pending()
        assert not list(output.directory.glob(".snapshot-owner-*.tmp"))


def test_snapshot_and_output_entries_are_synced_before_pending_publication(
    config, monkeypatch
):
    sync = os.fsync
    replace = os.replace
    events = []

    def observe_sync(fd):
        events.append(("sync", os.readlink(f"/proc/self/fd/{fd}")))
        sync(fd)

    def observe_replace(source, destination, **kwargs):
        events.append(("replace", source, destination))
        replace(source, destination, **kwargs)

    with (
        reserve_request(config, {"phase": "ownership"}) as output,
        reserve_snapshot(config.snapshot_directory, output.identity.run_id) as snapshot,
    ):
        monkeypatch.setattr(os, "fsync", observe_sync)
        monkeypatch.setattr(os, "replace", observe_replace)
        record = SnapshotOwnerRecord(output, snapshot, "owner")
        first_rename = next(
            i for i, event in enumerate(events) if event[0] == "replace"
        )
        _, temporary, target = events[first_rename]
        assert target == "snapshot-owner.json" and temporary.startswith(
            ".snapshot-owner-"
        )
        assert events[:2] == [
            ("sync", str(snapshot.path)),
            ("sync", str(snapshot.path.parent)),
        ]
        assert events[first_rename - 1] == (
            "sync",
            str(output.directory / temporary),
        )
        assert events[first_rename + 1 : first_rename + 3] == [
            ("sync", str(output.directory)),
            ("sync", str(output.directory.parent)),
        ]
        cutoff = len(events)
        record.pending()
        _, pending_temp, target = events[cutoff + 1]
        assert pending_temp != temporary and target == "snapshot-owner.json"
        assert events[cutoff:] == [
            ("sync", str(output.directory / pending_temp)),
            ("replace", pending_temp, "snapshot-owner.json"),
            ("sync", str(output.directory)),
        ]


@pytest.mark.parametrize("boundary", ["unlink", "directory-sync"])
def test_retirement_reports_failure_without_recreating_record(
    config, monkeypatch, caplog, boundary
):
    with (
        reserve_request(config, {"phase": "ownership"}) as output,
        reserve_snapshot(config.snapshot_directory, output.identity.run_id) as snapshot,
    ):
        record = SnapshotOwnerRecord(output, snapshot, "owner")
        path = output.directory / "snapshot-owner.json"
        old_report = output.paths["result.json"].read_bytes()

        def fail(*_args):
            raise OSError("injected retirement failure")

        if boundary == "unlink":
            monkeypatch.setattr(PosixDescriptorOps, "unlinkat", fail)
        else:
            monkeypatch.setattr(os, "fsync", fail)
        record.retire()
        assert output.paths["result.json"].read_bytes() == old_report
        assert path.exists() is (boundary == "unlink")
        expected = (
            "record retained"
            if boundary == "unlink"
            else "retirement durability unconfirmed"
        )
        assert expected in caplog.text


@pytest.mark.parametrize("fault", ["wrong-label", "unconfirmed-absence", "sync"])
def test_recovery_retains_created_binding_when_ownership_or_absence_is_uncertain(
    config, monkeypatch, caplog, fault
):
    import uuid

    from footman.container import ContainerError

    host = HostIdentity(uuid.UUID(int=1), uuid.UUID(int=2), os.getpid())
    resource = HostIdentity(host.installation, uuid.UUID(int=3), host.pid).owner()
    identity = "a" * 64
    with (
        reserve_request(config, {"phase": "ownership"}) as output,
        reserve_snapshot(config.snapshot_directory, output.identity.run_id) as snapshot,
    ):
        record = SnapshotOwnerRecord(output, snapshot, resource.encode())
        record.pending()
        record.created(identity)
        path = output.directory / "snapshot-owner.json"
        original = path.read_bytes()
        reconciler = Reconciler(config, host)
        removals = []

        def listing(term, _deadline, _resources=None):
            if (
                term.startswith("label=")
                and term.endswith(resource.encode())
                and fault == "wrong-label"
            ):
                return set()
            return {identity}

        def remove(container_id, _deadline):
            removals.append(container_id)
            raise ContainerError("injected absence unconfirmed")

        def sync(_fd):
            raise OSError("injected repeated sync failure")

        monkeypatch.setattr(reconciler, "_listed", listing)
        monkeypatch.setattr(reconciler, "_remove_container", remove)
        if fault == "sync":
            monkeypatch.setattr(os, "fsync", sync)
        reconciler.run()
        assert path.read_bytes() == original
        assert snapshot.path.is_dir()
        assert removals == ([identity] if fault == "unconfirmed-absence" else [])
        expected = {
            "wrong-label": "identity or label does not match",
            "unconfirmed-absence": "absence unconfirmed",
            "sync": "repeated sync failure",
        }
        assert expected[fault] in caplog.text


@pytest.mark.parametrize("record_named_directory", [False, True])
@pytest.mark.parametrize("vanishes_at", [None, "stat", "open"])
def test_reconciliation_recovers_two_sibling_records_in_one_pass(
    config, monkeypatch, caplog, vanishes_at, record_named_directory
):
    import uuid
    from dataclasses import replace

    from footman.filesystem.descriptors import DirectoryDescriptor

    if record_named_directory:
        config = replace(
            config, output_suffix=("{phase}", "snapshot-owner.json", "{utc_datetime}")
        )
    host = HostIdentity(uuid.UUID(int=1), uuid.UUID(int=2), os.getpid())
    orphan = HostIdentity(host.installation, uuid.UUID(int=3), host.pid).owner()
    artifacts = []
    for _ in range(2):
        with (
            reserve_request(config, {"phase": "ownership"}) as output,
            reserve_snapshot(
                config.snapshot_directory, output.identity.run_id
            ) as snapshot,
        ):
            SnapshotOwnerRecord(output, snapshot, orphan.encode())
            artifacts.append((snapshot.path, output.directory / "snapshot-owner.json"))
    assert len({record.parent for _, record in artifacts}) == 2
    assert len({record.parent.parent for _, record in artifacts}) == 1
    if record_named_directory:
        assert artifacts[0][1].parent.parent.name == "snapshot-owner.json"
    if vanishes_at is not None:
        ghost = config.output_root / "vanishing"
        ghost.mkdir()
        original_list = DirectoryDescriptor.list_names
        original_stat = DirectoryDescriptor.stat_child
        original_open = DirectoryDescriptor.open_directory

        def list_names(self):
            names = original_list(self)
            if ghost.name in names:
                return (ghost.name, *(name for name in names if name != ghost.name))
            return names

        def stat_child(self, name, **kwargs):
            if name == ghost.name and vanishes_at == "stat":
                ghost.rmdir()
            return original_stat(self, name, **kwargs)

        def open_directory(self, name, **kwargs):
            if name == ghost.name and vanishes_at == "open":
                ghost.rmdir()
            return original_open(self, name, **kwargs)

        monkeypatch.setattr(DirectoryDescriptor, "list_names", list_names)
        monkeypatch.setattr(DirectoryDescriptor, "stat_child", stat_child)
        monkeypatch.setattr(DirectoryDescriptor, "open_directory", open_directory)

    reconciler = Reconciler(config, host)
    monkeypatch.setattr(reconciler, "_listed", lambda *_: set())
    reconciler.run()

    for snapshot_path, record in artifacts:
        assert not snapshot_path.exists()
        assert not record.exists()
    assert "reconciliation failed" not in caplog.text
    assert ("skipped vanished results entry" in caplog.text) is (
        vanishes_at is not None
    )


def test_unsettled_label_query_blocks_snapshot_until_fresh_absence(
    config, monkeypatch, caplog
):
    import uuid
    from contextlib import contextmanager
    from types import SimpleNamespace

    from footman import reconciliation
    from footman.configuration import RESOURCE_OWNER_LABEL
    from footman.process import ProcessStream, StreamOutcome

    host = HostIdentity(uuid.UUID(int=1), uuid.UUID(int=2), os.getpid())
    orphan = HostIdentity(host.installation, uuid.UUID(int=3), host.pid).owner()
    identity = "a" * 64
    discovery = f"label={RESOURCE_OWNER_LABEL}"
    exact_label = f"{discovery}={orphan.encode()}"
    exact_id = f"id={identity}"
    requests = []
    present = True
    retained = SimpleNamespace(complete=False, failures=())

    @contextmanager
    def launch(argv, **_kwargs):
        term = argv[-1]
        requests.append(term)
        status = (
            retained
            if term == exact_label
            else SimpleNamespace(complete=True, failures=())
        )

        def stream(chunk, *, on_stream_end):
            if present:
                chunk(ProcessStream.STDOUT, identity[:13].encode())
                chunk(ProcessStream.STDOUT, (identity[13:] + "\n").encode())
            on_stream_end(ProcessStream.STDOUT, StreamOutcome.EOF)
            return SimpleNamespace(
                returncode=None if term == exact_label else 0,
                timed_out=False,
                lifecycle=status,
                stderr=b"",
            )

        yield SimpleNamespace(cleanup_status=status, stream=stream)

    monkeypatch.setattr(reconciliation, "OwnedProcess", SimpleNamespace(launch=launch))
    with (
        reserve_request(config, {"phase": "ownership"}) as output,
        reserve_snapshot(config.snapshot_directory, output.identity.run_id) as snapshot,
    ):
        record = SnapshotOwnerRecord(output, snapshot, orphan.encode())
        record.pending()
        record.created(identity)
        path = output.directory / "snapshot-owner.json"
        original = path.read_bytes()

    reconciler = Reconciler(config, host)
    reconciler.run()
    assert requests == [discovery, exact_id, exact_label]
    assert exact_label in caplog.text
    assert "exit status unavailable" in caplog.text
    assert "process observation incomplete" in caplog.text
    assert "local process cleanup incomplete" in caplog.text
    assert snapshot.path.is_dir()
    assert path.read_bytes() == original

    present = False
    reconciler.run()
    assert requests == [discovery, exact_id, exact_label, discovery]
    assert "associated reconciliation query still settling" in caplog.text
    assert snapshot.path.is_dir()
    assert path.read_bytes() == original

    retained.complete = True
    reconciler.run()
    assert requests == [
        discovery,
        exact_id,
        exact_label,
        discovery,
        discovery,
        exact_id,
    ]
    assert not snapshot.path.exists()
    assert not path.exists()


@pytest.mark.parametrize("failure_source", ["stream-result", "final-cleanup"])
def test_settled_query_pipe_failure_requires_fresh_absence(
    config, monkeypatch, caplog, failure_source
):
    import uuid
    from contextlib import contextmanager
    from types import SimpleNamespace

    from footman import reconciliation
    from footman.configuration import RESOURCE_OWNER_LABEL
    from footman.process import (
        FailureInfo,
        FailureKind,
        FailurePhase,
        LifecycleResult,
        ProcessStream,
        StreamOutcome,
    )

    host = HostIdentity(uuid.UUID(int=1), uuid.UUID(int=2), os.getpid())
    orphan = HostIdentity(host.installation, uuid.UUID(int=3), host.pid).owner()
    identity = "a" * 64
    discovery = f"label={RESOURCE_OWNER_LABEL}"
    exact_id = f"id={identity}"
    requests = []
    fail = True
    success = LifecycleResult(True)
    read_failed = failure_source == "stream-result"
    stderr_outcome = StreamOutcome.READ_FAILED if read_failed else StreamOutcome.ABORTED
    pipe_failure = LifecycleResult(
        True,
        (
            FailureInfo(
                OSError("injected query pipe failure"),
                FailureKind.ORDINARY,
                FailurePhase.READ if read_failed else FailurePhase.RELEASE,
                ProcessStream.STDERR if read_failed else None,
            ),
        ),
    )

    @contextmanager
    def launch(argv, **_kwargs):
        term = argv[-1]
        requests.append(term)
        inject = fail and term == exact_id

        def stream(chunk, *, on_stream_end):
            if inject:
                chunk(ProcessStream.STDERR, b"pipe diagnostic\n\x1b[0m")
            on_stream_end(
                ProcessStream.STDERR, stderr_outcome if inject else StreamOutcome.EOF
            )
            on_stream_end(ProcessStream.STDOUT, StreamOutcome.EOF)
            return SimpleNamespace(
                returncode=0,
                timed_out=False,
                lifecycle=pipe_failure
                if inject and failure_source == "stream-result"
                else success,
            )

        owner = SimpleNamespace(cleanup_status=success, stream=stream)
        try:
            yield owner
        finally:
            if inject and failure_source == "final-cleanup":
                owner.cleanup_status = pipe_failure

    monkeypatch.setattr(reconciliation, "OwnedProcess", SimpleNamespace(launch=launch))
    with (
        reserve_request(config, {"phase": "ownership"}) as output,
        reserve_snapshot(config.snapshot_directory, output.identity.run_id) as snapshot,
    ):
        record = SnapshotOwnerRecord(output, snapshot, orphan.encode())
        record.pending()
        record.created(identity)
        path = output.directory / "snapshot-owner.json"
        original = path.read_bytes()

    reconciler = Reconciler(config, host)
    reconciler.run()
    assert requests == [discovery, exact_id]
    (warning,) = caplog.records
    assert "injected query pipe failure" in warning.getMessage()
    assert snapshot.path.is_dir()
    assert path.read_bytes() == original

    fail = False
    reconciler.run()
    assert requests == [discovery, exact_id, discovery, exact_id]
    assert not snapshot.path.exists()
    assert not path.exists()

    import time

    from footman.container import ContainerError

    fail = True
    with pytest.raises(ContainerError) as caught:
        reconciler._listed(exact_id, time.monotonic() + 1)
    assert caught.value.__cause__ is pipe_failure.failures[0].error
    message = warning.getMessage()
    assert "\n" not in message
    assert [
        part for part in (exact_id, "pipe diagnostic\\n\\x1b[0m") if part not in message
    ] == []
    assert f"stderr did not reach EOF ({stderr_outcome.name})" in message


@pytest.mark.parametrize("cutoff", ["parse-row", "parse-tail", "after-collection"])
def test_listing_deadline_preserves_context_and_requires_fresh_absence(
    config, monkeypatch, caplog, cutoff
):
    import uuid
    from contextlib import contextmanager
    from types import SimpleNamespace

    from footman import reconciliation
    from footman import snapshot as snapshots
    from footman.configuration import RESOURCE_OWNER_LABEL
    from footman.process import LifecycleResult, ProcessStream, StreamOutcome

    host = HostIdentity(uuid.UUID(int=1), uuid.UUID(int=2), os.getpid())
    orphan = HostIdentity(host.installation, uuid.UUID(int=3), host.pid).owner()
    identity = "a" * 64
    discovery = f"label={RESOURCE_OWNER_LABEL}"
    exact_id = f"id={identity}"
    now = 100.0
    expire = True
    requests = []
    complete = LifecycleResult(True)

    @contextmanager
    def launch(argv, **_kwargs):
        nonlocal now
        term = argv[-1]
        requests.append(term)
        expire_here = expire and term == exact_id

        def stream(chunk, *, on_stream_end):
            nonlocal now
            if expire_here:
                chunk(ProcessStream.STDERR, b"listing detail\n\x1b[0m")
                if cutoff == "parse-row":
                    now = 106.0
                    chunk(ProcessStream.STDOUT, (identity + "\n").encode())
                elif cutoff == "parse-tail":
                    chunk(ProcessStream.STDOUT, identity.encode())
                    now = 106.0
            on_stream_end(ProcessStream.STDOUT, StreamOutcome.EOF)
            on_stream_end(ProcessStream.STDERR, StreamOutcome.EOF)
            return SimpleNamespace(returncode=0, timed_out=False, lifecycle=complete)

        yield SimpleNamespace(cleanup_status=complete, stream=stream)
        if expire_here and cutoff == "after-collection":
            now = 106.0

    clock = SimpleNamespace(monotonic=lambda: now)
    monkeypatch.setattr(reconciliation, "time", clock)
    monkeypatch.setattr(snapshots, "time", clock)
    monkeypatch.setattr(reconciliation, "OwnedProcess", SimpleNamespace(launch=launch))
    with (
        reserve_request(config, {"phase": "ownership"}) as output,
        reserve_snapshot(config.snapshot_directory, output.identity.run_id) as snapshot,
    ):
        record = SnapshotOwnerRecord(output, snapshot, orphan.encode())
        record.pending()
        record.created(identity)
        path = output.directory / "snapshot-owner.json"
        original = path.read_bytes()

    reconciler = Reconciler(config, host)
    reconciler.run()
    assert requests == [discovery, exact_id]
    assert snapshot.path.is_dir()
    assert path.read_bytes() == original
    (warning,) = [
        r.getMessage() for r in caplog.records if "retained resources" in r.getMessage()
    ]
    assert "reconciliation allowance exhausted" in warning

    expire = False
    reconciler.run()
    assert requests == [discovery, exact_id, discovery, exact_id]
    assert not snapshot.path.exists()
    assert not path.exists()
    assert exact_id in warning
    assert "listing detail\\n\\x1b[0m" in warning
    assert "\n" not in warning


@pytest.mark.parametrize("boundary", ["directory-call", "traversal-mutex"])
def test_reconciliation_expires_cooperatively_without_more_cleanup(
    config, monkeypatch, caplog, boundary
):
    import uuid
    from types import SimpleNamespace

    from footman import reconciliation
    from footman.filesystem.descriptors import DirectoryDescriptor

    now = 100.0
    observed = []
    host = HostIdentity(uuid.UUID(int=1), uuid.UUID(int=2), os.getpid())
    reconciler = Reconciler(config, host)

    def listed(_term, deadline):
        assert deadline == 105
        return set()

    def list_names(_directory):
        nonlocal now
        observed.append("listing")
        now = 106
        return ("snapshot-owner.json",)

    def acquire(*, timeout):
        observed.append(timeout)
        return False

    def record(*_args):
        pytest.fail("ownership inspected after cooperative cutoff")

    monkeypatch.setattr(reconciliation, "time", SimpleNamespace(monotonic=lambda: now))
    monkeypatch.setattr(reconciler, "_listed", listed)
    monkeypatch.setattr(reconciler, "_record", record)
    if boundary == "directory-call":
        config.output_root.mkdir(parents=True, exist_ok=True)
        monkeypatch.setattr(DirectoryDescriptor, "list_names", list_names)
    else:
        monkeypatch.setattr(
            reconciliation, "_TRAVERSAL", SimpleNamespace(acquire=acquire)
        )
    reconciler.run()
    assert observed == (["listing"] if boundary == "directory-call" else [5])
    assert "reconciliation failed" in caplog.text


@pytest.mark.parametrize(
    "cutoff",
    [
        "before-create",
        "snapshot-sync",
        "snapshot-parent-sync",
        "record-replace",
        "output-directory-sync",
        "published",
        "after-removal",
    ],
)
def test_recovery_of_interrupted_snapshot_publication(
    config, monkeypatch, caplog, cutoff
):
    import uuid

    host = HostIdentity(uuid.UUID(int=1), uuid.UUID(int=2), os.getpid())
    owner = HostIdentity(host.installation, uuid.UUID(int=3), host.pid).owner()
    sync = os.fsync
    replace = os.replace
    with reserve_request(config, {"phase": "ownership"}) as output:
        path = config.snapshot_directory / output.identity.run_id
        record = output.directory / "snapshot-owner.json"
        if cutoff != "before-create":
            with reserve_snapshot(
                config.snapshot_directory, output.identity.run_id
            ) as snapshot:

                def fault_sync(fd):
                    directory = os.readlink(f"/proc/self/fd/{fd}")
                    fail_at = {
                        "snapshot-sync": path,
                        "snapshot-parent-sync": path.parent,
                        "output-directory-sync": output.directory,
                    }.get(cutoff)
                    if fail_at is not None and directory == str(fail_at):
                        raise OSError("interrupted publication checkpoint")
                    sync(fd)

                def fault_replace(source, destination, **kwargs):
                    if (
                        cutoff == "record-replace"
                        and destination == "snapshot-owner.json"
                    ):
                        raise OSError("interrupted publication checkpoint")
                    replace(source, destination, **kwargs)

                with monkeypatch.context() as fault:
                    fault.setattr(os, "fsync", fault_sync)
                    fault.setattr(os, "replace", fault_replace)
                    if cutoff in {"published", "after-removal"}:
                        SnapshotOwnerRecord(output, snapshot, owner.encode())
                    else:
                        with pytest.raises(
                            OSError, match="interrupted publication checkpoint"
                        ):
                            SnapshotOwnerRecord(output, snapshot, owner.encode())
                if cutoff == "after-removal":
                    snapshot.remove()
        assert record.exists() is (
            cutoff in {"output-directory-sync", "published", "after-removal"}
        )
        manifest = output.paths["result.json"].read_bytes()

    reconciler = Reconciler(config, host)
    listed = []

    def discover(filter_value, _deadline):
        listed.append(filter_value)
        return set()

    monkeypatch.setattr(reconciler, "_listed", discover)
    reconciler.run()
    assert listed == ["label=io.footman.resource-owner"]
    assert not record.exists()
    assert path.exists() is (
        cutoff in {"snapshot-sync", "snapshot-parent-sync", "record-replace"}
    )
    if path.exists():
        assert "snapshot without a matched ownership record" in caplog.text
    assert output.paths["result.json"].read_bytes() == manifest


def test_ownership_decoder_normalizes_recursion_error(config, monkeypatch):
    def exhausted(*_args, **_kwargs):
        raise RecursionError("decoder recursion limit")

    monkeypatch.setattr(json, "loads", exhausted)
    with pytest.raises(
        ValueError, match="ownership JSON nesting exceeds decoder limit"
    ):
        SavedOwnership.decode(b"{}", config.snapshot_directory)


def test_reconciliation_preserves_snapshot_and_record_after_final_identity_cutoff(
    config, monkeypatch, caplog
):
    import uuid
    from types import SimpleNamespace

    from footman import reconciliation
    from footman import snapshot as snapshots

    host = HostIdentity(uuid.UUID(int=1), uuid.UUID(int=2), os.getpid())
    owner = HostIdentity(host.installation, uuid.UUID(int=3), host.pid).owner()
    with (
        reserve_request(config, {"phase": "ownership"}) as output,
        reserve_snapshot(config.snapshot_directory, output.identity.run_id) as snapshot,
    ):
        SnapshotOwnerRecord(output, snapshot, owner.encode())
        path = snapshot.path
        record = output.directory / "snapshot-owner.json"
        payload = record.read_bytes()

    now = 100.0
    clock = SimpleNamespace(monotonic=lambda: now)
    check = snapshots.SnapshotReservation._same_cleanup_child
    checks = 0

    def delayed_identity(self, parent, name, child):
        nonlocal checks, now
        check(self, parent, name, child)
        checks += 1
        now = 106.0

    reconciler = Reconciler(config, host)
    monkeypatch.setattr(reconciliation, "time", clock)
    monkeypatch.setattr(snapshots, "time", clock)
    monkeypatch.setattr(
        snapshots.SnapshotReservation, "_same_cleanup_child", delayed_identity
    )
    monkeypatch.setattr(reconciler, "_listed", lambda *_: set())
    reconciler.run()
    assert checks == 1
    assert "snapshot cleanup allowance exhausted" in caplog.text
    assert path.is_dir()
    assert record.read_bytes() == payload


@pytest.mark.parametrize(
    "error", [RuntimeError("thread unavailable"), KeyboardInterrupt()]
)
def test_reconciliation_propagates_cleanup_thread_start_failure(
    config, monkeypatch, error
):
    import time
    import uuid

    from footman import reconciliation
    from footman.container import ContainerError

    identity = "c" * 64
    action = reconciliation.ContainerCleanup(identity)

    def unavailable():
        raise error

    monkeypatch.setattr(action._thread, "start", unavailable)
    monkeypatch.setattr(reconciliation, "ContainerCleanup", lambda _: action)
    reconciler = Reconciler(
        config, HostIdentity(uuid.UUID(int=1), uuid.UUID(int=2), 123)
    )
    expected = ContainerError if isinstance(error, RuntimeError) else KeyboardInterrupt
    with pytest.raises(expected) as caught:
        reconciler._remove_container(identity, time.monotonic() + 1)
    if isinstance(error, RuntimeError):
        assert caught.value.__cause__ is error
    else:
        assert caught.value is error
    assert not action.confirmed_absent and not reconciler._cleanup


@pytest.mark.parametrize(
    "error",
    [
        RuntimeError("can't start new thread"),
        RuntimeError("cleanup continuation did not become ready"),
        OSError("injected missing Docker executable"),
        KeyboardInterrupt(),
    ],
)
def test_reconciliation_query_launch_preserves_cause(config, monkeypatch, error):
    import time
    import uuid
    from contextlib import contextmanager
    from types import SimpleNamespace

    from footman import reconciliation
    from footman.container import ContainerError

    @contextmanager
    def fail_launch(*_args, **_kwargs):
        if error is not None:
            raise error
        yield

    monkeypatch.setattr(
        reconciliation, "OwnedProcess", SimpleNamespace(launch=fail_launch)
    )
    reconciler = Reconciler(
        config, HostIdentity(uuid.UUID(int=1), uuid.UUID(int=2), 123)
    )
    from footman.configuration import RESOURCE_OWNER_LABEL

    filter_value = f"label={RESOURCE_OWNER_LABEL}"
    expected = (
        KeyboardInterrupt if isinstance(error, KeyboardInterrupt) else ContainerError
    )
    with pytest.raises(expected) as caught:
        reconciler._listed(filter_value, time.monotonic() + 1)
    assert not reconciler._queries
    if isinstance(error, KeyboardInterrupt):
        assert caught.value is error
    else:
        assert caught.value.__cause__ is error
        assert str(error) in str(caught.value)
        assert filter_value in str(caught.value)
        assert "exit status" not in str(caught.value)
        assert "stderr" not in str(caught.value)


def test_reconciliation_logs_docker_exit_status_and_bounded_stderr(
    config, monkeypatch, tmp_path, caplog
):
    import uuid

    docker = tmp_path / "docker"
    docker.write_text(
        "#!/bin/sh\n"
        "printf 'permission denied\\nsecond line\\n' >&2\n"
        "printf '%02048d\\n' 0 >&2\n"
        "printf 'excluded trailing marker\\n' >&2\n"
        "exit 42\n"
    )
    docker.chmod(0o700)
    monkeypatch.setenv("PATH", str(tmp_path))
    reconciler = Reconciler(
        config, HostIdentity(uuid.UUID(int=1), uuid.UUID(int=2), 123)
    )
    reconciler.run()
    (record,) = caplog.records
    message = record.getMessage()
    assert "label=io.footman.resource-owner" in message
    assert "exit status 42" in message
    assert "\n" not in message
    assert "0" * 1024 not in message
    assert not reconciler._queries
    assert "permission denied\\nsecond line" in message
    assert "excluded trailing marker" not in message
    assert "stderr did not reach EOF" not in message


@pytest.mark.parametrize(
    ("command", "reason"),
    [("exec /bin/sleep 20", "timed out"), ("kill -TERM $$", "terminated by signal 15")],
)
def test_reconciliation_distinguishes_timeout_from_signal(
    config, monkeypatch, tmp_path, caplog, command, reason
):
    import uuid

    docker = tmp_path / "docker"
    docker.write_text(f"#!/bin/sh\n{command}\n")
    docker.chmod(0o700)
    monkeypatch.setenv("PATH", str(tmp_path))
    reconciler = Reconciler(
        config, HostIdentity(uuid.UUID(int=1), uuid.UUID(int=2), 123)
    )
    reconciler.run()
    (warning,) = caplog.records
    assert "label=io.footman.resource-owner" in warning.getMessage()
    assert reason in warning.getMessage()
    assert ("timed out" in warning.getMessage()) == (reason == "timed out")
    assert not reconciler._queries


def test_malformed_docker_listing_retains_saved_owner(
    config, monkeypatch, tmp_path, caplog
):
    import uuid

    host = HostIdentity(uuid.UUID(int=1), uuid.UUID(int=2), os.getpid())
    orphan = HostIdentity(host.installation, uuid.UUID(int=3), host.pid).owner()
    identity = "a" * 64
    exact_filter = f"id={identity}"
    journal = tmp_path / "queries"
    docker = tmp_path / "docker"
    docker.write_text(
        "#!/bin/sh\n"
        f'printf "%s\\n" "$*" >> "{journal}"\n'
        'case "$8" in\n'
        "  label=io.footman.resource-owner) exit 0 ;;\n"
        f"  {exact_filter})\n"
        "    printf 'malformed-id\\n'\n"
        "    printf 'malformed listing detail\\n\\033[0m' >&2\n"
        "    printf '%02048d' 0 >&2\n"
        "    printf 'excluded trailing marker\\n' >&2\n"
        "    exit 0 ;;\n"
        "esac\nexit 97\n"
    )
    docker.chmod(0o700)
    monkeypatch.setenv("PATH", str(tmp_path))
    with (
        reserve_request(config, {"phase": "ownership"}) as output,
        reserve_snapshot(config.snapshot_directory, output.identity.run_id) as snapshot,
    ):
        record = SnapshotOwnerRecord(output, snapshot, orphan.encode())
        record.pending()
        record.created(identity)
        path = output.directory / "snapshot-owner.json"
        original = path.read_bytes()

    Reconciler(config, host).run()
    prefix = "container ls --all --no-trunc --format {{.ID}} --filter "
    assert journal.read_text().splitlines() == [
        prefix + "label=io.footman.resource-owner",
        prefix + exact_filter,
    ]
    assert snapshot.path.is_dir() and path.read_bytes() == original
    (warning,) = caplog.records
    message = warning.getMessage()
    assert "invalid or ambiguous Docker reconciliation query output" in message
    assert "excluded trailing marker" not in message
    assert "\n" not in message
    assert [
        part
        for part in (exact_filter, "malformed listing detail\\n\\x1b[0m")
        if part not in message
    ] == []


def test_reopen_only_removes_verified_binding(tmp_path):
    run = RequestIdentity.create().run_id
    with reserve_snapshot(tmp_path, run) as original:
        device, inode = original.durable_binding()
    with pytest.raises(SnapshotError, match="mismatch"):
        reopen_snapshot(tmp_path, run, device, inode + 1)
    assert (tmp_path / run).is_dir()
    snapshot = reopen_snapshot(tmp_path, run, device, inode)
    assert snapshot is not None
    with snapshot:
        snapshot.remove()
        snapshot.remove()
    assert reopen_snapshot(tmp_path, run, device, inode) is None


@pytest.mark.parametrize("primary", [None, OSError("stat failed"), KeyboardInterrupt()])
def test_reopen_cleanup_on_failure(tmp_path, monkeypatch, primary):
    run = RequestIdentity.create().run_id
    with reserve_snapshot(tmp_path, run) as original:
        device, inode = original.durable_binding()
    opened = tmp_path / run
    close = PosixDescriptorOps.close
    fstat = PosixDescriptorOps.fstat
    releases = []

    def close_with_failure(self, fd):
        path = os.readlink(f"/proc/self/fd/{fd}")
        close(self, fd)
        if path in {str(tmp_path), str(opened)}:
            releases.append(path)
            if path == str(opened):
                raise OSError("close failed")

    monkeypatch.setattr(PosixDescriptorOps, "close", close_with_failure)
    if primary is None:
        snapshot = reopen_snapshot(tmp_path, run, device, inode)
        assert snapshot is not None
        with pytest.raises(OSError, match="close failed"):
            snapshot.close()
        snapshot.close()
    else:

        def fail_binding_stat(self, fd):
            if os.readlink(f"/proc/self/fd/{fd}") == str(opened):
                # The descriptor's initial safety check still succeeds.
                if fail_binding_stat.seen:
                    raise primary
                fail_binding_stat.seen = True
            return fstat(self, fd)

        fail_binding_stat.seen = False
        monkeypatch.setattr(PosixDescriptorOps, "fstat", fail_binding_stat)
        with pytest.raises(type(primary)) as raised:
            reopen_snapshot(tmp_path, run, device, inode)
        assert raised.value is primary
    assert releases == [str(opened), str(tmp_path)]
