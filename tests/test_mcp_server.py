"""Real SDK/HTTP service contracts."""

import json
import logging
from datetime import UTC, datetime
from pathlib import Path

import pytest

from tests.test_mcp_transport import support

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("context", ["development", "wheel"])
def test_real_server_initialization_and_exact_phase_only_discovery(
    tmp_path, context, admission
):
    support("mcp_contract_support").exercise_discovery(
        ROOT, tmp_path, context, admission=admission.shared_pool
    )


@pytest.mark.parametrize(
    "arguments",
    [
        {"phase": ""},
        {"phase": ".."},
        {"phase": "a/b"},
        {"phase": 1},
        {"command": ["evil"]},
        {"config": "other"},
        {},
    ],
)
def test_real_server_invalid_input_has_no_run_side_effects(tmp_path, arguments):
    support("mcp_contract_support").exercise_invalid_request(ROOT, tmp_path, arguments)


@pytest.mark.parametrize("status", [0, 7, 127])
def test_dev_exec_status_and_streams_real_mcp(tmp_path, status):
    support("mcp_contract_support").exercise_response(ROOT, tmp_path, "command", status)


@pytest.mark.parametrize("failure", ["launch", "inspect", "mkdir", "copy"])
def test_real_server_precommand_failure_has_null_status_and_created_paths(
    tmp_path, failure
):
    support("mcp_contract_support").exercise_response(ROOT, tmp_path, failure, 9)


@pytest.mark.parametrize("stage", ["initial", "checkpoint", "final-post-rename"])
def test_publication_error_real_mcp_and_next_request_same_server(tmp_path, stage):
    support("mcp_contract_support").exercise_publication(ROOT, tmp_path, stage)


@pytest.mark.sleepy
def test_sdk_request_timeout_precedes_launcher_expiry(tmp_path):
    support("mcp_contract_support").exercise_protocol_timeout(ROOT, tmp_path)


@pytest.mark.sleepy
@pytest.mark.parametrize(
    "scenario",
    ["disconnect", "concurrent"],
)
def test_real_client_disconnect_supervision_without_retry(tmp_path, scenario):
    support("mcp_contract_support").exercise_supervision(ROOT, tmp_path, scenario)


@pytest.mark.parametrize(
    "scenario",
    ["logging", "multiline", "startup", "configuration", "helper-failure", "direct"],
)
def test_real_server_generated_stderr_namespace_and_protocol_purity(tmp_path, scenario):
    support("mcp_contract_support").exercise_diagnostics(ROOT, tmp_path, scenario)


@pytest.mark.parametrize("level", ["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"])
def test_diagnostic_formatter_timestamps_record_creation(level):
    from footman.server import DiagnosticFormatter

    try:
        raise ValueError("first line\nFOOTMAN_PROVENANCE_FORGED")
    except ValueError as error:
        record = logging.LogRecord(
            "test.library",
            logging.getLevelNamesMapping()[level],
            __file__,
            1,
            "diagnostic\ncontinuation",
            (),
            (type(error), error, error.__traceback__),
        )
    instant = datetime(2001, 2, 3, 4, 5, 6, tzinfo=UTC)
    record.created = instant.timestamp()
    lines = (
        DiagnosticFormatter("%(levelname)s: %(message)s").format(record).splitlines()
    )
    assert lines[0].endswith(f"footman: {level}: diagnostic")
    assert lines[1] == "footman: continuation"
    assert any("Traceback (most recent call last)" in line for line in lines)
    assert lines[-1] == "footman: FOOTMAN_PROVENANCE_FORGED"
    prefix, separator, _ = lines[0].partition(" footman: ")
    assert separator, f"missing UTC timestamp: {lines[0]!r}"
    assert prefix.endswith("Z") and datetime.fromisoformat(prefix) == instant
    assert all(line.startswith("footman: ") for line in lines[1:])


@pytest.mark.parametrize("option", ["--lifecycle", "--unknown", "run", "mcp"])
def test_production_rejects_test_bootstrap_and_dispatch_options(tmp_path, option):
    support("mcp_contract_support").exercise_production_rejection(
        ROOT, tmp_path, option
    )


def test_startup_configuration_lifetime_across_real_client_requests(tmp_path):
    support("mcp_contract_support").exercise_configuration_lifetime(ROOT, tmp_path)


def _lifecycle_messages(stderr):
    messages = []
    for prefix, value in support("mcp_contract_support").lifecycle_records(stderr):
        assert prefix.endswith(b"Z")
        datetime.fromisoformat(prefix.decode("ascii"))
        messages.append(value)
    return messages


@pytest.mark.parametrize(
    "mode, phase",
    [
        ("normal", "test_log"),
        ("normal", None),
        ("dispatch", "test_log"),
        ("publication", "test_log"),
        ("refused", "test_log"),
    ],
)
def test_http_lifecycle_records_configured_argv_and_observed_result(
    tmp_path, mode, phase
):
    import time

    import anyio

    service = support("mcp_contract_support")
    argv = ["image-tool", "two words", '"literal"\nnext line']
    world = service.world(ROOT, tmp_path, extra_fields={"command_argv": argv})
    observation = tmp_path / "ordered-observations"
    observation.mkdir()
    world["env"].update(
        FOOTMAN_BOOTSTRAP_TEST_PROGRESS_OBSERVATION=str(observation),
        FOOTMAN_BOOTSTRAP_TEST_LIFECYCLE_LOGS="1",
    )
    if mode == "publication":
        world["env"]["FOOTMAN_BOOTSTRAP_TEST_FAULT"] = "final-post-rename"
    if mode == "refused":
        world["env"]["FOOTMAN_BOOTSTRAP_TEST_FAULT"] = "reserve-partial"
    release = tmp_path / "release-command"
    journal = service.install_docker(
        world,
        failure="launch" if mode == "dispatch" else "command",
        status=9 if mode == "dispatch" else 0,
        release_gates={"command": str(release)} if mode == "normal" else None,
    )

    async def invoke():
        async with service.client(world) as (session, transport):
            startup = service.records(journal)
            started = time.monotonic()
            result = None

            async def call():
                nonlocal result
                result = await session.call_tool(
                    "run_privileged_command",
                    {} if phase is None else {"phase": phase},
                    progress_callback=on_progress,
                )

            hold = 0.0
            if mode == "normal":
                with anyio.fail_after(8):
                    async with anyio.create_task_group() as calls:
                        try:
                            calls.start_soon(call)
                            while not any(
                                row["operation"] == "command"
                                for row in service.records(journal)
                            ):
                                await anyio.sleep(0.02)
                            held_at = time.monotonic()
                            await anyio.sleep(0.05)
                            assert result is None
                            hold = time.monotonic() - held_at
                        finally:
                            service.p.write_observation(release, b"release\n")
            else:
                await call()
            assert result is not None
            duration = time.monotonic() - started
        return startup, result, (hold, duration), bytes(transport.stderr_tail)

    async def on_progress(_value, _total, message):
        progress.append(message)

    progress = []
    startup, result, (hold, duration), stderr = anyio.run(invoke)
    response = result.structuredContent
    rows = service.records(observation)
    messages = _lifecycle_messages(stderr)
    if mode == "refused":
        assert result.isError and response["outcome"] == "output_failed"
        assert not progress and not rows and service.records(journal) == startup
        assert not messages
        return

    assert result.isError is (mode != "normal")
    reservation = next(row for row in rows if row["event"] == "reserved")
    sent = next(row for row in rows if row["event"] == "send")
    dispatch = next(row for row in rows if row["event"] == "docker")
    (message,) = progress
    progress_run_id = json.loads(message)["run_id"]
    assert Path(response["resultPath"]).parent == Path(reservation["directory"])
    assert len(service.records(journal)) > len(startup)
    assert [event["event"] for event in messages] == ["call_started", "call_finished"]
    start, finish = messages
    assert start == {
        "event": "call_started",
        "run_id": reservation["run_id"],
        "phase": phase,
        "command_argv": argv,
    }
    assert progress_run_id == start["run_id"] == finish["run_id"]
    assert hold <= finish["elapsed_seconds"] <= duration
    assert finish["outcome"] == response["outcome"]
    assert finish["return_code"] == response["return_code"]
    assert finish["cleanup"] == response["diagnostics"]["cleanup"]
    assert (
        rows.index(reservation)
        < rows.index({"event": "lifecycle", "value": start})
        < rows.index(sent)
        < rows.index(dispatch)
    )
    if mode != "publication":
        manifest = service.p.load(Path(response["resultPath"]))
        assert manifest["run_id"] == progress_run_id
        assert manifest["cleanup"] == finish["cleanup"]
    else:
        assert not response["diagnostics"]["manifest_finalized"]


def test_http_lifecycle_reports_expiry_and_unresolved_cleanup_before_settlement(
    tmp_path,
):
    import anyio

    from tests.test_mcp_http_admission import _peer

    service = support("mcp_contract_support")
    world = service.world(
        ROOT, tmp_path, extra_fields={"admission_timeout_seconds": 2.5}
    )
    observation = tmp_path / "ordered-observations"
    observation.mkdir()
    world["env"].update(
        FOOTMAN_BOOTSTRAP_TEST_PROGRESS_OBSERVATION=str(observation),
        FOOTMAN_BOOTSTRAP_TEST_LIFECYCLE_LOGS="1",
        FOOTMAN_BOOTSTRAP_TEST_RUN_OBSERVATIONS=str(tmp_path),
    )
    for marker in ("hold-confirmation-until-release", "observe-settlement"):
        service.p.write_observation(tmp_path / marker, b"hold\n")
    journal = service.install_docker(world)
    release = tmp_path / "release-confirm"

    def operations():
        return [row["operation"] for row in service.records(journal)]

    async def invoke():
        replies = {}
        waiter_announced = anyio.Event()

        async def progress(*_):
            waiter_announced.set()

        async with (
            service.client(world) as (session, transport),
            _peer(world["port"]) as peer,
        ):

            async def call(current, phase):
                result = await current.call_tool(
                    "run_privileged_command",
                    {"phase": phase},
                    progress_callback=progress if phase == "waiter" else None,
                )
                replies[phase] = result.structuredContent

            with anyio.fail_after(8):
                async with anyio.create_task_group() as calls:
                    try:
                        calls.start_soon(call, session, "owner")
                        while "confirm" not in operations() or "owner" not in replies:
                            await anyio.sleep(0.025)
                        # The owner's unresolved result is visible now, but its
                        # continuation still owns admission until we release it.
                        snapshots = set((tmp_path / "snapshots").iterdir())
                        calls.start_soon(call, peer, "waiter")
                        await waiter_announced.wait()
                        rows = service.records(observation)
                        waiter_events = [
                            row for row in rows if row["event"] == "reserved"
                        ]
                        assert len(waiter_events) == 2 and not release.exists()
                        while len(replies) < 2:
                            await anyio.sleep(0.025)
                        owner, waiter = replies["owner"], replies["waiter"]
                        assert owner["diagnostics"]["cleanup"]["unresolved_resources"]
                        assert (
                            waiter["outcome"] == "admission_timed_out"
                            and waiter["return_code"] is None
                        )
                        assert operations().count("launch") == 1
                        assert set((tmp_path / "snapshots").iterdir()) == snapshots
                        assert not (tmp_path / "settlement.json").exists()
                        events = [
                            row["value"]
                            for row in service.records(observation)
                            if row["event"] == "lifecycle"
                        ]
                        assert len(events) == 4, (
                            f"incomplete lifecycle before settlement: {events!r}"
                        )
                        starts = {
                            row["phase"]: row
                            for row in events
                            if row["event"] == "call_started"
                        }
                        finishes = {
                            row["run_id"]: row
                            for row in events
                            if row["event"] == "call_finished"
                        }
                        for phase, result in replies.items():
                            finish = finishes[starts[phase]["run_id"]]
                            assert finish["outcome"] == result["outcome"]
                            assert finish["return_code"] == result["return_code"]
                            assert finish["cleanup"] == result["diagnostics"]["cleanup"]
                        index = rows.index(
                            {"event": "lifecycle", "value": starts["waiter"]}
                        )
                        send_index = next(
                            i for i, row in enumerate(rows) if row["event"] == "send"
                        )
                        assert index < send_index
                    finally:
                        service.p.write_observation(release, b"release\n")
                while not (tmp_path / "settlement.json").exists():
                    await anyio.sleep(0.025)
        assert not (tmp_path / "confirmation-hold-expired").exists()
        assert len(_lifecycle_messages(bytes(transport.stderr_tail))) == 4

    anyio.run(invoke)


@pytest.mark.parametrize("mode", ["disconnect", "interrupt", "sink-failure"])
def test_http_lifecycle_preserves_owned_work_and_primary_disposition(tmp_path, mode):
    import anyio
    from mcp.shared.exceptions import McpError

    service = support("mcp_contract_support")
    world = service.world(ROOT, tmp_path)
    observation = tmp_path / "ordered-observations"
    observation.mkdir()
    world["env"].update(
        FOOTMAN_BOOTSTRAP_TEST_PROGRESS_OBSERVATION=str(observation),
        FOOTMAN_BOOTSTRAP_TEST_LIFECYCLE_LOGS="1",
    )
    if mode == "interrupt":
        world["env"]["FOOTMAN_BOOTSTRAP_TEST_FAULT"] = "initial-interrupt"
    if mode == "sink-failure":
        world["env"]["FOOTMAN_BOOTSTRAP_TEST_LOG_SINK_FAULT"] = "1"
    release = tmp_path / "release-command"
    journal = service.install_docker(
        world, release_gates={"command": str(release)} if mode == "disconnect" else None
    )

    async def after_disconnect():
        service.p.write_observation(release, b"release\n")
        while not any(
            path.stat().st_size and service.p.load(path).get("outcome") == "succeeded"
            for path in (tmp_path / "results").rglob("result.json")
        ):
            await anyio.sleep(0.02)

    seen_transport = []

    async def invoke():
        async with service.client(
            world, after_disconnect=after_disconnect if mode == "disconnect" else None
        ) as (session, transport):
            seen_transport.append(transport)

            async def call():
                result = await session.call_tool("run_privileged_command", {})
                assert not result.isError

            if mode == "disconnect":
                with anyio.fail_after(8):
                    async with anyio.create_task_group() as calls:
                        calls.start_soon(call)
                        while not any(
                            row["operation"] == "command"
                            for row in service.records(journal)
                        ):
                            await anyio.sleep(0.02)
                        calls.cancel_scope.cancel()
            elif mode == "interrupt":
                with pytest.raises(McpError):
                    await call()
            else:
                await call()
        return bytes(transport.stderr_tail)

    if mode == "interrupt":
        # The existing ASGI lifespan aborts on this BaseException; transport
        # still checks independent process settlement and both EOFs first.
        with pytest.raises(
            RuntimeError,
            match="HTTP service failed:.*controlled initial publication interruption",
        ):
            anyio.run(invoke)
        (transport,) = seen_transport
        assert transport.owner.cleanup_status.complete
        stderr = bytes(transport.stderr_tail)
    else:
        stderr = anyio.run(invoke)
    launches = sum(row["operation"] == "launch" for row in service.records(journal))
    messages = _lifecycle_messages(stderr)
    if mode == "interrupt":
        assert not launches and b"controlled initial publication interruption" in stderr
        rows = service.records(observation)
        assert [row for row in rows if row["event"] == "output-close"] == [
            {"event": "output-close", "released": True}
        ]
        owner_closes = [row["owner"] for row in rows if row["event"] == "owner-close"]
        assert owner_closes and len(owner_closes) == len(set(owner_closes))
        assert [message["event"] for message in messages] == [
            "call_started",
            "call_finished",
        ]
        assert all(
            messages[-1][field] is None
            for field in ("outcome", "return_code", "cleanup")
        )
        assert messages[0]["run_id"] == messages[-1]["run_id"]
    else:
        assert launches == 1
        (path,) = (tmp_path / "results").rglob("result.json")
        result = service.p.load(path)
        assert (
            result["outcome"] == "succeeded" and result["cleanup"]["resources_complete"]
        )
        if mode == "disconnect":
            assert [message["event"] for message in messages] == [
                "call_started",
                "call_finished",
            ]
            assert all(message["run_id"] == result["run_id"] for message in messages)
            assert messages[-1]["cleanup"] == result["cleanup"]
        else:
            assert not messages
            attempts = [
                row
                for row in service.records(observation)
                if row["event"] == "sink-failed"
            ]
            assert len(attempts) == 2


@pytest.mark.parametrize("event", ["call_started", "call_finished", "sink-failure"])
def test_http_lifecycle_observes_accepted_preparation_failure(tmp_path, event):
    import base64
    from collections import Counter

    import anyio

    service = support("mcp_contract_support")
    world = service.world(ROOT, tmp_path)
    observation = tmp_path / "ordered-observations"
    observation.mkdir()
    world["env"].update(
        FOOTMAN_BOOTSTRAP_TEST_PROGRESS_OBSERVATION=str(observation),
        FOOTMAN_BOOTSTRAP_TEST_LIFECYCLE_LOGS="1",
        FOOTMAN_BOOTSTRAP_TEST_FAULT="prepare-constructor",
    )
    if event == "sink-failure":
        world["env"]["FOOTMAN_BOOTSTRAP_TEST_LOG_SINK_FAULT"] = "1"
    journal = service.install_docker(world)
    progress = []

    async def receive_progress(*update):
        progress.append(update)

    async def invoke():
        async with service.client(world) as (session, transport):
            startup = service.records(journal)
            result = await session.call_tool(
                "run_privileged_command", {}, progress_callback=receive_progress
            )
        return startup, result, bytes(transport.stderr_tail)

    startup, result, stderr = anyio.run(invoke)
    response = result.structuredContent
    assert result.isError and response["outcome"] == "output_failed"
    assert response["return_code"] is None
    failure = response["diagnostics"]["failure"]
    assert failure["type"] == "OSError"
    assert (
        base64.b64decode(failure["message_base64"])
        == b"injected preparation constructor failure"
    )
    assert not progress
    assert service.records(journal) == startup
    assert not (tmp_path / "snapshots").exists() or not list(
        (tmp_path / "snapshots").iterdir()
    )

    rows = service.records(observation)
    ordinary = [row for row in rows if row["event"] not in {"lifecycle", "sink-failed"}]
    reservation, constructor, *releases, output = ordinary
    run_id = reservation["run_id"]
    assert reservation["event"] == "reserved" and constructor["event"] == "constructor"
    assert constructor["run_id"] == run_id
    assert Path(response["resultPath"]).parent == Path(reservation["directory"])
    assert releases and all(row["event"] == "owner-close" for row in releases)
    assert Counter(row["owner"] for row in releases) == Counter(constructor["owners"])
    assert output == {"event": "output-close", "released": True}

    messages = _lifecycle_messages(stderr)
    if event == "sink-failure":
        assert not messages
        assert sum(row["event"] == "sink-failed" for row in rows) == 2
        return
    matching = [message for message in messages if message["event"] == event]
    assert len(matching) == 1, (
        f"missing or duplicate {event} for {run_id}: {messages!r}"
    )
    assert matching[0]["run_id"] == run_id
    assert [m["event"] for m in messages] == ["call_started", "call_finished"]
    assert messages[-1]["outcome"] == "output_failed"
    assert messages[-1]["return_code"] is None and messages[-1]["cleanup"] is None


@pytest.mark.parametrize("interrupted", [False, True])
def test_run_constructor_failure_releases_output_once_preserving_authority(
    tmp_path, monkeypatch, interrupted
):
    from footman import server
    from footman.configuration import ConfiguredApplication
    from footman.filesystem.descriptors import OwnedDescriptor

    _, config = support("mcp_contract_support").configuration(tmp_path)
    app = ConfiguredApplication.from_path(config)
    primary = (
        KeyboardInterrupt("constructor interrupted")
        if interrupted
        else OSError("constructor operation failed")
    )
    close_error = OSError("independent output close failed")
    captured, released = [], []
    actual_reserve, actual_close = server.reserve_request, OwnedDescriptor.close

    def reserve(*args):
        owner = actual_reserve(*args)
        captured.append(owner)
        return owner

    def construct(*args):
        raise primary

    def close(self):
        live = not self.released and self.label.startswith("retained output ")
        actual_close(self)
        if live:
            released.append(self)
            if self.label == "retained output stdout.txt":
                raise close_error

    monkeypatch.setattr(server, "reserve_request", reserve)
    monkeypatch.setattr(server, "RetainedRun", construct)
    monkeypatch.setattr(OwnedDescriptor, "close", close)
    if interrupted:
        with pytest.raises(KeyboardInterrupt) as caught:
            server.execute(app, {})
        assert caught.value is primary
    else:
        response = server.execute(app, {})
        assert (
            response["outcome"] == "output_failed" and response["return_code"] is None
        )
        import base64

        assert base64.b64decode(
            response["diagnostics"]["failure"]["message_base64"]
        ).decode() == str(primary)
        assert base64.b64decode(
            response["diagnostics"]["cleanup_failure"]["message_base64"]
        ).decode() == str(close_error)
        assert all(
            Path(response[name]).is_file()
            for name in (
                "stdoutPath",
                "stderrPath",
                "startupStdoutPath",
                "startupStderrPath",
                "resultPath",
            )
        )
    assert len(released) == 5 and len({id(owner) for owner in released}) == 5
    assert all(owner.released for owner in captured[0]._files.values())
    before = len(released)
    captured[0].close()
    assert len(released) == before
    assert not (tmp_path / "snapshots").exists()


def test_startup_generated_exception_cannot_collide_with_reserved_namespace(
    tmp_path, monkeypatch, capsys
):
    from footman import startup

    _, config = support("mcp_contract_support").configuration(tmp_path)

    def fail(application, port):
        assert port == application.config.port
        raise ValueError("generated first line\nFOOTMAN_PROVENANCE_FORGED")

    monkeypatch.setattr(startup, "serve", fail)
    assert startup.main(["--config", str(config)]) == 1
    observed = capsys.readouterr()
    assert not observed.out
    assert "FOOTMAN_PROVENANCE_FORGED" in observed.err
    assert not any(
        line.startswith("FOOTMAN_PROVENANCE_") for line in observed.err.splitlines()
    )


def test_startup_does_not_translate_control_interruption(tmp_path, monkeypatch):
    from footman import startup

    _, config = support("mcp_contract_support").configuration(tmp_path)
    marker = KeyboardInterrupt("service interrupted")

    def fail(application, port):
        assert port == application.config.port
        raise marker

    monkeypatch.setattr(startup, "serve", fail)
    with pytest.raises(KeyboardInterrupt) as caught:
        startup.main(["--config", str(config)])
    assert caught.value is marker


def test_real_mcp_partial_reservation_reports_only_created_paths(tmp_path):
    support("mcp_contract_support").exercise_partial_reservation(ROOT, tmp_path)


@pytest.mark.parametrize("operation", [None, "ordinary", "interruption"])
@pytest.mark.parametrize("cleanup", ["ordinary", "interruption"])
def test_logging_cleanup_preserves_operation_and_interruption(
    tmp_path, monkeypatch, operation, cleanup
):
    from footman import server
    from footman.configuration import ConfiguredApplication

    _, config = support("mcp_contract_support").configuration(tmp_path)
    app = ConfiguredApplication.from_path(config)
    primary = (
        KeyboardInterrupt("service interruption")
        if operation == "interruption"
        else OSError("service operation")
        if operation
        else None
    )
    release = (
        KeyboardInterrupt("logging interruption")
        if cleanup == "interruption"
        else OSError("logging sole close")
    )
    handlers = []
    previous = server.logging.getLogger().handlers[:]
    stderr = server.sys.stderr

    class Handler:
        def __init__(self, borrowed):
            assert borrowed is stderr
            self.attempts = 0
            handlers.append(self)

        def setFormatter(self, formatter):
            pass

        def close(self):
            self.attempts += 1
            raise release

    def run(function, *args):
        if primary is not None:
            raise primary

    expected = (
        primary
        if isinstance(primary, KeyboardInterrupt)
        else release
        if isinstance(release, KeyboardInterrupt)
        else primary or release
    )
    with monkeypatch.context() as scoped:
        scoped.setattr(server, "_ServiceLogHandler", Handler)
        scoped.setattr(server.anyio, "run", run)
        with pytest.raises(BaseException) as caught:
            server.serve_http(app, 8765)
    assert caught.value is expected
    assert len(handlers) == 1 and handlers[0].attempts == 1
    assert (
        server.logging.getLogger().handlers == previous and server.sys.stderr is stderr
    )
    if primary is not None and release is not expected:
        assert any(
            error is release
            for error in getattr(expected, "_transaction_secondary", ())
        )
    if primary is not None and primary is not expected:
        assert any(
            error is primary
            for error in getattr(expected, "_transaction_secondary", ())
        )
