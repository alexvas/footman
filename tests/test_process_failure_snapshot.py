"""Upstream Jigbox Phase 6BC: failed collection retains supported bounded observations."""

import io
from dataclasses import FrozenInstanceError
from unittest import mock

import pytest

from footman.process import OwnedProcess, ProcessResult

pytestmark = pytest.mark.process_time


class Pipe(io.BytesIO):
    def __init__(self, data: bytes, error: BaseException | None = None) -> None:
        super().__init__(data)
        self.error = error
        self.attempts = 0

    def close(self) -> None:
        self.attempts += 1
        super().close()
        if self.error is not None:
            raise self.error


class Child:
    def __init__(self, error: BaseException | None = None) -> None:
        self.stdout = Pipe(b"retained stdout", error)
        self.stderr = Pipe(b"retained stderr")
        self.returncode = 7

    def poll(self) -> int:
        return self.returncode

    def wait(self, timeout: float | None = None) -> int:
        return self.returncode

    def terminate(self) -> None:
        self.returncode = -15

    def kill(self) -> None:
        self.returncode = -9


@pytest.mark.parametrize("method", ["capture", "stream"])
@pytest.mark.parametrize("kind", [OSError, RuntimeError, KeyboardInterrupt])
def test_release_failure_returns_value_or_propagates_control_flow(
    method: str, kind: type[BaseException]
) -> None:
    error = kind("release")
    child = Child(error)
    owner = OwnedProcess.launch(
        ["child"], factory=lambda *a, **k: child, capture_limit=6, grace_seconds=0.1
    )
    calls = []

    def collect() -> ProcessResult:
        return (
            owner.stream(lambda name, chunk: calls.append((name, chunk)))
            if method == "stream"
            else owner.capture()
        )

    if kind is KeyboardInterrupt:
        with pytest.raises(KeyboardInterrupt) as caught:
            collect()
        assert caught.value is error
        lifecycle = owner.cleanup_status
    else:
        result = collect()
        assert isinstance(result, ProcessResult)
        assert (result.stdout, result.stderr, result.returncode) == (
            b"stdout",
            b"stderr",
            7,
        )
        assert not result.timed_out
        with pytest.raises(FrozenInstanceError):
            result.stdout = b"changed"  # type: ignore  # frozen result must reject writes
        lifecycle = result.lifecycle
    assert lifecycle.complete and lifecycle.failures[0].error is error
    assert lifecycle.failures[0].phase.name == "RELEASE"
    assert not hasattr(error, "process_result")
    assert child.stdout.attempts == child.stderr.attempts == 1
    before = tuple(calls)
    assert owner.wait_cleanup(0.1).complete
    owner.shutdown()
    assert not hasattr(error, "process_result")
    with pytest.raises(RuntimeError):
        collect()
    assert tuple(calls) == before
    assert child.stdout.attempts == child.stderr.attempts == 1


def test_prepared_factory_failure_returns_owner_without_exception_snapshot() -> None:
    error = OSError("launch")
    owner = OwnedProcess.launch(["child"], factory=mock.Mock(side_effect=error))
    result = owner.capture()
    assert result.lifecycle.failures[0].error is error
    assert result.lifecycle.failures[0].phase.name == "SETUP"
    assert result.returncode is None and result.stdout == result.stderr == b""
    assert owner.wait_cleanup(0.1).complete
    assert not hasattr(error, "process_result")
