"""Produce a root-owned tar stream from an owned staged-tree capability."""

from __future__ import annotations

import os
import stat
import tarfile
from collections.abc import Callable
from typing import IO, TYPE_CHECKING, cast

from footman.filesystem.descriptors import DirectoryDescriptor, OwnedDescriptor

if TYPE_CHECKING:
    from footman.filesystem.operations import DescriptorOps


type ArchiveSink = Callable[[bytes], None]


class SnapshotArchiveError(Exception):
    """The exported tree cannot be represented safely in the transfer."""


class _ArchiveAcquisitionOps:
    """Check the deadline inside multi-step directory acquisition and adoption.

    Descriptor owners still perform all releases; a deadline never gates close.
    Traversal and reads have their own checkpoints at the archive call sites.
    """

    def __init__(self, ops: DescriptorOps, checkpoint: Callable[[], None]) -> None:
        self._ops = ops
        self._checkpoint = checkpoint

    def __getattr__(self, name: str) -> object:
        return getattr(self._ops, name)

    def openat(
        self, directory_fd: int | None, name: str, flags: int, mode: int = 0
    ) -> int:
        self._checkpoint()
        return self._ops.openat(directory_fd, name, flags, mode)

    def fstat(self, fd: int) -> os.stat_result:
        self._checkpoint()
        return self._ops.fstat(fd)


def checked_acquisition_ops(
    ops: DescriptorOps, checkpoint: Callable[[], None]
) -> DescriptorOps:
    # All other DescriptorOps methods are forwarded unchanged by the proxy.
    return cast("DescriptorOps", _ArchiveAcquisitionOps(ops, checkpoint))


class _EntryReader:
    def __init__(
        self, ops: DescriptorOps, owner: OwnedDescriptor, checkpoint: Callable[[], None]
    ) -> None:
        self.ops = ops
        self.owner = owner
        self.checkpoint = checkpoint

    def read(self, count: int) -> bytes:
        # tarfile's copy loop requires an exact-size read except at EOF.
        data = bytearray()
        while len(data) < count:
            self.checkpoint()
            block = self.ops.read(self.owner.fd, count - len(data))
            self.checkpoint()
            if not block:
                break
            data.extend(block)
        return bytes(data)


def _identity(info: os.stat_result) -> tuple[int, int, int]:
    return info.st_dev, info.st_ino, stat.S_IFMT(info.st_mode)


def _member(name: str, info: os.stat_result) -> tarfile.TarInfo:
    entry = tarfile.TarInfo(name)
    entry.mode = stat.S_IMODE(info.st_mode)
    entry.uid = entry.gid = 0
    entry.uname = entry.gname = ""
    entry.mtime = int(info.st_mtime)
    return entry


def _add_member(
    archive: tarfile.TarFile, member: tarfile.TarInfo, reader: IO[bytes] | None = None
) -> None:
    archive.addfile(member, reader)
    # On the write-only archive getmembers returns the live cache without
    # scanning. addfile populates it even in stream mode; we never need it.
    archive.getmembers().clear()


def _walk(
    ops: DescriptorOps,
    directory: DirectoryDescriptor,
    archive: tarfile.TarFile,
    prefix: str,
    checkpoint: Callable[[], None],
) -> None:
    checkpoint()
    member = _member(prefix, ops.fstat(directory.fd))
    member.type = tarfile.DIRTYPE
    _add_member(archive, member)
    checkpoint()
    for name in sorted(directory.list_names()):
        checkpoint()
        base = directory.child_basename(name)
        path = f"{prefix}/{base}"
        info = directory.stat_child(base)
        if stat.S_ISDIR(info.st_mode):
            checkpoint()
            with directory.open_directory(base) as child:
                checkpoint()
                if _identity(ops.fstat(child.fd)) != _identity(info):
                    raise SnapshotArchiveError(f"snapshot directory changed: {path!r}")
                _walk(ops, child, archive, path, checkpoint)
        elif stat.S_ISLNK(info.st_mode):
            member = _member(path, info)
            member.type = tarfile.SYMTYPE
            checkpoint()
            member.linkname = ops.readlinkat(directory.fd, base)
            checkpoint()
            if _identity(directory.stat_child(base)) != _identity(info):
                raise SnapshotArchiveError(f"snapshot symlink changed: {path!r}")
            _add_member(archive, member)
        elif stat.S_ISREG(info.st_mode):
            flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
            checkpoint()
            fd = ops.openat(directory.fd, base, flags, 0)
            with OwnedDescriptor(ops, fd, label=path) as owner:
                checkpoint()
                actual = ops.fstat(owner.fd)
                if _identity(actual) != _identity(info):
                    raise SnapshotArchiveError(f"snapshot file changed: {path!r}")
                member = _member(path, actual)
                member.size = actual.st_size
                _add_member(
                    archive,
                    member,
                    cast("IO[bytes]", _EntryReader(ops, owner, checkpoint)),
                )
        else:
            raise SnapshotArchiveError(f"unsupported snapshot entry: {path!r}")


class _TarOutput:
    """A sequential writer without a second buffer or close authority."""

    def __init__(self, deliver: ArchiveSink, checkpoint: Callable[[], None]) -> None:
        self.deliver = deliver
        self.checkpoint = checkpoint
        self.offset = 0

    def tell(self) -> int:
        return self.offset

    def write(self, data: bytes) -> int:
        self.checkpoint()
        self.deliver(data)
        self.offset += len(data)
        return len(data)


def write_archive(
    ops: DescriptorOps,
    root: DirectoryDescriptor,
    deliver: ArchiveSink,
    checkpoint: Callable[[], None],
) -> None:
    """Borrow root and sink; return only after successful archive finalization."""
    # The uncompressed writer needs only tell/write. In particular, avoid the
    # streaming wrapper that flushes its buffer on an exceptional context exit.
    checkpoint()
    output = cast("IO[bytes]", _TarOutput(deliver, checkpoint))
    with tarfile.open(fileobj=output, mode="w", format=tarfile.PAX_FORMAT) as archive:
        _walk(ops, root, archive, ".", checkpoint)
        checkpoint()
    checkpoint()
