"""Archive entry reads and descriptor release at the filesystem boundary."""

import io
import tarfile

import pytest

from footman.filesystem.descriptors import DirectoryDescriptor
from footman.filesystem.operations import PosixDescriptorOps
from footman.snapshot import SnapshotError
from footman.snapshot_archive import checked_acquisition_ops, write_archive
from tests.dispatcher_harness import write_bytes
from tests.launcher_case_support import source

__all__ = ["source"]


def _unlimited():
    pass


class _Ops(PosixDescriptorOps):
    def __init__(self, read_error, close_error):
        self.read_error = read_error
        self.close_error = close_error
        self.read_fd = None
        self.entry_closes = 0

    def read(self, fd, count):
        self.read_fd = fd
        if self.read_error is not None:
            raise self.read_error
        return super().read(fd, min(count, 2))

    def close(self, fd):
        super().close(fd)
        if fd == self.read_fd:
            self.entry_closes += 1
            if self.close_error is not None:
                raise self.close_error


@pytest.mark.parametrize(
    ("read_error", "close_error"),
    [
        (None, None),
        (OSError("entry read"), OSError("entry close")),
        (None, OSError("entry close")),
        (KeyboardInterrupt(), OSError("entry close")),
    ],
)
def test_entry_read_and_release(tmp_path, read_error, close_error):
    write_bytes(tmp_path / "payload", b"staged\x00bytes")
    ops = _Ops(read_error, close_error)
    chunks = []
    with DirectoryDescriptor.open_secure_path(ops, tmp_path, label="test root") as root:
        expected = read_error or close_error
        if expected is not None:
            with pytest.raises(type(expected)) as caught:
                write_archive(ops, root, chunks.append, _unlimited)
            assert caught.value is expected
        else:
            write_archive(ops, root, chunks.append, _unlimited)
            with tarfile.open(
                fileobj=io.BytesIO(b"".join(chunks)), mode="r:"
            ) as archive:
                entry = archive.getmember("./payload")
                assert (entry.uid, entry.gid, entry.uname, entry.gname) == (
                    0,
                    0,
                    "",
                    "",
                )
                stream = archive.extractfile(entry)
                assert stream is not None
                with stream:
                    assert stream.read() == b"staged\x00bytes"
        assert root.stat_child("payload").st_size == 12
        assert ops.entry_closes == 1
    root.close()
    assert ops.entry_closes == 1


@pytest.mark.parametrize(
    "phase, primary",
    [
        ("delivery", None),
        ("delivery", OSError("delivery")),
        ("handoff", KeyboardInterrupt()),
        ("handoff", TimeoutError("deadline expired")),
        ("cancel", None),
    ],
)
def test_transfer_directory_release_does_not_release_reservation(
    source, monkeypatch, phase, primary
):
    opened = []
    closed = []
    real_open = PosixDescriptorOps.openat
    real_close = PosixDescriptorOps.close
    release_error = OSError("transfer root close")

    def openat(ops, fd, name, flags, mode=0):
        result = real_open(ops, fd, name, flags, mode)
        if name == source.path.name:
            opened.append(result)
        return result

    def close(ops, fd):
        real_close(ops, fd)
        if fd in opened:
            closed.append(fd)
            raise release_error

    def deliver(data):
        if primary is not None:
            raise primary

    def authorize():
        assert len(opened) == 1 and closed == []
        if phase == "handoff":
            raise primary
        return None if phase == "cancel" else deliver

    with monkeypatch.context() as patch:
        patch.setattr(PosixDescriptorOps, "openat", openat)
        patch.setattr(PosixDescriptorOps, "close", close)
        with pytest.raises(BaseException) as caught:
            source.prepare_copy_archive(source.path)(authorize, _unlimited)
        assert caught.value is (primary if primary is not None else release_error)
        if primary is not None:
            assert primary._transaction_secondary == [release_error]
        assert len(opened) == 1 and closed == opened
        assert source.copy_source() == source.path
        assert closed == opened
    source.close()
    source.close()


def test_many_entries_do_not_accumulate_tar_metadata(tmp_path, monkeypatch):
    names = {f"entry-{index:04}" for index in range(1024)}
    for name in names:
        write_bytes(tmp_path / name, b"")
    output = io.BytesIO()
    original = tarfile.TarFile.addfile
    peak = 0

    def addfile(archive, member, fileobj=None):
        nonlocal peak
        original(archive, member, fileobj)
        peak = max(peak, len(archive.members))

    monkeypatch.setattr(tarfile.TarFile, "addfile", addfile)
    ops = PosixDescriptorOps()
    with DirectoryDescriptor.open_secure_path(ops, tmp_path, label="test root") as root:
        write_archive(ops, root, output.write, _unlimited)
    assert peak == 1
    output.seek(0)
    with tarfile.open(fileobj=output, mode="r:") as archive:
        assert set(archive.getnames()) == {".", *(f"./{name}" for name in names)}


def test_producer_rejects_replacement_after_handoff(source):
    produce = source.prepare_copy_archive(source.path)
    moved = source.path.with_name("original")
    source.path.rename(moved)
    try:
        source.path.mkdir()
        try:
            with pytest.raises(SnapshotError, match="snapshot source identity changed"):
                produce(
                    lambda: pytest.fail("replacement snapshot reached handoff"),
                    _unlimited,
                )
        finally:
            source.path.rmdir()
    finally:
        moved.rename(source.path)
    assert source.copy_source() == source.path


@pytest.mark.parametrize("boundary", ["parent-open", "leaf-open", "adoption-stat"])
@pytest.mark.parametrize("failure", [RuntimeError("expired"), KeyboardInterrupt()])
def test_source_acquisition_unwinds_without_new_filesystem_work(
    tmp_path, boundary, failure
):
    parent = tmp_path / "checked-parent"
    parent.mkdir()
    leaf = parent / "checked-leaf"
    leaf.mkdir()
    entered = False
    opened = set()
    closed = []
    close_error = OSError("independent close failure")

    def checkpoint():
        if entered:
            raise failure

    class Ops(PosixDescriptorOps):
        def openat(self, parent_fd, name, flags, mode=0):
            nonlocal entered
            assert not entered
            fd = super().openat(parent_fd, name, flags, mode)
            if name in {parent.name, leaf.name}:
                opened.add(fd)
            if (name, boundary) in {
                (parent.name, "parent-open"),
                (leaf.name, "leaf-open"),
            }:
                entered = True
            return fd

        def fstat(self, fd):
            nonlocal entered
            assert not entered
            result = super().fstat(fd)
            assert boundary == "adoption-stat"
            entered = True
            return result

        def close(self, fd):
            super().close(fd)
            if fd in opened:
                closed.append(fd)
                # Make the sole close failure occur on unwind, not normal handover.
                if entered and len(closed) == (1 if boundary != "adoption-stat" else 2):
                    raise close_error

    with pytest.raises(type(failure)) as caught:
        with DirectoryDescriptor.open_secure_path(
            checked_acquisition_ops(Ops(), checkpoint), leaf
        ):
            checkpoint()
    assert caught.value is failure
    assert close_error in failure._transaction_secondary
    assert entered and len(closed) == len(opened) == (
        1 if boundary == "parent-open" else 2
    )
    assert set(closed) == opened


def test_handoff_keeps_same_verified_directory(source):
    produce = source.prepare_copy_archive(source.path)
    moved = source.path.with_name("original")
    chunks = []

    def authorize():
        source.path.rename(moved)
        source.path.mkdir()
        write_bytes(source.path / "replacement", b"not staged")
        return chunks.append

    try:
        produce(authorize, _unlimited)
    finally:
        if moved.exists():
            (source.path / "replacement").unlink(missing_ok=True)
            source.path.rmdir()
            moved.rename(source.path)
    with tarfile.open(fileobj=io.BytesIO(b"".join(chunks)), mode="r:") as archive:
        assert "./replacement" not in archive.getnames()
        assert len(archive.getnames()) > 1


@pytest.mark.parametrize(
    "operation", ["enumerate", "metadata", "open", "read", "finalize"]
)
def test_expiry_stops_archive_at_the_next_boundary(tmp_path, operation):
    write_bytes(tmp_path / "payload", b"staged bytes")
    expired = False
    trace = []

    def checkpoint():
        if expired:
            raise TimeoutError("expired")

    def observed(name):
        nonlocal expired
        assert not expired, f"late filesystem work: {name}"
        trace.append(name)
        if name == operation:
            expired = True

    class Ops(PosixDescriptorOps):
        file_fd = None
        file_closes = 0

        def listdir(self, fd):
            observed("enumerate")
            return super().listdir(fd)

        def statat(self, fd, name, *, follow_symlinks):
            observed("metadata")
            return super().statat(fd, name, follow_symlinks=follow_symlinks)

        def openat(self, fd, name, flags, mode=0):
            if name == "payload":
                observed("open")
                self.file_fd = super().openat(fd, name, flags, mode)
                return self.file_fd
            return super().openat(fd, name, flags, mode)

        def fstat(self, fd):
            if fd == self.file_fd:
                observed("verify-entry")
            return super().fstat(fd)

        def read(self, fd, count):
            observed("read")
            return super().read(fd, 1 if expired else count)

        def close(self, fd):
            nonlocal expired
            super().close(fd)
            if fd == self.file_fd:
                self.file_closes += 1
                if operation == "finalize":
                    expired = True

    ops = Ops()
    with DirectoryDescriptor.open_secure_path(ops, tmp_path) as root:

        def deliver(data):
            assert not expired, "archive delivered after expiry"

        with pytest.raises(TimeoutError, match="expired"):
            write_archive(ops, root, deliver, checkpoint)
        assert expired
        assert trace.count(operation) == (0 if operation == "finalize" else 1)
        assert ops.file_closes == (0 if operation in {"enumerate", "metadata"} else 1)
    root.close()
    assert ops.file_closes == (0 if operation in {"enumerate", "metadata"} else 1)


@pytest.mark.parametrize("primary", [None, OSError("listing"), KeyboardInterrupt()])
def test_child_directory_release_does_not_release_parent(tmp_path, primary):
    (tmp_path / "nested").mkdir()
    release_error = OSError("child directory close")

    class Ops(PosixDescriptorOps):
        child: int | None = None
        child_closes = 0

        def openat(self, fd, name, flags, mode=0):
            opened = super().openat(fd, name, flags, mode)
            if name == "nested":
                self.child = opened
            return opened

        def listdir(self, fd):
            if fd == self.child and primary is not None:
                raise primary
            return super().listdir(fd)

        def close(self, fd):
            super().close(fd)
            if fd == self.child:
                self.child_closes += 1
                raise release_error

    ops = Ops()
    with DirectoryDescriptor.open_secure_path(ops, tmp_path, label="parent") as root:
        with pytest.raises(BaseException) as caught:
            write_archive(ops, root, lambda _: None, _unlimited)
        assert caught.value is (primary if primary is not None else release_error)
        assert ops.child_closes == 1
        assert root.list_names() == ("nested",)
    root.close()
    assert ops.child_closes == 1
