"""Upstream Jigbox Phase 2 task 2.1 — descriptor-operations protocol and POSIX adapter.

These contracts pin the injectable ``DescriptorOps`` seam and prove that the
production ``PosixDescriptorOps`` adapter delegates to the corresponding
descriptor-relative POSIX calls while preserving the raised ``OSError``
subclass, ``errno``, and cause behavior.
"""

from __future__ import annotations

import errno
import inspect
import os
import stat
import tempfile
import unittest
from pathlib import Path
from types import UnionType
from typing import Never, get_type_hints

import pytest

from footman.filesystem.descriptors import DirectoryDescriptor, OwnedDescriptor
from footman.filesystem.operations import DescriptorOps, PosixDescriptorOps

_OPS_NAMES = (
    "openat",
    "close",
    "fstat",
    "fchmod",
    "mkdirat",
    "statat",
    "listdir",
    "unlinkat",
    "rmdirat",
)

_POK = inspect.Parameter.POSITIONAL_OR_KEYWORD
_KO = inspect.Parameter.KEYWORD_ONLY
_EMPTY = inspect.Parameter.empty


def _borrowed_close(fd: int) -> Never:
    raise AssertionError("borrowed fd closed")


def _params[FuncT](
    func: FuncT,
) -> list[
    tuple[str, inspect._ParameterKind, type[inspect.Parameter.empty] | int | None]
]:
    assert callable(func)
    return [
        (parameter.name, parameter.kind, parameter.default)
        for parameter in inspect.signature(func).parameters.values()
    ]


_DESIGN_SIGNATURES: dict[
    str,
    list[
        tuple[str, inspect._ParameterKind, type[inspect.Parameter.empty] | int | None]
    ],
] = {
    "openat": [
        ("self", _POK, _EMPTY),
        ("directory_fd", _POK, _EMPTY),
        ("name", _POK, _EMPTY),
        ("flags", _POK, _EMPTY),
        ("mode", _POK, 0),
    ],
    "close": [("self", _POK, _EMPTY), ("fd", _POK, _EMPTY)],
    "fstat": [("self", _POK, _EMPTY), ("fd", _POK, _EMPTY)],
    "fchmod": [("self", _POK, _EMPTY), ("fd", _POK, _EMPTY), ("mode", _POK, _EMPTY)],
    "mkdirat": [
        ("self", _POK, _EMPTY),
        ("directory_fd", _POK, _EMPTY),
        ("name", _POK, _EMPTY),
        ("mode", _POK, _EMPTY),
    ],
    "statat": [
        ("self", _POK, _EMPTY),
        ("directory_fd", _POK, _EMPTY),
        ("name", _POK, _EMPTY),
        ("follow_symlinks", _KO, _EMPTY),
    ],
    "listdir": [("self", _POK, _EMPTY), ("fd", _POK, _EMPTY)],
    "unlinkat": [
        ("self", _POK, _EMPTY),
        ("directory_fd", _POK, _EMPTY),
        ("name", _POK, _EMPTY),
    ],
    "rmdirat": [
        ("self", _POK, _EMPTY),
        ("directory_fd", _POK, _EMPTY),
        ("name", _POK, _EMPTY),
    ],
}


def _publication(
    root: Path,
    ops: DescriptorOps,
    payload: bytes,
    *,
    owners: list[OwnedDescriptor] | None = None,
) -> tuple[bytes, str, str]:
    observed = bytearray()
    with DirectoryDescriptor.open_secure_path(ops, root) as directory:
        if owners is not None:
            owners.append(directory)
        with OwnedDescriptor(
            ops,
            ops.openat(
                directory.fd, "incoming", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600
            ),
            label="publication writer",
        ) as writer:
            if owners is not None:
                owners.append(writer)
            remaining = memoryview(payload)
            while remaining:
                count = ops.write(writer.fd, remaining)
                assert 0 < count <= len(remaining)
                remaining = remaining[count:]
            ops.fsync(writer.fd)
        ops.replaceat(directory.fd, "incoming", directory.fd, "published")
        ops.fsync(directory.fd)
        with OwnedDescriptor(
            ops,
            ops.openat(directory.fd, "published", os.O_RDONLY),
            label="publication reader",
        ) as reader:
            if owners is not None:
                owners.append(reader)
            while chunk := ops.read(reader.fd, 3):
                observed.extend(chunk)
        relative = ops.readlinkat(directory.fd, "pointer")
        absolute = ops.readlinkat(None, str(root / "pointer"))
    return bytes(observed), relative, absolute


def test_descriptor_ops_file_publication_round_trip(tmp_path: Path) -> None:
    payload = b"\x00\xff\xe2\x98\x83body\n"
    (tmp_path / "pointer").symlink_to("published")
    assert _publication(tmp_path, PosixDescriptorOps(), payload) == (
        payload,
        "published",
        "published",
    )
    assert not (tmp_path / "incoming").exists()


@pytest.mark.parametrize(
    "name,annotations",
    [
        ("read", {"fd": int, "count": int, "return": bytes}),
        ("write", {"fd": int, "data": bytes | bytearray | memoryview, "return": int}),
        ("fsync", {"fd": int, "return": type(None)}),
        (
            "replaceat",
            {
                "src_directory_fd": int | None,
                "src_name": str,
                "dst_directory_fd": int | None,
                "dst_name": str,
                "return": type(None),
            },
        ),
        ("readlinkat", {"directory_fd": int | None, "name": str, "return": str}),
    ],
)
def test_descriptor_ops_extended_signatures(
    name: str, annotations: dict[str, type | UnionType]
) -> None:
    for interface in (DescriptorOps, PosixDescriptorOps):
        method = getattr(interface, name)
        assert _params(method) == [
            (key, _POK, _EMPTY)
            for key in ("self", *annotations.keys())
            if key != "return"
        ]
        assert get_type_hints(method) == annotations


_BUFFER = memoryview(bytearray(b"abcde"))[1:4]
_EXTENDED_CALLS = [
    ("read", "read", (37, 6), (37, 6), {}, b"xy"),
    ("read", "read", (37, 6), (37, 6), {}, b""),
    ("write", "write", (37, _BUFFER), (37, _BUFFER), {}, 1),
    ("write", "write", (37, b"abc"), (37, b"abc"), {}, 1),
    ("write", "write", (37, bytearray(b"abc")), (37, bytearray(b"abc")), {}, 1),
    ("fsync", "fsync", (37,), (37,), {}, None),
    (
        "replaceat",
        "replace",
        (37, "src", 41, "dst"),
        ("src", "dst"),
        {"src_dir_fd": 37, "dst_dir_fd": 41},
        None,
    ),
    (
        "replaceat",
        "replace",
        (None, "/src", 41, "/dst"),
        ("/src", "/dst"),
        {"src_dir_fd": None, "dst_dir_fd": 41},
        None,
    ),
    (
        "readlinkat",
        "readlink",
        (37, "link"),
        ("link",),
        {"dir_fd": 37},
        "../raw/./target",
    ),
    (
        "readlinkat",
        "readlink",
        (None, "/proc/self/fd/37"),
        ("/proc/self/fd/37",),
        {"dir_fd": None},
        "/raw/./target",
    ),
]


@pytest.mark.parametrize(
    "name,os_name,arguments,positional,keywords,returned", _EXTENDED_CALLS
)
def test_descriptor_ops_extended_delegation(
    monkeypatch: pytest.MonkeyPatch,
    name: str,
    os_name: str,
    arguments: tuple[int | str | bytes | bytearray | memoryview | None, ...],
    positional: tuple[int | str | bytes | bytearray | memoryview | None, ...],
    keywords: dict[str, int | None],
    returned: bytes | str | int | None,
) -> None:
    adapter = PosixDescriptorOps()
    calls = []

    def external(
        *args: int | str | bytes | bytearray | memoryview | None,
        **kwargs: int | None,
    ) -> bytes | str | int | None:
        calls.append((args, kwargs))
        return returned

    with monkeypatch.context() as patches:
        patches.setattr(os, os_name, external)
        patches.setattr(os, "close", _borrowed_close)
        assert getattr(adapter, name)(*arguments) is returned
    assert calls == [(positional, keywords)]
    if name == "write":
        assert calls[0][0][1] is arguments[1]


class _IOInterruption(BaseException):
    pass


@pytest.mark.parametrize(
    "name,os_name,arguments",
    [
        ("read", "read", (37, 1)),
        ("write", "write", (37, _BUFFER)),
        ("fsync", "fsync", (37,)),
        ("replaceat", "replace", (37, "src", 41, "dst")),
        ("readlinkat", "readlink", (None, "/link")),
    ],
)
@pytest.mark.parametrize(
    "error_type,code",
    [
        (OSError, errno.EIO),
        (InterruptedError, errno.EINTR),
        (BlockingIOError, errno.EAGAIN),
        (_IOInterruption, None),
    ],
)
def test_descriptor_ops_extended_failures_are_not_retried(
    monkeypatch: pytest.MonkeyPatch,
    name: str,
    os_name: str,
    arguments: tuple[int | str | memoryview | None, ...],
    error_type: type[BaseException],
    code: int | None,
) -> None:
    failure = error_type("injected") if code is None else error_type(code, "injected")
    cause = ValueError("original cause")
    calls = []

    def external(*args: int | str | memoryview | None, **kwargs: int | None) -> Never:
        calls.append((args, kwargs))
        raise failure from cause

    with monkeypatch.context() as patches:
        patches.setattr(os, os_name, external)
        patches.setattr(os, "close", _borrowed_close)
        with pytest.raises(error_type) as caught:
            getattr(PosixDescriptorOps(), name)(*arguments)
    assert caught.value is failure
    assert caught.value.__cause__ is cause
    if code is not None:
        assert isinstance(caught.value, OSError)
        assert caught.value.errno == code
    assert len(calls) == 1


@pytest.mark.parametrize("target_name", ["incoming", "published", "directory"])
@pytest.mark.parametrize(
    "case", ["operation-close", "sole-close", "interruption", "repeat"]
)
def test_descriptor_ops_extended_fixture_cleanup_authority(
    tmp_path: Path, target_name: str, case: str
) -> None:
    paths = {name: tmp_path / name for name in ("incoming", "published")}
    paths["directory"] = tmp_path
    target = paths[target_name]
    primary = (
        _IOInterruption("stop")
        if case == "interruption"
        else OSError(errno.EIO, "operation")
    )
    close_error = OSError(errno.EIO, "sole owner close")
    independent_error = OSError(errno.EIO, "independent directory close")
    owners = []
    traces = []
    closed = []

    class Faults(PosixDescriptorOps):
        @staticmethod
        def path(fd: int) -> Path:
            return Path(os.readlink(f"/proc/self/fd/{fd}"))

        def fault(self, fd: int) -> None:
            if self.path(fd) == target and case in {"operation-close", "interruption"}:
                raise primary

        def write(self, fd: int, data: bytes | bytearray | memoryview) -> int:
            self.fault(fd)
            return super().write(fd, data)

        def read(self, fd: int, count: int) -> bytes:
            self.fault(fd)
            return super().read(fd, count)

        def fsync(self, fd: int) -> None:
            path = self.path(fd)
            if path == tmp_path:
                self.fault(fd)
            traces.append(("fsync", path))
            return super().fsync(fd)

        def replaceat(
            self,
            src_directory_fd: int | None,
            src_name: str,
            dst_directory_fd: int | None,
            dst_name: str,
        ) -> None:
            traces.append(("replace", tmp_path))
            return super().replaceat(
                src_directory_fd, src_name, dst_directory_fd, dst_name
            )

        def close(self, fd: int) -> None:
            path = self.path(fd)
            super().close(fd)
            if path not in paths.values():
                return
            closed.append(path)
            if path == target and case != "repeat":
                raise close_error
            if path == tmp_path and target != tmp_path and case == "operation-close":
                raise independent_error

    (tmp_path / "pointer").symlink_to("published")
    payload = b"\xffabc"
    ops = Faults()
    if case == "repeat":
        assert _publication(tmp_path, ops, payload, owners=owners) == (
            payload,
            "published",
            "published",
        )
        assert traces == [
            ("fsync", paths["incoming"]),
            ("replace", tmp_path),
            ("fsync", tmp_path),
        ]
    else:
        expected = close_error if case == "sole-close" else primary
        with pytest.raises(type(expected)) as caught:
            _publication(tmp_path, ops, payload, owners=owners)
        assert caught.value is expected
        if case != "sole-close":
            secondary = getattr(expected, "_transaction_secondary", ())
            assert close_error in secondary
            if case == "operation-close" and target != tmp_path:
                assert independent_error in secondary
    before = list(closed)
    assert closed.count(target) == 1 and closed.count(tmp_path) == 1
    assert len(closed) == len(owners) == len(set(closed))
    for owner in reversed(owners):
        owner.close()
    assert closed == before


class DescriptorOpsContractTests(unittest.TestCase):
    def test_protocol_exposes_every_design_method(self) -> None:
        self.assertTrue(getattr(DescriptorOps, "_is_protocol", False))
        for name in _OPS_NAMES:
            with self.subTest(name=name):
                self.assertTrue(callable(getattr(DescriptorOps, name, None)))

    def test_production_adapter_exposes_every_design_method(self) -> None:
        for name in _OPS_NAMES:
            with self.subTest(name=name):
                self.assertTrue(callable(getattr(PosixDescriptorOps, name, None)))

    def test_production_adapter_signatures_match_protocol(self) -> None:
        for name in _OPS_NAMES:
            with self.subTest(name=name):
                protocol = inspect.signature(getattr(DescriptorOps, name))
                adapter = inspect.signature(getattr(PosixDescriptorOps, name))
                self.assertEqual(
                    [(p.name, p.kind, p.default) for p in protocol.parameters.values()],
                    [(p.name, p.kind, p.default) for p in adapter.parameters.values()],
                )


class DescriptorOpsSignatureTests(unittest.TestCase):
    """Upstream Jigbox Task 2.14 — the operations surface matches the design exactly."""

    def test_protocol_and_adapter_match_the_design_signatures(self) -> None:
        for name, expected in _DESIGN_SIGNATURES.items():
            with self.subTest(name=name):
                self.assertEqual(_params(getattr(DescriptorOps, name)), expected)
                self.assertEqual(_params(getattr(PosixDescriptorOps, name)), expected)

    def test_no_extra_constructor_options(self) -> None:
        for name in _OPS_NAMES:
            with self.subTest(name=name):
                kinds = {
                    parameter.kind
                    for parameter in inspect.signature(
                        getattr(DescriptorOps, name)
                    ).parameters.values()
                }
                self.assertNotIn(inspect.Parameter.VAR_KEYWORD, kinds)
                self.assertNotIn(inspect.Parameter.VAR_POSITIONAL, kinds)


class PosixDescriptorOpsDelegationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = self.tmp.name
        self.ops = PosixDescriptorOps()

    def _open_root(self) -> int:
        fd = self.ops.openat(None, self.root, os.O_RDONLY | os.O_DIRECTORY)
        self.addCleanup(self._close_quietly, fd)
        return fd

    def _close_quietly(self, fd: int) -> None:
        try:
            self.ops.close(fd)
        except OSError:
            pass

    def test_openat_fstat_listdir_and_close_delegate(self) -> None:
        fd = self._open_root()
        self.assertTrue(stat.S_ISDIR(self.ops.fstat(fd).st_mode))
        self.assertEqual(self.ops.listdir(fd), [])
        with open(os.path.join(self.root, "entry"), "w", encoding="utf-8") as stream:
            stream.write("x")
        self.assertIn("entry", self.ops.listdir(fd))
        self.ops.close(fd)
        with self.assertRaises(OSError):
            self.ops.fstat(fd)

    def test_mkdirat_statat_rmdirat_and_unlinkat_delegate(self) -> None:
        fd = self._open_root()
        self.ops.mkdirat(fd, "child", 0o700)
        child = self.ops.statat(fd, "child", follow_symlinks=False)
        self.assertTrue(stat.S_ISDIR(child.st_mode))
        self.ops.rmdirat(fd, "child")
        with self.assertRaises(FileNotFoundError):
            self.ops.statat(fd, "child", follow_symlinks=False)

        leaf_fd = self.ops.openat(fd, "leaf", os.O_CREAT | os.O_WRONLY, 0o600)
        self.ops.close(leaf_fd)
        self.assertTrue(
            stat.S_ISREG(self.ops.statat(fd, "leaf", follow_symlinks=False).st_mode)
        )
        self.ops.unlinkat(fd, "leaf")
        with self.assertRaises(FileNotFoundError):
            self.ops.statat(fd, "leaf", follow_symlinks=False)

    def test_fchmod_delegates(self) -> None:
        fd = self._open_root()
        leaf_fd = self.ops.openat(fd, "leaf", os.O_CREAT | os.O_WRONLY, 0o600)
        try:
            self.ops.fchmod(leaf_fd, 0o640)
            self.assertEqual(stat.S_IMODE(self.ops.fstat(leaf_fd).st_mode), 0o640)
        finally:
            self.ops.close(leaf_fd)

    def test_statat_preserves_no_follow_and_follow_behavior(self) -> None:
        fd = self._open_root()
        self.ops.mkdirat(fd, "target", 0o700)
        os.symlink("target", os.path.join(self.root, "link"))
        link_info = self.ops.statat(fd, "link", follow_symlinks=False)
        self.assertTrue(stat.S_ISLNK(link_info.st_mode))
        target_info = self.ops.statat(fd, "link", follow_symlinks=True)
        self.assertTrue(stat.S_ISDIR(target_info.st_mode))

    def test_missing_entry_preserves_oserror_subclass_and_errno(self) -> None:
        fd = self._open_root()
        with self.assertRaises(FileNotFoundError) as ctx:
            self.ops.openat(None, os.path.join(self.root, "missing"), os.O_RDONLY)
        self.assertEqual(ctx.exception.errno, errno.ENOENT)
        with self.assertRaises(FileNotFoundError) as ctx:
            self.ops.statat(fd, "missing", follow_symlinks=False)
        self.assertEqual(ctx.exception.errno, errno.ENOENT)

    def test_not_a_directory_preserves_errno(self) -> None:
        fd = self._open_root()
        leaf_fd = self.ops.openat(fd, "leaf", os.O_CREAT | os.O_WRONLY, 0o600)
        self.ops.close(leaf_fd)
        with self.assertRaises(NotADirectoryError) as ctx:
            self.ops.openat(fd, "leaf/child", os.O_RDONLY)
        self.assertEqual(ctx.exception.errno, errno.ENOTDIR)


if __name__ == "__main__":
    unittest.main()
