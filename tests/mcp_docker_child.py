"""Lightweight Docker-free CLI peer; no MCP SDK startup cost in cleanup budgets."""

import json
import os
import sys
import time
import uuid
from pathlib import Path

from tests import mcp_provenance as p


def main():
    value = json.loads(os.environ["FOOTMAN_MCP_STUB"])
    argv = sys.argv[1:]
    operation = (
        "launch"
        if argv[0] == "run"
        else "inspect"
        if argv[:2] == ["container", "inspect"]
        else "copy"
        if argv[0] == "cp"
        else "remove"
        if argv[0] == "rm"
        else "confirm"
        if argv[:2] == ["container", "ls"]
        else "mkdir"
        if "mkdir" in argv
        else "command"
    )
    record = Path(value["records"]) / f"{time.time_ns()}-{os.getpid()}.json"
    # Call records are ephemeral observations, not durable provenance. File and
    # directory fsync must not consume the native helper's cleanup allowance.
    p.write_observation(record, p.canonical({"operation": operation, "argv": argv}))
    gate = value.get("release_gates", {}).get(operation)
    if gate is not None:
        release = Path(gate)
        cutoff = time.monotonic() + 32
        while not release.exists():
            if time.monotonic() >= cutoff:
                raise SystemExit(f"fixture release not observed: {operation}")
            time.sleep(0.025)
        p.write_observation(
            record.with_name(f"{record.stem}-released.json"),
            p.canonical({"operation": f"{operation}-released", "argv": argv}),
        )
    status = value["status"] if value["failure"] == operation else 0
    if operation == "launch":
        data = (uuid.uuid7().hex * 2 + "\n").encode()
    elif operation == "inspect":
        data = (argv[-1] + "|running|sha256:" + "b" * 64 + "\n").encode()
    elif operation == "confirm" and "remove" in value.get("release_gates", {}):
        # The simulated container still exists if rm was killed before its
        # gate opened. A release request alone does not remove the container.
        identity = next(
            arg.removeprefix("id=") for arg in argv if arg.startswith("id=")
        )
        data = (
            b""
            if any(
                p.load(path)["argv"][-1] == identity
                for path in record.parent.glob("*-released.json")
                if not path.name.startswith(".")
                and p.load(path)["operation"] == "remove-released"
            )
            else (identity + "\n").encode()
        )
    elif operation == "command":
        time.sleep(value["delay"])
        data = b"command stdout\x00\xff\n"
        sys.stderr.buffer.write(b"command stderr\x00\xfe\n")
    else:
        data = b""
    sys.stdout.buffer.write(data)
    sys.stdout.buffer.flush()
    sys.stderr.buffer.flush()
    raise SystemExit(status)
