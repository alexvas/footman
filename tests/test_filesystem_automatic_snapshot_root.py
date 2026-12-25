"""Automatic storage owns its directory capabilities and never retries release."""

import os
from pathlib import Path

import pytest

from footman.filesystem.operations import PosixDescriptorOps
from footman.snapshot_storage import AutomaticSnapshotRoot, SnapshotBindingError


class FaultOps(PosixDescriptorOps):
    def __init__(self, parent):
        self.parent = parent
        self.root = None
        self.operation_failure = None
        self.remove_failure = None
        self.close_failures = {}
        self.events = []

    def mkdirat(self, directory_fd, name, mode):
        self.events.append("mkdir")
        if self.operation_failure in ("mkdir", "occupied"):
            if self.operation_failure == "occupied":
                self.root = self.parent / name
                self.root.mkdir()
                raise FileExistsError(name)
            raise PermissionError("allocation refused")
        super().mkdirat(directory_fd, name, mode)
        self.root = self.parent / name

    def fchmod(self, fd, mode):
        if isinstance(self.operation_failure, BaseException):
            raise self.operation_failure
        super().fchmod(fd, mode)

    def close(self, fd):
        target = Path(os.readlink(f"/proc/self/fd/{fd}").removesuffix(" (deleted)"))
        label = (
            "root"
            if target == self.root
            else "parent"
            if target == self.parent
            else None
        )
        super().close(fd)
        if label:
            self.events.append(f"close {label}")
            if label in self.close_failures:
                raise self.close_failures[label]

    def rmdirat(self, directory_fd, name):
        self.events.append("rmdir")
        if self.remove_failure is not None:
            raise self.remove_failure
        super().rmdirat(directory_fd, name)


@pytest.mark.parametrize("boundary", ["mkdir", "occupied"])
def test_failed_exclusive_allocation_does_not_acquire_removal_authority(
    tmp_path, boundary
):
    ops = FaultOps(tmp_path)
    ops.operation_failure = boundary
    error = PermissionError if boundary == "mkdir" else FileExistsError
    with pytest.raises(error):
        AutomaticSnapshotRoot.allocate(parent_path=tmp_path, ops=ops)
    assert ops.events == ["mkdir", "close parent"]
    assert list(tmp_path.iterdir()) == ([] if boundary == "mkdir" else [ops.root])


@pytest.mark.parametrize("interrupted", [False, True])
def test_partial_acquisition_rolls_back_and_preserves_primary(
    tmp_path, interrupted, caplog
):
    ops = FaultOps(tmp_path)
    primary = KeyboardInterrupt() if interrupted else PermissionError("securing failed")
    ops.operation_failure = primary
    ops.close_failures = {
        "root": OSError("root close failed"),
        "parent": OSError("parent close failed"),
    }
    with pytest.raises(type(primary)) as caught:
        AutomaticSnapshotRoot.allocate(parent_path=tmp_path, ops=ops)
    assert caught.value is primary
    assert ops.events == ["mkdir", "rmdir", "close root", "close parent"]
    assert not ops.root.exists()
    assert "root close failed" in caplog.text and "parent close failed" in caplog.text


@pytest.mark.parametrize("label", ["parent", "root"])
def test_sole_close_failure_is_observable_without_a_retry(tmp_path, label):
    ops = FaultOps(tmp_path)
    failure = OSError(f"{label} release failed")
    ops.close_failures[label] = failure
    root = AutomaticSnapshotRoot.allocate(parent_path=tmp_path, ops=ops)
    with pytest.raises(OSError) as caught:
        root.finish(remove=False)
    assert caught.value is failure
    root.finish(remove=True)
    assert ops.events == ["mkdir", "close root", "close parent"]
    assert root.path.is_dir()


def test_replaced_name_is_not_removed_when_releasing_original_owner(tmp_path, caplog):
    ops = FaultOps(tmp_path)
    root = AutomaticSnapshotRoot.allocate(parent_path=tmp_path, ops=ops)
    moved = tmp_path / "moved"
    root.path.rename(moved)
    root.path.mkdir()
    ops.root = moved
    with pytest.raises(OSError, match="binding was replaced"):
        root.finish(remove=True)
    root.finish(remove=True)
    assert ops.events == ["mkdir", "close root", "close parent"]
    assert moved.is_dir() and root.path.is_dir()
    assert str(root.path) in caplog.text


@pytest.mark.parametrize("interrupted", [False, True])
@pytest.mark.parametrize("close_failure", [False, True])
def test_root_removal_failure_still_releases_independent_owners_once(
    tmp_path, interrupted, close_failure, caplog
):
    ops = FaultOps(tmp_path)
    root = AutomaticSnapshotRoot.allocate(parent_path=tmp_path, ops=ops)
    foreign = root.path / "keep"
    foreign.touch()
    primary = KeyboardInterrupt() if interrupted else PermissionError("rmdir refused")
    ops.remove_failure = primary
    if close_failure:
        ops.close_failures = {
            "root": OSError("root release"),
            "parent": OSError("parent release"),
        }
    with pytest.raises(type(primary)) as caught:
        root.finish(remove=True)
    assert caught.value is primary
    root.finish(remove=True)
    assert ops.events == ["mkdir", "rmdir", "close root", "close parent"]
    assert foreign.is_file()
    if close_failure:
        assert "root release" in caplog.text and "parent release" in caplog.text


def test_bound_open_rejects_substitution_during_open_and_releases_its_fd(tmp_path):
    class ReplaceDuringOpen(FaultOps):
        active = False

        def openat(self, directory_fd, name, flags, mode):
            if self.active and name == self.root.name:
                self.active = False
                self.root.rename(self.parent / "moved")
                self.root.mkdir()
            return super().openat(directory_fd, name, flags, mode)

    ops = ReplaceDuringOpen(tmp_path)
    root = AutomaticSnapshotRoot.allocate(parent_path=tmp_path, ops=ops)
    ops.active = True
    ops.close_failures["root"] = OSError("view release failed")
    with pytest.raises(SnapshotBindingError, match="binding was replaced"):
        root.binding.open(ops)
    assert ops.events.count("close root") == 1
    ops.close_failures.clear()
    ops.root = tmp_path / "moved"
    root.finish(remove=False)
    assert ops.events.count("close root") == 2
    assert "rmdir" not in ops.events
    assert root.path.is_dir() and ops.root.is_dir()


def test_interrupted_bound_open_keeps_interruption_over_close_failure(tmp_path):
    interrupted = KeyboardInterrupt()

    class InterruptValidation(FaultOps):
        observations = 0
        active = False

        def fstat(self, fd):
            if self.active:
                self.observations += 1
                if self.observations == 2:
                    raise interrupted
            return super().fstat(fd)

    ops = InterruptValidation(tmp_path)
    root = AutomaticSnapshotRoot.allocate(parent_path=tmp_path, ops=ops)
    ops.active = True
    ops.close_failures["root"] = OSError("view release failed")
    with pytest.raises(KeyboardInterrupt) as caught:
        root.binding.open(ops)
    assert caught.value is interrupted
    assert ops.events.count("close root") == 1
    ops.close_failures.clear()
    root.finish(remove=True)
    assert not root.path.exists()


def test_bound_capability_handoff_has_one_release_even_on_sole_close_error(tmp_path):
    ops = FaultOps(tmp_path)
    root = AutomaticSnapshotRoot.allocate(parent_path=tmp_path, ops=ops)
    view = root.binding.open(ops)
    ops.close_failures["root"] = OSError("view release failed")
    with pytest.raises(OSError, match="view release failed"):
        view.close()
    view.close()
    assert ops.events.count("close root") == 1
    ops.close_failures.clear()
    root.finish(remove=True)
    assert ops.events.count("close root") == 2
    assert not root.path.exists()
