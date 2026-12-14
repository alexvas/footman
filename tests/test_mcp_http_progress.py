"""Observe reserved-run progress through the real HTTP SDK client."""

import json
from pathlib import Path

import anyio
import httpx
import pytest
from httpx_sse import EventSource

from tests import mcp_contract_support as service
from tests import mcp_provenance as provenance

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize(
    "mode",
    [
        "progress",
        "no-token",
        "invalid",
        "reservation-failed",
        "delivery-failed",
        "delivery-stalled",
    ],
)
def test_reserved_run_notification(tmp_path, mode):
    world = service.world(ROOT, tmp_path)
    observation = tmp_path / "progress-events"
    observation.mkdir()
    world["env"]["FOOTMAN_BOOTSTRAP_TEST_PROGRESS_OBSERVATION"] = str(observation)
    faults = {
        "reservation-failed": "reserve-partial",
        "delivery-failed": "progress-delivery",
        "delivery-stalled": "progress-stalled",
    }
    if mode in faults:
        world["env"]["FOOTMAN_BOOTSTRAP_TEST_FAULT"] = faults[mode]
    release = tmp_path / "release-command"
    journal = service.install_docker(world, release_gates={"command": str(release)})
    notifications = []
    response = None

    async def progress(value, total, message):
        notifications.append((value, total, message))

    def release_command():
        if not release.exists():
            provenance.write_observation(release, b"release\n")

    async def scenario():
        nonlocal response
        async with service.client(world) as (session, _):

            async def call():
                nonlocal response
                response = await session.call_tool(
                    "run_privileged_command",
                    {"phase": "x"} if mode == "invalid" else {},
                    progress_callback=progress if mode != "no-token" else None,
                )

            if mode in {"invalid", "reservation-failed"}:
                with anyio.fail_after(5):
                    await call()
                return [], []

            async with anyio.create_task_group() as group:
                group.start_soon(call)
                try:
                    with anyio.fail_after(5):
                        while not any(
                            row["operation"] == "command"
                            for row in service.records(journal)
                        ):
                            await anyio.sleep(0.025)
                    if mode == "progress":
                        with anyio.move_on_after(1):
                            while not notifications:
                                await anyio.sleep(0.025)
                    before_release = list(notifications)
                    directories = [
                        path.parent
                        for path in (tmp_path / "results").rglob("stdout.txt")
                    ]
                finally:
                    release_command()
            return before_release, directories

    try:
        before_release, directories = anyio.run(scenario)
    finally:
        release_command()

    assert response is not None
    operations = [row["operation"] for row in service.records(journal)]
    if mode in {"invalid", "reservation-failed"}:
        assert response.isError and not notifications
        assert operations == ["discover"], "only startup reconciliation is allowed"
        assert not list(observation.iterdir())
        if mode == "invalid":
            assert not list((tmp_path / "results").rglob("stdout.txt"))
        else:
            assert response.structuredContent["outcome"] == "output_failed"
        return

    assert not response.isError
    result_path = Path(response.structuredContent["resultPath"])
    report = provenance.load(result_path)
    assert report["outcome"] == "succeeded" and report["cleanup"]["confirmed_absent"]
    for operation in ("launch", "command", "command-released", "remove", "confirm"):
        assert operations.count(operation) == 1, operations
    events = service.records(observation)
    assert events[0] == {"event": "reserved", "directory": str(result_path.parent)}
    send_events = [event for event in events if event["event"] == "send"]
    if mode == "no-token":
        assert not notifications and not send_events
        assert events[1]["event"] == "docker"
        return

    assert send_events == [events[1]]
    expected = ["reserved", "send"]
    if mode == "progress":
        expected.append("send-completed")
    assert [event["event"] for event in events[: len(expected) + 1]] == [
        *expected,
        "docker",
    ]
    sent = send_events[0]
    assert str(sent["token"]) == sent["related_request_id"]
    assert sent["progress"] == 0 and "total" not in sent
    identity = {
        "run_id": report["run_id"],
        "utc_datetime": result_path.parent.name,
        "output_dir": report["output_directory"],
    }
    assert directories == [result_path.parent]
    assert json.loads(sent["message"]) == identity
    if mode in {"delivery-failed", "delivery-stalled"}:
        assert not notifications
        return

    assert len(before_release) == len(notifications) == 1, (
        "accepted command completed after release without early progress"
    )
    value, total, message = before_release[0]
    assert value == 0 and total is None
    assert json.loads(message) == identity


def test_explicit_progress_token_routes_to_originating_http_request(tmp_path):
    world = service.world(ROOT, tmp_path)
    release = tmp_path / "release-command"
    journal = service.install_docker(world, release_gates={"command": str(release)})
    request_id = "originating-call"
    token = "opaque-progress-token"
    url = f"http://127.0.0.1:{world['port']}/mcp"

    def release_command():
        if not release.exists():
            provenance.write_observation(release, b"release\n")

    async def scenario():
        # Use the owned executable harness, but send this call on a separate
        # wire session so ClientSession cannot replace the explicit token.
        async with (
            service.client(world),
            httpx.AsyncClient(trust_env=False, timeout=5) as client,
        ):
            async with client.stream(
                "POST",
                url,
                headers={"Accept": "application/json, text/event-stream"},
                json={
                    "jsonrpc": "2.0",
                    "id": "initialize",
                    "method": "initialize",
                    "params": {
                        "protocolVersion": "2025-03-26",
                        "capabilities": {},
                        "clientInfo": {"name": "explicit-token-test", "version": "1"},
                    },
                },
            ) as initialization:
                initialization.raise_for_status()
                session_id = initialization.headers["mcp-session-id"]
                async for event in EventSource(initialization).aiter_sse():
                    if event.data:
                        initialized = event.json()
                        break
                else:
                    pytest.fail("missing initialization response")
            assert initialized["id"] == "initialize"
            headers = {
                "Accept": "application/json, text/event-stream",
                "Mcp-Session-Id": session_id,
                "MCP-Protocol-Version": initialized["result"]["protocolVersion"],
            }
            acknowledgement = await client.post(
                url,
                headers=headers,
                json={"jsonrpc": "2.0", "method": "notifications/initialized"},
            )
            assert acknowledgement.status_code == 202
            async with client.stream(
                "POST",
                url,
                headers=headers,
                json={
                    "jsonrpc": "2.0",
                    "id": request_id,
                    "method": "tools/call",
                    "params": {
                        "name": "run_privileged_command",
                        "arguments": {},
                        "_meta": {"progressToken": token},
                    },
                },
            ) as call:
                call.raise_for_status()
                messages = []
                with anyio.fail_after(8):
                    async for event in EventSource(call).aiter_sse():
                        if not event.data:
                            continue
                        message = event.json()
                        messages.append(message)
                        if message.get("method") == "notifications/progress":
                            release_command()
                return messages

    try:
        notification, response = anyio.run(scenario)
    finally:
        release_command()

    assert notification["method"] == "notifications/progress"
    assert notification["params"]["progressToken"] == token
    assert response["id"] == request_id
    assert response["result"]["structuredContent"]["outcome"] == "succeeded"
    operations = [row["operation"] for row in service.records(journal)]
    assert operations.count("command-released") == 1
