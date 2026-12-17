"""Check the project skill metadata and its pointer to the guest guide."""

import re

from tests.dispatcher_harness import read_bytes
from tests.test_pi_footman_guide import GUIDE, HEADING


def test_footman_skill_points_to_guest_guide():
    skill = GUIDE.parents[1] / ".agents" / "skills" / "footman-mcp" / "SKILL.md"
    assert skill.is_file(), "Footman project skill is missing"
    text = read_bytes(skill).decode()
    blank, metadata, body = text.split("---\n", 2)
    assert blank == ""
    assert "name: footman-mcp" in metadata.splitlines()
    assert re.search(r"^description: \S.+$", metadata, re.M)
    (link,) = re.findall(r"\[[^\]]+\]\(([^)]+)\)", body)
    path, anchor = link.split("#", 1)
    assert (skill.parent / path).resolve(strict=True) == GUIDE
    assert anchor == HEADING.removeprefix("## ").lower().replace(" ", "-")
    assert HEADING in read_bytes(GUIDE).decode().splitlines()
    assert "mcpServers" not in body and "```" not in body
