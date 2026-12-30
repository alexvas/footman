"""Lightweight Docker-free CLI peer; no MCP SDK startup cost in cleanup budgets."""

import json
import os
import signal
import sys
import time
import uuid
from pathlib import Path

from tests import mcp_provenance as p

OWNER_LABEL = "io.footman.resource-owner"


def seed_container(store: Path, identity: str, owner: str) -> None:
    """Publish a test daemon's creation independently of the Footman process."""
    p.write_observation(store / f"{identity}.json", p.canonical({"owner": owner}))


def _filters(argv):
    return [argv[index + 1] for index, arg in enumerate(argv) if arg == "--filter"] + [
        arg.removeprefix("--filter=") for arg in argv if arg.startswith("--filter=")
    ]


def _matching_ids(store, filters):
    matches = []
    for path in sorted(store.glob("[!.]*.json")):
        value = p.load(path)
        if value is None:
            continue
        if all(
            term == f"id={path.stem}"
            or term == f"label={OWNER_LABEL}={value['owner']}"
            or term == f"label={OWNER_LABEL}"
            and value["owner"] is not None
            for term in filters
        ):
            matches.append(path.stem)
    return matches


def main():
    value = json.loads(os.environ["FOOTMAN_MCP_STUB"])
    argv = sys.argv[1:]
    filters = _filters(argv) if argv[:2] == ["container", "ls"] else []
    operation = (
        "launch"
        if argv[0] == "run"
        else "inspect"
        if argv[:2] == ["container", "inspect"]
        else "copy"
        if argv[0] == "cp"
        else "remove"
        if argv[0] == "rm"
        else "verify-ownership"
        if any(term.startswith(f"label={OWNER_LABEL}=") for term in filters)
        else "discover"
        if any(term.partition("=")[0] == "label" for term in filters)
        else "confirm"
        if argv[:2] == ["container", "ls"]
        else "resolve-exec-uid"
        if argv[:2] == ["exec", "-u"] and argv[4:] == ["id", "-u"]
        else "resolve-exec-gid"
        if argv[:2] == ["exec", "-u"] and argv[4:] == ["id", "-g"]
        else "prepare-snapshot-ownership"
        if len(argv) == 11
        and argv[:3] == ["exec", "-u", "root"]
        and argv[4:9] == ["chown", "-h", "-R", "-P", "--"]
        else "mkdir"
        if argv[:3] == ["exec", "-u", "root"] and argv[4:6] == ["mkdir", "--"]
        else "command"
    )
    # Call records are ephemeral observations, not durable provenance. File and
    # directory fsync must not consume the native helper's cleanup allowance.
    observed = {"operation": operation, "argv": argv}
    if operation == "prepare-snapshot-ownership" and value.get("partial_ownership"):
        # External fixture marker for a prefix of simulated work, not a chown.
        observed["simulated_partial_ownership"] = True
    if argv[:2] == ["cp", "-"]:
        # Fault tests observe invocation separately from the EOF-sequenced journal.
        if value.get("copy_prefix") is not None:
            started = Path(value["records"]).parent / f"copy-invoked-{os.getpid()}.json"
            p.write_observation(started, p.canonical(observed))
        if value.get("observe_copy_stdin"):
            from tests.docker_copy_observation import observe_copy_stdin

            observed["archive"] = observe_copy_stdin()
        else:
            fault = value.get("copy_fault")
            marker = value.get("copy_prefix")
            if marker is not None and not Path(marker).exists():
                prefix = (
                    b"not reading\n"
                    if fault == "unread"
                    else sys.stdin.buffer.read1(4096)
                )
                p.write_observation(Path(marker), prefix)
            if fault == "unread":
                release = Path(value["records"]).parent / "release-copy-read"
                end = time.monotonic() + 20
                while not release.exists():
                    if time.monotonic() >= end:
                        raise SystemExit("unread copy fixture release expired")
                    time.sleep(0.01)
            if fault != "early-exit":
                while sys.stdin.buffer.read(65536):
                    pass
    # A copy record is sequenced at EOF, not when the child first started.
    record = Path(value["records"]) / f"{time.time_ns()}-{os.getpid()}.json"
    p.write_observation(record, p.canonical(observed))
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
    store = Path(value["store"]) if value.get("store") else None
    if operation == "launch":
        identity = uuid.uuid7().hex * 2
        if store is not None and status == 0:
            prefix = f"--label={OWNER_LABEL}="
            owner = next(
                (
                    arg.removeprefix(prefix)
                    for arg in argv[: argv.index("--")]
                    if arg.startswith(prefix)
                ),
                None,
            )
            p.write_observation(
                store / f"{identity}.json", p.canonical({"owner": owner})
            )
        data = (identity + "\n").encode()
    elif operation == "inspect":
        data = (argv[-1] + "|running|sha256:" + "b" * 64 + "\n").encode()
        if store is not None:
            container = p.load(store / f"{argv[-1]}.json")
            if container is None:
                status, data = 1, b""
            elif any("Config.Labels" in arg for arg in argv):
                labels = {OWNER_LABEL: container["owner"]} if container["owner"] else {}
                data = (json.dumps(labels) + "\n").encode()
    elif operation == "remove" and store is not None:
        if status == 0 or value.get("remove_despite_failure"):
            (store / f"{argv[-1]}.json").unlink(missing_ok=True)
        data = b""
    elif operation in {"discover", "verify-ownership", "confirm"} and store is not None:
        data = (
            "".join(
                f"{identity}\n" for identity in _matching_ids(store, filters)
            ).encode()
            if status == 0
            else b""
        )
        if operation == "verify-ownership" and status == 0:
            override = value.get("verify_stdout")
            if override is not None:
                data = override.encode()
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
    elif operation == "resolve-exec-uid":
        data = value.get("exec_uid_stdout", "0\n").encode()
    elif operation == "resolve-exec-gid":
        data = value.get("exec_gid_stdout", "0\n").encode()
    elif operation == "command":
        time.sleep(value["delay"])
        data = b"command stdout\x00\xff\n"
        sys.stderr.buffer.write(b"command stderr\x00\xfe\n")
    else:
        data = b""
    sys.stdout.buffer.write(data)
    sys.stdout.buffer.flush()
    sys.stderr.buffer.flush()
    if status < 0:
        # The peer terminates itself; the test owns no borrowed signal/wait path.
        os.kill(os.getpid(), signal.Signals(-status))
    raise SystemExit(status)
