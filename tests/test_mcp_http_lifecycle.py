"""Accepted-work observations through the real SDK and Footman executable."""

import signal
import subprocess
import time
from datetime import timedelta
from pathlib import Path

import anyio
import httpx
import pytest
from mcp.shared.exceptions import McpError

from tests import mcp_contract_support as service
from tests import mcp_provenance as provenance

ROOT = Path(__file__).resolve().parents[1]
STARTUP_SECONDS = 8
CALL_OVERHEAD_SECONDS = 2
EXECUTION_SECONDS = 25
CLEANUP_SECONDS = 5
OBSERVATION_MARGIN_SECONDS = 5
STOP_GRACE_SECONDS = 15
LAUNCHER_SECONDS = 60
DISCONNECT_HOLD_SECONDS = 15


async def _wait_for(read, *, deadline):
    with anyio.fail_after(max(0, deadline - time.monotonic())):
        while not (value := read()):
            await anyio.sleep(0.025)
    return value


def _operations(journal):
    return [row["operation"] for row in service.records(journal)]


def _retained(tmp_path, outcome):
    for path in (tmp_path / "results").rglob("result.json"):
        result = provenance.load(path)
        if result and result.get("outcome") == outcome:
            return result
    return None


def test_disconnect_keeps_accepted_work_and_cleanup(tmp_path):
    assert LAUNCHER_SECONDS == (
        STARTUP_SECONDS
        + CALL_OVERHEAD_SECONDS
        + EXECUTION_SECONDS
        + CLEANUP_SECONDS
        + OBSERVATION_MARGIN_SECONDS
        + STOP_GRACE_SECONDS
    )
    assert service.HTTP_STOP_POLICY.stages[0].seconds < DISCONNECT_HOLD_SECONDS
    world = service.world(
        ROOT,
        tmp_path,
        extra_fields={
            "timeout_seconds": EXECUTION_SECONDS,
            "cleanup_grace_seconds": CLEANUP_SECONDS,
        },
    )
    release = tmp_path / "release-command"
    journal = service.install_docker(world, release_gates={"command": str(release)})

    def release_command():
        if not release.exists():
            provenance.write_observation(release, b"release\n")

    async def scenario():
        launch_origin = time.monotonic()
        earliest_auto_stop = launch_origin + LAUNCHER_SECONDS - STOP_GRACE_SECONDS
        accepted = 0.0
        observation = service.TransportObservation()

        async def after_disconnect():
            await anyio.sleep(DISCONNECT_HOLD_SECONDS)
            assert observation.owner.returncode is None
            assert observation.stop_requested_monotonic is None
            assert "remove" not in _operations(journal)
            release_command()
            retained = await _wait_for(
                lambda: _retained(tmp_path, "succeeded"), deadline=earliest_auto_stop
            )
            assert time.monotonic() < earliest_auto_stop
            assert observation.owner.returncode is None
            assert observation.stop_requested_monotonic is None
            assert retained["return_code"] == 0
            assert retained["cleanup"]["confirmed_absent"]
            assert not retained["cleanup"]["unresolved_resources"]
            operations = _operations(journal)
            for operation in (
                "launch",
                "command",
                "command-released",
                "remove",
                "confirm",
            ):
                assert operations.count(operation) == 1, operations
            assert accepted + EXECUTION_SECONDS + CLEANUP_SECONDS < earliest_auto_stop

        async with service.client(
            world, timeout=LAUNCHER_SECONDS, after_disconnect=after_disconnect
        ) as (session, observed):
            observation = observed
            assert time.monotonic() < launch_origin + STARTUP_SECONDS

            async def invoke():
                await session.call_tool(
                    "run_privileged_command",
                    {},
                    read_timeout_seconds=timedelta(seconds=EXECUTION_SECONDS),
                )
                raise AssertionError("tool returned while the command gate was held")

            async with anyio.create_task_group() as group:
                group.start_soon(invoke)
                await _wait_for(
                    lambda: "command" in _operations(journal),
                    deadline=launch_origin + STARTUP_SECONDS + CALL_OVERHEAD_SECONDS,
                )
                accepted = time.monotonic()
                assert _operations(journal).count("launch") == 1
                group.cancel_scope.cancel()

    try:
        anyio.run(scenario)
    finally:
        release_command()


def test_execution_and_cleanup_cutoffs_precede_automatic_stop(tmp_path):
    world = service.world(
        ROOT,
        tmp_path,
        extra_fields={
            "timeout_seconds": EXECUTION_SECONDS,
            "cleanup_grace_seconds": CLEANUP_SECONDS,
        },
    )
    releases = {
        operation: tmp_path / f"release-{operation}"
        for operation in ("command", "remove")
    }
    journal = service.install_docker(
        world,
        release_gates={operation: str(path) for operation, path in releases.items()},
    )

    async def scenario():
        origin = time.monotonic()
        async with service.client(world, timeout=LAUNCHER_SECONDS) as (
            session,
            observed,
        ):
            auto_stop = observed.pre_stop_deadline
            assert auto_stop is not None
            async with anyio.create_task_group() as group:

                async def invoke():
                    # The retained outcome, not the SDK timer, is the oracle.
                    try:
                        await session.call_tool(
                            "run_privileged_command",
                            {},
                            read_timeout_seconds=timedelta(seconds=EXECUTION_SECONDS),
                        )
                    except McpError as error:
                        assert error.error.code == 408

                issued = time.monotonic()
                group.start_soon(invoke)
                await _wait_for(
                    lambda: "command" in _operations(journal),
                    deadline=origin + STARTUP_SECONDS + CALL_OVERHEAD_SECONDS,
                )
                accepted = time.monotonic()
                cutoff = accepted + EXECUTION_SECONDS + CLEANUP_SECONDS
                assert cutoff < auto_stop
                await _wait_for(
                    lambda: "remove" in _operations(journal),
                    deadline=cutoff,
                )
                assert time.monotonic() >= issued + EXECUTION_SECONDS
                retained = await _wait_for(
                    lambda: _retained(tmp_path, "timed_out"),
                    deadline=cutoff,
                )
                assert time.monotonic() < auto_stop
                assert observed.stop_requested_monotonic is None
                assert observed.owner.returncode is None
                assert retained["cleanup"]["unresolved_resources"]
                assert not retained["cleanup"]["confirmed_absent"]
                operations = _operations(journal)
                for operation in ("launch", "command", "remove"):
                    assert operations.count(operation) == 1, operations
                assert "command-released" not in operations
                assert "remove-released" not in operations
                group.cancel_scope.cancel()

    try:
        anyio.run(scenario)
    finally:
        for path in releases.values():
            provenance.write_observation(path, b"release\n")


@pytest.mark.parametrize(
    ("hold_http_body", "hold_removal", "hold_through_deadline"),
    [
        (False, False, False),
        (True, False, False),
        (False, True, False),
        (False, False, True),
    ],
    ids=["drain", "drain-cap", "unresolved-cleanup", "execution-deadline"],
)
def test_managed_stop_drains_http_without_truncating_work(
    tmp_path, monkeypatch, hold_http_body, hold_removal, hold_through_deadline
):
    kill_attempts = []
    real_kill = subprocess.Popen.kill

    def observe_kill(child):
        kill_attempts.append(child.pid)
        return real_kill(child)

    # Observe escalation without becoming a second signal or reap authority.
    monkeypatch.setattr(subprocess.Popen, "kill", observe_kill)
    world = service.world(
        ROOT,
        tmp_path,
        extra_fields={
            "timeout_seconds": EXECUTION_SECONDS,
            "cleanup_grace_seconds": CLEANUP_SECONDS,
        },
    )
    release = tmp_path / "release-command"
    removal_release = tmp_path / "release-remove"
    confirmation_release = tmp_path / "release-confirm"
    gates = {"command": str(release)}
    if hold_removal:
        gates.update(remove=str(removal_release), confirm=str(confirmation_release))
        provenance.write_observation(tmp_path / "hold-confirmation", b"hold\n")
    journal = service.install_docker(world, release_gates=gates)
    world["env"]["FOOTMAN_BOOTSTRAP_TEST_RUN_OBSERVATIONS"] = str(tmp_path)
    shutdown_marker = b"Shutting down"
    drained_marker = b"Waiting for application shutdown."
    drain_cap_marker = b"timeout graceful shutdown exceeded"

    def release_command():
        if not release.exists():
            provenance.write_observation(release, b"release\n")

    async def scenario():
        origin = time.monotonic()
        async with service.client(world, timeout=LAUNCHER_SECONDS) as (
            session,
            observed,
        ):

            async def invoke():
                try:
                    await session.call_tool(
                        "run_privileged_command",
                        {},
                        read_timeout_seconds=timedelta(seconds=EXECUTION_SECONDS),
                    )
                except McpError:
                    # The connection can disappear at the drain cutoff. Work
                    # settlement is checked independently below.
                    pass

            async with anyio.create_task_group() as group:
                issued = time.monotonic()
                group.start_soon(invoke)
                await _wait_for(
                    lambda: "command" in _operations(journal),
                    deadline=origin + STARTUP_SECONDS + CALL_OVERHEAD_SECONDS,
                )
                execution_deadline = provenance.load(tmp_path / "execution.json")[
                    "deadline"
                ]
                accepted = time.monotonic()
                assert issued + EXECUTION_SECONDS <= execution_deadline
                assert execution_deadline <= accepted + EXECUTION_SECONDS
                # Stop late enough to exercise the remaining execution allowance,
                # while leaving time for HTTP drain and the original cleanup stage.
                await anyio.sleep(max(0, execution_deadline - 9 - time.monotonic()))
                if hold_http_body:
                    body_sent = anyio.Event()

                    async def partial_body():
                        yield b"{"
                        body_sent.set()
                        # Keep a real HTTP request pending without submitting
                        # a second MCP call or mocking cancellation.
                        await anyio.sleep_forever()

                    async def hold_body():
                        async with httpx.AsyncClient(
                            timeout=8, trust_env=False
                        ) as probe:
                            await probe.post(
                                f"http://127.0.0.1:{world['port']}/mcp",
                                content=partial_body(),
                                headers={
                                    "content-type": "application/json",
                                    "accept": "application/json, text/event-stream",
                                },
                            )

                    group.start_soon(hold_body)
                    with anyio.fail_after(2):
                        await body_sent.wait()
                assert observed.request_stop is not None
                requested = time.monotonic()
                stage_end = requested + service.HTTP_STOP_POLICY.stages[0].seconds
                group.start_soon(observed.request_stop)
                await _wait_for(
                    lambda: shutdown_marker in observed.stderr_tail,
                    deadline=requested + 2,
                )
                async with httpx.AsyncClient(timeout=1, trust_env=False) as probe:
                    with pytest.raises(httpx.ConnectError):
                        await probe.get(f"http://127.0.0.1:{world['port']}/mcp")
                try:
                    await _wait_for(
                        lambda: drained_marker in observed.stderr_tail,
                        deadline=requested + 6,
                    )
                except TimeoutError as error:
                    raise AssertionError(
                        bytes(observed.stderr_tail).decode(errors="replace")
                    ) from error
                if hold_http_body:
                    assert drain_cap_marker in observed.stderr_tail
                    assert time.monotonic() >= requested + 5.1
                else:
                    assert drain_cap_marker not in observed.stderr_tail
                # In either case accepted work must still be live beyond
                # the HTTP graceful-wait window.
                release_at = max(requested + 5.1, execution_deadline - 2)
                await anyio.sleep(max(0, release_at - time.monotonic()))
                assert time.monotonic() < execution_deadline
                assert "remove" not in _operations(journal)
                if hold_through_deadline:
                    outcome = "timed_out"
                else:
                    release_command()
                    outcome = "dispatch_failed" if hold_removal else "succeeded"
                retained = await _wait_for(
                    lambda: _retained(tmp_path, outcome), deadline=stage_end
                )
                budgets = provenance.load(tmp_path / "cleanup.json")
                assert budgets["command_deadline"] == pytest.approx(
                    execution_deadline, abs=0.25
                )
                assert budgets["deadline"] - budgets["started"] == pytest.approx(
                    CLEANUP_SECONDS / 2, abs=0.25
                )
                assert budgets["final_deadline"] == budgets["deadline"]
                assert budgets["same_action"] and budgets["same_continuation"]
                if hold_removal:
                    assert budgets["same_rm_owner"]
                    operations = {
                        op["name"]: op for op in retained["infrastructure_operations"]
                    }
                    assert operations["rm"]["timed_out"]
                    assert operations["confirmation"]["timed_out"]
                    assert budgets["action_pending"]
                    cutoff = budgets["deadline"]
                    # Publication follows the original action cutoff; allow the
                    # command owner's local reserve and polling/scheduling lag.
                    assert cutoff <= budgets["supervisor_returned"] <= time.monotonic()
                    assert time.monotonic() <= cutoff + CLEANUP_SECONDS / 10 + 0.5
                    assert not confirmation_release.exists()
                assert budgets["command_timed_out"] is hold_through_deadline
                if hold_through_deadline:
                    # Observe the command owner's actual deadline-triggered stop,
                    # not the SDK timeout, cleanup completion or launcher exit.
                    cutoff = budgets["command_deadline_stop"]
                    assert cutoff is not None
                    assert execution_deadline <= cutoff <= execution_deadline + 0.5
                    assert cutoff <= budgets["started"] < stage_end
                else:
                    assert budgets["command_deadline_stop"] is None
                    assert retained["return_code"] == 0
                assert retained["cleanup"]["confirmed_absent"] is not hold_removal
                assert retained["cleanup"]["unresolved_resources"] is hold_removal
                assert "remove-released" not in _operations(journal)
                await _wait_for(
                    lambda: observed.owner.returncode is not None, deadline=stage_end
                )
                assert time.monotonic() < stage_end
                assert observed.owner.returncode == -signal.SIGTERM, (
                    "direct launch must exit from Uvicorn's SIGTERM handoff"
                )
                group.cancel_scope.cancel()
        assert not kill_attempts, f"forced escalation attempted: {kill_attempts}"
        operations = _operations(journal)
        for operation in ("launch", "command", "remove"):
            assert operations.count(operation) == 1, operations
        assert operations.count("command-released") == (
            0 if hold_through_deadline else 1
        )
        assert operations.count("confirm") == 1, operations
        if hold_removal:
            assert "confirm-released" not in operations

    try:
        anyio.run(scenario)
    finally:
        release_command()
        if hold_removal:
            provenance.write_observation(removal_release, b"release\n")
            provenance.write_observation(confirmation_release, b"release\n")
