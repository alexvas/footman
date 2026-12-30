"""Literal dedicated-container execution; no Docker policy in the owners.

This adapter retains observations and the same local process owners. Container
removal/snapshot deletion and durable result publication belong to the run
supervisor, not this execution boundary. It exposes no public CLI.
"""

from __future__ import annotations

import base64
import re
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from footman.configuration import (
    MAX_DOCKER_ID,
    RESOURCE_OWNER_LABEL,
    Configuration,
    is_explicit_numeric_root,
)
from footman.filesystem.cleanup import CleanupFailures
from footman.process import (
    FailureInfo,
    FailureKind,
    FailurePhase,
    LifecycleResult,
    OwnedProcess,
    ProcessResult,
    ProcessStream,
    StdinStateError,
    StdinWriteError,
    StopPolicy,
    StopStage,
    StreamOutcome,
)
from footman.snapshot import ArchiveProducer, SnapshotReservation

_PREFIX_LIMIT = 4096
_CONTAINER_ID = re.compile(rb"[0-9A-Fa-f]{64}")
_IMAGE_ID = re.compile(rb"sha256:[0-9A-Fa-f]{64}")
_EXEC_ID = re.compile(rb"[0-9]+")
INSPECT_FORMAT = "{{.Id}}|{{.State.Status}}|{{.Image}}"
type ChunkSink = Callable[[ProcessStream, bytes], None]


class ContainerError(Exception):
    """Dispatch failed; retained adapter state supplies reconciliation identity."""


class _CopyFailure(ContainerError):
    def __init__(self, stage: str, error: Exception) -> None:
        super().__init__(stage)
        self.error = error

    def __str__(self) -> str:
        error = self.error
        detail = error.cause if isinstance(error, StdinWriteError) else error
        return f"cp {self.args[0]} failed: {detail}"


class _CopyTransfer:
    """One producer and its release path, observable after result publication."""

    def __init__(self, produce: Callable[[_CopyTransfer], None]) -> None:
        self._produce = produce
        self._claim = threading.Lock()
        self._started = threading.Event()
        self._ready_or_settled = threading.Event()
        self._delivery = threading.Event()
        self._settled = threading.Event()
        self._authorized = False
        self._owner: OwnedProcess | None = None
        self.failure: BaseException | None = None
        self._thread = threading.Thread(
            target=self._work, name="footman-snapshot-copy", daemon=True
        )

    def start(self) -> None:
        if not self._claim.acquire(blocking=False):
            raise RuntimeError("snapshot transfer already attempted")
        try:
            self._thread.start()
            self._authorized = True
        except BaseException as error:
            # Even if start was interrupted after the OS created the thread,
            # its gated entry cannot acquire a source or start writing.
            self._authorized = False
            self.failure = error
            self._settled.set()
            raise
        finally:
            self._started.set()

    def _work(self) -> None:
        self._started.wait()
        if not self._authorized:
            return
        try:
            self._produce(self)
        except BaseException as error:  # noqa: BLE001 - publish producer failure after its owner releases
            self.failure = error
        finally:
            self._settled.set()
            self._ready_or_settled.set()

    def await_delivery(self, remaining: Callable[[], float]) -> OwnedProcess | None:
        timeout = remaining()
        self._ready_or_settled.set()
        delivered_or_cancelled = self._delivery.wait(timeout)
        if not delivered_or_cancelled or self._owner is not None:
            remaining()
        return self._owner

    def wait_ready(self, timeout: float) -> bool:
        return self._ready_or_settled.wait(timeout)

    def authorize_delivery(self, owner: OwnedProcess) -> None:
        self._owner = owner
        self._delivery.set()

    def cancel_pending_delivery(self) -> None:
        self._delivery.set()

    def wait(self, timeout: float) -> bool:
        return self._settled.wait(timeout)

    @property
    def cleanup_status(self) -> LifecycleResult:
        if not self._settled.is_set():
            return LifecycleResult(False)
        error = self.failure
        if error is None:
            return LifecycleResult(True)
        kind = (
            FailureKind.ORDINARY
            if isinstance(error, ContainerError)
            else FailureKind.UNEXPECTED
            if isinstance(error, Exception)
            else FailureKind.INTERRUPTION
        )
        return LifecycleResult(True, (FailureInfo(error, kind, FailurePhase.ACTION),))


@dataclass
class StreamSummary:
    observed_bytes: int = 0
    prefix: bytearray = field(default_factory=bytearray, repr=False)
    outcome: StreamOutcome = StreamOutcome.PENDING

    @property
    def excerpt_base64(self) -> str:
        return base64.b64encode(self.prefix).decode("ascii")

    @property
    def retained_bytes(self) -> int:
        return len(self.prefix)

    @property
    def truncated(self) -> bool:
        return self.observed_bytes > _PREFIX_LIMIT


class InfrastructureCollector:
    """Leading raw bytes, independent of generic tails and protocol parsing."""

    def __init__(self) -> None:
        self.summaries = {stream: StreamSummary() for stream in ProcessStream}
        self.failure: Exception | None = None

    def _retain(self, summary: StreamSummary, data: bytes) -> None:
        summary.prefix.extend(data[: max(0, _PREFIX_LIMIT - len(summary.prefix))])

    def chunk(self, stream: ProcessStream, data: bytes) -> None:
        summary = self.summaries[stream]
        summary.observed_bytes += len(data)
        if self.failure is None:
            try:
                self._retain(summary, data)
            except Exception as error:  # noqa: BLE001 - retain collector defects outside diagnostic-only callbacks
                # Ordinary process callbacks are diagnostic-only. This explicit
                # domain failure remains authoritative even after a zero exit.
                self.failure = error

    def end(self, stream: ProcessStream, outcome: StreamOutcome) -> None:
        self.summaries[stream].outcome = outcome

    def finish(self, result: ProcessResult) -> None:
        for stream, outcome in result.stream_outcomes:
            self.end(stream, outcome)


class _Record:
    """Bounded parser state, separate from excerpts; track the entire record."""

    def __init__(self) -> None:
        self.prefix = bytearray()
        self.size = 0
        self.newlines = 0
        self.last_newline = -1

    def feed(self, data: bytes) -> None:
        self.prefix.extend(data[: max(0, 256 - len(self.prefix))])
        self.newlines += data.count(b"\n")
        if b"\n" in data:
            self.last_newline = self.size + data.rfind(b"\n")
        self.size += len(data)

    def record(self) -> bytes:
        if self.newlines and (self.newlines != 1 or self.last_newline != self.size - 1):
            raise ContainerError("expected one record with at most one trailing LF")
        return (
            bytes(self.prefix).removesuffix(b"\n")
            if self.size <= 256
            else bytes(self.prefix)
        )

    def container_id(self, *, operation: str = "startup") -> str:
        message = f"{operation} stdout must contain only one full container ID"
        try:
            record = self.record()
        except ContainerError as error:
            raise ContainerError(message) from error
        if self.size not in (64, 65) or _CONTAINER_ID.fullmatch(record) is None:
            raise ContainerError(message)
        return record.decode("ascii")

    def effective_id(self) -> int:
        message = f"expected one ASCII decimal ID in range 0–{MAX_DOCKER_ID}"
        try:
            record = self.record()
        except ContainerError as error:
            raise ContainerError(message) from error
        if self.size > len(self.prefix) or _EXEC_ID.fullmatch(record) is None:
            raise ContainerError(message)
        value = int(record)
        if value > MAX_DOCKER_ID:
            raise ContainerError(message)
        return value


@dataclass
class InfrastructureOperation:
    name: str
    argv: tuple[str, ...] = ()
    started_at: str | None = None
    ended_at: str | None = None
    result: ProcessResult | None = None
    collector: InfrastructureCollector = field(default_factory=InfrastructureCollector)
    diagnostics: list[str] = field(default_factory=list)
    failure: BaseException | None = None
    # An interrupted collection may never return a ProcessResult. Preserve
    # only the status/lifecycle already observed by the same owner, if any.
    observed_returncode: int | None = None
    observed_lifecycle: LifecycleResult | None = None


def owned_launch_argv(config: Configuration, resource_owner: str) -> tuple[str, ...]:
    template = config.container_start_argv
    delimiter = template.index("--", 4)
    return (
        *template[:delimiter],
        f"--label={RESOURCE_OWNER_LABEL}={resource_owner}",
        "--",
        config.image_id,
        *template[delimiter + 2 :],
    )


def ownership_query_argv(resource_owner: str) -> tuple[str, ...]:
    return (
        "docker",
        "container",
        "ls",
        "--all",
        "--no-trunc",
        "--format",
        "{{.ID}}",
        "--filter",
        f"label={RESOURCE_OWNER_LABEL}={resource_owner}",
    )


def _timestamp() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds")


class ContainerExecution:
    """One attempt, retained identity and once-collected local child owners.

    Callers supply separate startup/command sinks; no persistence or aggregate
    success claim is made here. The Phase 6 supervisor consumes retained owners
    and known container identity on every terminal path.
    """

    def __init__(
        self,
        config: Configuration,
        snapshot: SnapshotReservation,
        *,
        launch: Callable[..., Any] = OwnedProcess.launch,
    ) -> None:
        self.config = config
        self._numeric_root = is_explicit_numeric_root(config.user)
        self.snapshot = snapshot
        self._launch = launch
        self.processes: list[OwnedProcess] = []
        self._copy_transfer: _CopyTransfer | None = None
        self.container_id: str | None = None
        self.observed_image_id: str | None = None
        self.startup_result: ProcessResult | None = None
        self.startup_operation = InfrastructureOperation("startup")
        self.command_result: ProcessResult | None = None
        self.command_operation = InfrastructureOperation("command")
        self.observer: Callable[[], None] | None = None
        self.resource_owner: str | None = None
        self.before_submission: Callable[[], None] | None = None
        self.startup_submission_attempted = False
        self.after_verification: Callable[[str], None] | None = None
        self.deadline_expired = False
        self.startup_argv: tuple[str, ...] = ()
        self.command_argv: tuple[str, ...] = ()
        self.infrastructure_operations = [
            InfrastructureOperation(name) for name in ("inspect", "mkdir", "cp")
        ]
        self._claim = threading.Lock()
        self._started = False
        self._deadline = time.monotonic() + config.timeout_seconds
        # Reserve half of the ONE configured allowance for domain cleanup.
        # The managed path may add one ownership-verification child.
        self.cleanup_allowance_reserved = config.cleanup_grace_seconds / 2
        self.failure: BaseException | None = None
        self.command_cleanup_action: Any = None

    @property
    def local_grace_seconds(self) -> float:
        helpers = 6 if self.resource_owner is not None else 5
        # A probe-required identity can add up to three helpers. Allocate
        # their local releases within the original reserve, not in addition.
        return self.cleanup_allowance_reserved / (
            helpers if self._numeric_root else helpers + 3
        )

    @property
    def cleanup_status(self) -> tuple[LifecycleResult, ...]:
        processes = tuple(owner.cleanup_status for owner in self.processes)
        transfer = self._copy_transfer
        return processes if transfer is None else (*processes, transfer.cleanup_status)

    def _remaining(self, operation_name: str) -> float:
        remaining = self._deadline - time.monotonic()
        if remaining <= 0:
            self.deadline_expired = True
            raise ContainerError(
                f"{operation_name}: container execution deadline exhausted"
            )
        return remaining

    def _feed_copy(self, transfer: _CopyTransfer, produce: ArchiveProducer) -> None:
        owner: OwnedProcess | None = None

        def remaining() -> float:
            return self._remaining("cp archive")

        def check_deadline() -> None:
            remaining()

        def authorize() -> Callable[[bytes], None] | None:
            nonlocal owner
            owner = transfer.await_delivery(remaining)
            if owner is None:
                return None
            pipe = owner

            def deliver(data: bytes) -> None:
                try:
                    pipe.write_stdin(
                        data, timeout_seconds=self._remaining("cp delivery")
                    )
                except (
                    ContainerError,
                    StdinWriteError,
                    StdinStateError,
                    OSError,
                ) as error:
                    raise _CopyFailure("stdin delivery", error) from error

            return deliver

        def eof() -> None:
            if owner is not None:
                owner.close_stdin(timeout_seconds=self._remaining("cp EOF"))

        try:
            produce(authorize, check_deadline)
        except BaseException as error:
            failures = CleanupFailures(error)
            failures.run(eof, ordinary=(ContainerError, StdinStateError, OSError))
            failures.complete()
            if isinstance(error, Exception) and not isinstance(error, _CopyFailure):
                raise _CopyFailure("archive production", error) from error
            raise
        try:
            eof()
        except (ContainerError, StdinStateError, OSError) as error:
            raise _CopyFailure("stdin delivery (EOF)", error) from error

    def _run(
        self,
        argv: tuple[str, ...],
        *,
        sink: ChunkSink | None = None,
        parser: _Record | None = None,
        operation: InfrastructureOperation | None = None,
        configured_command: bool = False,
        preparation_check: Callable[[], None] | None = None,
        copy_archive: ArchiveProducer | None = None,
        on_stream_end: Callable[[ProcessStream, StreamOutcome], None] | None = None,
    ) -> ProcessResult:
        collector = operation.collector if operation else InfrastructureCollector()
        operation_name = operation.name if operation is not None else "Docker helper"
        sink_failure: Exception | None = None
        if operation is not None:
            operation.argv = argv

        def chunk(stream: ProcessStream, data: bytes) -> None:
            nonlocal sink_failure
            collector.chunk(stream, data)
            # Protocol attribution must continue after an independent sink
            # failure. Parser state never comes from an excerpt or raw tail.
            try:
                if parser is not None and stream is ProcessStream.STDOUT:
                    parser.feed(data)
            except Exception as error:  # noqa: BLE001 - retain parser failures while continuing stream collection
                if sink_failure is None:
                    sink_failure = error
            if sink_failure is not None:
                return
            try:
                if sink is not None:
                    sink(stream, data)
            except Exception as error:  # noqa: BLE001 - retain arbitrary sink failure outside the callback
                sink_failure = error

        def end(stream: ProcessStream, outcome: StreamOutcome) -> None:
            nonlocal sink_failure
            collector.end(stream, outcome)
            try:
                if on_stream_end is not None:
                    on_stream_end(stream, outcome)
            except Exception as error:  # noqa: BLE001 - retain terminal callback failure for the operation
                if sink_failure is None:
                    sink_failure = error

        def validate(result: ProcessResult) -> None:
            reasons: list[str] = []
            if result.timed_out:
                reasons.append("timed out")
            if not result.lifecycle.complete:
                reasons.append("process observation incomplete")
            for stream in ProcessStream:
                outcome = collector.summaries[stream].outcome
                if outcome is not StreamOutcome.EOF:
                    state = outcome.name if outcome else "unobserved"
                    reasons.append(f"{stream.name.lower()} did not reach EOF ({state})")
            incomplete = (
                ContainerError(
                    f"{operation_name}: local child or stream observation incomplete: {'; '.join(reasons)}"
                )
                if reasons
                else None
            )
            primary = sink_failure or collector.failure
            if preparation_check is not None and primary is None:
                assert operation is not None
                # Attribute a known unsuccessful exit or invalid complete
                # probe before processing ordinary release failures.
                if result.returncode not in (None, 0) and not result.timed_out:
                    primary = ContainerError(
                        f"{operation_name} failed: return code {result.returncode}"
                    )
                elif incomplete is not None:
                    primary = incomplete
                elif result.returncode is None:
                    primary = ContainerError(
                        f"{operation_name}: exit status unavailable"
                    )
                else:
                    try:
                        preparation_check()
                    except ContainerError as error:
                        primary = error
                if isinstance(primary, ContainerError) and primary is not incomplete:
                    operation.diagnostics.append(str(primary))
            failures = CleanupFailures(primary)

            def report(
                error: BaseException, ordinary: tuple[type[Exception], ...]
            ) -> None:
                def propagate() -> None:
                    raise error

                failures.run(propagate, ordinary=ordinary)

            for info in result.lifecycle.failures:
                report(
                    info.error,
                    (Exception,) if info.kind is FailureKind.ORDINARY else (),
                )
            if incomplete is not None and incomplete is not primary:
                report(incomplete, (ContainerError,))
            selected = failures.complete()
            if selected is not None:
                raise selected
            if primary is not None:
                raise primary

        transfer = None
        owner = None
        try:
            remaining = self._remaining(operation_name)
            if operation is not None:
                operation.started_at = _timestamp()
            if copy_archive is not None:
                transfer = _CopyTransfer(
                    lambda worker: self._feed_copy(worker, copy_archive)
                )
                self._copy_transfer = transfer
                transfer.start()
                if not transfer.wait_ready(self._remaining("cp source verification")):
                    self.deadline_expired = True
                    raise ContainerError(
                        "cp: source verification remained incomplete at the execution deadline"
                    )
                if transfer.failure is not None:
                    raise transfer.failure
            action = self.command_cleanup_action if configured_command else None
            grace = self.local_grace_seconds
            policy = StopPolicy((), grace)
            total = grace
            if action is not None:
                action.identity = self.container_id
                policy = StopPolicy(
                    (
                        StopStage(
                            self.cleanup_allowance_reserved,
                            action=action,
                            run_on_normal=True,
                            local_stop_before=True,
                        ),
                    ),
                    grace,
                )
                total = self.cleanup_allowance_reserved + grace
            if operation is self.startup_operation:
                # An acquisition exception cannot in general prove that the
                # child never ran. Only failures before this boundary can.
                self.startup_submission_attempted = True
            deadline = (
                {"deadline_monotonic": self._deadline}
                if copy_archive is not None or preparation_check is not None
                else {"deadline_seconds": remaining}
            )
            if transfer is not None:
                self._remaining("cp launch")
            if preparation_check is not None:
                assert operation is not None
                self._remaining(operation_name)
                self.infrastructure_operations.append(operation)
            with self._launch(
                argv,
                **deadline,
                grace_seconds=total,
                stop_policy=policy,
                capture_limit=0,
                stdin_mode="pipe" if copy_archive else "closed",
            ) as owner:
                self.processes.append(owner)
                if transfer is not None:
                    self._remaining("cp delivery handoff")
                    transfer.authorize_delivery(owner)
                result = owner.stream(chunk, on_stream_end=end)
                if preparation_check is not None:
                    assert operation is not None
                    operation.result = result
                    collector.finish(result)
                    validate(result)
                    return result
                if transfer is not None:
                    assert operation is not None
                    operation.result = result
                    collector.finish(result)
                    if not transfer.wait(max(0, self._deadline - time.monotonic())):
                        self.deadline_expired = True
                        raise ContainerError(
                            "cp: archive production or stdin delivery remained incomplete at the execution deadline"
                        )
                    if transfer.failure is not None:
                        raise transfer.failure
                if configured_command:
                    # An observation, not a success claim: retain before owner
                    # exit or any sink/collector/lifecycle failure can raise.
                    self.command_result = result
            collector.finish(result)
            if operation is not None:
                operation.result = result
            if operation is self.startup_operation:
                self.startup_result = result
            validate(result)
            return result
        except BaseException as error:
            if operation is not None:
                operation.failure = error
                if (
                    preparation_check is not None
                    and operation.result is None
                    and owner is not None
                ):
                    operation.observed_returncode = owner.returncode
                    operation.observed_lifecycle = owner.cleanup_status
            raise
        finally:
            if transfer is not None:
                transfer.cancel_pending_delivery()
            if operation is not None and operation.started_at is not None:
                operation.ended_at = _timestamp()

    def _inspect(self, operation: InfrastructureOperation, identity: str) -> None:
        parser = _Record()
        result = self._run(
            ("docker", "container", "inspect", "--format", INSPECT_FORMAT, identity),
            parser=parser,
            operation=operation,
        )
        try:
            if result.returncode != 0:
                raise ContainerError(
                    f"container inspection failed: return code {result.returncode}"
                )
            fields = parser.record().split(b"|", 2)
            if (
                len(fields) < 2
                or _CONTAINER_ID.fullmatch(fields[0]) is None
                or fields[0].decode("ascii").lower() != identity.lower()
                or fields[1] != b"running"
            ):
                raise ContainerError(
                    "inspection requires the exact full container ID and running state"
                )
            image = fields[2] if len(fields) == 3 else b""
            if _IMAGE_ID.fullmatch(image) is not None and parser.size <= 256:
                self.observed_image_id = image.decode("ascii")
            else:
                operation.diagnostics.append(
                    "observed image identity unknown: unavailable or unusable metadata"
                )
        except ContainerError as error:
            operation.diagnostics.append(str(error))
            operation.failure = error
            raise

    def _preparation(
        self, name: str, argv: tuple[str, ...], *, probe: bool = False
    ) -> int | None:
        operation = InfrastructureOperation(name)
        parser = _Record() if probe else None
        effective_id = None

        def check() -> None:
            nonlocal effective_id
            if parser is not None:
                try:
                    effective_id = parser.effective_id()
                except ContainerError as error:
                    raise ContainerError(f"{name}: {error}") from error

        self._run(argv, operation=operation, parser=parser, preparation_check=check)
        return effective_id

    def _resolve_execution_id(self, identity: str, kind: str, flag: str) -> int:
        effective_id = self._preparation(
            f"resolve-exec-{kind}",
            ("docker", "exec", "-u", self.config.user, identity, "id", flag),
            probe=True,
        )
        assert effective_id is not None
        return effective_id

    def _prepare_snapshot(self, identity: str, destination: str) -> None:
        if self._numeric_root:
            return
        uid = self._resolve_execution_id(identity, "uid", "-u")
        if uid == 0:
            return
        gid = self._resolve_execution_id(identity, "gid", "-g")
        self._preparation(
            "prepare-snapshot-ownership",
            (
                "docker",
                "exec",
                "-u",
                "root",
                identity,
                "chown",
                "-h",
                "-R",
                "-P",
                "--",
                f"+{uid}:+{gid}",
                destination,
            ),
        )

    def execute(
        self,
        startup: ChunkSink,
        command: ChunkSink,
        *,
        startup_end: Callable[[ProcessStream, StreamOutcome], None] | None = None,
        command_end: Callable[[ProcessStream, StreamOutcome], None] | None = None,
    ) -> None:
        with self._claim:
            if self._started:
                raise RuntimeError("container execution already attempted")
            self._started = True
        parser = _Record()
        try:
            source = self.snapshot.copy_source_path()
            self.startup_argv = tuple(
                self.config.image_id if arg == "{image_id}" else arg
                for arg in self.config.container_start_argv
            )
            owner = self.resource_owner
            if owner is not None:
                if self.before_submission is None or self.after_verification is None:
                    raise ContainerError("ownership publication callbacks are required")
                self.startup_argv = owned_launch_argv(self.config, owner)
                self.before_submission()
            self.startup_result = self._run(
                self.startup_argv,
                sink=startup,
                parser=parser,
                operation=self.startup_operation,
                on_stream_end=startup_end,
            )
            try:
                if self.startup_result.returncode != 0:
                    raise ContainerError(
                        f"container startup failed: return code {self.startup_result.returncode}"
                    )
                identity = parser.container_id()
            except ContainerError as error:
                self.startup_operation.failure = error
                raise
            if owner is not None:
                verification = InfrastructureOperation("verify-ownership")
                self.infrastructure_operations.insert(0, verification)
                proof = _Record()
                result = self._run(
                    ownership_query_argv(owner), parser=proof, operation=verification
                )
                try:
                    if result.returncode != 0:
                        raise ContainerError(
                            f"{verification.name} failed: return code {result.returncode}"
                        )
                    if (
                        verification.collector.summaries[ProcessStream.STDOUT].outcome
                        is not StreamOutcome.EOF
                    ):
                        raise ContainerError(
                            f"{verification.name}: stdout did not reach EOF"
                        )
                    if (
                        proof.container_id(operation=verification.name) != identity
                        or identity != identity.lower()
                    ):
                        raise ContainerError(
                            f"{verification.name}: identity mismatch; listing did not prove the exact full container ID"
                        )
                except ContainerError as error:
                    verification.failure = error
                    raise
                self.container_id = identity
                assert self.after_verification is not None
                self.after_verification(identity)
            else:
                self.container_id = identity
            if self.observer is not None:
                self.observer()
            inspect, mkdir, copy = self.infrastructure_operations[-3:]
            self._inspect(inspect, identity)
            if self.observer is not None:
                self.observer()
            destination = self.config.container_snapshot_directory
            for op, argv in (
                (
                    mkdir,
                    (
                        "docker",
                        "exec",
                        "-u",
                        "root",
                        identity,
                        "mkdir",
                        "--",
                        destination,
                    ),
                ),
                (
                    copy,
                    (
                        "docker",
                        "cp",
                        "-",
                        identity + ":" + destination.rstrip("/") + "/",
                    ),
                ),
            ):
                producer = (
                    self.snapshot.prepare_copy_archive(source) if op is copy else None
                )
                result = self._run(argv, operation=op, copy_archive=producer)
                if result.returncode != 0:
                    error = ContainerError(
                        f"{op.name} failed: return code {result.returncode}; configured command not started"
                    )
                    op.failure = error
                    op.diagnostics.append(str(error))
                    raise error
                if self.observer is not None:
                    self.observer()
            self._prepare_snapshot(identity, destination)
            self.command_argv = (
                "docker",
                "exec",
                "-u",
                self.config.user,
                "-w",
                self.config.container_working_directory,
                identity,
                *self.config.command_argv,
            )
            self._run(
                self.command_argv,
                sink=command,
                configured_command=True,
                operation=self.command_operation,
                on_stream_end=command_end,
            )
        except BaseException as error:
            # A valid zero-status, fully observed ID remains attributable even
            # if persistence or sole pipe release failed. Never infer an ID
            # from a nonzero/unknown startup status or incomplete stdout.
            if (
                self.resource_owner is None
                and self.container_id is None
                and self.startup_result is not None
                and self.startup_result.returncode == 0
                and self.startup_operation.collector.summaries[
                    ProcessStream.STDOUT
                ].outcome
                is StreamOutcome.EOF
            ):
                try:
                    self.container_id = parser.container_id()
                except ContainerError:
                    pass
            self.failure = error
            raise
