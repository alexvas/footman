"""Footman's PEP 517 adapter for the pinned Hatchling build environment."""

from __future__ import annotations

import errno
import json
import os
import re
import shutil
import stat
import tempfile
from collections.abc import Iterator
from contextlib import closing, contextmanager
from functools import partial
from importlib import import_module
from pathlib import Path
from threading import Lock

from footman._build_record import RECORD_LIMIT, parse_source_record
from footman.filesystem.cleanup import CleanupFailures
from footman.filesystem.descriptors import OwnedDescriptor
from footman.filesystem.operations import PosixDescriptorOps
from footman.process import (
    FailureKind,
    FailurePhase,
    OwnedProcess,
    ProcessStream,
    StreamOutcome,
)

_CARRIER = "_footman_build_source.json"
_WHEEL_RECORD = "footman/build-info.json"
_OPS = PosixDescriptorOps()
_TEMP_KEYS = ("TMPDIR", "TEMP", "TMP")
_TEMP_SCOPE = Lock()
_REPOSITORY_SELECTORS = frozenset(
    {
        "GIT_DIR",
        "GIT_WORK_TREE",
        "GIT_COMMON_DIR",
        "GIT_INDEX_FILE",
        "GIT_OBJECT_DIRECTORY",
        "GIT_ALTERNATE_OBJECT_DIRECTORIES",
        "GIT_IMPLICIT_WORK_TREE",
        "GIT_PREFIX",
        "GIT_GRAFT_FILE",
        "GIT_SHALLOW_FILE",
        "GIT_REPLACE_REF_BASE",
        "GIT_CEILING_DIRECTORIES",
        "GIT_DISCOVERY_ACROSS_FILESYSTEM",
    }
)


def __getattr__(name: str):
    # Keep editable and metadata/dependency hooks exactly as Hatchling exposes
    # them, including pip's optional-metadata-hook detection.
    if (
        name.startswith(("get_requires_for_build_", "prepare_metadata_for_build_"))
        or name == "build_editable"
    ):
        return getattr(import_module("hatchling.build"), name)
    raise AttributeError(name)


def _available_temp_root(source: Path) -> Path:
    # tempfile's default discovery can write a probe before returning a path.
    candidates = [os.environ[key] for key in _TEMP_KEYS if os.environ.get(key)]
    candidates.extend(("/tmp", "/var/tmp", "/usr/tmp"))
    for candidate in candidates:
        try:
            parent = Path(candidate).resolve(strict=True)
            if not parent.is_relative_to(source) and parent.is_dir():
                return Path(tempfile.mkdtemp(prefix="footman-build-", dir=parent))
        except OSError:
            continue
    raise OSError("no usable temporary directory outside the Footman source tree")


def _restore_environment(key: str, value: str | None) -> None:
    if value is None:
        os.environ.pop(key, None)
    else:
        os.environ[key] = value


@contextmanager
def _workspace(source: Path) -> Iterator[Path]:
    with _TEMP_SCOPE:
        previous = {key: os.environ.get(key) for key in _TEMP_KEYS}
        cache = tempfile.tempdir
        primary = None
        scratch = _available_temp_root(source)
        try:
            tempfile.tempdir = str(scratch)
            for key in _TEMP_KEYS:
                os.environ[key] = str(scratch)
            yield scratch
        except BaseException as error:
            primary = error
            raise
        finally:
            failures = CleanupFailures(primary)
            tempfile.tempdir = cache
            for key, value in previous.items():
                failures.run(
                    partial(_restore_environment, key, value), ordinary=(OSError,)
                )
            failures.run(lambda: shutil.rmtree(scratch), ordinary=(OSError,))
            if error := failures.complete():
                raise error


def _git(
    executable: str,
    root: Path,
    environment: dict[str, str],
    *args: str,
    limit: int = 0,
) -> bytes | bool | None:
    stdout = bytearray()
    nonempty = False
    overflow = False

    def collect(stream: ProcessStream, data: bytes) -> None:
        nonlocal nonempty, overflow
        if stream is ProcessStream.STDOUT and data:
            nonempty = True
            if limit:
                if len(stdout) + len(data) > limit:
                    overflow = True
                elif not overflow:
                    stdout.extend(data)

    with OwnedProcess.launch(
        [executable, *args],
        deadline_seconds=30,
        capture_limit=0,
        popen_kwargs={"cwd": root, "env": environment},
    ) as owner:
        result = owner.stream(collect)
    cleanup = owner.cleanup_status
    failures = result.lifecycle.failures
    outcomes = dict(result.stream_outcomes)
    # Only demote an exec error indicating Git is unavailable (including a
    # missing shebang interpreter), not a cwd, pipe or other launch failure.
    # The exec error must be the sole failure after collection and cleanup settle.
    if (
        not result.timed_out
        and result.lifecycle.complete
        and cleanup == result.lifecycle
        and result.returncode is None
        and outcomes == dict.fromkeys(ProcessStream, StreamOutcome.PENDING)
        and len(failures) == 1
    ):
        (failure,) = failures
        if (
            failure.kind is FailureKind.ORDINARY
            and failure.phase is FailurePhase.SETUP
            and failure.stream is None
            and isinstance(failure.error, OSError)
            and failure.error.filename == executable
            and failure.error.errno
            in {errno.ENOENT, errno.ENOTDIR, errno.EACCES, errno.ENOEXEC}
        ):
            return None
    if (
        result.timed_out
        or not result.lifecycle.complete
        or not cleanup.complete
        or failures
        or cleanup.failures
        or outcomes != dict.fromkeys(ProcessStream, StreamOutcome.EOF)
        or result.returncode is None
        or result.returncode < 0
    ):
        cause = failures[0].error if failures else None
        raise RuntimeError(
            f"incomplete Git provenance observation: {args[0]}"
        ) from cause
    if result.returncode or overflow:
        return None
    return bytes(stdout) if limit else nonempty


def _checkout_fields(root: Path) -> dict[str, str]:
    unknown = {"commit": "unknown"}
    executable = shutil.which("git")
    if executable is None:
        return unknown
    env = {
        key: value
        for key, value in os.environ.items()
        if key not in _REPOSITORY_SELECTORS
    }
    env.update(GIT_OPTIONAL_LOCKS="0", GIT_NO_REPLACE_OBJECTS="1")
    top_level = _git(executable, root, env, "rev-parse", "--show-toplevel", limit=16384)
    if top_level != os.fsencode(root) + b"\n":
        return unknown
    object_format = _git(
        executable, root, env, "rev-parse", "--show-object-format", limit=16
    )
    pattern = {b"sha1\n": rb"[0-9a-f]{40}\n", b"sha256\n": rb"[0-9a-f]{64}\n"}.get(
        object_format
    )
    if pattern is None:
        return unknown
    commit = _git(
        executable, root, env, "rev-parse", "--verify", "HEAD^{commit}", limit=65
    )
    if not isinstance(commit, bytes) or re.fullmatch(pattern, commit) is None:
        return unknown
    dirty = _git(
        executable,
        root,
        env,
        "status",
        "--porcelain=v1",
        "-z",
        "--untracked-files=all",
        "--ignore-submodules=none",
    )
    if dirty is None:
        return unknown
    fields = {"commit": commit[:-1].decode("ascii")}
    if dirty:
        fields["source"] = "working-tree"
    return fields


def _read_carrier(root: Path) -> bytes | None:
    path = str(root / _CARRIER)
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    label = "Footman sdist source record"
    read_failure = None
    primary = None
    try:
        fd = _OPS.openat(None, path, flags)
    except OSError as error:
        # Missing, inaccessible and rejected special entries are unavailable
        # input. Resource failures are not evidence about the carrier.
        if error.errno in {
            errno.ENOENT,
            errno.ENOTDIR,
            errno.EACCES,
            errno.EPERM,
            errno.ELOOP,
            errno.ENXIO,
            errno.ENODEV,
        }:
            return None
        raise
    owner = OwnedDescriptor(_OPS, fd, label=label)
    try:
        if not stat.S_ISREG(_OPS.fstat(owner.fd).st_mode):
            return None
        payload = bytearray()
        while len(payload) <= RECORD_LIMIT:
            chunk = _OPS.read(owner.fd, RECORD_LIMIT + 1 - len(payload))
            if not chunk:
                return bytes(payload)
            payload.extend(chunk)
        return None
    except OSError as error:
        read_failure = error
        return None
    except BaseException as error:
        primary = error
        raise
    finally:
        # An unreadable input permits fallback only after its owner is settled.
        failures = CleanupFailures(primary if primary is not None else read_failure)
        failures.run(owner.close, ordinary=(OSError,))
        if close_failure := failures.complete():
            raise close_failure
        if read_failure is not None and failures.ordinary_failures:
            raise read_failure


def _source_fields(root: Path) -> dict[str, str]:
    try:
        (root / ".git").lstat()
    except FileNotFoundError:
        payload = _read_carrier(root)
        if payload is not None and (record := parse_source_record(payload)) is not None:
            return record
        return {"commit": "unknown"}
    except OSError:
        return {"commit": "unknown"}
    # A linked worktree has a .git file. Refusal here is unavailable checkout
    # evidence, not permission to borrow an archive record or an enclosing HEAD.
    return _checkout_fields(root)


def _write_record(path: Path, record: dict[str, str]) -> None:
    payload = memoryview((json.dumps(record, sort_keys=True) + "\n").encode("utf-8"))
    label = "Footman wheel build record"
    fd = _OPS.openat(None, str(path), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    with OwnedDescriptor(_OPS, fd, label=label) as owner:
        while payload:
            count = _OPS.write(owner.fd, payload)
            if count <= 0:
                raise OSError("writing the build record made no progress")
            payload = payload[count:]


def _build(directory: str, *, wheel: bool) -> str:
    root = Path.cwd().resolve()
    with _workspace(root) as scratch:
        fields = _source_fields(root)
        if wheel:
            builder = import_module("hatchling.builders.wheel").WheelBuilder(str(root))
            fields["version"] = builder.metadata.version
            destination = _WHEEL_RECORD
        else:
            builder = import_module("hatchling.builders.sdist").SdistBuilder(str(root))
            destination = _CARRIER
        record = scratch / Path(destination).name
        _write_record(record, fields)
        config = builder.config
        forced = config.target_config.get(
            "force-include", config.build_config.get("force-include", {})
        )
        config.target_config["force-include"] = forced | {str(record): destination}
        with closing(
            builder.build(directory=directory, versions=["standard"])
        ) as artifacts:
            return os.path.basename(next(artifacts))


def build_wheel(
    wheel_directory: str,
    config_settings: dict[str, object] | None = None,
    metadata_directory: str | None = None,
) -> str:
    return _build(wheel_directory, wheel=True)


def build_sdist(
    sdist_directory: str, config_settings: dict[str, object] | None = None
) -> str:
    return _build(sdist_directory, wheel=False)
