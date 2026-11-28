"""Borrowed-descriptor observations and scoped fault selection for P6."""

import os
from collections import Counter
from pathlib import Path

from footman.filesystem.operations import PosixDescriptorOps
from tests.acceptance_filesystem_request import OPERATIONS


class RecordingOps:
    def __init__(self, faults):
        self.delegate = PosixDescriptorOps()
        self.borrowed = {}
        self.identities = {}
        self.events = []
        self.fired = []
        self.counts = Counter()
        self.faults = faults

    def _directory(self, fd):
        if fd is None:
            return Path.cwd()
        if fd in self.borrowed:
            return Path(self.borrowed[fd])
        # Some callers open a leaf outside the selected adapter in scaffolding;
        # observing the real fd does not claim its ownership.
        return Path(os.readlink(f"/proc/self/fd/{fd}"))

    def _target(self, operation, args):
        if operation in {"fstat", "listdir", "read", "write", "fsync", "close"}:
            return str(self._directory(args[0]))
        directory, name = args[2:4] if operation == "replaceat" else args[:2]
        return (
            os.path.abspath(self._directory(directory) / name)
            if not os.path.isabs(name)
            else os.path.abspath(name)
        )

    def __getattr__(self, operation):
        delegate = getattr(self.delegate, operation)
        if operation not in OPERATIONS:
            return delegate

        def call(*args, **kwargs):
            target = self._target(operation, args)
            key = operation, target
            self.counts[key] += 1
            occurrence = self.counts[key]
            event = {
                "operation": operation,
                "target": target,
                "occurrence": occurrence,
                "outcome": "attempted",
            }
            self.events.append(event)
            selected = None
            for index, fault in enumerate(self.faults):
                if (fault["operation"], fault["target"], fault["occurrence"]) == (
                    *key,
                    occurrence,
                ):
                    selected = fault
                    self.fired.append(index)
                    break
            effect = selected["effect"] if selected else None
            parameters = selected["parameters"] if selected else {}

            def deliver():
                if effect == "interrupt":
                    raise KeyboardInterrupt(f"injected {operation}: {target}")
                if effect == "os_error":
                    code = parameters["errno"]
                    raise OSError(code, os.strerror(code), target)

            try:
                if operation != "close":
                    deliver()
                if effect == "short_write":
                    args = args[0], memoryview(args[1])[: parameters["maximum_bytes"]]
                if effect == "replace_entry":
                    before = self.delegate.statat(None, target, follow_symlinks=False)
                    self.delegate.replaceat(
                        None, parameters["replacement_path"], None, target
                    )
                    after = self.delegate.statat(None, target, follow_symlinks=False)
                    event["replacement"] = {
                        "before": [before.st_dev, before.st_ino],
                        "after": [after.st_dev, after.st_ino],
                    }
                result = delegate(*args, **kwargs)
                if operation == "openat":
                    self.borrowed[result] = target
                if operation == "fstat":
                    identity = [result.st_dev, result.st_ino]
                    self.identities[args[0]] = identity
                    event["identity"] = identity
                if operation == "close":
                    self.borrowed.pop(args[0], None)
                    self.identities.pop(args[0], None)
                    event["outcome"] = "released"
                    deliver()
                if effect == "foreign_uid":
                    # Keep the complete observed result, overriding only st_uid.
                    event["original_uid"] = result.st_uid
                    result = _ForeignOwner(result, parameters["uid"])
                if operation != "close":
                    event["outcome"] = "returned"
                return result
            except BaseException:
                event["outcome"] = (
                    "released_then_failed"
                    if event["outcome"] == "released"
                    else "failed"
                )
                raise

        return call


class _ForeignOwner:
    def __init__(self, original, uid):
        self.original = original
        self.st_uid = uid

    def __getattr__(self, name):
        return getattr(self.original, name)
