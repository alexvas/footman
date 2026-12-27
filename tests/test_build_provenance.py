"""Distributable provenance at the real source and archive boundaries."""

import ctypes
import errno
import io
import json
import os
import shutil
import stat
import struct
import sys
import tarfile
import tempfile
import tomllib
import zipfile
from contextlib import contextmanager
from email.parser import BytesParser
from pathlib import Path, PurePosixPath

import pytest

import _footman_build_backend as backend
from _footman_acceptance import AcceptanceInputs
from footman.filesystem.descriptors import DirectoryDescriptor, OwnedDescriptor
from footman.filesystem.operations import PosixDescriptorOps
from footman.process import (
    FailureInfo,
    FailureKind,
    FailurePhase,
    LifecycleResult,
    ProcessResult,
    ProcessStream,
    StreamOutcome,
)
from tests import acceptance_build_support, mcp_wheel_support
from tests.acceptance_build_support import clean_environment, command
from tests.acceptance_filesystem_faults import RecordingOps
from tests.dispatcher_harness import GitFixture, read_bytes, write_bytes

ROOT = Path(__file__).resolve().parents[1]
RECORD = "footman/build-info.json"
CARRIER = "_footman_build_source.json"
_OPS = PosixDescriptorOps()


def _source(path):
    path.mkdir(exist_ok=True)
    shutil.copytree(
        ROOT / "src", path / "src", ignore=shutil.ignore_patterns("__pycache__")
    )
    for name in ("README.md", "pyproject.toml"):
        write_bytes(path / name, read_bytes(ROOT / name))
    return path


def _checkout(path):
    git = GitFixture.create(path)
    _source(path)
    write_bytes(path / ".gitignore", b"ignored.txt\n__pycache__/\ndist/\n")
    git.git("add", "--", "src", "README.md", "pyproject.toml", ".gitignore")
    git.git("commit", "-qm", "packageable sources")
    return git


def _invoke(argv, cwd, env=None):
    result = command(
        argv,
        cwd=cwd,
        env=clean_environment() if env is None else env,
        timeout_seconds=90,
    )
    assert result["status"] == 0, result
    return result["stdout"]


def _build(source, output, kind="wheel", *, cwd=None, env=None):
    output.mkdir()
    _invoke(
        ["uv", "build", source, f"--{kind}", "--out-dir", output], cwd or source, env
    )
    # uv creates its own ignore marker in an otherwise fresh output directory.
    (artifact,) = (entry for entry in output.iterdir() if entry.name != ".gitignore")
    assert artifact.name.endswith(".whl" if kind == "wheel" else ".tar.gz")
    return artifact


def _record(wheel):
    with zipfile.ZipFile(io.BytesIO(read_bytes(wheel))) as archive:
        members = archive.namelist()
        (metadata,) = [name for name in members if name.endswith(".dist-info/METADATA")]
        version = BytesParser().parsebytes(archive.read(metadata))["Version"]
        assert version
        assert members.count(RECORD) == 1, (
            "expected one build-info.json in the built wheel"
        )
        return json.loads(archive.read(RECORD)), version


@pytest.mark.parametrize(
    "state", ["clean", "staged", "unstaged", "untracked", "ignored"]
)
def test_direct_wheel_records_independent_git_state(tmp_path, state):
    git = _checkout(tmp_path / "checkout")
    source = git.path
    commit = git.git("rev-parse", "--verify", "HEAD^{commit}").stdout.decode().strip()
    if state in {"staged", "unstaged"}:
        write_bytes(source / "src/footman/__init__.py", b"# on-disk edit\n")
        if state == "staged":
            git.git("add", "--", "src/footman/__init__.py")
    elif state in {"untracked", "ignored"}:
        write_bytes(
            source / "ignored.txt" if state == "ignored" else source / "new.txt",
            b"new file\n",
        )
    before = read_bytes(source / ".git/index")
    wheel = _build(source, tmp_path / "wheel")
    assert read_bytes(source / ".git/index") == before
    actual, version = _record(wheel)
    expected = {"commit": commit, "version": version}
    if state in {"staged", "unstaged", "untracked"}:
        expected["source"] = "working-tree"
    assert actual == expected
    assert not (source / "src" / RECORD).exists()


def test_direct_wheel_records_unstaged_submodule_despite_local_ignore(tmp_path):
    git = _checkout(tmp_path / "checkout")
    submodule = GitFixture.create(tmp_path / "submodule-origin")
    submodule.git("commit", "-qm", "new revision", "--allow-empty")
    git.git(
        "-c",
        "protocol.file.allow=always",
        "submodule",
        "add",
        str(submodule.path),
        "sub",
    )
    git.git("commit", "-qm", "track submodule")
    commit = git.git("rev-parse", "HEAD").stdout.decode().strip()
    GitFixture(git.path / "sub").git("checkout", "--quiet", "--detach", "HEAD^")
    git.git("config", "submodule.sub.ignore", "all")
    assert git.git("status", "--porcelain=v1", "-z").stdout == b""
    before = read_bytes(git.path / ".git/index")

    wheel = _build(git.path, tmp_path / "wheel")

    actual, version = _record(wheel)
    assert actual == {"commit": commit, "version": version, "source": "working-tree"}
    assert read_bytes(git.path / ".git/index") == before


@pytest.mark.parametrize("location", ["non-git", "nested", "unborn"])
def test_direct_wheel_unknown_without_own_git_evidence(tmp_path, location):
    if location == "nested":
        parent = GitFixture.create(tmp_path / "unrelated")
        source = _source(parent.path / "export")
    else:
        source = _source(tmp_path / "source")
        if location == "unborn":
            _invoke(["git", "init", "--quiet"], source)
    actual, version = _record(_build(source, tmp_path / "wheel"))
    assert actual == {"commit": "unknown", "version": version}


@pytest.mark.parametrize(
    "reply", ["large-status", "status-error", "trust-refusal", "overlong-head"]
)
def test_direct_wheel_requires_complete_git_observation(tmp_path, reply):
    git = _checkout(tmp_path / "checkout")
    commit = git.git("rev-parse", "--verify", "HEAD^{commit}").stdout.decode().strip()
    directory = tmp_path / "bin"
    directory.mkdir()
    journal = tmp_path / "git-observations"
    executable = shutil.which("git")
    assert executable
    write_bytes(
        directory / "git",
        f"""\
#!{sys.executable} -B
import os
import sys

args = sys.argv[1:]
reply = {reply!r}
if reply == 'large-status' and 'status' in args:
    payload, status = b'?? name\\x00' * 20000, 0
elif reply == 'status-error' and 'status' in args:
    payload, status = b'?? one\\x00', 1
elif reply == 'overlong-head' and 'HEAD^{{commit}}' in args:
    payload, status = b'a' * 131072 + b'{commit}\\n', 0
elif reply == 'trust-refusal' and '--show-toplevel' in args:
    assert not any('safe.directory' in arg for arg in args), args
    assert 'safe.directory' not in repr(dict(os.environ))
    sys.stderr.write('fatal: detected dubious ownership in repository\\n')
    payload, status = b'', 128
else:
    os.execv({executable!r}, ['git', *args])
sys.path.insert(0, {str(git.path / "src")!r})
from footman.filesystem.descriptors import OwnedDescriptor
from footman.filesystem.operations import PosixDescriptorOps
ops = PosixDescriptorOps()
label = 'Git stimulus journal'
entry = repr((args, len(payload), status)).encode()
fd = os.open({str(journal)!r}, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
with OwnedDescriptor(ops, fd, label=label) as owner:
    assert os.write(owner.fd, entry) == len(entry)
sys.stdout.buffer.write(payload)
sys.exit(status)
""".encode(),
        mode=0o700,
    )
    env = clean_environment({"PATH": str(directory) + os.pathsep + os.environ["PATH"]})
    wheel = _build(git.path, tmp_path / "wheel", env=env)
    actual, version = _record(wheel)
    assert journal.is_file(), "Git helper stimulus was not reached"
    expected = {"version": version, "commit": "unknown"}
    if reply == "large-status":
        expected.update(commit=commit, source="working-tree")
    assert actual == expected


def test_linked_checkout_ignores_ambient_repository_and_leaves_stale_index(
    tmp_path, build_python
):
    actual = _checkout(tmp_path / "actual")
    unrelated = GitFixture.create(tmp_path / "unrelated")
    linked = tmp_path / "linked"
    actual.git("worktree", "add", "--quiet", "--detach", str(linked))
    checkout = GitFixture(linked)
    commit = (
        checkout.git("rev-parse", "--verify", "HEAD^{commit}").stdout.decode().strip()
    )
    index = (
        checkout.git("rev-parse", "--path-format=absolute", "--git-path", "index")
        .stdout.decode()
        .strip()
    )
    before = read_bytes(index)
    os.utime(linked / "README.md", ns=(985000000000000000, 985000000000000000))
    env = clean_environment(
        {
            "GIT_DIR": str(unrelated.path / ".git"),
            "GIT_WORK_TREE": str(unrelated.path),
            "GIT_INDEX_FILE": str(unrelated.path / ".git/index"),
            "GIT_OPTIONAL_LOCKS": "1",
        }
    )
    unrelated_before = read_bytes(unrelated.path / ".git/index")
    wheel = _backend_entry(build_python, linked, tmp_path / "wheel", "wheel", env=env)
    record, version = _record(wheel)
    assert record == {"commit": commit, "version": version}
    assert read_bytes(index) == before
    assert read_bytes(unrelated.path / ".git/index") == unrelated_before
    assert checkout.git("status", "--porcelain=v1").stdout == b""
    assert read_bytes(index) != before, (
        "positive control did not refresh stale index stat data"
    )


def test_interrupted_git_status_does_not_publish_unknown_wheel(tmp_path):
    git = _checkout(tmp_path / "checkout")
    directory = tmp_path / "bin"
    directory.mkdir()
    executable = shutil.which("git")
    assert executable
    write_bytes(
        directory / "git",
        f"""\
#!/bin/sh
if [ "$1" = status ]; then
    printf '?? seen-before-interruption\\000'
    kill -TERM "$$"
fi
exec '{executable}' "$@"
""".encode(),
        mode=0o700,
    )
    env = clean_environment({"PATH": str(directory) + os.pathsep + os.environ["PATH"]})
    output = tmp_path / "output"
    result = command(
        ["uv", "build", "--wheel", "--out-dir", output],
        cwd=git.path,
        env=env,
        timeout_seconds=90,
    )
    assert result["status"] != 0, result
    assert b"incomplete Git provenance observation: status" in result["stderr"], result
    assert not list(output.glob("*.whl"))


def test_source_archive_can_rebuild_without_source_checkout(tmp_path):
    git = _checkout(tmp_path / "checkout")
    expected = _expected_fields(git, dirty=False)
    archive = _build(git.path, tmp_path / "archive", "sdist")
    with tarfile.open(
        fileobj=io.BytesIO(read_bytes(archive)), mode="r:gz"
    ) as distribution:
        members = {name.partition("/")[2] for name in distribution.getnames()}
    git.path.rename(tmp_path / "inaccessible-by-original-path")
    wheel = _build(archive, tmp_path / "wheel", cwd=tmp_path)
    assert {
        "pyproject.toml",
        "README.md",
        "src/_footman_build_backend.py",
        "src/footman/__init__.py",
        "src/footman/_build_record.py",
        "src/footman/process.py",
        "src/footman/filesystem/__init__.py",
        "src/footman/filesystem/cleanup.py",
        "src/footman/filesystem/streams.py",
        "src/footman/filesystem/descriptors.py",
        "src/footman/filesystem/operations.py",
    } <= members
    actual, version = _record(wheel)
    assert actual == expected | {"version": version}


def _carrier(path):
    with tarfile.open(fileobj=io.BytesIO(read_bytes(path)), mode="r:gz") as archive:
        matches = [
            member
            for member in archive.getmembers()
            if PurePosixPath(member.name).name == CARRIER
        ]
        assert len(matches) == 1, (
            f"expected one source carrier in the built sdist, got {matches!r}"
        )
        member = matches[0]
        relative = PurePosixPath(member.name)
        assert len(relative.parts) == 2 and not relative.is_absolute(), member.name
        assert member.isfile()
        with archive.extractfile(member) as data:
            return relative.parts[0], data.read()


def _author_archive(original, destination, source_fields):
    # An independent fixture, not evidence that the backend can produce a carrier.
    result = io.BytesIO()
    with (
        tarfile.open(fileobj=io.BytesIO(read_bytes(original)), mode="r:gz") as old,
        tarfile.open(fileobj=result, mode="w:gz") as new,
    ):
        members = old.getmembers()
        roots = {PurePosixPath(member.name).parts[0] for member in members}
        (root,) = roots
        member_path = f"{root}/{CARRIER}"
        for member in members:
            if member.name == member_path:
                continue
            if member.isfile():
                with old.extractfile(member) as data:
                    new.addfile(member, data)
            else:
                new.addfile(member)
        encoded = json.dumps(source_fields).encode()
        member = tarfile.TarInfo(member_path)
        member.size = len(encoded)
        new.addfile(member, io.BytesIO(encoded))
    destination.mkdir()
    archive = destination / original.name
    write_bytes(archive, result.getvalue())
    return archive


def _expected_fields(git, *, dirty):
    commit = git.git("rev-parse", "--verify", "HEAD^{commit}").stdout.decode().strip()
    fields = {"commit": commit}
    if dirty:
        write_bytes(git.path / "src/footman/__init__.py", b"# local source edit\n")
        fields["source"] = "working-tree"
    return fields


@pytest.mark.parametrize("dirty", [False, True], ids=["clean", "dirty"])
def test_sdist_records_source_fields_for_archive_only_rebuild(tmp_path, dirty):
    git = _checkout(tmp_path / "checkout")
    expected = _expected_fields(git, dirty=dirty)
    source = git.path
    archive = _build(source, tmp_path / "archive", "sdist")
    assert not (source / CARRIER).exists()
    source.rename(tmp_path / "no-longer-at-source-path")
    wheel = _build(archive, tmp_path / "wheel", cwd=tmp_path)
    _, carrier = _carrier(archive)
    assert json.loads(carrier) == expected
    record, version = _record(wheel)
    assert record == expected | {"version": version}
    if dirty:
        with zipfile.ZipFile(io.BytesIO(read_bytes(wheel))) as dist:
            assert dist.read("footman/__init__.py") == b"# local source edit\n"


def test_wheel_uses_independently_authored_archive_carrier(tmp_path):
    source = _source(tmp_path / "checkout")
    baseline = _build(source, tmp_path / "baseline", "sdist")
    expected = {"commit": "b" * 40, "source": "working-tree"}
    archive = _author_archive(baseline, tmp_path / "authored", expected)
    assert json.loads(_carrier(archive)[1]) == expected
    source.rename(tmp_path / "no-longer-at-source-path")
    wheel = _build(archive, tmp_path / "wheel", cwd=tmp_path)
    record, version = _record(wheel)
    assert record == expected | {"version": version}


def test_default_build_preserves_dirty_source_across_sdist(tmp_path):
    git = _checkout(tmp_path / "checkout")
    expected = _expected_fields(git, dirty=True)
    _invoke(["uv", "build"], git.path)
    (archive,) = (git.path / "dist").glob("*.tar.gz")
    (wheel,) = (git.path / "dist").glob("*.whl")
    record, version = _record(wheel)
    assert record == expected | {"version": version}
    assert json.loads(_carrier(archive)[1]) == expected


def test_unknown_provenance_is_carried_through_sdist(tmp_path):
    source = _source(tmp_path / "source")
    archive = _build(source, tmp_path / "archive", "sdist")
    wheel = _build(archive, tmp_path / "wheel", cwd=tmp_path)
    record, version = _record(wheel)
    assert record == {"commit": "unknown", "version": version}
    assert json.loads(_carrier(archive)[1]) == {"commit": "unknown"}


@pytest.mark.parametrize("authored", [True, False], ids=["authored", "produced"])
def test_repackaging_includes_one_carrier_and_preserves_input(tmp_path, authored):
    git = _checkout(tmp_path / "checkout")
    expected = _expected_fields(git, dirty=True)
    archive = _build(git.path, tmp_path / "archive", "sdist")
    if authored:
        archive = _author_archive(archive, tmp_path / "authored", expected)
    root, original_bytes = _carrier(archive)
    unpacked = tmp_path / "unpacked"
    unpacked.mkdir()
    _invoke(["tar", "-xzf", archive], unpacked)
    git.path.rename(tmp_path / "no-longer-at-source-path")
    source = unpacked / root
    new_archive = _build(source, tmp_path / "repackaged", "sdist")
    assert read_bytes(source / CARRIER) == original_bytes
    assert json.loads(_carrier(new_archive)[1]) == expected
    wheel = _build(new_archive, tmp_path / "wheel", cwd=tmp_path)
    record, version = _record(wheel)
    assert record == expected | {"version": version}


@pytest.mark.parametrize("git_available", [True, False])
def test_checkout_does_not_use_stale_carrier(tmp_path, build_python, git_available):
    git = _checkout(tmp_path / "checkout")
    commit = git.git("rev-parse", "--verify", "HEAD^{commit}").stdout.decode().strip()
    carrier = git.path / CARRIER
    stale = b'{"commit":"bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"}\n'
    write_bytes(carrier, stale)
    env = clean_environment()
    if not git_available:
        empty = tmp_path / "empty-bin"
        empty.mkdir()
        env["PATH"] = str(empty)
    wheel = _backend_entry(build_python, git.path, tmp_path / "wheel", "wheel", env=env)
    record, version = _record(wheel)
    expected = (
        {"commit": commit, "source": "working-tree"}
        if git_available
        else {"commit": "unknown"}
    )
    assert record == expected | {"version": version}
    assert read_bytes(carrier) == stale


def test_carried_revision_needs_no_git_executable_or_enclosing_repo(
    tmp_path, build_python
):
    parent = GitFixture.create(tmp_path / "unrelated")
    source = _source(parent.path / "export")
    expected = {"commit": "a" * 64}
    write_bytes(source / CARRIER, json.dumps(expected).encode())
    empty = tmp_path / "empty-bin"
    empty.mkdir()
    wheel = _backend_entry(
        build_python,
        source,
        tmp_path / "wheel",
        "wheel",
        env=clean_environment({"PATH": str(empty)}),
    )
    record, version = _record(wheel)
    assert record == expected | {"version": version}


@pytest.mark.parametrize(
    "case",
    [
        "malformed",
        "duplicates",
        "unknown-dirty",
        "version",
        "overlong",
        "symlink",
        "directory",
    ],
)
def test_unusable_archive_carrier_does_not_supply_provenance(tmp_path, case):
    source = _source(tmp_path / "source")
    carrier = source / CARRIER
    revision = "d" * 40
    if case == "symlink":
        target = tmp_path / "alternate"
        write_bytes(target, json.dumps({"commit": revision}).encode())
        carrier.symlink_to(target)
    elif case == "directory":
        carrier.mkdir()
    else:
        payload = {
            "malformed": b"{",
            "duplicates": f'{{"commit":"unknown", "commit":"{revision}"}}'.encode(),
            "unknown-dirty": b'{"commit":"unknown", "source":"working-tree"}',
            "version": json.dumps({"commit": revision, "version": "7.8.9"}).encode(),
            "overlong": json.dumps({"commit": revision}).encode() + b" " * 4096,
        }[case]
        write_bytes(carrier, payload)
    record, version = _record(_build(source, tmp_path / "wheel"))
    assert record == {"commit": "unknown", "version": version}


@pytest.mark.parametrize("validator", ["host", "phase10", "phase9"])
@pytest.mark.parametrize(
    "profile",
    ["adapter", "former", "backend", "missing-path", "path", "pin", "extra-key"],
)
def test_each_validator_requires_exact_adapter(
    tmp_path, monkeypatch, validator, profile
):
    declaration = {
        "adapter": 'requires = ["hatchling==1.27.0"]\nbuild-backend = "_footman_build_backend"\nbackend-path = ["src"]',
        "former": 'requires = ["hatchling==1.27.0"]\nbuild-backend = "hatchling.build"',
    }
    adapter = declaration["adapter"]
    declaration.update(
        {
            "backend": adapter.replace("_footman_build_backend", "different_backend"),
            "missing-path": adapter.split("\nbackend-path")[0],
            "path": adapter.replace('["src"]', '["other"]'),
            "pin": adapter.replace("1.27.0", "1.27.1"),
            "extra-key": adapter + '\nextra = "value"',
        }
    )
    write_bytes(
        tmp_path / "pyproject.toml",
        f"""[build-system]
{declaration[profile]}
[project]
name = "footman"
version = "4.31.2"
readme = "README.md"
[tool.hatch.build.targets.wheel]
packages = ["src/footman"]
""".encode(),
    )
    for key in tuple(os.environ):
        if key.startswith(("UV_", "HATCH_")):
            monkeypatch.delenv(key)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    monkeypatch.setenv("XDG_CONFIG_DIRS", str(tmp_path / "xdg-dirs"))

    def predict():
        if validator == "host":
            return AcceptanceInputs(tmp_path).predict()
        env = clean_environment()
        if validator == "phase10":
            return acceptance_build_support.predict(tmp_path, env)
        return mcp_wheel_support.predict(tmp_path, env)

    if profile == "adapter":
        assert predict() == (
            tmp_path / "dist/footman-4.31.2.tar.gz",
            tmp_path / "dist/footman-4.31.2-py3-none-any.whl",
        )
    else:
        with pytest.raises(ValueError, match="unsupported build backend"):
            predict()


@pytest.fixture(scope="module")
def build_python(tmp_path_factory):
    wheelhouse = os.environ.get("FOOTMAN_DEPLOY_TEST_WHEELHOUSE")
    assert wheelhouse, "provision the deployment test wheelhouse (see docs/testing.md)"
    work = tmp_path_factory.mktemp("provenance-builder")
    venv = work / "venv"
    _invoke([sys.executable, "-m", "venv", "--without-pip", venv], work)
    interpreter = venv / "bin/python"
    _invoke(
        [
            "uv",
            "pip",
            "install",
            "--python",
            interpreter,
            "--no-index",
            "--find-links",
            wheelhouse,
            "hatchling==1.27.0",
        ],
        work,
    )
    return interpreter


# Observe writes, not reads. Overflow and lost watches are always delivered.
_MUTATIONS = 0x2 | 0x4 | 0x8 | 0x40 | 0x80 | 0x100 | 0x200 | 0x400 | 0x800
_BAD_OBSERVATION = 0x2000 | 0x4000 | 0x8000
_EVENT = struct.Struct("iIII")


def _writes_during(root, exercise):
    libc = ctypes.CDLL(None, use_errno=True)
    libc.inotify_add_watch.argtypes = (ctypes.c_int, ctypes.c_char_p, ctypes.c_uint32)
    label = "build source inotify"
    fd = libc.inotify_init1(os.O_NONBLOCK | os.O_CLOEXEC)
    if fd < 0:
        raise OSError(ctypes.get_errno(), "inotify_init1")
    with OwnedDescriptor(_OPS, fd, label=label) as owner:
        paths = {}

        def arm(directory, path):
            watch = libc.inotify_add_watch(owner.fd, os.fsencode(path), _MUTATIONS)
            if watch < 0:
                raise OSError(ctypes.get_errno(), f"inotify_add_watch: {path}")
            paths[watch] = path
            for name in directory.list_names():
                if stat.S_ISDIR(directory.stat_child(name).st_mode):
                    with directory.open_directory(name) as child:
                        arm(child, path / name)

        with DirectoryDescriptor.open_secure_path(_OPS, root) as directory:
            arm(directory, root)
        exercise()
        events = []
        while True:
            try:
                data = os.read(owner.fd, 65536)
            except BlockingIOError:
                return events
            assert data, "inotify observation ended unexpectedly"
            offset = 0
            while offset < len(data):
                watch, mask, _, size = _EVENT.unpack_from(data, offset)
                assert not mask & _BAD_OBSERVATION, (
                    "watch lost or observation overflowed"
                )
                offset += _EVENT.size
                assert offset + size <= len(data), "truncated inotify event"
                name = data[offset : offset + size].split(b"\0", 1)[0]
                offset += size
                events.append((paths[watch] / os.fsdecode(name), mask))


def _descriptor_fault(target, operation, effect):
    return {
        "target": str(target),
        "operation": operation,
        "occurrence": 1,
        "effect": effect,
        "parameters": {"errno": errno.ENOSPC if operation == "close" else errno.EIO},
    }


@pytest.mark.parametrize(
    "operation", ["sole-close", "read", "read-close", "interrupt-close"]
)
def test_archive_reader_close_precedence_and_once_only_release(
    tmp_path, monkeypatch, operation
):
    carrier = tmp_path / CARRIER
    payload = b'{"commit":"unknown"}'
    write_bytes(carrier, payload)
    faults = []
    if operation != "read":
        faults.append(_descriptor_fault(carrier, "close", "os_error"))
    if operation != "sole-close":
        faults.append(
            _descriptor_fault(
                carrier,
                "read",
                "interrupt" if operation == "interrupt-close" else "os_error",
            )
        )
    ops = RecordingOps(faults)
    monkeypatch.setattr(backend, "_OPS", ops)
    if operation == "read":
        assert backend._read_carrier(tmp_path) is None
    else:
        with pytest.raises(
            KeyboardInterrupt if operation == "interrupt-close" else OSError
        ) as failure:
            backend._read_carrier(tmp_path)
        if operation != "interrupt-close":
            assert failure.value.errno == (
                errno.ENOSPC if operation == "sole-close" else errno.EIO
            )
        if operation != "sole-close":
            (secondary,) = failure.value._transaction_secondary
            assert secondary.errno == errno.ENOSPC
    assert sorted(ops.fired) == list(range(len(faults))) and not ops.borrowed
    assert [
        event["outcome"] for event in ops.events if event["operation"] == "close"
    ] == ["released" if operation == "read" else "released_then_failed"]
    with pytest.raises(LookupError):
        try:
            raise LookupError("unrelated caller failure")
        except LookupError:
            assert backend._read_carrier(tmp_path) == payload
            raise
    assert (
        sum(event["operation"] == "close" for event in ops.events) == 2
        and not ops.borrowed
    )


@pytest.mark.parametrize("operation", ["none", "write", "interrupt"])
def test_record_descriptor_failure_releases_once_and_cleans_scratch(
    tmp_path, monkeypatch, operation
):
    source = tmp_path / "source"
    source.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    prior = outside / "prior-work"
    write_bytes(prior, b"unowned")
    monkeypatch.setenv("TMPDIR", str(outside))
    expected_type = KeyboardInterrupt if operation == "interrupt" else OSError
    with pytest.raises(expected_type) as failure, backend._workspace(source) as scratch:
        target = scratch / "record"
        faults = [_descriptor_fault(target, "close", "os_error")]
        if operation != "none":
            faults.append(
                _descriptor_fault(
                    target,
                    "write",
                    "interrupt" if operation == "interrupt" else "os_error",
                )
            )
        ops = RecordingOps(faults)
        monkeypatch.setattr(backend, "_OPS", ops)
        backend._write_record(target, {"commit": "unknown"})
    if operation != "interrupt":
        assert failure.value.errno == (
            errno.ENOSPC if operation == "none" else errno.EIO
        )
    if operation != "none":
        (secondary,) = failure.value._transaction_secondary
        assert secondary.errno == errno.ENOSPC
    assert sorted(ops.fired) == list(range(len(faults))) and not ops.borrowed
    assert [
        event["outcome"] for event in ops.events if event["operation"] == "close"
    ] == ["released_then_failed"]
    assert set(outside.iterdir()) == {prior} and read_bytes(prior) == b"unowned"
    # A second workspace is independent; the prior failure is not retried.
    with backend._workspace(source) as scratch:
        backend._write_record(scratch / "record", {"commit": "unknown"})
    assert set(outside.iterdir()) == {prior}
    assert (
        sum(
            event["target"] == str(target) and event["operation"] == "close"
            for event in ops.events
        )
        == 1
    )


@pytest.mark.parametrize(
    "operation", [None, OSError(errno.EIO, "operation"), KeyboardInterrupt("interrupt")]
)
def test_scratch_cleanup_failure_preserves_authority_and_restores_environment(
    tmp_path, monkeypatch, operation
):
    source = tmp_path / "source"
    source.mkdir()
    monkeypatch.setenv("TMPDIR", str(tmp_path))
    monkeypatch.delenv("TEMP", raising=False)
    monkeypatch.setenv("TMP", "original")
    monkeypatch.setattr(tempfile, "tempdir", str(source))
    initial = {key: os.environ.get(key) for key in ("TMPDIR", "TEMP", "TMP")}
    closed = []
    remove = shutil.rmtree
    close_failure = OSError(errno.ENOSPC, "scratch removal")

    def release(path):
        closed.append(path)
        remove(path)
        raise close_failure

    monkeypatch.setattr(backend.shutil, "rmtree", release)
    expected = operation or close_failure
    with (
        pytest.raises(type(expected)) as failure,
        backend._workspace(source) as scratch,
    ):
        if operation is not None:
            raise operation
    assert failure.value is expected
    if operation is not None:
        assert failure.value._transaction_secondary == [close_failure]
    assert closed == [scratch] and not scratch.exists()
    assert {key: os.environ.get(key) for key in initial} == initial
    assert tempfile.tempdir == str(source)


@pytest.mark.parametrize(
    "operation", [None, OSError(errno.EIO, "observe"), KeyboardInterrupt("observe")]
)
def test_inotify_descriptor_released_once_despite_fault(
    tmp_path, monkeypatch, operation
):
    ops = RecordingOps([_descriptor_fault("anon_inode:inotify", "close", "os_error")])
    monkeypatch.setattr(sys.modules[__name__], "_OPS", ops)

    def observe():
        if operation is not None:
            raise operation

    with pytest.raises(
        type(operation) if operation is not None else OSError
    ) as failure:
        _writes_during(tmp_path, observe)
    owners = [event for event in ops.events if event["operation"] == "close"]
    assert [
        event["outcome"] for event in owners if event["target"] == "anon_inode:inotify"
    ] == ["released_then_failed"]
    assert any(
        event["outcome"] == "released" and event["target"] == str(tmp_path)
        for event in owners
    )
    assert not ops.borrowed
    if operation is None:
        assert failure.value.errno == errno.ENOSPC
    else:
        assert failure.value is operation
        (secondary,) = operation._transaction_secondary
        assert secondary.errno == errno.ENOSPC


def _backend_entry(
    build_python, source, output, kind, *, stock=False, cache="", failure="", env
):
    output.mkdir()
    settings = tomllib.loads(read_bytes(source / "pyproject.toml").decode())[
        "build-system"
    ]
    backend = "hatchling.build" if stock else settings["build-backend"]
    script = """
import importlib
import os
import sys
import tempfile
from pathlib import Path
kind, output, module, cache, failure, *paths = sys.argv[1:]
if cache != '-':
    tempfile.tempdir = cache
keys = ('TEMP', 'TMP', 'TMPDIR')
before = tempfile.tempdir, {name: os.environ.get(name) for name in keys}
sys.path[:0] = paths
backend = importlib.import_module(module)
if module == '_footman_build_backend':
    source = Path('src').resolve()
    for name in (module, 'footman.process', 'footman.filesystem.descriptors',
                 'footman.filesystem.operations', 'footman.filesystem.cleanup',
                 'footman.filesystem.streams'):
        assert Path(sys.modules[name].__file__).resolve().is_relative_to(source), name
try:
    archive = getattr(backend, 'build_' + kind)(output)
except (RuntimeError, KeyboardInterrupt) as error:
    assert type(error).__name__ == failure and str(error) == 'controlled build failure', error
else:
    assert failure == '-'
    assert (Path(output) / archive).is_file()
if module != 'hatchling.build':
    assert before == (tempfile.tempdir, {name: os.environ.get(name) for name in keys})
"""
    _invoke(
        [
            build_python,
            "-BP",
            "-c",
            script,
            kind,
            output,
            backend,
            cache or "-",
            failure or "-",
            *(source / path for path in settings.get("backend-path", [])),
        ],
        source,
        env,
    )
    if failure:
        assert list(output.iterdir()) == []
        return None
    (artifact,) = output.iterdir()
    return artifact


@pytest.mark.parametrize("code", [errno.EMFILE, errno.ENFILE], ids=["EMFILE", "ENFILE"])
def test_carrier_open_descriptor_exhaustion_aborts_wheel(tmp_path, build_python, code):
    source = _source(tmp_path / "source")
    carrier = source / CARRIER
    payload = json.dumps({"commit": "a" * 40}).encode()
    write_bytes(carrier, payload)
    output = tmp_path / "wheel"
    output.mkdir()
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    script = """\
import os
import sys

sys.path.insert(0, 'src')
import _footman_build_backend as backend

output, carrier, code = sys.argv[1:]
code = int(code)
open_error = OSError(code, os.strerror(code), carrier)
attempts = []

class ExhaustedCarrierOps(backend.PosixDescriptorOps):
    def openat(self, directory_fd, name, flags, mode=0):
        if name == carrier:
            attempts.append(name)
            raise open_error
        return super().openat(directory_fd, name, flags, mode)

backend._OPS = ExhaustedCarrierOps()
try:
    backend.build_wheel(output)
except OSError as error:
    assert error is open_error, error
else:
    raise AssertionError('wheel published despite carrier open failure')
assert attempts == [carrier], attempts
"""
    _invoke(
        [build_python, "-BP", "-c", script, output, carrier, str(code)],
        source,
        clean_environment({"TMPDIR": str(scratch)}),
    )
    assert list(output.iterdir()) == []
    assert list(scratch.iterdir()) == []
    assert read_bytes(carrier) == payload


@pytest.mark.parametrize("kind", ["wheel", "sdist"])
@pytest.mark.parametrize("mode", ["direct", "symlink", "cached", "stock-control"])
def test_archive_build_scratch_is_external(tmp_path, build_python, kind, mode):
    source = _source(tmp_path / "source")
    unsafe = source / "unsafe"
    unsafe.mkdir()
    alias = tmp_path / "alias"
    alias.symlink_to(unsafe, target_is_directory=True)
    location = unsafe if mode == "direct" else alias
    external = tmp_path / "external"
    external.mkdir()
    env = clean_environment({"TMPDIR": str(location), "TEMP": str(external)})
    env.pop("TMP", None)
    output = tmp_path / "output"
    events = _writes_during(
        source,
        lambda: _backend_entry(
            build_python,
            source,
            output,
            kind,
            stock=mode == "stock-control",
            cache=str(location) if mode in {"cached", "stock-control"} else "",
            env=env,
        ),
    )
    suffix = ".whl" if kind == "wheel" else ".tar.gz"
    (artifact,) = output.iterdir()
    assert artifact.name.endswith(suffix)
    assert list(unsafe.iterdir()) == []
    assert list(external.iterdir()) == []
    if mode == "stock-control":
        assert any(
            path.parent == unsafe and path.name.endswith(suffix) and mask & 0x100
            for path, mask in events
        ), events
    else:
        assert events == [], (
            f"transient writes during the real {kind} build: {events!r}"
        )


@pytest.mark.parametrize("kind", ["wheel", "sdist"])
@pytest.mark.parametrize("failure", ["RuntimeError", "KeyboardInterrupt"])
def test_builder_unwind_restores_temp_defaults_and_removes_workspace(
    tmp_path, build_python, kind, failure
):
    source = _source(tmp_path / "source")
    unsafe = source / "unsafe"
    unsafe.mkdir()
    external = tmp_path / "external"
    external.mkdir()
    prior = external / "pre-existing"
    write_bytes(prior, b"not owned by a build")
    project = source / "pyproject.toml"
    write_bytes(project, read_bytes(project) + b"\n[tool.hatch.build.hooks.custom]\n")
    write_bytes(
        source / "hatch_build.py",
        f"""\
import os
import tempfile
from pathlib import Path
from hatchling.builders.hooks.plugin.interface import BuildHookInterface

class CustomBuildHook(BuildHookInterface):
    def initialize(self, version, build_data):
        scratch = Path(tempfile.gettempdir())
        assert scratch.parent == Path({str(external)!r}) and scratch.is_dir()
        assert all(Path(os.environ[key]) == scratch for key in ('TMPDIR', 'TEMP', 'TMP'))
        raise {failure}('controlled build failure')
""".encode(),
    )
    env = clean_environment({"TMPDIR": str(unsafe), "TEMP": str(external)})
    env.pop("TMP", None)
    output = tmp_path / "output"
    assert not _writes_during(
        source,
        lambda: _backend_entry(
            build_python,
            source,
            output,
            kind,
            cache=str(unsafe),
            failure=failure,
            env=env,
        ),
    )
    assert set(external.iterdir()) == {prior}
    assert read_bytes(prior) == b"not owned by a build"


@pytest.mark.parametrize("cleanup_complete", [False, True])
def test_git_launch_error_with_cleanup_failure_is_fatal(
    tmp_path, monkeypatch, cleanup_complete
):
    launch_failure = FailureInfo(
        FileNotFoundError(errno.ENOENT, "missing interpreter", "git"),
        FailureKind.ORDINARY,
        FailurePhase.SETUP,
    )
    release_failure = FailureInfo(
        OSError("cleanup failure"), FailureKind.ORDINARY, FailurePhase.RELEASE
    )

    class FailedLaunch:
        cleanup_status = LifecycleResult(
            cleanup_complete, (launch_failure, release_failure)
        )

        def stream(self, _collect):
            return ProcessResult(
                b"",
                b"",
                None,
                False,
                LifecycleResult(True, (launch_failure,)),
                tuple(dict.fromkeys(ProcessStream, StreamOutcome.PENDING).items()),
            )

    @contextmanager
    def launch(*_args, **_kwargs):
        yield FailedLaunch()

    monkeypatch.setattr(backend.OwnedProcess, "launch", launch)
    with pytest.raises(RuntimeError, match="incomplete Git provenance observation"):
        backend._git("git", tmp_path, {}, "rev-parse")


def test_git_launch_resource_failure_aborts_wheel(tmp_path, build_python):
    git = _checkout(tmp_path / "checkout")
    output = tmp_path / "wheel"
    output.mkdir()
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    script = """\
import errno
import sys
from functools import partial

sys.path.insert(0, 'src')
import _footman_build_backend as backend

launch_error = OSError(errno.EMFILE, 'injected descriptor exhaustion')

def fail_to_launch(argv, **kwargs):
    assert argv[1:] == ['rev-parse', '--show-toplevel']
    raise launch_error

backend.OwnedProcess.launch = partial(backend.OwnedProcess.launch, factory=fail_to_launch)
try:
    backend.build_wheel(sys.argv[1])
except RuntimeError as error:
    assert str(error) == 'incomplete Git provenance observation: rev-parse', error
    assert error.__cause__ is launch_error
else:
    raise AssertionError('wheel build succeeded despite Git launch resource failure')
"""
    _invoke(
        [build_python, "-BP", "-c", script, output],
        git.path,
        clean_environment({"TMPDIR": str(scratch)}),
    )
    assert not list(output.iterdir())
    assert not list(scratch.iterdir())


@pytest.mark.parametrize("git_on_path", ["missing", "missing-interpreter"])
def test_direct_wheel_unknown_when_git_unavailable(tmp_path, build_python, git_on_path):
    git = _checkout(tmp_path / "checkout")
    directory = tmp_path / "bin"
    directory.mkdir()
    if git_on_path == "missing-interpreter":
        executable = directory / "git"
        interpreter = directory / "no-interpreter"
        assert not interpreter.exists()
        write_bytes(executable, f"#!{interpreter}\n".encode(), mode=0o700)
        assert shutil.which("git", path=str(directory)) == str(executable)
    wheel = _backend_entry(
        build_python,
        git.path,
        tmp_path / "wheel",
        "wheel",
        env=clean_environment({"PATH": str(directory)}),
    )
    actual, version = _record(wheel)
    assert actual == {"commit": "unknown", "version": version}
