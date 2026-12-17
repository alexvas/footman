"""Check the published Pi example without requiring Pi or a guest route."""

import json
import re
from pathlib import Path

from tests.dispatcher_harness import read_bytes

GUIDE = Path(__file__).resolve().parents[1] / "docs" / "mcp.md"
HEADING = "## Connect Pi from a guest"


def guest_example(section: str) -> dict:
    (snippet,) = re.findall(r"^```json\n(.*?)\n```$", section, re.M | re.S)
    return json.loads(snippet)


def test_guide_publishes_copyable_guest_configuration():
    _, found, remainder = read_bytes(GUIDE).decode().partition(f"\n{HEADING}\n")
    assert found, "guest Pi configuration section is missing"
    section = remainder.partition("\n## ")[0]
    server = guest_example(section)["mcpServers"]["footman"]
    assert server["url"] == "http://10.0.2.2:8765/mcp"
    assert server.get("type", "http") in {"http", "streamable-http"}
    assert "command" not in server
    assert "~/.pi/agent/mcp.json" in section
    assert "`pi mcp list`" in section and "`run_privileged_command`" in section


def test_guide_distinguishes_guest_discovery_from_service_exposure():
    text = read_bytes(GUIDE).decode()
    assert "existing trusted route" in text, (
        "existing guest route prerequisite is missing"
    )
    section = text.partition(f"\n{HEADING}\n")[2].partition("\n## ")[0]
    assert "127.0.0.1:<operator TOML port>" in section
    assert "host.docker.internal:8765/mcp" in section
    assert "without invoking it" in section
    assert "merge" in section.lower() and "operator TOML" in section
    assert "timeout" in section and "Progress notifications reset" in section
