"""Validated persisted inputs for host resource reconciliation."""

from __future__ import annotations

import json
import logging
import os
import re
import stat
import threading
import time
from contextlib import ExitStack, nullcontext
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from footman.configuration import RESOURCE_OWNER_LABEL, Configuration
from footman.container import ContainerError, ownership_query_argv
from footman.filesystem.descriptors import (
    DescriptorError,
    DirectoryDescriptor,
    OwnedDescriptor,
)
from footman.filesystem.operations import PosixDescriptorOps
from footman.identity import HostIdentity, ResourceOwner
from footman.process import (
    FailureKind,
    FailurePhase,
    OwnedProcess,
    ProcessStream,
    StopContext,
    StreamOutcome,
)
from footman.results import (
    _publish_durably,
    retire_snapshot_owner,
    snapshot_owner_temporary,
)
from footman.snapshot import SnapshotError, reopen_snapshot
from footman.supervision import ContainerCleanup

_NAME = re.compile(r"[0-7][0-9a-hjkmnp-tv-z]{25}")
_ID = re.compile(r"[0-9a-f]{64}")
# Bound Python stack use and the number of simultaneously open directories.
_MAX_RESULTS_DEPTH = 64

type ContainerState = Literal["not_submitted", "creation_pending", "created"]


def _unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate snapshot ownership field")
        result[key] = value
    return result


class _ForeignSnapshotBinding(ValueError):
    """A record names snapshot storage outside this service's authority."""


@dataclass(frozen=True, slots=True)
class SavedOwnership:
    owner: ResourceOwner
    name: str
    device: int
    inode: int
    state: ContainerState
    container_id: str | None

    @classmethod
    def decode(cls, data: bytes, snapshot_root: Path) -> SavedOwnership:
        try:
            value = json.loads(data, object_pairs_hook=_unique_object)
        except RecursionError as error:
            raise ValueError(
                "snapshot ownership JSON nesting exceeds decoder limit"
            ) from error
        if not isinstance(value, dict) or value.keys() != {
            "owner",
            "snapshot_root",
            "snapshot_name",
            "device",
            "inode",
            "container",
        }:
            raise ValueError("invalid snapshot ownership fields")
        recorded_root = value["snapshot_root"]
        if isinstance(recorded_root, str) and recorded_root != str(snapshot_root):
            raise _ForeignSnapshotBinding("invalid snapshot directory binding")
        name = value["snapshot_name"]
        device = value["device"]
        inode = value["inode"]
        owner = value["owner"]
        if (
            not isinstance(recorded_root, str)
            or not isinstance(name, str)
            or _NAME.fullmatch(name) is None
            or type(device) is not int
            or device < 0
            or type(inode) is not int
            or inode <= 0
            or not isinstance(owner, str)
        ):
            raise ValueError("invalid snapshot directory binding")
        container = value["container"]
        if not isinstance(container, dict) or container.keys() != {"state", "id"}:
            raise ValueError("invalid container ownership fields")
        state = container["state"]
        identity = container["id"]
        if state == "created":
            if not isinstance(identity, str) or _ID.fullmatch(identity) is None:
                raise ValueError("created ownership requires a full container ID")
        elif state not in ("not_submitted", "creation_pending") or identity is not None:
            raise ValueError("invalid container ownership state")
        return cls(ResourceOwner.decode(owner), name, device, inode, state, identity)


_LOG = logging.getLogger(__name__)
_TRAVERSAL = threading.Lock()
_LIMIT = 8192


def _remaining(deadline: float) -> float:
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise TimeoutError("reconciliation allowance exhausted")
    return remaining


@dataclass(frozen=True, slots=True)
class _QueryResources:
    snapshot: str
    container: str | None

    def overlaps(self, other: _QueryResources) -> bool:
        return self.snapshot == other.snapshot or (
            self.container is not None and self.container == other.container
        )


_QUERY_STDERR_LIMIT = 1024


class _IDRows:
    """Collect complete Docker ID rows, independently of diagnostic excerpts."""

    def __init__(self, deadline: float) -> None:
        self.deadline = deadline
        self.ids: set[str] = set()
        self.tail = b""
        self.outcome: StreamOutcome | None = None
        self.failure: Exception | None = None
        self.stderr_prefix = bytearray()
        self.stderr_outcome: StreamOutcome | None = None

    def stderr_detail(self) -> str:
        # Stderr observations qualify a rejection; they do not decide whether
        # the stdout listing proves presence or absence.
        detail = ""
        outcome = self.stderr_outcome
        if outcome is StreamOutcome.READ_FAILED or outcome is StreamOutcome.ABORTED:
            detail = f"; stderr did not reach EOF ({outcome.name})"
        if self.stderr_prefix:
            excerpt = ascii(self.stderr_prefix.decode(errors="replace"))
            detail += f"; stderr excerpt (first {_QUERY_STDERR_LIMIT} bytes at most): {excerpt}"
        return detail

    def _row(self, raw: bytes) -> None:
        _remaining(self.deadline)
        row = raw.decode("ascii")
        if _ID.fullmatch(row) is None or row in self.ids:
            raise ContainerError(
                "invalid or ambiguous Docker reconciliation query output"
            )
        self.ids.add(row)

    def chunk(self, stream: ProcessStream, data: bytes) -> None:
        if stream is ProcessStream.STDERR:
            available = _QUERY_STDERR_LIMIT - len(self.stderr_prefix)
            self.stderr_prefix.extend(data[:available])
            return
        if stream is not ProcessStream.STDOUT or self.failure is not None:
            return
        try:
            *rows, self.tail = (self.tail + data).split(b"\n")
            for row in rows:
                self._row(row)
            if len(self.tail) > 64:
                raise ContainerError("invalid Docker reconciliation query row length")
        except (ContainerError, TimeoutError, UnicodeError) as error:
            self.failure = error

    def end(self, stream: ProcessStream, outcome: StreamOutcome) -> None:
        if stream is ProcessStream.STDERR:
            self.stderr_outcome = outcome
        elif stream is ProcessStream.STDOUT:
            self.outcome = outcome
            if outcome is StreamOutcome.EOF and self.tail and self.failure is None:
                try:
                    self._row(self.tail)
                except (ContainerError, TimeoutError, UnicodeError) as error:
                    self.failure = error


class Reconciler:
    """Run one cooperative reconciliation pass under server admission."""

    def __init__(self, config: Configuration, host: HostIdentity) -> None:
        self.config = config
        self.host = host
        self.ops = PosixDescriptorOps()
        self._queries: dict[
            tuple[tuple[str, ...], _QueryResources | None], OwnedProcess
        ] = {}
        self._cleanup: dict[str, ContainerCleanup] = {}

    def _check_queries(
        self, resources: _QueryResources | None, argv: tuple[str, ...] | None = None
    ) -> None:
        for key, previous in tuple(self._queries.items()):
            command, affected = key
            if previous.cleanup_status.complete:
                del self._queries[key]
            elif (
                resources.overlaps(affected)
                if resources is not None and affected is not None
                else resources is affected and argv == command
            ):
                raise ContainerError("associated reconciliation query still settling")

    def _query(
        self, argv: tuple[str, ...], deadline: float, resources: _QueryResources | None
    ) -> set[str]:
        self._check_queries(resources, argv)
        key = (argv, resources)
        remaining = _remaining(deadline)
        grace = remaining / 4
        collector = _IDRows(deadline)
        query = f"Docker reconciliation query {argv[-1]}"
        try:
            with ExitStack() as stack:
                try:
                    owner = stack.enter_context(
                        OwnedProcess.launch(
                            argv,
                            deadline_monotonic=deadline - grace,
                            grace_seconds=grace,
                            capture_limit=0,
                        )
                    )
                except (OSError, RuntimeError) as error:
                    raise ContainerError(
                        f"could not launch {query}: {error}"
                    ) from error
                self._queries[key] = owner
                result = owner.stream(collector.chunk, on_stream_end=collector.end)
        finally:
            registered = self._queries.get(key)
            if registered is not None and registered.cleanup_status.complete:
                del self._queries[key]
        cleanup = owner.cleanup_status
        failures = (*result.lifecycle.failures, *cleanup.failures)
        for failure in failures:
            if failure.kind is FailureKind.INTERRUPTION:
                raise failure.error
        if failures:
            primary = failures[0]
            if (
                primary.phase is FailurePhase.SETUP
                and primary.stream is None
                and result.returncode is None
                and not result.timed_out
                and collector.outcome is None
            ):
                error = primary.error
                raise ContainerError(f"could not launch {query}: {error}") from error
        reasons: list[str] = []
        if result.timed_out:
            reasons.append("timed out")
        if result.returncode is None:
            reasons.append("exit status unavailable")
        elif result.returncode < 0:
            reasons.append(f"terminated by signal {-result.returncode}")
        elif result.returncode != 0:
            reasons.append(f"exit status {result.returncode}")
        if not result.lifecycle.complete:
            reasons.append("process observation incomplete")
        if not cleanup.complete:
            reasons.append("local process cleanup incomplete")
        if collector.outcome is not StreamOutcome.EOF:
            outcome = collector.outcome.name if collector.outcome else "unobserved"
            reasons.append(f"stdout did not reach EOF ({outcome})")
        if failures:
            error = failures[0].error
            detail = "; ".join([str(error), *reasons])
            raise ContainerError(
                f"{query} failed: {detail}{collector.stderr_detail()}"
            ) from error
        if reasons:
            detail = "; ".join(reasons)
            raise ContainerError(f"{query} failed: {detail}{collector.stderr_detail()}")
        failure = collector.failure
        if not isinstance(failure, TimeoutError):
            try:
                _remaining(deadline)
            except TimeoutError as expired:
                failure = expired
        if isinstance(failure, TimeoutError):
            raise TimeoutError(
                f"{query} failed: {failure}{collector.stderr_detail()}"
            ) from failure
        if failure is not None:
            raise ContainerError(
                f"{query} rejected output: {failure}{collector.stderr_detail()}"
            ) from failure
        return collector.ids

    def _listed(
        self,
        filter_value: str,
        deadline: float,
        resources: _QueryResources | None = None,
    ) -> set[str]:
        return self._query(
            (
                "docker",
                "container",
                "ls",
                "--all",
                "--no-trunc",
                "--format",
                "{{.ID}}",
                "--filter",
                filter_value,
            ),
            deadline,
            resources,
        )

    def _read(self, directory: DirectoryDescriptor, deadline: float) -> bytes:
        _remaining(deadline)
        name = "snapshot-owner.json"
        flags = os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC
        fd = self.ops.openat(directory.fd, name, flags)
        with OwnedDescriptor(self.ops, fd, label=name) as owner:
            info = self.ops.fstat(owner.fd)
            if not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid():
                raise ValueError("ownership record is not an owned regular file")
            data = bytearray()
            while len(data) <= _LIMIT:
                _remaining(deadline)
                chunk = self.ops.read(owner.fd, _LIMIT + 1 - len(data))
                if not chunk:
                    break
                data.extend(chunk)
            if len(data) > _LIMIT:
                raise ValueError("snapshot ownership record exceeds size limit")
        return bytes(data)

    def _remove_container(self, identity: str, deadline: float) -> None:
        previous = self._cleanup.get(identity)
        if previous is not None:
            observation = previous.observe()
            if not observation.done or not observation.cleanup_complete:
                raise ContainerError("previous removal still settling")
            del self._cleanup[identity]
        remaining = _remaining(deadline)
        action = ContainerCleanup(identity)
        action.local_reserve = remaining / 8
        self._cleanup[identity] = action
        action.start(
            StopContext("reconciliation", None, deadline - action.local_reserve)
        )
        while True:
            observation = action.observe()
            if observation.done and observation.cleanup_complete:
                del self._cleanup[identity]
                break
            time.sleep(min(0.005, _remaining(deadline)))
        # Absence and successful removal are independent observations. Retain
        # the snapshot on failure; a later pass must query Docker afresh.
        if observation.failures:
            failure = observation.failures[0]
            if failure.kind is FailureKind.ORDINARY:
                raise ContainerError(
                    f"container removal failed: {failure.error}"
                ) from failure.error
            raise failure.error
        _remaining(deadline)
        if not action.confirmed_absent:
            raise ContainerError("reconciliation could not confirm container absence")

    def _record(
        self,
        directory: DirectoryDescriptor,
        deadline: float,
        unattributed: set[str],
        bound: set[str],
    ) -> None:
        binding = self.config.automatic_snapshot_root
        if binding is not None:
            binding.verify_path()
        raw = self._read(directory, deadline)
        saved = SavedOwnership.decode(raw, self.config.snapshot_root)
        bound.add(saved.name)
        if saved.container_id is not None:
            unattributed.discard(saved.container_id)
        if not self.host.is_orphan(saved.owner, active=frozenset()):
            return
        _remaining(deadline)
        snapshot = reopen_snapshot(
            binding or self.config.snapshot_root, saved.name, saved.device, saved.inode
        )
        with snapshot if snapshot is not None else nullcontext():
            self._settle_record(directory, saved, raw, deadline, unattributed)
            if snapshot is not None:
                snapshot.remove(deadline=deadline)
        _remaining(deadline)
        retire_snapshot_owner(directory)

    def _settle_record(
        self,
        directory: DirectoryDescriptor,
        saved: SavedOwnership,
        raw: bytes,
        deadline: float,
        unattributed: set[str],
    ) -> None:
        identity = saved.container_id
        resources = _QueryResources(saved.name, identity)
        self._check_queries(resources)
        if saved.state == "creation_pending":
            matches = self._query(
                ownership_query_argv(saved.owner.encode()), deadline, resources
            )
            if len(matches) != 1:
                raise ContainerError(
                    "snapshot creation is pending without a unique matching container"
                )
            (identity,) = matches
            resources = _QueryResources(saved.name, identity)
            self._check_queries(resources)
            unattributed.discard(identity)
            payload = json.loads(raw)
            payload["container"] = {"state": "created", "id": identity}
            _remaining(deadline)
            _publish_durably(
                directory,
                (json.dumps(payload, sort_keys=True) + "\n").encode(),
                temporary=snapshot_owner_temporary(),
                destination="snapshot-owner.json",
                label="recovered snapshot owner publication",
                ops=self.ops,
            )
        else:
            _remaining(deadline)
            name = "snapshot-owner.json"
            fd = self.ops.openat(
                directory.fd,
                name,
                os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC,
            )
            with OwnedDescriptor(self.ops, fd, label=name) as owner:
                info = self.ops.fstat(owner.fd)
                if (
                    not stat.S_ISREG(info.st_mode)
                    or info.st_uid != os.geteuid()
                    or self.ops.read(owner.fd, _LIMIT + 1) != raw
                ):
                    raise ValueError("ownership record changed during recovery")
                _remaining(deadline)
                os.fsync(owner.fd)
            _remaining(deadline)
            os.fsync(directory.fd)
        if saved.state == "not_submitted":
            return
        assert identity is not None
        previous = self._cleanup.get(identity)
        if previous is not None:
            observation = previous.observe()
            if not observation.done or not observation.cleanup_complete:
                raise ContainerError("associated removal still settling")
            del self._cleanup[identity]
        present = self._listed(f"id={identity}", deadline, resources)
        if not present:
            return
        if present != {identity} or self._listed(
            f"label={RESOURCE_OWNER_LABEL}={saved.owner.encode()}", deadline, resources
        ) != {identity}:
            raise ContainerError("saved container identity or label does not match")
        self._remove_container(identity, deadline)

    def _walk(
        self,
        directory: DirectoryDescriptor,
        path: Path,
        deadline: float,
        unattributed: set[str],
        bound: set[str],
        depth: int = 0,
    ) -> None:
        _remaining(deadline)
        names = directory.list_names()
        _remaining(deadline)
        record_name = "snapshot-owner.json"
        record_is_directory = False
        if record_name in names:
            try:
                record_is_directory = stat.S_ISDIR(
                    directory.stat_child(record_name).st_mode
                )
                if not record_is_directory:
                    self._record(directory, deadline, unattributed, bound)
            except (
                OSError,
                ValueError,
                ContainerError,
                DescriptorError,
                SnapshotError,
            ) as error:
                if (
                    isinstance(error, _ForeignSnapshotBinding)
                    and self.config.automatic_snapshot_root is not None
                ):
                    # Only report the record location from the validated results
                    # walk; never follow or endorse the root inside the record.
                    _LOG.warning(
                        "snapshot reconciliation retained foreign ownership record at %s: %s",
                        path / record_name,
                        error,
                    )
                else:
                    _LOG.warning(
                        "snapshot reconciliation retained resources: %s", error
                    )
        for name in names:
            _remaining(deadline)
            if name == record_name and not record_is_directory:
                continue  # The record may have been retired since listing.
            try:
                if not stat.S_ISDIR(directory.stat_child(name).st_mode):
                    continue
                if depth == _MAX_RESULTS_DEPTH:
                    _LOG.warning(
                        "reconciliation retained results subtree %r: directory depth limit exceeded",
                        name,
                    )
                    continue
                _remaining(deadline)
                child = directory.open_directory(name)
            except (FileNotFoundError, DescriptorError) as error:
                if isinstance(error, DescriptorError) and (
                    error.stage != "open-descriptor"
                    or not isinstance(error.cause, FileNotFoundError)
                ):
                    raise
                _LOG.warning(
                    "reconciliation skipped vanished results entry %r: %s", name, error
                )
                continue
            with child:
                self._walk(child, path / name, deadline, unattributed, bound, depth + 1)

    def _report_unbound_snapshots(self, bound: set[str], deadline: float) -> None:
        _remaining(deadline)
        binding = self.config.automatic_snapshot_root
        try:
            root = (
                binding.open(self.ops)
                if binding is not None
                else DirectoryDescriptor.open_secure_path(
                    self.ops, self.config.snapshot_root
                )
            )
        except DescriptorError as error:
            if error.stage == "open-descriptor" and isinstance(
                error.cause, FileNotFoundError
            ):
                return
            raise
        with root:
            for name in root.list_names():
                _remaining(deadline)
                if name not in bound and _NAME.fullmatch(name):
                    _LOG.warning(
                        "reconciliation preserved snapshot without a matched ownership record: %s",
                        name,
                    )

    @property
    def cleanup_settled(self) -> bool:
        """Observe retained local owners without restarting or waiting on them."""
        return all(
            owner.cleanup_status.complete for owner in self._queries.values()
        ) and all(action.cleanup_settled for action in self._cleanup.values())

    def report_unsettled(self) -> None:
        """Report retained owners at shutdown without restarting their work."""
        for (argv, resources), owner in tuple(self._queries.items()):
            if not owner.cleanup_status.complete:
                _LOG.warning(
                    "reconciliation query cleanup remains unsettled at shutdown: %r (%r)",
                    argv,
                    resources,
                )
        for identity, action in tuple(self._cleanup.items()):
            observation = action.observe()
            if not observation.done or not observation.cleanup_complete:
                _LOG.warning(
                    "reconciliation removal remains unsettled at shutdown: %s", identity
                )

    def run(self) -> None:
        deadline = time.monotonic() + 5
        unattributed: set[str] = set()
        binding = self.config.automatic_snapshot_root
        try:
            if binding is not None:
                binding.verify_path()
            unattributed = self._listed(f"label={RESOURCE_OWNER_LABEL}", deadline)
            if not _TRAVERSAL.acquire(timeout=_remaining(deadline)):
                raise TimeoutError("results traversal mutex deadline exceeded")
            try:
                _remaining(deadline)
                if binding is not None:
                    binding.verify_path()
                bound: set[str] = set()
                try:
                    root = DirectoryDescriptor.open_secure_path(
                        self.ops, self.config.output_root
                    )
                except DescriptorError as error:
                    if error.stage != "open-descriptor" or not isinstance(
                        error.cause, FileNotFoundError
                    ):
                        raise
                else:
                    with root:
                        self._walk(
                            root, self.config.output_root, deadline, unattributed, bound
                        )
                self._report_unbound_snapshots(bound, deadline)
            finally:
                _TRAVERSAL.release()
            _remaining(deadline)
        except (
            OSError,
            ValueError,
            ContainerError,
            DescriptorError,
            SnapshotError,
        ) as error:
            _LOG.warning("reconciliation failed: %s", error)
        if unattributed:
            _LOG.warning(
                "reconciliation preserved labeled containers without a matched ownership record: %s",
                ", ".join(sorted(unattributed)),
            )
