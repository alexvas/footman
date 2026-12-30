"""Adapter failure handoff and once-only collection, without raw child authority."""

import threading
import time
from types import SimpleNamespace

import pytest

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
from tests.launcher_case_support import ID, IMAGE, api, config, source

__all__ = ["source"]


def _produce(verify, checkpoint):
    deliver = verify()
    if deliver is not None:
        deliver(b"archive stand-in")


class PreparedOwner:
    def __init__(
        self,
        *,
        error=None,
        complete=True,
        interrupt=None,
        code=0,
        stdout_outcome=StreamOutcome.EOF,
    ):
        self.returncode = code
        self.stdout_outcome = stdout_outcome
        self.error = error
        self.complete = complete
        self.interrupt = interrupt
        self.collections = 0
        self.exits = 0
        self.chunks = b""

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.exits += 1

    @property
    def cleanup_status(self):
        return LifecycleResult(self.complete)

    def wait_cleanup(self, timeout):
        return self.cleanup_status

    def write_stdin(self, data, *, timeout_seconds):
        assert timeout_seconds > 0
        return len(data)

    def close_stdin(self, *, timeout_seconds):
        assert timeout_seconds > 0

    def stream(self, chunk, *, on_stream_end):
        self.collections += 1
        chunk(ProcessStream.STDOUT, self.chunks)
        on_stream_end(ProcessStream.STDOUT, self.stdout_outcome)
        on_stream_end(ProcessStream.STDERR, StreamOutcome.EOF)
        if self.interrupt:
            raise self.interrupt
        failures = (
            ()
            if self.error is None
            else (
                FailureInfo(
                    self.error,
                    FailureKind.ORDINARY,
                    FailurePhase.RELEASE,
                    ProcessStream.STDERR,
                ),
            )
        )
        return ProcessResult(
            b"tail must not be used",
            b"tail",
            self.returncode,
            False,
            LifecycleResult(self.complete, failures),
            (
                (ProcessStream.STDOUT, self.stdout_outcome),
                (ProcessStream.STDERR, StreamOutcome.EOF),
            ),
        )


@pytest.mark.parametrize("stage", range(5))
@pytest.mark.parametrize(
    "kind", ["sole-close", "operation-close", "interrupt", "incomplete"]
)
def test_each_child_failure_retains_owner_and_primary(stage, kind):
    module = api()
    close_error = OSError("release failed")
    operation_error = OSError("domain sink failed")
    interruption = KeyboardInterrupt("caller")
    owners = []

    def launch(argv, **kwargs):
        index = len(owners)
        owner = PreparedOwner(
            error=close_error
            if index == stage and kind in ("sole-close", "operation-close")
            else None,
            complete=not (index == stage and kind == "incomplete"),
            interrupt=interruption if index == stage and kind == "interrupt" else None,
        )
        owner.chunks = (
            (ID + "\n").encode()
            if index == 0
            else (f"{ID}|running|{IMAGE}").encode()
            if index == 1
            else b"bytes"
        )
        owners.append(owner)
        return owner

    snapshot = SimpleNamespace(
        path=__import__("pathlib").Path("/snapshot"),
        copy_source_path=lambda: __import__("pathlib").Path("/snapshot"),
        prepare_copy_archive=lambda _path: _produce,
    )
    run = module.ContainerExecution(config(), snapshot, launch=launch)
    if kind == "operation-close":
        original = module.InfrastructureCollector._retain

        def fail(self, summary, data):
            if len(owners) - 1 == stage:
                raise operation_error
            return original(self, summary, data)

        # Startup/command use their supplied domain sink; infrastructure uses
        # the same collector retention boundary, independently of process tails.
        from unittest.mock import patch

        context = patch.object(module.InfrastructureCollector, "_retain", fail)
    else:
        from contextlib import nullcontext

        context = nullcontext()

    def sink(*args):
        if kind == "operation-close" and len(owners) - 1 == stage:
            raise operation_error

    with context:
        with pytest.raises(BaseException) as caught:
            run.execute(sink, sink)
    if kind == "interrupt":
        assert caught.value is interruption
    elif kind == "operation-close":
        assert caught.value is operation_error
    elif kind == "sole-close":
        assert caught.value is close_error
    else:
        assert isinstance(caught.value, module.ContainerError)
    assert len(owners) == stage + 1
    assert run.processes == owners
    assert all(p.collections == 1 and p.exits == 1 for p in owners)
    if stage >= 3:
        assert run._copy_transfer.wait(1)
    for _ in range(2):
        statuses = run.cleanup_status
        assert len(statuses) == len(owners) + (stage >= 3)
        if stage >= 3:
            assert statuses[-1].complete and not statuses[-1].failures
    assert all(p.collections == 1 and p.exits == 1 for p in owners)


@pytest.mark.parametrize(
    ("index", "fault"),
    [
        (0, "status-close"),
        (1, "status-close"),
        (2, "status-close"),
        (0, "parse-close"),
        (1, "parse-close"),
        (2, "close"),
        (2, "interrupt"),
        (1, "incomplete"),
        (0, "missing-eof"),
        (0, "launch"),
        (2, "launch"),
        (0, "expired"),
    ],
)
def test_preparation_failure_preserves_observations(source, index, fault):
    from tests.clock_support import ManualClock, module_clock
    from tests.launcher_case_support import steps

    module = api()
    cfg = config(user="worker:staff")
    base = [(item["argv"], item.get("stdout", b"")) for item in steps(source, cfg)[:4]]
    prep = [
        (
            "resolve-exec-uid",
            ["docker", "exec", "-u", cfg.user, ID, "id", "-u"],
            b"271\n",
        ),
        (
            "resolve-exec-gid",
            ["docker", "exec", "-u", cfg.user, ID, "id", "-g"],
            b"392\n",
        ),
        (
            "prepare-snapshot-ownership",
            [
                "docker",
                "exec",
                "-u",
                "root",
                ID,
                "chown",
                "-h",
                "-R",
                "-P",
                "--",
                "+271:+392",
                cfg.container_snapshot_directory,
            ],
            b"",
        ),
    ]
    target, target_argv, _ = prep[index]
    close_error = OSError("ordinary pipe close failure")
    launch_error = OSError("preparation could not launch")
    interruption = KeyboardInterrupt("preparation collection interrupted")
    script = base + [(argv, data) for _, argv, data in prep[: index + 1]]
    owners, calls = [], []
    clock = ManualClock()

    def launch(argv, **kwargs):
        step = len(calls)
        calls.append(list(argv))
        expected, stdout = script[step]
        assert list(argv) == expected
        if step >= len(base):
            assert kwargs["deadline_monotonic"] == run._deadline
            assert not kwargs["stop_policy"].stages
            assert kwargs["stdin_mode"] == "closed"
        selected = list(argv) == target_argv
        if selected and fault == "launch":
            raise launch_error
        owner = PreparedOwner(
            error=close_error
            if selected and fault in {"status-close", "parse-close", "close"}
            else None,
            complete=not (selected and fault == "incomplete"),
            interrupt=interruption if selected and fault == "interrupt" else None,
            code=37
            if selected and fault == "status-close"
            else -2
            if selected and fault == "interrupt"
            else 0,
            stdout_outcome=StreamOutcome.READ_FAILED
            if selected and fault == "missing-eof"
            else StreamOutcome.EOF,
        )
        owner.chunks = b"1\nextra\n" if selected and fault == "parse-close" else stdout
        owners.append(owner)
        return owner

    with module_clock(module, clock):
        run = module.ContainerExecution(cfg, source, launch=launch)
        if fault == "expired":

            def after_helper():
                if len(calls) == len(base):
                    clock.advance(cfg.timeout_seconds)

            run.observer = after_helper
        error_type = {
            "launch": OSError,
            "close": OSError,
            "interrupt": KeyboardInterrupt,
        }.get(fault, module.ContainerError)
        with pytest.raises(error_type) as caught:
            run.execute(
                lambda *_: None, lambda *_: pytest.fail("configured exec reached")
            )

    attempted = 0 if fault == "expired" else index + 1
    assert calls == [argv for argv, _ in script[: len(base) + attempted]]
    assert len(owners) == len(calls) - int(fault == "launch")
    assert run.processes == owners and run.container_id == ID and run.command_argv == ()
    assert [op.name for op in run.infrastructure_operations[3:]] == [
        name for name, _, _ in prep[:attempted]
    ]
    if fault == "expired":
        assert run.deadline_expired and target in str(caught.value)
    else:
        operation = run.infrastructure_operations[-1]
        assert (
            operation.argv == tuple(target_argv) and operation.failure is caught.value
        )
        if fault == "launch":
            assert caught.value is launch_error and operation.result is None
        elif fault == "interrupt":
            from footman.results import operation_record

            assert caught.value is interruption
            record = operation_record(operation)
            assert record["return_code"] == -2 and record["signal"] == 2
        else:
            assert operation.result.returncode == (37 if fault == "status-close" else 0)
    if fault in {"status-close", "parse-close"}:
        assert target in str(caught.value)
        assert (
            "return code 37" if fault == "status-close" else "ASCII decimal ID"
        ) in str(caught.value)
        assert close_error in caught.value._transaction_secondary
    if fault == "close":
        assert caught.value is close_error
    retained = run.cleanup_status
    assert run.cleanup_status == retained and run.cleanup_status == retained
    assert len(retained) == len(owners) + 1 and retained[-1].complete
    if fault == "incomplete":
        assert not retained[-2].complete
        owners[-1].complete = True
        assert run.cleanup_status[-2].complete
    assert all(owner.collections == owner.exits == 1 for owner in owners)


@pytest.mark.parametrize(
    "outcome", [StreamOutcome.READ_FAILED, StreamOutcome.ABORTED, StreamOutcome.PENDING]
)
def test_zero_exit_does_not_mask_partial_observation(outcome):
    module = api()
    collector = module.InfrastructureCollector()
    collector.chunk(ProcessStream.STDERR, b"partial\xff")
    collector.end(ProcessStream.STDERR, outcome)
    summary = collector.summaries[ProcessStream.STDERR]
    assert summary.observed_bytes == 8
    assert summary.retained_bytes == 8
    assert not summary.truncated
    assert summary.outcome is outcome


def test_collector_failure_is_explicit_and_continues_count(monkeypatch):
    module = api()
    collector = module.InfrastructureCollector()
    error = OSError("retention failed")

    def fail(*args):
        raise error

    monkeypatch.setattr(collector, "_retain", fail)
    collector.chunk(ProcessStream.STDERR, b"first")
    collector.chunk(ProcessStream.STDERR, b"second")
    assert collector.failure is error
    assert collector.summaries[ProcessStream.STDERR].observed_bytes == 11
    assert collector.summaries[ProcessStream.STDERR].retained_bytes == 0


def test_terminal_result_is_not_generic_tail():
    module = api()
    collector = module.InfrastructureCollector()
    collector.chunk(ProcessStream.STDOUT, b"leading")
    result = ProcessResult(
        b"wrong tail",
        b"other tail",
        0,
        False,
        LifecycleResult(True),
        ((ProcessStream.STDOUT, StreamOutcome.ABORTED),),
    )
    collector.finish(result)
    assert collector.summaries[ProcessStream.STDOUT].outcome is StreamOutcome.ABORTED
    assert collector.summaries[ProcessStream.STDERR].outcome is StreamOutcome.PENDING
    assert collector.summaries[ProcessStream.STDOUT].observed_bytes == 7


def test_unsupported_source_prevents_acquisition():
    module = api()
    from pathlib import Path

    calls = []
    for path in (Path("relative"), Path("/missing-source")):
        snapshot = SimpleNamespace(
            path=path,
            copy_source_path=lambda: (_ for _ in ()).throw(
                ValueError("invalid snapshot source")
            ),
        )
        run = module.ContainerExecution(
            config(), snapshot, launch=lambda *a, **kw: calls.append(a)
        )
        with pytest.raises(ValueError, match="invalid snapshot source"):
            run.execute(lambda *a: None, lambda *a: None)
    assert not calls


@pytest.mark.parametrize("status", [0, 127])
@pytest.mark.parametrize(
    "failure",
    ["sink", "collector", "timeout", "incomplete", "partial", "release", "exit"],
)
def test_rejected_command_retains_returned_result(monkeypatch, status, failure):
    module = api()
    error = OSError(f"command {failure} failed")
    outcomes = tuple(
        (stream, StreamOutcome.ABORTED if failure == "partial" else StreamOutcome.EOF)
        for stream in ProcessStream
    )
    returned = ProcessResult(
        b"command stdout",
        b"command stderr",
        status,
        failure == "timeout",
        LifecycleResult(
            failure != "incomplete",
            (
                FailureInfo(
                    error,
                    FailureKind.ORDINARY,
                    FailurePhase.RELEASE,
                    ProcessStream.STDERR,
                ),
            )
            if failure == "release"
            else (),
        ),
        outcomes,
    )
    observations_at_exit = []

    class CommandOwner(PreparedOwner):
        def stream(self, chunk, *, on_stream_end):
            super().stream(chunk, on_stream_end=on_stream_end)
            return returned

        def __exit__(self, *args):
            observations_at_exit.append(run.command_result)
            super().__exit__(*args)
            if failure == "exit":
                raise error

    owners = [PreparedOwner() for _ in range(4)] + [CommandOwner()]
    owners[0].chunks = (ID + "\n").encode()
    owners[1].chunks = f"{ID}|running|{IMAGE}".encode()
    owners[-1].chunks = b"command output"
    launched = []

    def launch(argv, **kwargs):
        owner = owners[len(launched)]
        launched.append(owner)
        return owner

    if failure == "collector":
        original = module.InfrastructureCollector._retain

        def retain(collector, summary, data):
            if len(launched) == 5:
                raise error
            return original(collector, summary, data)

        monkeypatch.setattr(module.InfrastructureCollector, "_retain", retain)

    def sink(*args):
        if failure == "sink" and len(launched) == 5:
            raise error

    snapshot = SimpleNamespace(
        copy_source_path=lambda: "/snapshot",
        prepare_copy_archive=lambda _path: _produce,
    )
    run = module.ContainerExecution(config(), snapshot, launch=launch)
    # Intentionally use the SAME sink for startup and command: invocation
    # identity must be explicit, never guessed from the sink or argv.
    with pytest.raises(BaseException) as caught:
        run.execute(sink, sink)
    if failure in ("sink", "collector", "release", "exit"):
        assert caught.value is error
    else:
        assert isinstance(caught.value, module.ContainerError)
        expected = {
            "timeout": "timed out",
            "incomplete": "process observation incomplete",
            "partial": "stdout did not reach EOF (ABORTED); stderr did not reach EOF (ABORTED)",
        }
        assert expected[failure] in str(caught.value)
    assert run.failure is caught.value
    assert observations_at_exit == [returned]
    assert run.command_result is returned
    assert run.command_result.returncode == status
    assert run.command_result.stream_outcomes == outcomes
    assert run.command_result.timed_out == (failure == "timeout")
    assert run.command_result.lifecycle.complete == (failure != "incomplete")
    for _ in range(2):
        assert len(run.cleanup_status) == 6
        assert run.cleanup_status[-1] == LifecycleResult(True)
        for owner in owners:
            owner.wait_cleanup(0)
    with pytest.raises(RuntimeError, match="already attempted"):
        run.execute(sink, sink)
    assert run.failure is caught.value
    assert run.command_result is returned
    assert launched == owners
    assert all(owner.collections == 1 and owner.exits == 1 for owner in owners)


@pytest.mark.parametrize("primary", [None, OSError("source read"), KeyboardInterrupt()])
def test_copy_production_and_eof_error_precedence(primary):
    module = api()
    failure = OSError("stdin close")
    calls = []

    class Owner(PreparedOwner):
        def close_stdin(self, *, timeout_seconds):
            assert timeout_seconds > 0
            calls.append("close")
            raise failure

    def produce(authorize, checkpoint):
        deliver = authorize()
        assert deliver is not None
        if primary is not None:
            raise primary
        deliver(b"archive stand-in")

    run = module.ContainerExecution(config(), SimpleNamespace())
    transfer = module._CopyTransfer(lambda _: None)
    transfer.authorize_delivery(Owner())
    with pytest.raises(BaseException) as caught:
        run._feed_copy(transfer, produce)
    if isinstance(primary, KeyboardInterrupt):
        assert caught.value is primary
    else:
        assert caught.value.__cause__ is (primary if primary is not None else failure)
        expected = "archive production" if primary is not None else "stdin delivery"
        assert expected in str(caught.value)
    assert calls == ["close"]


@pytest.mark.parametrize("interrupted", [False, True])
def test_copy_start_failure_never_hands_off_source(monkeypatch, interrupted):
    module = api()
    produced = []
    transfer = module._CopyTransfer(lambda _: produced.append(True))
    original = transfer._thread.start
    error = KeyboardInterrupt() if interrupted else RuntimeError("thread unavailable")

    def start():
        if interrupted:
            original()
        raise error

    monkeypatch.setattr(transfer._thread, "start", start)
    with pytest.raises(type(error)) as caught:
        transfer.start()
    assert caught.value is error
    with pytest.raises(RuntimeError, match="already attempted"):
        transfer.start()
    if interrupted:
        transfer._thread.join(1)
        assert not transfer._thread.is_alive()
    for _ in range(2):
        assert transfer.cleanup_status.complete
        [failure] = transfer.cleanup_status.failures
        assert failure.error is error
    assert produced == []


@pytest.mark.parametrize(
    "fault", ["launch", "interrupt", "expired", "expired-in-launch"]
)
@pytest.mark.parametrize("close_fails", [False, True])
def test_verified_source_is_released_without_delivery(
    source, monkeypatch, fault, close_fails
):
    module = api()
    error = (
        KeyboardInterrupt("waiting for delivery authorization")
        if fault == "interrupt"
        else OSError("Docker launch failed")
    )
    close_error = OSError("verified source close failed")
    opened = []
    closed = []
    filesystem_work = []
    calls = []
    real_open = PosixDescriptorOps.openat
    real_close = PosixDescriptorOps.close
    real_stat = PosixDescriptorOps.fstat
    wait_ready = module._CopyTransfer.wait_ready

    def openat(ops, parent, name, flags, mode=0):
        fd = real_open(ops, parent, name, flags, mode)
        if name == source.path.name:
            opened.append(fd)
        return fd

    def close(ops, fd):
        real_close(ops, fd)
        if fd in opened:
            closed.append(fd)
            if close_fails:
                raise close_error

    def fstat(ops, fd):
        if fd in opened and threading.current_thread().name == "footman-snapshot-copy":
            filesystem_work.append(fd)
        return real_stat(ops, fd)

    def ready(transfer, timeout):
        assert wait_ready(transfer, timeout)
        assert opened and not closed
        if fault == "interrupt":
            raise error
        if fault == "expired":
            run._deadline = time.monotonic() - 1
        return True

    class CopyOwner(PreparedOwner):
        def write_stdin(self, *args, **kwargs):
            pytest.fail("expired handoff wrote to stdin")

    def launch(argv, **kwargs):
        calls.append(argv[1])
        if argv[1] == "cp":
            assert opened and not closed
            assert run._copy_transfer is not None
            assert not run._copy_transfer.cleanup_status.complete
            if fault == "launch":
                raise error
            assert fault == "expired-in-launch"
            run._deadline = time.monotonic() - 1
            return CopyOwner()
        owner = PreparedOwner()
        if argv[1] == "run":
            owner.chunks = (ID + "\n").encode()
        elif argv[1] == "container":
            owner.chunks = f"{ID}|running|{IMAGE}".encode()
        return owner

    monkeypatch.setattr(PosixDescriptorOps, "openat", openat)
    monkeypatch.setattr(PosixDescriptorOps, "fstat", fstat)
    monkeypatch.setattr(PosixDescriptorOps, "close", close)
    monkeypatch.setattr(module._CopyTransfer, "wait_ready", ready)
    run = module.ContainerExecution(config(), source, launch=launch)
    expected_type = (
        module.ContainerError if fault.startswith("expired") else type(error)
    )
    with pytest.raises(expected_type) as caught:
        run.execute(lambda *args: None, lambda *args: None)
    if fault.startswith("expired"):
        assert "deadline exhausted" in str(caught.value)
    else:
        assert caught.value is error
    assert calls == ["run", "container", "exec"] + (
        ["cp"] if fault in {"launch", "expired-in-launch"} else []
    )
    assert (
        run.container_id == ID and run.command_result is None and not run.command_argv
    )
    transfer = run._copy_transfer
    assert transfer is not None and transfer.wait(4)
    for _ in range(2):
        assert run.cleanup_status[-1].complete
        if close_fails:
            [failure] = run.cleanup_status[-1].failures
            assert isinstance(failure.error, module._CopyFailure)
            assert failure.error.__cause__ is close_error
        else:
            assert not run.cleanup_status[-1].failures
        assert len(opened) == 1 and closed == opened
        assert (
            filesystem_work == opened * 2
        )  # adoption and binding check, no archive traversal


def test_command_collection_without_result_retains_none():
    module = api()
    interruption = KeyboardInterrupt("command collection interrupted")
    owners = [PreparedOwner() for _ in range(4)] + [
        PreparedOwner(interrupt=interruption)
    ]
    owners[0].chunks = (ID + "\n").encode()
    owners[1].chunks = f"{ID}|running|{IMAGE}".encode()
    launched = []

    def launch(argv, **kwargs):
        owner = owners[len(launched)]
        launched.append(owner)
        return owner

    run = module.ContainerExecution(
        config(),
        SimpleNamespace(
            copy_source_path=lambda: "/snapshot",
            prepare_copy_archive=lambda _path: _produce,
        ),
        launch=launch,
    )
    with pytest.raises(KeyboardInterrupt) as caught:
        run.execute(lambda *args: None, lambda *args: None)
    assert caught.value is interruption
    assert run.failure is interruption
    assert run.command_result is None
    for _ in range(2):
        assert len(run.cleanup_status) == 6
        assert run.cleanup_status[-1] == LifecycleResult(True)
        for owner in owners:
            owner.wait_cleanup(0)
    with pytest.raises(RuntimeError, match="already attempted"):
        run.execute(lambda *args: None, lambda *args: None)
    assert run.command_result is None
    assert launched == owners
    assert all(owner.collections == 1 and owner.exits == 1 for owner in owners)
