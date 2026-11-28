"""Parent-side observations for the fixed-base span; no resource ownership."""

import fcntl
import os
import time
from pathlib import Path


class FixedBaseSpan:
    def __init__(self, monkeypatch, *, base, lock, pool_first=None):
        self._pool_first = pool_first
        self.base = base
        self.lock = lock
        self.events = []
        self.timing = {}
        self._mutex_fd = None
        self._pool_fds = set()
        readlink = os.readlink

        def fd_path(fd):
            try:
                return Path(readlink(f"/proc/self/fd/{fd}"))
            except OSError:
                return None

        def path(value, directory_fd):
            if isinstance(value, int):
                return fd_path(value)
            candidate = Path(os.fsdecode(value))
            if not candidate.is_absolute() and directory_fd is not None:
                parent = fd_path(directory_fd)
                if parent is None:
                    return None
                candidate = parent / candidate
            return Path(os.path.abspath(candidate))

        def watch(name, original):
            def observe(value, *args, **kwargs):
                target = path(value, kwargs.get("dir_fd"))
                if (
                    name == "open"
                    and target == lock
                    and self._pool_fds
                    and pool_first != "flock"
                ):
                    self.events.append(("mutex-open", target))
                    assert not self._pool_fds, "mutex open while holding pool capacity"
                if target is not None and target.is_relative_to(base):
                    self.observe_access(name, target)
                return original(value, *args, **kwargs)

            return observe

        # Observe both absolute/pathlib access and relative descriptor use.
        for name in (
            "open",
            "stat",
            "lstat",
            "mkdir",
            "rmdir",
            "unlink",
            "listdir",
            "scandir",
            "readlink",
            "read",
            "write",
            "fstat",
            "chmod",
        ):
            monkeypatch.setattr(os, name, watch(name, getattr(os, name)))

        flock = fcntl.flock
        close = os.close

        def observe_flock(fd, operation):
            target = fd_path(fd)
            mutex = target == lock
            pool = (
                target is not None
                and target.parent == lock.parent
                and target.name.startswith("admission-slot-")
            )
            if mutex:
                self.events.append(("mutex-attempt", target))
                self.timing.setdefault("mutex_first_attempt", time.monotonic())
                assert not self._pool_fds, "mutex attempt while holding pool capacity"
                assert self._mutex_fd is None, "nested same-name mutex attempt"
            if pool:
                self.events.append(("pool-attempt", target))
                self.timing.setdefault("pool_first_attempt", time.monotonic())
                if pool_first is None:
                    assert self._mutex_fd is not None, "pool attempt outside mutex span"
            result = flock(fd, operation)
            if mutex:
                self._mutex_fd = fd
                self.events.append(("mutex-acquired", target))
                self.timing["mutex_acquired"] = time.monotonic()
            if pool:
                self._pool_fds.add(fd)
                self.events.append(("pool-acquired", target))
                self.timing["pool_acquired"] = time.monotonic()
            return result

        def observe_close(fd):
            mutex = fd == self._mutex_fd
            pool = fd in self._pool_fds
            try:
                return close(fd)
            finally:
                if pool:
                    self._pool_fds.remove(fd)
                    self.events.append(("pool-released", None))
                    self.timing["pool_released"] = time.monotonic()
                if mutex:
                    self._mutex_fd = None
                    self.events.append(("mutex-released", None))
                    self.timing["mutex_released"] = time.monotonic()
                    assert not self._pool_fds, "mutex released before pool capacity"

        monkeypatch.setattr(fcntl, "flock", observe_flock)
        monkeypatch.setattr(os, "close", observe_close)

    def observe_access(self, operation, target):
        self.events.append(("base-access", (operation, target)))
        assert self._mutex_fd is not None, f"{operation} outside mutex span: {target}"

    def assert_complete(self, *, reversed_release=False):
        kinds = [kind for kind, _ in self.events]
        if self._pool_first is not None:
            rejected = "mutex-open" if self._pool_first == "open" else "mutex-attempt"
            assert kinds == ["pool-attempt", "pool-acquired", rejected, "pool-released"]
            assert self._mutex_fd is None and not self._pool_fds
            return
        assert kinds.count("mutex-attempt") == 1
        assert kinds.count("mutex-acquired") == 1
        assert kinds.count("mutex-released") == 1
        assert kinds[0] == "mutex-attempt"
        if reversed_release:
            assert kinds[-2:] == ["mutex-released", "pool-released"]
        else:
            assert kinds[-1] == "mutex-released"
        assert "base-access" in kinds
        assert self._mutex_fd is None and not self._pool_fds
