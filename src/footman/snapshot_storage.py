"""Ownership of automatic snapshot storage, independent of individual runs."""

from __future__ import annotations

import logging
import os
import stat
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

from footman.filesystem.cleanup import CleanupFailures
from footman.filesystem.descriptors import DescriptorError, DirectoryDescriptor
from footman.filesystem.operations import DescriptorOps, PosixDescriptorOps


def _identity(info: os.stat_result) -> tuple[int, int]:
    return info.st_dev, info.st_ino


class SnapshotBindingError(OSError):
    """An automatic snapshot_directory no longer denotes its original owner."""


@dataclass(frozen=True, slots=True)
class SnapshotRootBinding:
    path: Path
    identity: tuple[int, int]

    def verify_identity(self, info: os.stat_result) -> None:
        if not stat.S_ISDIR(info.st_mode) or _identity(info) != self.identity:
            raise SnapshotBindingError(
                f"snapshot_directory binding was replaced: {self.path}"
            )

    def verify_path(self) -> None:
        try:
            info = self.path.lstat()
        except OSError as error:
            raise SnapshotBindingError(
                f"snapshot_directory binding unavailable: {self.path}: {error}"
            ) from error
        self.verify_identity(info)

    def verify_open(self, ops: DescriptorOps, directory: DirectoryDescriptor) -> None:
        # Verify the acquired capability before enumerating it or changing it,
        # and recheck its canonical name in case it has since been moved.
        self.verify_identity(ops.fstat(directory.fd))
        self.verify_path()
        if Path(os.readlink(f"/proc/self/fd/{directory.fd}")) != self.path:
            raise SnapshotBindingError(f"snapshot_directory binding moved: {self.path}")

    def open(self, ops: DescriptorOps) -> DirectoryDescriptor:
        self.verify_path()
        try:
            directory = DirectoryDescriptor.open_secure_path(ops, self.path)
        except DescriptorError as error:
            raise SnapshotBindingError(
                f"cannot open snapshot_directory binding {self.path}: {error}"
            ) from error
        try:
            self.verify_open(ops, directory)
        except BaseException as error:
            failures = CleanupFailures(error)
            failures.run(directory.close, ordinary=(OSError,))
            selected = failures.complete()
            if selected is None or selected is error:
                raise
            raise selected from error
        return directory


class AutomaticSnapshotRoot:
    def __init__(self, path: Path) -> None:
        self.path = path
        self._parent: DirectoryDescriptor | None = None
        self._child: DirectoryDescriptor | None = None
        self._binding: SnapshotRootBinding | None = None
        self._created = False
        self._finalized = False

    @classmethod
    def allocate(
        cls,
        *,
        parent_path: Path = Path("/tmp"),
        ops: DescriptorOps | None = None,
    ) -> AutomaticSnapshotRoot:
        parent_path = parent_path.resolve(strict=True)
        root = cls(parent_path / f"footman-snapshot-{uuid4().hex}")
        ops = ops if ops is not None else PosixDescriptorOps()
        try:
            parent = root._parent = DirectoryDescriptor.open_secure_path(
                ops, parent_path, require_owner=False
            )
            name = parent.child_basename(root.path.name)
            ops.mkdirat(parent.fd, name, 0o700)
            root._created = True
            info = parent.stat_child(name)
            if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid():
                raise OSError(
                    f"cannot establish ownership of snapshot_directory {root.path}"
                )
            root._binding = SnapshotRootBinding(root.path, _identity(info))
            child = root._child = parent.open_directory(name)
            root.binding.verify_open(ops, child)
            root._verify_name()
            ops.fchmod(child.fd, 0o700)
        except BaseException as error:
            root.finish(remove=True, primary=error)
            raise
        return root

    @property
    def binding(self) -> SnapshotRootBinding:
        if self._binding is None:
            raise SnapshotBindingError(
                f"snapshot_directory identity could not be established: {self.path}"
            )
        return self._binding

    @property
    def finalized(self) -> bool:
        return self._finalized

    def _verify_name(self) -> None:
        assert self._parent is not None
        self.binding.verify_path()
        self.binding.verify_identity(self._parent.stat_child(self.path.name))
        if (
            self._child is not None
            and Path(os.readlink(f"/proc/self/fd/{self._child.fd}")) != self.path
        ):
            raise SnapshotBindingError(f"snapshot_directory binding moved: {self.path}")

    def finish(self, *, remove: bool, primary: BaseException | None = None) -> None:
        if self._finalized:
            return
        self._finalized = True
        failures = CleanupFailures(primary)
        parent, child = self._parent, self._child
        if remove and self._created:
            assert parent is not None

            def remove_empty_root() -> None:
                self._verify_name()
                parent.remove_child_directory(self.path.name)

            failures.run(remove_empty_root, ordinary=(OSError,))
        if child is not None:
            failures.run(child.close, ordinary=(OSError,))
        if parent is not None:
            failures.run(parent.close, ordinary=(OSError,))
        for error in failures.ordinary_failures:
            logging.getLogger(__name__).error(
                "automatic snapshot_directory cleanup failed; retained path (if present) %s: %s",
                self.path,
                error,
            )
        selected = failures.complete()
        if selected is not None and selected is not primary:
            raise selected
