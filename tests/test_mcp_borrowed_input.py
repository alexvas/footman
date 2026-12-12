"""Independent bootstrap control-input deadline."""

import sys
import threading
from pathlib import Path
from types import SimpleNamespace

import anyio
import pytest

from tests import mcp_lifecycle
from tests import mcp_server_child as child


@pytest.mark.parametrize(
    "boundary", ["start", "join", "interrupted-join", "select", "read", "signal"]
)
def test_control_watcher_failure_still_restores_signal_and_finishes_journal(
    monkeypatch, tmp_path, boundary
):
    calls = []
    failure = (
        KeyboardInterrupt("join")
        if boundary == "interrupted-join"
        else RuntimeError(boundary)
    )
    previous = object()
    watcher_fault = boundary in {"select", "read", "signal"}
    control = SimpleNamespace(fileno=lambda: 123)
    stop_requested = threading.Event()
    handler = None

    def request_stop(signum):
        assert signum == child.signal.SIGTERM
        stop_requested.set()

    def kill(pid, signum):
        calls.append("kill")
        if boundary == "signal":
            raise failure
        request_stop(signum)

    def fallback(signum):
        calls.append("fallback")
        request_stop(signum)

    def poll(*args):
        if boundary == "select":
            raise failure
        return ([control], [], [])

    def read(*args):
        if boundary == "read":
            raise failure
        return b""

    def set_signal(signum, new_handler):
        nonlocal handler
        assert signum == child.signal.SIGTERM
        calls.append("restore" if new_handler is previous else "install")
        handler = new_handler
        return previous

    class Watcher:
        def __init__(self, *, target, name):
            self.thread = threading.Thread(target=target, name=name, daemon=True)

        def start(self):
            calls.append("start")
            if boundary == "start":
                raise failure
            if watcher_fault:
                self.thread.start()

        def join(self):
            calls.append("join")
            assert stopped.is_set()
            if not watcher_fault:
                raise failure
            self.thread.join(timeout=2)
            assert not self.thread.is_alive()

    def run_path(*args, **kwargs):
        calls.append("service")
        if watcher_fault:
            assert ready.is_set()
            assert stop_requested.wait(2), "watcher did not request service stop"
            handler(child.signal.SIGTERM, None)
        raise SystemExit(0)

    stopped = child.threading.Event()
    ready = child.threading.Event()
    events = iter((stopped, ready))
    provenance = SimpleNamespace(
        require=lambda condition, message: None,
        load=lambda path: {"context": "wheel", "entrypoint": {}},
        manifest_set=lambda manifest: None,
        verify=lambda manifest: (),
        emit=lambda entries, stream: None,
    )
    journal = mcp_lifecycle.Journal({"service_deadline_monotonic": 100})
    journal.owner = SimpleNamespace(close=lambda: calls.append("close-journal"))
    journal.parent = SimpleNamespace(close=lambda: calls.append("close-parent"))
    monkeypatch.setattr(
        mcp_lifecycle.Journal, "publish", lambda self, state: calls.append(state)
    )
    modules = {
        "mcp_provenance": provenance,
        "mcp_lifecycle": SimpleNamespace(start=lambda *a, **kw: journal),
    }
    monkeypatch.setattr(child, "support", modules.__getitem__)
    monkeypatch.setattr(child, "validate_launcher", lambda *a: None)
    monkeypatch.setattr(child, "publication_gate", lambda *a: None)
    monkeypatch.setattr(child, "install_test_faults", lambda: None)
    monkeypatch.setattr(
        child, "threading", SimpleNamespace(Thread=Watcher, Event=lambda: next(events))
    )
    monkeypatch.setattr(
        child,
        "signal",
        SimpleNamespace(SIGTERM=child.signal.SIGTERM, signal=set_signal),
    )
    monkeypatch.setattr(child, "runpy", SimpleNamespace(run_path=run_path))
    monkeypatch.setattr(child, "time", SimpleNamespace(monotonic=lambda: 99))
    monkeypatch.setattr(child, "select", SimpleNamespace(select=poll))
    monkeypatch.setattr(
        child, "os", SimpleNamespace(environ={}, read=read, kill=kill, getpid=lambda: 1)
    )
    monkeypatch.setattr(child, "_thread", SimpleNamespace(interrupt_main=fallback))
    monkeypatch.setattr(sys, "stdin", SimpleNamespace(buffer=control))
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "bootstrap",
            "--expected-origin",
            str(tmp_path / "origin"),
            "--entrypoint",
            str(Path(sys.prefix) / "bin/footman"),
            "--lifecycle",
            str(tmp_path / "lifecycle"),
            "--",
            "--config",
            str(tmp_path / "config"),
        ],
    )

    with pytest.raises(type(failure)) as caught:
        child.main()
    assert caught.value is failure
    service = [] if boundary == "start" else ["service"]
    if watcher_fault:
        service.append("kill")
        if boundary == "signal":
            service.append("fallback")
    if boundary != "start":
        service.append("join")
    assert calls == [
        "install",
        "start",
        *service,
        "restore",
        "close-journal",
        "close-parent",
    ]
    assert journal.finished
    assert stopped.is_set()


def test_lifecycle_polling_keeps_original_deadline(monkeypatch):
    from tests import mcp_lifecycle

    now = [10.0]
    polls = []

    def poll(readable, writable, exceptional, timeout):
        polls.append(timeout)
        now[0] += timeout
        return [], [], []

    monkeypatch.setattr(
        mcp_lifecycle, "time", SimpleNamespace(monotonic=lambda: now[0])
    )
    monkeypatch.setattr(mcp_lifecycle, "select", SimpleNamespace(select=poll))
    # Synthetic borrowed descriptor: the poll stub never touches the OS.
    reader = mcp_lifecycle.DeadlineReader(SimpleNamespace(fileno=lambda: 123), 10.12)
    reader.pending.extend(b"unfinished")

    async def exercise():
        assert await anyio.to_thread.run_sync(reader.readline) == b""
        assert await anyio.to_thread.run_sync(reader.readline) == b""

    anyio.run(exercise)
    assert polls == pytest.approx([0.05, 0.05, 0.02])
    assert reader.deadline == 10.12
    assert now[0] == 10.12
    assert reader.pending == b"unfinished"
