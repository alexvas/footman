"""Same-child test bootstrap. No subprocess, inherited-handle ownership or sys.path injection."""

import _thread
import argparse
import ast
import hashlib
import importlib.util
import os
import runpy
import select
import signal
import sys
import threading
import time
import traceback
from pathlib import Path


def support(name):
    spec = importlib.util.spec_from_file_location(
        name, Path(__file__).with_name(name + ".py")
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("missing declared bootstrap support")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


LAUNCHER = """import sys
from footman.startup import main
if __name__ == "__main__":
    if sys.argv[0].endswith("-script.pyw"):
        sys.argv[0] = sys.argv[0][:-11]
    elif sys.argv[0].endswith(".exe"):
        sys.argv[0] = sys.argv[0][:-4]
    sys.exit(main())
"""


def launcher_body(data, interpreter):
    quoted = "'" + str(interpreter).replace("'", "'\"'\"'") + "'"
    prefix = ("#!/bin/sh\n'''exec' " + quoted + ' "$0" "$@"\n' + "' '''\n").encode()
    if data.startswith(b"#!/bin/sh\n"):
        if not data.startswith(prefix):
            raise ValueError("unsupported generated launcher semantics")
        return data[len(prefix) :]
    return data


def validate_launcher(p, entrypoint, script):
    p.require(
        isinstance(entrypoint, dict)
        and set(entrypoint) == {"script_path", "target", "observed_script_sha256"},
        "invalid launcher expectations",
    )
    p.require(
        entrypoint["target"] == "footman.startup:main"
        and entrypoint["script_path"] == str(script),
        "wrong launcher target/path",
    )
    data = p.read(script)
    p.require(
        hashlib.sha256(data).hexdigest() == entrypoint["observed_script_sha256"],
        "changed generated launcher",
    )
    p.require(
        ast.dump(ast.parse(launcher_body(data, sys.executable)))
        == ast.dump(ast.parse(LAUNCHER)),
        "unsupported generated launcher semantics",
    )


def install_run_observation(p, directory):
    """Observe the actual run; do not stop, wait on, or replace its owners."""
    from footman.process import OwnedProcess
    from footman.supervision import ContainerCleanup, RunSupervisor

    execute = RunSupervisor.execute
    start = ContainerCleanup.start
    helper = ContainerCleanup._helper
    work = ContainerCleanup._work
    shutdown = OwnedProcess._shutdown
    starts = {}
    helpers = {}
    deadline_stops = {}

    def observe_shutdown(owner, *args, **kwargs):
        if kwargs.get("reason") == "deadline":
            deadline_stops.setdefault(owner, time.monotonic())
        return shutdown(owner, *args, **kwargs)

    def observe_start(action, context):
        before = time.monotonic()
        continuation = action._thread
        start(action, context)
        starts.setdefault(action, (before, action._deadline, continuation))

    def observe_helper(action, operation):
        try:
            return helper(action, operation)
        finally:
            if operation is action.operations[0] and action.owners:
                helpers[action] = action.owners[0]
            release_hold = directory / "hold-confirmation-until-release"
            if operation is action.operations[1] and (
                release_hold.exists() or (directory / "hold-confirmation").exists()
            ):
                # Keep the continuation pending past the action's cutoff. The
                # admission test observes two independent deadlines, so only
                # its explicit marker may open the hold during the scenario.
                until_release = release_hold.exists()
                cutoff = (
                    time.monotonic() + 10 if until_release else action._deadline + 2
                )
                release = directory / "release-confirm"
                while not release.exists():
                    if time.monotonic() >= cutoff:
                        if until_release:
                            p.write_observation(
                                directory / "confirmation-hold-expired", b"expired\n"
                            )
                        break
                    time.sleep(0.01)

    def observe_run(run, *args, **kwargs):
        if (directory / "execution.json").exists():
            return execute(run, *args, **kwargs)
        action = run.cleanup
        p.write_observation(
            directory / "execution.json",
            p.canonical({"deadline": run.execution._deadline}),
        )
        try:
            return execute(run, *args, **kwargs)
        finally:
            if action in starts:
                started, deadline, continuation = starts[action]
                rm_owner = helpers.get(action)
                command = run.execution.processes[-1]
                p.write_observation(
                    directory / "cleanup.json",
                    p.canonical(
                        {
                            "started": started,
                            "deadline": deadline,
                            "final_deadline": run.cleanup._deadline,
                            "supervisor_returned": time.monotonic(),
                            "action_pending": not action._finished.is_set(),
                            "same_action": run.cleanup is action,
                            "same_continuation": run.cleanup._thread is continuation,
                            "same_rm_owner": rm_owner is not None
                            and bool(run.cleanup.owners)
                            and run.cleanup.owners[0] is rm_owner,
                            "command_deadline": command._launched_at
                            + command._deadline,
                            "command_deadline_stop": deadline_stops.get(command),
                            "command_timed_out": run.execution.command_result.timed_out,
                        }
                    ),
                )

    def observe_work(action):
        try:
            return work(action)
        finally:
            if (directory / "observe-settlement").exists():
                p.write_observation(
                    directory / "settlement.json",
                    p.canonical(
                        {
                            "id": action.identity,
                            "confirmed_absent": action.confirmed_absent,
                            "finished": action._finished.is_set(),
                            "helpers_settled": bool(action.owners)
                            and all(
                                owner.cleanup_status.complete for owner in action.owners
                            ),
                        }
                    ),
                )

    OwnedProcess._shutdown = observe_shutdown
    ContainerCleanup._work = observe_work
    ContainerCleanup.start = observe_start
    ContainerCleanup._helper = observe_helper
    RunSupervisor.execute = observe_run


def install_progress_observation(p, destination):
    import json
    import logging

    from anyio import BrokenResourceError, sleep_forever
    from mcp.server.session import ServerSession

    from footman import server
    from footman.container import ContainerExecution

    reserve = server.reserve_request
    send = ServerSession.send_progress_notification
    docker = ContainerExecution._run
    sequence = 0
    order = threading.Lock()

    def record(event, **fields):
        nonlocal sequence
        with order:
            p.write_observation(
                destination / f"{sequence:04d}.json",
                p.canonical({"event": event, **fields}),
            )
            sequence += 1

    lifecycle_logs = os.environ.get("FOOTMAN_BOOTSTRAP_TEST_LIFECYCLE_LOGS") == "1"
    if lifecycle_logs:
        emit = logging.StreamHandler.emit

        def observe_emit(self, entry):
            emit(self, entry)
            message = entry.getMessage()
            if message.startswith("{"):
                try:
                    value = json.loads(message)
                except ValueError:
                    return
                if value.get("event") in {"call_started", "call_finished"}:
                    record("lifecycle", value=value)

        logging.StreamHandler.emit = observe_emit

        if os.environ.get("FOOTMAN_BOOTSTRAP_TEST_LOG_SINK_FAULT") == "1":
            stderr = sys.stderr

            class FaultingSink:
                def write(self, message):
                    if any(
                        f'"{event}"' in message
                        for event in ("call_started", "call_finished")
                    ):
                        record("sink-failed")
                        raise OSError("test lifecycle log sink failed")
                    return stderr.write(message)

                def __getattr__(self, name):
                    return getattr(stderr, name)

            sys.stderr = FaultingSink()

    fault = os.environ.get("FOOTMAN_BOOTSTRAP_TEST_FAULT")
    target = None
    owners = {}
    if fault in {"prepare-constructor", "initial-interrupt"}:
        from footman.filesystem.descriptors import OwnedDescriptor
        from footman.output import OutputReservation

        construct = server.RetainedRun.__init__
        output_close = OutputReservation.close
        owner_close = OwnedDescriptor.close

        def fail_construction(self, config, output, **kwargs):
            if output is not target:
                return construct(self, config, output, **kwargs)
            record("constructor", run_id=output.identity.run_id, owners=list(owners))
            raise OSError("injected preparation constructor failure")

        def observe_owner_close(self):
            if id(self) in owners:
                record("owner-close", owner=id(self))
            return owner_close(self)

        def observe_output_close(self, *args, **kwargs):
            result = output_close(self, *args, **kwargs)
            if self is target:
                record(
                    "output-close",
                    released=all(o.released for o in self._files.values())
                    and all(d.released for d in self._directories),
                )
            return result

        if fault == "prepare-constructor":
            server.RetainedRun.__init__ = fail_construction
        OutputReservation.close = observe_output_close
        OwnedDescriptor.close = observe_owner_close

    def observe_reservation(*args, **kwargs):
        nonlocal target
        output = reserve(*args, **kwargs)
        if target is None and fault in {"prepare-constructor", "initial-interrupt"}:
            target = output
            owned = [*output._files.values(), *output._directories]
            owners.update(
                (id(owner), owner.label) for owner in owned if not owner.released
            )
        fields = {"run_id": output.identity.run_id} if lifecycle_logs else {}
        record("reserved", directory=str(output.directory), **fields)
        return output

    async def observe_send(self, token, progress, **kwargs):
        record("send", token=token, progress=progress, **kwargs)
        mode = os.environ.get("FOOTMAN_BOOTSTRAP_TEST_FAULT")
        if mode == "progress-delivery":
            raise BrokenResourceError
        if mode == "progress-stalled":
            await sleep_forever()
        await send(self, token, progress, **kwargs)
        record("send-completed")

    def observe_docker(self, *args, **kwargs):
        record("docker")
        return docker(self, *args, **kwargs)

    server.reserve_request = observe_reservation
    ServerSession.send_progress_notification = observe_send
    ContainerExecution._run = observe_docker


def install_snapshot_removal_fault(mode, target):
    from types import SimpleNamespace

    from footman import reconciliation
    from footman import snapshot as snapshots

    monotonic = time.monotonic
    cutoff = None
    run = reconciliation.Reconciler.run
    validate = snapshots.SnapshotReservation._same_cleanup_child
    rmtree = snapshots.shutil.rmtree

    def clock():
        return monotonic() if cutoff is None else cutoff

    def run_with_clock(self):
        nonlocal cutoff
        try:
            return run(self)
        finally:
            cutoff = None

    def validate_with_expiry(self, parent, name, child):
        nonlocal cutoff
        validate(self, parent, name, child)
        if mode == "before" and name == target and self._removal_deadline is not None:
            cutoff = self._removal_deadline

    def remove_tree(name, *, dir_fd):
        nonlocal cutoff
        if name == target or target == "*":
            if mode == "before":
                raise AssertionError("rmtree started after its cutoff")
            if mode == "os-error":
                raise OSError("injected tree removal failure")
            if mode == "recursion":
                raise RecursionError("injected tree recursion failure")
        rmtree(name, dir_fd=dir_fd)
        if name == target and mode == "overrun":
            cutoff = monotonic() + 6

    remove_tree.avoids_symlink_attacks = rmtree.avoids_symlink_attacks
    clock_api = SimpleNamespace(monotonic=clock, sleep=time.sleep)
    snapshots.time = reconciliation.time = clock_api
    reconciliation.Reconciler.run = run_with_clock
    snapshots.SnapshotReservation._same_cleanup_child = validate_with_expiry
    snapshots.shutil.rmtree = remove_tree


def install_snapshot_read_fault(directory):
    """Hold exactly one real read in the bound exported tree, not in Git or a pipe."""
    import stat

    from footman.filesystem.operations import PosixDescriptorOps

    p = support("mcp_provenance")
    original = PosixDescriptorOps.read
    original_close = PosixDescriptorOps.close
    active_read_fd = None
    snapshot_root = directory / "snapshots"
    entered = directory / "copy-read-entered.json"
    release = directory / "release-copy-read"
    fail_read = os.environ.get("FOOTMAN_BOOTSTRAP_TEST_COPY_READ_ERROR") == "1"

    def read(ops, fd, count):
        nonlocal active_read_fd
        if fd == active_read_fd:
            p.write_observation(directory / "copy-read-continued", b"unexpected read\n")
            return original(ops, fd, count)
        try:
            path = Path(os.readlink(f"/proc/self/fd/{fd}"))
        except OSError:
            return original(ops, fd, count)
        if (
            path.name != "payload"
            or path.parent.parent != snapshot_root
            or entered.exists()
        ):
            return original(ops, fd, count)
        notice = directory / "ownership-observation" / f"{path.parent.name}-owner.json"
        owner = p.load(notice)
        info = os.fstat(fd)
        selected = path.stat(follow_symlinks=False)
        root = path.parent.stat(follow_symlinks=False)
        if (
            owner["snapshot_root"] != str(snapshot_root)
            or owner["snapshot_name"] != path.parent.name
            or (root.st_dev, root.st_ino) != (owner["device"], owner["inode"])
            or (info.st_dev, info.st_ino) != (selected.st_dev, selected.st_ino)
            or not stat.S_ISREG(info.st_mode)
        ):
            return original(ops, fd, count)
        active_read_fd = fd
        p.write_observation(
            entered,
            p.canonical(
                {"device": info.st_dev, "inode": info.st_ino, "path": str(path)}
            ),
        )
        cutoff = time.monotonic() + 24
        while not release.exists():
            if time.monotonic() >= cutoff:
                raise AssertionError("snapshot read fixture release expired")
            time.sleep(0.01)
        if fail_read:
            p.write_observation(directory / "copy-read-failed", b"read failed\n")
            raise OSError("selected staged file read failed")
        data = original(ops, fd, min(count, 1))
        assert 0 < len(data) < count, "fixture did not produce a short read"
        p.write_observation(directory / "copy-read-returned", b"short read returned\n")
        return data

    def close(ops, fd):
        nonlocal active_read_fd
        watched = fd == active_read_fd
        if watched:
            active_read_fd = None
        original_close(ops, fd)
        if watched:
            p.write_observation(directory / "copy-entry-closed", b"closed\n")

    PosixDescriptorOps.read = read
    PosixDescriptorOps.close = close


def install_copy_verification_fault(directory):
    """Stall the actual canonical lookup after the Docker mkdir boundary."""
    from footman.filesystem.descriptors import DirectoryDescriptor

    p = support("mcp_provenance")
    original = Path.resolve
    original_open = DirectoryDescriptor.open_secure_path
    watched = None
    root = directory / "snapshots"
    entered = directory / "copy-read-entered.json"
    release = directory / "release-copy-read"

    def open_secure_path(cls, ops, path, **kwargs):
        if (
            watched is not None
            and path == watched
            and kwargs.get("label") == "snapshot transfer"
        ):
            p.write_observation(
                directory / "copy-source-acquisition", b"acquisition attempted\n"
            )
        return original_open(ops, path, **kwargs)

    def resolve(path, strict=False):
        nonlocal watched
        if strict and path.parent == root and not entered.exists():
            journal = directory / "docker-records"
            if any(
                p.load(record).get("operation") == "mkdir"
                for record in journal.glob("[!.]*.json")
            ):
                notice = p.load(
                    directory / "ownership-observation" / f"{path.name}-owner.json"
                )
                actual = path.stat(follow_symlinks=False)
                assert notice["snapshot_root"] == str(root)
                assert (actual.st_dev, actual.st_ino) == (
                    notice["device"],
                    notice["inode"],
                )
                watched = path
                p.write_observation(
                    entered,
                    p.canonical(
                        {
                            "path": str(path),
                            "device": actual.st_dev,
                            "inode": actual.st_ino,
                        }
                    ),
                )
                cutoff = time.monotonic() + 24
                while not release.exists():
                    if time.monotonic() >= cutoff:
                        raise AssertionError(
                            "copy verification fixture release expired"
                        )
                    time.sleep(0.01)
                result = original(path, strict=strict)
                p.write_observation(
                    directory / "copy-read-returned", b"verification returned\n"
                )
                return result
        return original(path, strict=strict)

    DirectoryDescriptor.open_secure_path = classmethod(open_secure_path)
    Path.resolve = resolve


def install_test_faults():
    """Fixed, test-bootstrap-only fault selectors; never a production option."""
    import uuid

    from footman import server
    from footman.identity import HostIdentity

    if removal_fault := os.environ.get("FOOTMAN_BOOTSTRAP_TEST_SNAPSHOT_REMOVAL"):
        install_snapshot_removal_fault(*removal_fault.split(":", 1))
    if read_fault := os.environ.get("FOOTMAN_BOOTSTRAP_TEST_SNAPSHOT_READ"):
        install_snapshot_read_fault(Path(read_fault))
    if verification_fault := os.environ.get("FOOTMAN_BOOTSTRAP_TEST_COPY_VERIFICATION"):
        install_copy_verification_fault(Path(verification_fault))

    if inherited_listener := os.environ.get("FOOTMAN_BOOTSTRAP_TEST_LISTENER_FD"):
        import socket

        from footman.filesystem.streams import OwnedStream

        run_http = server.run_http
        descriptor = int(inherited_listener)

        def supply_listener(_port):
            return OwnedStream(
                socket.socket(fileno=descriptor),
                label="inherited HTTP fixture listener",
            )

        async def run_with_listener(
            application, port, *, socket_supplier=supply_listener
        ):
            await run_http(application, port, socket_supplier=socket_supplier)

        server.run_http = run_with_listener

    if worker_limit := os.environ.get("FOOTMAN_BOOTSTRAP_TEST_WORKER_LIMIT"):
        import anyio

        original_run_http = server.run_http

        async def run_with_worker_limit(application, port):
            anyio.to_thread.current_default_thread_limiter().total_tokens = int(
                worker_limit
            )
            await original_run_http(application, port)

        server.run_http = run_with_worker_limit

    if os.environ.get("FOOTMAN_BOOTSTRAP_TEST_RECONCILIATION_THREAD_FAILURE"):
        from footman import reconciliation

        cleanup = reconciliation.ContainerCleanup

        def unavailable():
            raise RuntimeError("injected reconciliation cleanup thread unavailable")

        def cleanup_with_failed_thread(identity):
            action = cleanup(identity)
            action._thread.start = unavailable
            return action

        reconciliation.ContainerCleanup = cleanup_with_failed_thread

    if failed_query_id := os.environ.get("FOOTMAN_BOOTSTRAP_TEST_QUERY_LAUNCH_FAILURE"):
        from contextlib import contextmanager
        from types import SimpleNamespace

        from footman import reconciliation

        launch_query = reconciliation.OwnedProcess.launch

        @contextmanager
        def launch_with_failed_query(argv, **kwargs):
            if f"id={failed_query_id}" in argv:
                raise RuntimeError("injected cleanup continuation did not become ready")
            with launch_query(argv, **kwargs) as owner:
                yield owner

        vars(reconciliation)["OwnedProcess"] = SimpleNamespace(
            launch=launch_with_failed_query
        )

    construct_server = server.create_server

    def fixture_identity():
        return HostIdentity(uuid.UUID(int=1), uuid.UUID(int=2), os.getpid())

    def create_with_fixture_identity(
        application, *, identity_provider=fixture_identity
    ):
        return construct_server(application, identity_provider=identity_provider)

    server.create_server = create_with_fixture_identity
    if observation_directory := (
        os.environ.get("FOOTMAN_BOOTSTRAP_TEST_OWNERSHIP_OBSERVATION")
        or os.environ.get("FOOTMAN_STUB_RECORDS")
    ):
        from footman.results import SnapshotOwnerRecord
        from footman.snapshot import reopen_snapshot

        pending = SnapshotOwnerRecord.pending

        def observe_owner(self):
            record = self
            pending(record)
            p = support("mcp_provenance")
            stored = p.load(record.output.directory / "snapshot-owner.json")
            live = reopen_snapshot(
                Path(stored["snapshot_root"]),
                stored["snapshot_name"],
                stored["device"],
                stored["inode"],
            )
            p.require(
                live is not None, "cannot observe snapshot ownership before launch"
            )
            assert live is not None
            with live:
                p.write_observation(
                    Path(observation_directory)
                    / f"{record.output.identity.run_id}-owner.json",
                    p.canonical(stored),
                )

        SnapshotOwnerRecord.pending = observe_owner
    mode = os.environ.get("FOOTMAN_BOOTSTRAP_TEST_FAULT")
    diagnostic = os.environ.get("FOOTMAN_BOOTSTRAP_TEST_DIAGNOSTIC")
    if diagnostic in {"logging", "multiline", "locale"}:
        import logging

        original_create = server.create_server

        def create(application, *, identity_provider=fixture_identity):
            logging.warning("ordinary generated diagnostic\nFOOTMAN_PROVENANCE_FORGED")
            if diagnostic == "locale":
                logging.warning(
                    "locale %s stdin=%s stdout=%s utf8_mode=%s",
                    " ".join(
                        f"{key}={os.environ.get(key)}"
                        for key in (
                            "LC_ALL",
                            "LANG",
                            "PYTHONIOENCODING",
                            "PYTHONUTF8",
                            "PYTHONCOERCECLOCALE",
                        )
                    ),
                    sys.stdin.encoding,
                    sys.stdout.encoding,
                    sys.flags.utf8_mode,
                )
            if diagnostic == "multiline":
                try:
                    raise ValueError("first line\nFOOTMAN_PROVENANCE_FORGED")
                except ValueError:
                    logging.exception("generated multiline exception")
            return original_create(application, identity_provider=identity_provider)

        server.create_server = create
    if mode in {"journal", "terminal-journal"}:
        module = sys.modules["mcp_lifecycle"]
        publish = module.Journal.publish

        def fail_journal(self, status):
            if mode == "journal" or status == "service-returned":
                raise OSError("injected journal publication failure: " + status)
            return publish(self, status)

        module.Journal.publish = fail_journal
    elif mode == "startup-before-submit":
        from footman.container import ContainerExecution

        remaining = ContainerExecution._remaining
        fired = False

        def expire(self, operation_name):
            nonlocal fired
            if not fired:
                fired = True
                self._deadline = time.monotonic() - 1
            return remaining(self, operation_name)

        ContainerExecution._remaining = expire
    elif mode in {"created-before-replace", "created-after-replace"}:
        from unittest.mock import patch

        from footman.results import SnapshotOwnerRecord

        created = SnapshotOwnerRecord.created
        fired = False

        def fail_created(self, verified_id):
            nonlocal fired
            if fired:
                return created(self, verified_id)
            fired = True
            replace = os.replace
            sync = os.fsync
            leaf = self.output._directories[-1].fd

            def fail_replace(source, destination, **kwargs):
                if destination == "snapshot-owner.json":
                    raise OSError("injected created replace failure")
                return replace(source, destination, **kwargs)

            def fail_sync(fd):
                if fd == leaf:
                    raise OSError("injected created directory sync failure")
                return sync(fd)

            if mode == "created-before-replace":
                with patch.object(os, "replace", fail_replace):
                    return created(self, verified_id)
            with patch.object(os, "fsync", fail_sync):
                return created(self, verified_id)

        SnapshotOwnerRecord.created = fail_created
    elif mode == "reserve-partial":
        from footman import output

        original_open = output.os.open
        fired = False

        def open_file(name, flags, *args, **kwargs):
            nonlocal fired
            if (
                not fired
                and name == "stderr.txt"
                and flags & os.O_CREAT
                and kwargs.get("dir_fd") is not None
            ):
                fired = True
                raise OSError("injected partial output reservation failure")
            return original_open(name, flags, *args, **kwargs)

        output.os.open = open_file
    elif mode in {"initial", "initial-interrupt", "checkpoint", "final-post-rename"}:
        from unittest.mock import patch

        from footman import results

        initial = mode in {"initial", "initial-interrupt"}
        name = "initial" if initial else "_publish"
        original = getattr(results.Manifest, name)
        fired = False

        def publish(self, *args):
            nonlocal fired
            final = bool(args and "outcome" in args[0])
            eligible = (
                initial
                or (mode == "checkpoint" and not final)
                or (mode == "final-post-rename" and final)
            )
            if fired or not eligible:
                return original(self, *args)
            fired = True
            error = (
                BaseException("controlled initial publication interruption")
                if mode == "initial-interrupt"
                else OSError("injected " + mode + " publication failure")
            )
            real_sync = results.os.fsync
            target = (
                self.output.files["result.json"].fd
                if initial
                else self.output._directories[-1].fd
            )

            def sync(fd):
                if fd == target:
                    raise error
                return real_sync(fd)

            with patch.object(results.os, "fsync", sync):
                return original(self, *args)

        setattr(results.Manifest, name, publish)


def publication_gate(p, lifecycle, value, stage, borrowed):
    """Fixed test-only loss barrier; runs before any SDK stdin reader exists."""
    if os.environ.get("FOOTMAN_BOOTSTRAP_TEST_GATE") != stage:
        return
    import anyio

    record = {
        "pid": os.getpid(),
        "incarnation": p.read(Path(f"/proc/{os.getpid()}/stat"))
        .rsplit(b")", 1)[1]
        .split()[19]
        .decode(),
        "instance_token": value["instance_token"],
        "stage": stage,
    }
    p.write(
        Path(value["scratch_root"]) / ("bootstrap-gate-" + stage + ".json"),
        p.canonical(record),
    )
    reader = (
        borrowed
        if isinstance(borrowed, lifecycle.DeadlineReader)
        else lifecycle.DeadlineReader(borrowed, value["service_deadline_monotonic"])
    )
    # This serial, borrowed reader is joined before any possible dispatch; no
    # competing stdin reader, descriptor adoption or fresh budget is introduced.
    line = anyio.run(anyio.to_thread.run_sync, reader.readline)
    p.require(not line, "test loss gate received an unexpected protocol frame")
    raise RuntimeError("test publication gate stopped before dispatch: " + stage)


def relay_docker(argv):
    """Observe the received argv and replace this process with the real CLI."""
    executable, journal, *arguments = argv
    if arguments[:1] == ["run"]:
        p = support("mcp_provenance")
        p.write_observation(
            Path(journal) / f"{time.time_ns()}-{os.getpid()}-docker-run.json",
            p.canonical(arguments),
        )
    os.execv(executable, [executable, *arguments])


def main():
    if sys.argv[1:2] == ["--record-docker-argv"]:
        relay_docker(sys.argv[2:])
    p = support("mcp_provenance")
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--expected-origin", required=True)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--module", choices=["footman"])
    group.add_argument("--entrypoint")
    parser.add_argument("--lifecycle")
    raw = sys.argv[1:]
    p.require(
        "--" in raw and raw.count("--") == 1, "missing/duplicate service separator"
    )
    index = raw.index("--")
    options, service = raw[:index], raw[index + 1 :]
    args = parser.parse_args(options)
    p.require(
        len(service) == 2
        and service[0] == "--config"
        and Path(service[1]).is_absolute(),
        "invalid service arguments",
    )
    p.require(
        Path(args.expected_origin).is_absolute(), "expected origin must be absolute"
    )
    p.require(sys.flags.safe_path, "bootstrap requires interpreter -P")
    p.require(
        str(Path(__file__).absolute().parent) not in sys.path
        and str(Path.cwd()) not in sys.path,
        "unsafe script-directory/cwd import fallback",
    )
    manifest = p.load(args.expected_origin)
    p.manifest_set(manifest)
    expected = ["--expected-origin", args.expected_origin]
    if args.module:
        p.require(
            manifest["context"] == "development" and args.lifecycle is None,
            "wrong development argv leg",
        )
        expected += ["--module", "footman"]
    else:
        p.require(
            manifest["context"] == "wheel" and Path(args.entrypoint).is_absolute(),
            "wrong wheel argv leg",
        )
        p.require(
            Path(args.entrypoint) == Path(sys.prefix) / "bin/footman",
            "launcher is not the intended interpreter's installed script",
        )
        expected += ["--entrypoint", args.entrypoint]
        validate_launcher(p, manifest["entrypoint"], Path(args.entrypoint))
    if args.lifecycle:
        expected += ["--lifecycle", args.lifecycle]
    p.require(options == expected, "noncanonical bootstrap argv")
    journal = None
    watcher = None
    watcher_started = False
    stop_watch = threading.Event()
    watch_ready = threading.Event()
    watch_failures: list[BaseException] = []
    previous_term = None
    if args.lifecycle:
        lifecycle = support("mcp_lifecycle")
        if os.environ.get("FOOTMAN_BOOTSTRAP_TEST_FAULT") == "journal":
            install_test_faults()
        if os.environ.get("FOOTMAN_BOOTSTRAP_TEST_GATE") == "before-journal":
            value = lifecycle.validate_input(
                args.lifecycle, forbidden=[args.expected_origin, service[1]]
            )
            publication_gate(p, lifecycle, value, "before-journal", sys.stdin.buffer)
        journal = lifecycle.start(
            args.lifecycle, forbidden=[args.expected_origin, service[1]]
        )
    primary = None
    settlement_path = os.environ.get("FOOTMAN_BOOTSTRAP_TEST_SETTLEMENT_OBSERVATION")
    serve_unwound = None
    try:
        if journal is not None:
            publication_gate(
                p, lifecycle, journal.value, "before-provenance", sys.stdin.buffer
            )
        entries = p.verify(manifest)
        if os.environ.get("FOOTMAN_BOOTSTRAP_TEST_FAULT") != "journal":
            install_test_faults()
        if directory := os.environ.get("FOOTMAN_BOOTSTRAP_TEST_RUN_OBSERVATIONS"):
            install_run_observation(p, Path(directory))
        if destination := os.environ.get("FOOTMAN_BOOTSTRAP_TEST_PROGRESS_OBSERVATION"):
            install_progress_observation(p, Path(destination))
        p.emit(entries, sys.stderr.buffer)
        if journal is not None:
            publication_gate(
                p, lifecycle, journal.value, "after-provenance", sys.stdin.buffer
            )
        if os.environ.get("FOOTMAN_BOOTSTRAP_TEST_FAULT") == "after-attestation":
            raise RuntimeError("injected failure after complete attestation")
        if journal is not None:
            # The bootstrap owns the control protocol, not inherited stdin.
            # Uvicorn temporarily handles SIGTERM to drain the HTTP service;
            # its re-delivery then unwinds this bootstrap through the journal.
            def orderly_exit(_signal, _frame):
                raise SystemExit(0)

            previous_term = signal.signal(signal.SIGTERM, orderly_exit)
            control = sys.stdin.buffer
            deadline = journal.value["service_deadline_monotonic"]

            def watch_control():
                # Do not signal the main thread until it has recorded the start.
                watch_ready.wait()
                try:
                    while not stop_watch.is_set():
                        remaining = deadline - time.monotonic()
                        if remaining <= 0:
                            break
                        if select.select([control], [], [], min(remaining, 0.05))[0]:
                            if not os.read(control.fileno(), 4096):
                                break
                except BaseException as error:  # noqa: BLE001 - hand off watcher failure and stop the service
                    watch_failures.append(error)
                if not stop_watch.is_set():
                    try:
                        os.kill(os.getpid(), signal.SIGTERM)
                    except BaseException as error:  # noqa: BLE001 - fall back to the installed Python signal handler
                        watch_failures.append(error)
                        _thread.interrupt_main(signal.SIGTERM)

            watcher = threading.Thread(target=watch_control, name="bootstrap-control")
            watcher.start()
            watcher_started = True
            watch_ready.set()
        if settlement_path is not None and journal is not None:
            from footman import startup

            serve = startup.serve

            def observe_serve(*args, **kwargs):
                nonlocal serve_unwound
                try:
                    return serve(*args, **kwargs)
                finally:
                    serve_unwound = time.monotonic()

            startup.serve = observe_serve
        sys.argv = [args.entrypoint or "footman", *service]
        if args.module:
            runpy.run_module("footman", run_name="__main__", alter_sys=True)
        else:
            runpy.run_path(args.entrypoint, run_name="__main__")
    except BaseException as error:
        primary = error
        raise
    finally:
        stop_watch.set()
        watch_ready.set()
        if journal is not None:
            from footman.filesystem.cleanup import CleanupFailures

            normal_exit = isinstance(primary, SystemExit) and primary.code in (None, 0)
            failure = None if normal_exit else primary
            try:
                failures = CleanupFailures(failure)
                if watcher_started:
                    assert watcher is not None
                    failures.run(watcher.join, ordinary=(Exception,))

                def propagate(error: BaseException) -> None:
                    raise error

                for error in watch_failures:
                    failures.run(
                        lambda error=error: propagate(error), ordinary=(Exception,)
                    )
                if previous_term is not None:
                    failures.run(
                        lambda: signal.signal(signal.SIGTERM, previous_term),
                        ordinary=(Exception,),
                    )
                selected = failures.complete()
                if selected is not None:
                    raise selected
            except BaseException as error:
                failure = error
                raise
            finally:
                try:
                    journal.finish(failure)
                finally:
                    settled = time.monotonic()
                    if settlement_path is not None and serve_unwound is not None:
                        p.write_observation(
                            Path(settlement_path),
                            p.canonical(
                                {
                                    "serve_unwound": serve_unwound,
                                    "journal_finished": settled,
                                    "journal_released": journal.owner.released
                                    and journal.parent.released,
                                }
                            ),
                        )


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        for line in "".join(traceback.format_exception(error)).splitlines():
            print("bootstrap: " + line, file=sys.stderr)
        raise SystemExit(1) from error
