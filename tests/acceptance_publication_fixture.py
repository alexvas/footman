"""Case-owned real orchestrator entry with an inspect-only executable double."""

import json
import os
import sys
import uuid

from tests import host_acceptance_contract_support as h
from tests import mcp_contract_support as service
from tests import mcp_provenance as p
from tests import mcp_wheel_support as wheel


def publication_probe(tmp_path, *, faults=(), existing_base=False):
    root = service.prepare_inputs(h.ROOT, tmp_path / "prepared")
    service.copy_tree(h.ROOT / "scripts", root / "scripts")
    for directory in ("tests", "host_tests"):
        (root / directory).mkdir()
        p.write(root / directory / "fixture.py", b"# Case-owned source marker.\n")
    p.write(root / "uv.lock", p.read(h.ROOT / "uv.lock"))
    h.synthetic_head(root, tmp_path)
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    tools = tmp_path / "tools"
    tools.mkdir()
    for tool, status in (("uv", 88), ("docker", 23)):
        command = tools / tool
        p.write(command, f"#!/bin/sh\nexit {status}\n".encode())
        command.chmod(0o700)
    base = scratch / "orchestrator-results"
    if existing_base:
        base.mkdir()
    run = base / "01950000000070008000000000000001"
    temporary = run / ".report-01950000000070008000000000000002"
    assert uuid.UUID(run.name).version == 7
    assert uuid.UUID(temporary.name.removeprefix(".report-")).version == 7
    targets = {
        "temporary": temporary,
        "report": run / "report.json",
        "checkout": root,
        "results-ancestor": scratch,
        "fixed-base": base,
    }
    request = tmp_path / "request.json"
    destination = tmp_path / "observation.json"
    p.write(
        request,
        p.canonical(
            {
                "schema_version": 1,
                "entry": "orchestrator",
                "prepared_root": str(root),
                "scratch_root": str(scratch),
                "argv": ["fixture:local"],
                "faults": [
                    dict(fault, target=str(targets[fault["target"]]))
                    for fault in faults
                ],
            }
        ),
    )
    result = wheel.command(
        [
            sys.executable,
            "-P",
            "tests/acceptance_filesystem_driver.py",
            "--request",
            str(request),
            "--observation",
            str(destination),
        ],
        cwd=h.ROOT,
        env={
            **os.environ,
            "PATH": str(tools) + os.pathsep + os.environ["PATH"],
            "GIT_OPTIONAL_LOCKS": "0",
        },
        timeout_seconds=30,
    )
    return result, json.loads(p.read(destination)), run, temporary
