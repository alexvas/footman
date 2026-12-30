"""Docker CLI simulation only: never execute exported code or contact a daemon.

The integration driver embeds the recorded state path in its private executable;
there is no production runner environment/control switch. Observations here are
scripted Docker responses, not evidence of container semantics.
"""

import base64
import os
import sys
import time
import uuid
from pathlib import Path

from tests import mcp_provenance as p
from tests.docker_copy_observation import observe_copy_stdin

IMAGE = "sha256:" + "a" * 64


def main(directory, argv, *, observed_uid=0):
    root = Path(directory)
    record = {"argv": argv, "simulation": True}
    status, stdout, stderr = 0, b"", b""
    selected = None
    state = None
    changed = False
    if argv == ["--version"]:
        stdout = b"Docker CLI simulation (not host proof)\n"
    elif argv[:2] == ["image", "inspect"]:
        p.require(
            argv[2:] == ["--format", "{{.Id}}", "footman-sandbox:latest"],
            "unexpected image inspection",
        )
        stdout = (IMAGE + "\n").encode()
    elif argv[:1] == ["run"]:
        p.require(
            argv[1:4] == ["--detach=true", "--pull=never", "--entrypoint=sleep"],
            "unexpected launch",
        )
        delimiter = argv.index("--", 4)
        p.require(
            argv[delimiter:] == ["--", IMAGE, "infinity"], "literal image changed"
        )
        label_prefix = "--label=io.footman.resource-owner="
        options = argv[4:delimiter]
        p.require(
            not options or (len(options) == 1 and options[0].startswith(label_prefix)),
            "unexpected ownership option",
        )
        selected = uuid.uuid4().hex + uuid.uuid4().hex
        state = {
            "active": True,
            "destination": None,
            "copied": None,
            "owner": options[0].removeprefix(label_prefix) if options else None,
        }
        changed = True
        stdout = (selected + "\n").encode()
    elif argv[:2] == ["container", "inspect"]:
        selected = argv[-1]
        state = p.load(root / (selected + ".json"))
        p.require(state["active"], "inspection of removed simulated container")
        stdout = (selected + "|running|" + IMAGE + "\n").encode()
    elif argv[:2] == ["container", "ls"]:
        p.require(argv[2:4] == ["--all", "--no-trunc"], "unexpected container query")
        query = argv[argv.index("--filter") + 1]
        if query.startswith("id="):
            selected = query.removeprefix("id=")
            path = root / (selected + ".json")
            state = p.load(path) if path.exists() else None
            stdout = (
                (selected + "\n").encode()
                if state is not None and state["active"]
                else b""
            )
        else:
            label = "label=io.footman.resource-owner"
            p.require(
                query == label or query.startswith(label + "="),
                "unexpected label query",
            )
            matches = []
            for path in sorted(root.glob("*.json")):
                if len(path.stem) != 64 or not all(
                    c in "0123456789abcdef" for c in path.stem
                ):
                    continue
                container = p.load(path)
                owner = container.get("owner")
                if (
                    container["active"]
                    and owner
                    and query in {label, f"{label}={owner}"}
                ):
                    matches.append(path.stem)
            stdout = "".join(identity + "\n" for identity in matches).encode()
    elif argv[:2] == ["rm", "-f"]:
        selected = argv[2]
        state = p.load(root / (selected + ".json"))
        state["active"] = False
        changed = True
        stdout = (selected + "\n").encode()
    elif argv[:1] == ["cp"]:
        source, target = argv[1:]
        selected, destination = target.split(":", 1)
        state = p.load(root / (selected + ".json"))
        p.require(
            source == "-" and destination == state["destination"] + "/",
            "copy operands changed",
        )
        entries = {entry["name"]: entry for entry in observe_copy_stdin()}
        changed = True
        state["copied"] = {
            "payload": entries["./payload"]["data"],
            "binary": entries["./binary"]["data"],
            "payload_mode": entries["./payload"]["mode"],
            "wrapper_mode": entries["./probe-wrapper"]["mode"],
            "link": entries["./internal-link"]["type"] == "2",
            "target": entries["./internal-link"]["link"],
            "wrapper": base64.b64decode(entries["./probe-wrapper"]["data"]).decode(),
        }
    elif argv[:1] == ["exec"]:
        p.require(argv[1:3] == ["-u", "root"], "execution identity changed")
        if argv[3] != "-w":
            selected, command = argv[3], argv[4:]
            state = p.load(root / (selected + ".json"))
            if command == ["id", "-u"]:
                p.require(
                    state["active"] and state["copied"] is not None,
                    "UID probe before copy",
                )
                stdout = b"0\n"
            else:
                p.require(command[:2] == ["mkdir", "--"], "unexpected preparation")
                destination = command[2]
                if destination == "/tmp" or destination.endswith("/source"):
                    status, stderr = (
                        1,
                        b"simulated mkdir: existing destination or missing parent\n",
                    )
                else:
                    state["destination"] = destination
                    changed = True
        else:
            destination, selected, command = argv[4], argv[5], argv[6:]
            state = p.load(root / (selected + ".json"))
            p.require(
                state["active"]
                and state["destination"] == destination
                and state["copied"] is not None,
                "command before successful copy",
            )
            copied = state["copied"]
            program = (
                command[2] if command[:2] == ["python3", "-c"] else copied["wrapper"]
            )
            if "v.update(alive=" in program:
                value = {
                    "pid": 42,
                    "start_ticks": "100",
                    "uid": 0,
                    "alive": True,
                    "file_uid": 0,
                    "file_regular": True,
                    "file_bytes": base64.b64encode(
                        b"container-only root bytes\x00\xff\n"
                    ).decode(),
                    "link_uid": 0,
                    "link_is_symlink": True,
                    "link_target": "root-owned-file",
                    "payload": base64.b64encode(
                        b"container changed payload\n"
                    ).decode(),
                }
                stdout = p.canonical(value) + b"\n"
            elif "root-owned-file" in program:
                stdout = (
                    p.canonical({"pid": 42, "start_ticks": "100", "uid": 0}) + b"\n"
                )
                if command[-1] == "timeout":
                    # This real local CLI child is terminated by its sole owner;
                    # survivor presence is separately scripted by OBSERVE above.
                    p.write(root / (uuid.uuid4().hex + ".event"), p.canonical(record))
                    sys.stdout.buffer.write(stdout)
                    sys.stdout.buffer.flush()
                    time.sleep(60)
            else:
                arguments = (
                    command[3:] if command[:2] == ["python3", "-c"] else command[1:]
                )
                value = {
                    key: value for key, value in copied.items() if key != "wrapper"
                }
                value.update(
                    uid=observed_uid,
                    cwd=destination,
                    argv=arguments,
                    entries=["binary", "internal-link", "payload", "probe-wrapper"],
                )
                stdout = p.canonical(value) + b"\nSTDOUT\x00\xff\n"
                stderr = b"STDERR\x00\x80\n"
                status = int(arguments[-1])
    else:
        raise AssertionError("unexpected Docker CLI: " + repr(argv))
    if changed:
        assert selected is not None and state is not None
        path = root / (selected + ".json")
        # Other simulated CLI processes enumerate these records concurrently.
        # Publish the complete new state without removing the previous version.
        temporary = root / f".{selected}.{uuid.uuid4().hex}.tmp"
        try:
            p.write(temporary, p.canonical(state))
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)
    record.update(status=status, stdout_hex=stdout.hex(), stderr_hex=stderr.hex())
    p.write(root / (uuid.uuid4().hex + ".event"), p.canonical(record))
    sys.stdout.buffer.write(stdout)
    sys.stderr.buffer.write(stderr)
    return status
