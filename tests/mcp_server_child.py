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
            if (
                operation is action.operations[1]
                and (directory / "hold-confirmation").exists()
            ):
                # The native helper has its own shorter timeout. Keep its
                # confirmation continuation pending so the supervisor must
                # reach the original action cutoff rather than settle early.
                cutoff = action._deadline + 2
                while (
                    time.monotonic() < cutoff
                    and not (directory / "release-confirm").exists()
                ):
                    time.sleep(0.01)

    def observe_run(run, *args, **kwargs):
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

    OwnedProcess._shutdown = observe_shutdown
    ContainerCleanup.start = observe_start
    ContainerCleanup._helper = observe_helper
    RunSupervisor.execute = observe_run


def install_progress_observation(p, destination):
    from anyio import BrokenResourceError, sleep_forever
    from mcp.server.session import ServerSession

    from footman import server
    from footman.container import ContainerExecution

    reserve = server.reserve_request
    send = ServerSession.send_progress_notification
    docker = ContainerExecution._run
    sequence = 0

    def record(event, **fields):
        nonlocal sequence
        p.write_observation(
            destination / f"{sequence:04d}.json",
            p.canonical({"event": event, **fields}),
        )
        sequence += 1

    def observe_reservation(*args, **kwargs):
        output = reserve(*args, **kwargs)
        record("reserved", directory=str(output.directory))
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


def install_test_faults():
    """Fixed, test-bootstrap-only fault selectors; never a production option."""
    mode = os.environ.get("FOOTMAN_BOOTSTRAP_TEST_FAULT")
    diagnostic = os.environ.get("FOOTMAN_BOOTSTRAP_TEST_DIAGNOSTIC")
    if diagnostic in {"logging", "multiline", "locale"}:
        import logging

        from footman import server

        original_create = server.create_server

        def create(application):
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
            return original_create(application)

        server.create_server = create
    if mode in {"journal", "terminal-journal"}:
        module = sys.modules["mcp_lifecycle"]
        publish = module.Journal.publish

        def fail_journal(self, status):
            if mode == "journal" or status == "service-returned":
                raise OSError("injected journal publication failure: " + status)
            return publish(self, status)

        module.Journal.publish = fail_journal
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
    elif mode in {"initial", "checkpoint", "final-post-rename"}:
        from unittest.mock import patch

        from footman import results

        name = "initial" if mode == "initial" else "_publish"
        original = getattr(results.Manifest, name)
        fired = False

        def publish(self, *args):
            nonlocal fired
            final = bool(args and "outcome" in args[0])
            eligible = (
                mode == "initial"
                or (mode == "checkpoint" and not final)
                or (mode == "final-post-rename" and final)
            )
            if fired or not eligible:
                return original(self, *args)
            fired = True
            error = OSError("injected " + mode + " publication failure")
            real_sync = results.os.fsync
            target = (
                self.output.files["result.json"].fd
                if mode == "initial"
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


def main():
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
